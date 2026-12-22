"""Bounded ingestion and a recoverable document lifecycle over SQLite + Chroma."""
import hashlib
import json
import logging
from pathlib import Path, PureWindowsPath
import re
import sqlite3
import uuid
import zipfile
from functools import cached_property

import aiofiles
from fastapi import HTTPException, UploadFile
from langchain_core.documents import Document as Chunk
from starlette.concurrency import run_in_threadpool

from .config import Settings
from .document_catalog import now
from .storage import get_embeddings, open_vectorstore
from .demo_limits import DemoPolicy, storage_admission

logger = logging.getLogger(__name__)
MIME_TYPES = {
    '.pdf': {'application/pdf'},
    '.docx': {'application/vnd.openxmlformats-officedocument.wordprocessingml.document'},
    '.txt': {'text/plain'}, '.md': {'text/plain', 'text/markdown', 'text/x-markdown'},
}


class DocumentProcessor:
    def __init__(self, config: Settings):
        self.config = config
        config.create_directories()
        self.upload_dir = config.upload_dir
        self.embeddings = None
        pipeline = (config.embedding_model, config.embedding_normalize,
                    config.document_chunk_size, config.document_chunk_overlap, 'extraction-v3-docx-tables')
        if config.embedding_provider == 'cloudflare':
            pipeline += ('cloudflare', '@cf/baai/bge-small-en-v1.5', 'mean')
        self.pipeline_hash = hashlib.sha256(json.dumps(pipeline).encode()).hexdigest()

    @cached_property
    def text_splitter(self):
        # Importing langchain's splitter package also loads optional ML libraries.
        # Keep that cost out of API import and metadata-only operations.
        from langchain_text_splitters import RecursiveCharacterTextSplitter
        return RecursiveCharacterTextSplitter(
            chunk_size=self.config.document_chunk_size,
            chunk_overlap=self.config.document_chunk_overlap,
            separators=['\n\n', '\n', ' ', ''])

    def get_embeddings(self):
        if self.embeddings is None:
            self.embeddings = get_embeddings(self.config)
        return self.embeddings

    def _scope(self, user_id):
        if user_id is None:
            return '__default__', self.config.data_dir
        try:
            return user_id, self.config.user_vectorstore_path(user_id)
        except ValueError:
            raise HTTPException(422, 'Invalid user ID') from None

    def _store(self, path, *, indexing=False):
        return open_vectorstore(path, self.config,
                                self.get_embeddings() if indexing else None,
                                metadata_only=not indexing)

    @staticmethod
    def _filename(upload):
        value = upload.filename or ''
        name = PureWindowsPath(value.replace('\\', '/')).name
        if not name or len(name) > 255 or any(ord(c) < 32 for c in name):
            raise HTTPException(400, 'A valid filename is required')
        extension = Path(name).suffix.lower()
        if extension not in MIME_TYPES:
            raise HTTPException(415, 'Supported file types: PDF, DOCX, TXT, MD')
        mime = (upload.content_type or '').split(';', 1)[0].lower()
        if mime and mime not in MIME_TYPES[extension] | {'application/octet-stream'}:
            raise HTTPException(415, 'Content type does not match the supported file extension')
        return name, extension

    async def _save_upload(self, upload, extension, owner):
        directory = self.upload_dir / owner
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f'{uuid.uuid4().hex}{extension}'
        size = 0
        digest = hashlib.sha256()
        try:
            await upload.seek(0)
            async with aiofiles.open(path, 'xb') as handle:
                while True:
                    part = await upload.read(64 * 1024)
                    if not part:
                        break
                    size += len(part)
                    if size > self.config.max_upload_bytes:
                        raise HTTPException(413, 'File exceeds MAX_UPLOAD_BYTES')
                    digest.update(part)
                    await handle.write(part)
            if size == 0:
                raise HTTPException(400, 'The uploaded file is empty')
            return path, digest.hexdigest()
        except BaseException:
            path.unlink(missing_ok=True)
            try:
                directory.rmdir()
            except OSError:
                pass
            raise

    def extract_segments(self, path, extension):
        """Preserve source locations before splitting; no original file retention."""
        segments = []
        chars = 0

        def add(text, **metadata):
            nonlocal chars
            text = text or ''
            chars += len(text)
            if chars > self.config.max_extracted_chars:
                raise HTTPException(413, 'Extracted text exceeds MAX_EXTRACTED_CHARS')
            if text.strip():
                segments.append(Chunk(page_content=text, metadata=metadata))

        try:
            if extension == '.pdf':
                from PyPDF2 import PdfReader
                with path.open('rb') as handle:
                    reader = PdfReader(handle)
                    if reader.is_encrypted:
                        raise HTTPException(400, 'Encrypted PDFs are not supported')
                    if len(reader.pages) > self.config.max_document_pages:
                        raise HTTPException(413, 'PDF exceeds MAX_DOCUMENT_PAGES')
                    for number, page in enumerate(reader.pages, 1):
                        text = page.extract_text() if '/Contents' in page else ''
                        add(text, page=number)
            elif extension == '.docx':
                from docx import Document
                from docx.table import Table
                from docx.text.paragraph import Paragraph
                with zipfile.ZipFile(path) as archive:
                    entries = archive.infolist()
                    if len(entries) > self.config.max_docx_archive_entries or sum(e.file_size for e in entries) > self.config.max_docx_uncompressed_bytes:
                        raise HTTPException(413, 'DOCX archive exceeds extraction limits')
                doc = Document(path)
                section = ''
                paragraph_index = table_index = 0
                for element in doc.element.body:
                    if element.tag.endswith('}p'):
                        paragraph_index += 1
                        paragraph = Paragraph(element, doc)
                        if paragraph.style and paragraph.style.name.startswith('Heading'):
                            section = paragraph.text
                        add(paragraph.text, paragraph=paragraph_index, section=section)
                    elif element.tag.endswith('}tbl'):
                        table_index += 1
                        table = Table(element, doc)
                        rows = iter(' | '.join(c.text for c in row.cells) for row in table.rows)
                        first = next(rows, '')
                        prefix = (section + '\n' if section else '') + first
                        block = prefix
                        for row in rows:
                            if len(block) + 1 + len(row) > self.config.document_chunk_size and block != prefix:
                                add(block, table=table_index, section=section)
                                block = prefix
                            block += '\n' + row
                        if first or block != prefix:
                            add(block, table=table_index, section=section)
            else:
                data = path.read_bytes()
                if data.startswith((b'\xff\xfe', b'\xfe\xff')):
                    text, encoding = data.decode('utf-16'), 'utf-16'
                else:
                    try:
                        text, encoding = data.decode('utf-8-sig'), 'utf-8'
                    except UnicodeDecodeError:
                        text, encoding = data.decode('latin-1'), 'latin-1'
                if any(ord(c) < 32 and c not in '\n\r\t\f' for c in text):
                    raise HTTPException(400, 'File contains binary or unsupported control data')
                if extension == '.md':
                    section, lines, fenced = '', [], False
                    for line in text.splitlines(keepends=True):
                        if line.lstrip().startswith(('```', '~~~')):
                            fenced = not fenced
                        heading = re.match(r'^ {0,3}#{1,6}\s+(.+)', line) if not fenced else None
                        if heading:
                            add(''.join(lines), section=section, encoding=encoding)
                            section, lines = heading.group(1).strip(), []
                        lines.append(line)
                    add(''.join(lines), section=section, encoding=encoding)
                else:
                    add(text, encoding=encoding)
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(400, 'Cannot extract this document; it may be corrupt or unsupported') from None
        if extension == '.docx':
            grouped, pending = [], []
            def flush():
                if pending:
                    meta = dict(pending[0].metadata)
                    meta['paragraph_end'] = pending[-1].metadata.get('paragraph', 0)
                    title = meta.get('section', '')
                    grouped.append(Chunk(page_content='\n\n'.join(([title] if title else []) + [s.page_content for s in pending]), metadata=meta))
                    pending.clear()
            for segment in segments:
                if pending and (segment.metadata.get('section') != pending[0].metadata.get('section') or 'table' in segment.metadata):
                    flush()
                if 'table' in segment.metadata:
                    grouped.append(segment)
                elif segment.page_content != segment.metadata.get('section'):
                    pending.append(segment)
            flush()
            segments = grouped
        if not segments:
            raise HTTPException(400, 'No extractable text found; scanned PDFs require OCR, which is not supported yet')
        return segments

    @staticmethod
    def _delete_ids(store, ids):
        for start in range(0, len(ids), 128):
            store.delete(ids=ids[start:start + 128])

    def _cleanup_retired(self, store, record):
        self._delete_ids(store, record.get('retired_ids', []))
        record['retired_ids'] = []
        store.catalog.write(record)

    def _adopt_legacy(self, store, owner):
        """Attach identities to historical chunks without deleting or re-embedding."""
        result = store.get(include=['metadatas'])
        groups = {}
        for chunk_id, metadata in zip(result['ids'], result['metadatas']):
            metadata = metadata or {}
            if 'document_id' not in metadata:
                groups.setdefault(metadata.get('source', 'legacy-document'), []).append((chunk_id, metadata))
        for source, entries in groups.items():
            document_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f'legacy:{owner}:{source}'))
            record = store.catalog.get(document_id)
            if record is None:
                record = dict(document_id=document_id, owner_id=owner, filename=str(source),
                              content_hash=None, file_type=Path(str(source)).suffix.lower(),
                              status='ready', generation='legacy', pipeline_hash=None,
                              chunk_ids=[entry[0] for entry in entries], retired_ids=[],
                              created_at=now(), updated_at=now(), last_error=None, legacy=True)
                store.catalog.write(record)
            # Persist the original IDs before updating metadata so interrupted
            # adoption and deletion remain recoverable without losing old chunks.
            for start in range(0, len(entries), 128):
                batch = entries[start:start + 128]
                store._collection.update(ids=[e[0] for e in batch], metadatas=[
                    {**e[1], 'document_id': document_id, 'generation': 'legacy', 'owner_id': owner} for e in batch])

    def _recover(self, store):
        for attempt in store.catalog.attempts():
            record = store.catalog.get(attempt['document_id'])
            self._delete_ids(store, attempt['chunk_ids'])
            if record:
                if record['status'] == 'processing':
                    record.update(status='failed', last_error=record.get('last_error') or 'interrupted_processing', updated_at=now())
                store.catalog.write(record, attempt=None)
        for record in store.catalog.all():
            if record['status'] == 'deleting':
                self._delete_ids(store, record['chunk_ids'] + record.get('retired_ids', []))
                store.catalog.remove(record['document_id'])
            elif record.get('retired_ids'):
                self._cleanup_retired(store, record)

    def _response(self, record, duplicate=False):
        return dict(status='success', message='Document already indexed' if duplicate else 'Document indexed',
                    document_id=record['document_id'], document_name=record['filename'],
                    chunks_created=0 if duplicate else len(record['chunk_ids']),
                    chunks=len(record['chunk_ids']), duplicate=duplicate,
                    processing_status=record['status'], cleanup_pending=bool(record.get('retired_ids')))

    def _index_saved(self, path, digest, filename, extension, owner, directory, replace_id):
        with storage_admission(self.config):
            return self._index_locked(path, digest, filename, extension, owner, directory, replace_id)

    def _index_locked(self, path, digest, filename, extension, owner, directory, replace_id):
        store = self._store(directory)
        with store.catalog.mutation():
            self._adopt_legacy(store, owner)
            self._recover(store)
            records = store.catalog.all(owner)
            previous = store.catalog.get(replace_id) if replace_id else None
            if replace_id and (not previous or previous['owner_id'] != owner):
                raise HTTPException(404, 'Document not found')
            matching = next((r for r in records if r['content_hash'] == digest and r['file_type'] == extension and r['status'] == 'ready'), None)
            if matching:
                if replace_id and matching['document_id'] != replace_id:
                    raise HTTPException(409, 'This content is already indexed as another document')
                if matching['pipeline_hash'] == self.pipeline_hash:
                    return self._response(matching, duplicate=True)
                if not replace_id:
                    raise HTTPException(409, 'Index settings changed; replace this document by ID to reindex it')
            if not replace_id:
                previous = next((r for r in records if r['content_hash'] == digest and r['file_type'] == extension and r['status'] == 'failed'), None)
            others = [r for r in records if not previous or r['document_id'] != previous['document_id']]
            if owner != '__default__' and len(others) >= self.config.max_workspace_documents:
                raise HTTPException(413, 'Workspace document allowance reached; delete a document first')
            document_id = previous['document_id'] if previous else str(uuid.uuid5(uuid.NAMESPACE_URL, f'{owner}:{digest}:{extension}'))
            sequence = 0
            while not previous and store.catalog.get(document_id):
                sequence += 1
                document_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f'{owner}:{digest}:{extension}:{sequence}'))
            generation = hashlib.sha256((digest + self.pipeline_hash).encode()).hexdigest()[:32]
            record = previous or dict(document_id=document_id, owner_id=owner, filename=filename,
                                     content_hash=digest, file_type=extension, status='processing',
                                     generation=generation, pipeline_hash=self.pipeline_hash,
                                     chunk_ids=[], retired_ids=[], created_at=now(), updated_at=now(),
                                     last_error=None, legacy=False)
            attempt = dict(document_id=document_id, generation=generation, chunk_ids=[])
            store.catalog.write(record, attempt=attempt)
            try:
                segments = self.extract_segments(path, extension)
                chunks = []
                for segment in segments:
                    for text in self.text_splitter.split_text(segment.page_content):
                        index = len(chunks)
                        if index >= self.config.max_document_chunks:
                            raise HTTPException(413, 'Document exceeds MAX_DOCUMENT_CHUNKS')
                        chunk_id = f'{document_id}:{generation}:{index}'
                        chunks.append(Chunk(id=chunk_id, page_content=text, metadata={
                            **segment.metadata, 'source': filename, 'document_id': document_id,
                            'generation': generation, 'owner_id': owner, 'chunk_id': index,
                            'file_type': extension, 'document_type': 'uploaded_document'}))
                if owner != '__default__' and len(chunks) + sum(len(r['chunk_ids']) for r in others) > self.config.max_workspace_chunks:
                    raise HTTPException(413, 'Workspace chunk allowance reached; delete documents or upload a smaller file')
                # Conservative admission estimate, not a promise of an exact physical cap.
                reserve = 1024 * 1024 + sum(8192 + len(c.page_content.encode('utf-8')) * 4 for c in chunks)
                DemoPolicy(self.config, None).check_disk(directory, reserve=reserve)
                attempt['chunk_ids'] = [c.id for c in chunks]
                store.catalog.write(record, attempt=attempt)
                index_store = self._store(directory, indexing=True)
                for start in range(0, len(chunks), 128):
                    batch = chunks[start:start + 128]
                    index_store.add_documents(batch, ids=[c.id for c in batch])
                retired = record['chunk_ids'] + record.get('retired_ids', [])
                published = dict(record, filename=filename, content_hash=digest, file_type=extension,
                                 status='ready', generation=generation, pipeline_hash=self.pipeline_hash,
                                 chunk_ids=attempt['chunk_ids'], retired_ids=retired,
                                 updated_at=now(), last_error=None, legacy=False)
                store.catalog.write(published, attempt=None)
            except Exception as exc:
                record.update(last_error='invalid_document' if isinstance(exc, HTTPException) else 'indexing_failed', updated_at=now())
                if record['status'] != 'ready':
                    record['status'] = 'failed'
                # Retain recovery intent if vector cleanup cannot finish now.
                store.catalog.write(record)
                try:
                    self._delete_ids(store, attempt['chunk_ids'])
                    store.catalog.write(record, attempt=None)
                except Exception:
                    logger.warning('Index cleanup pending for document %s', document_id)
                if isinstance(exc, HTTPException):
                    raise
                logger.warning('Indexing failed for document %s (%s)', document_id, type(exc).__name__)
                raise HTTPException(503, 'Document indexing failed; retry the upload') from None
            try:
                self._cleanup_retired(store, published)
            except Exception:
                logger.warning('Retired vector cleanup pending for document %s', document_id)
            return self._response(published)

    async def process_and_store_document(self, upload_file: UploadFile, user_id=None, replace_id=None):
        path = None
        try:
            owner, directory = self._scope(user_id)
            filename, extension = self._filename(upload_file)
            DemoPolicy(self.config, None).check_disk(directory, reserve=self.config.max_upload_bytes)
            path, digest = await self._save_upload(upload_file, extension, owner)
            return await run_in_threadpool(self._index_saved, path, digest, filename, extension, owner, directory, replace_id)
        except HTTPException:
            raise
        except sqlite3.OperationalError:
            raise HTTPException(503, 'Document catalog is unavailable or busy; retry later') from None
        except Exception:
            raise HTTPException(503, 'Document storage is unavailable; retry later') from None
        finally:
            try:
                if path:
                    path.unlink(missing_ok=True)
                    try:
                        path.parent.rmdir()
                    except OSError:
                        pass  # Another upload may still use the owner's staging directory.
            finally:
                await upload_file.close()

    def list_user_documents(self, user_id):
        owner, directory = self._scope(user_id)
        if self.config.storage_provider == 'local' and not directory.exists():
            return []
        try:
            store = self._store(directory)
            with store.catalog.mutation():
                self._adopt_legacy(store, owner)
                self._recover(store)
                return [dict(document_id=r['document_id'], owner_id=r['owner_id'], name=r['filename'],
                             content_hash=r['content_hash'], file_type=r['file_type'], status=r['status'],
                             chunks=len(r['chunk_ids']), chunk_ids=r['chunk_ids'],
                             created_at=r['created_at'], updated_at=r['updated_at'],
                             last_error=r['last_error'], legacy=r.get('legacy', False),
                             document_type='uploaded_document') for r in store.catalog.all(owner)]
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503, 'Document catalog or vector storage is unavailable') from None

    def delete_user_document(self, user_id, document_id):
        owner, directory = self._scope(user_id)
        if self.config.storage_provider == 'local' and not directory.exists():
            raise HTTPException(404, 'Document not found')
        try:
            store = self._store(directory)
            with store.catalog.mutation():
                self._adopt_legacy(store, owner)
                record = store.catalog.get(document_id)
                if not record or record['owner_id'] != owner:
                    raise HTTPException(404, 'Document not found')
                count = len(record['chunk_ids'])
                store.catalog.mark_deleting([record])
                self._recover(store)
                return dict(status='success', document_id=document_id, deleted_chunks=count, message='Document deleted')
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503, 'Deletion is pending; retry by document ID') from None

    def clear_user_documents(self, user_id):
        owner, directory = self._scope(user_id)
        if self.config.storage_provider == 'local' and not directory.exists():
            return dict(status='success', deleted_documents=0, message='Knowledge base is empty')
        try:
            store = self._store(directory)
            with store.catalog.mutation():
                self._adopt_legacy(store, owner)
                records = store.catalog.all(owner)
                store.catalog.mark_deleting(records)
                self._recover(store)
                return dict(status='success', deleted_documents=len(records), message='Knowledge base cleared')
        except Exception:
            raise HTTPException(503, 'Clear operation is pending; retry to finish cleanup') from None
