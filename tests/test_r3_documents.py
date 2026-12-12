"""R3 lifecycle tests: real Chroma/SQLite, fixture embeddings, no paid API calls."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT))

from docx import Document
from fastapi import HTTPException, UploadFile
from fastapi.testclient import TestClient
from langchain_core.documents import Document as Chunk
from langchain_core.embeddings import Embeddings

from ragchallenge.api import api, storage
from ragchallenge.api.config import Settings
from ragchallenge.api.document_catalog import now
from ragchallenge.api.document_processor import DocumentProcessor
from ragchallenge.api.managed_vectorstore import ManagedChroma


class FixtureEmbeddings(Embeddings):
    def embed_query(self, text):
        return [1.] + [text.lower().count(c) / max(len(text), 1) for c in 'abcdefg']

    def embed_documents(self, texts):
        return [self.embed_query(text) for text in texts]


def pdf_bytes(pages):
    """Small valid PDF fixture with extractable text and optional blank pages."""
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>',
               ('<< /Type /Pages /Count %d /Kids [%s] >>' %
                (len(pages), ' '.join(f'{4+2*i} 0 R' for i in range(len(pages))))).encode(),
               b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    for i, text in enumerate(pages):
        objects.append(('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] '
                        '/Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>' % (5+2*i)).encode())
        escaped = (text or '').replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
        content = f'BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET'.encode()
        objects.append(f'<< /Length {len(content)} >>\nstream\n'.encode() + content + b'\nendstream')
    result = bytearray(b'%PDF-1.4\n')
    offsets = [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(result))
        result.extend(f'{i} 0 obj\n'.encode() + obj + b'\nendobj\n')
    xref = len(result)
    result.extend(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode())
    for offset in offsets[1:]:
        result.extend(f'{offset:010} 00000 n \n'.encode())
    result.extend(f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF'.encode())
    return bytes(result)


def docx_bytes():
    doc = Document()
    doc.add_heading('Deployment', level=1)
    doc.add_paragraph('The application codename is Cedar.')
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = 'Port'
    table.cell(0, 1).text = '8082'
    output = BytesIO()
    doc.save(output)
    return output.getvalue()


class DocumentLifecycleTests(unittest.TestCase):
    def setUp(self):
        (ROOT / 'tmp').mkdir(exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(prefix='r3-test-', dir=ROOT / 'tmp')
        self.config = Settings(_env_file=None, storage_root=Path(self.tmp.name) / 'data', llm_provider='mock')
        self.embedding_patch = patch.object(storage, '_load_embeddings', return_value=FixtureEmbeddings())
        self.embedding_patch.start()
        self.app = api.create_app(self.config)
        self.client = TestClient(self.app)
        self.client.__enter__()
        self.processor = self.app.state.document_processor

    def tearDown(self):
        self.client.__exit__(None, None, None)
        self.embedding_patch.stop()
        from chromadb.api.shared_system_client import SharedSystemClient
        for identifier, system in list(SharedSystemClient._identifier_to_system.items()):
            if str(identifier).startswith(self.tmp.name):
                system.stop()
                del SharedSystemClient._identifier_to_system[identifier]
        import gc
        gc.collect()
        self.tmp.cleanup()

    def upload(self, name='facts.txt', data=b'The project codename is Cedar.', owner='alice'):
        return self.client.post('/documents/upload', params={'user_id': owner},
                                files={'file': (name, data, 'application/octet-stream')})

    def store(self, owner='alice'):
        return storage.open_vectorstore(self.config.user_vectorstore_path(owner), self.config)

    def records(self, owner='alice'):
        response = self.client.get(f'/documents/list/{owner}')
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()['documents']

    def assert_no_uploads(self):
        self.assertEqual(list(self.config.upload_dir.iterdir()), [])

    def test_all_formats_upload_list_retrieve_delete_with_locations(self):
        cases = [('facts.txt', b'Cedar plain text', None),
                 ('facts.md', b'# Deployment\nCedar uses port 8082.', ('section', 'Deployment')),
                 ('facts.pdf', pdf_bytes([None, 'Cedar appears on page two.']), ('page', 2)),
                 ('facts.docx', docx_bytes(), ('section', 'Deployment'))]
        for name, content, location in cases:
            with self.subTest(name=name):
                response = self.upload(name, content)
                self.assertEqual(response.status_code, 200, response.text)
                document_id = response.json()['document_id']
                record = next(r for r in self.records() if r['document_id'] == document_id)
                self.assertEqual(record['status'], 'ready')
                self.assertEqual(record['owner_id'], 'alice')
                chunks = self.store().similarity_search('Cedar', k=100)
                found = [d for d in chunks if d.metadata['document_id'] == document_id]
                self.assertTrue(found)
                if location:
                    self.assertTrue(any(d.metadata.get(location[0]) == location[1] for d in found))
                if name.endswith('.docx'):
                    self.assertTrue(any('8082' in d.page_content and 'table' in d.metadata for d in found))
                deleted = self.client.delete(f'/documents/alice/{document_id}')
                self.assertEqual(deleted.status_code, 200, deleted.text)
                self.assertFalse(any(d.metadata.get('document_id') == document_id for d in self.store().similarity_search('Cedar', k=100)))
        self.assertEqual(self.records(), [])
        self.assert_no_uploads()

    def test_duplicate_content_is_idempotent_after_reopening(self):
        first = self.upload().json()
        response = self.upload('renamed.txt')
        self.assertEqual(response.status_code, 200, response.text)
        second = response.json()
        self.assertEqual(first['document_id'], second['document_id'])
        self.assertTrue(second['duplicate'])
        self.assertEqual(second['chunks_created'], 0)
        processor = DocumentProcessor(self.config)
        reopened = asyncio.run(processor.process_and_store_document(UploadFile(filename='facts.txt', file=BytesIO(b'The project codename is Cedar.')), 'alice'))
        self.assertTrue(reopened['duplicate'])
        self.assertEqual(self.store()._collection.count(), first['chunks'])
        self.assertEqual(len(self.records()), 1)

    def test_concurrent_duplicate_uploads_serialize(self):
        def submit():
            processor = DocumentProcessor(self.config)
            return asyncio.run(processor.process_and_store_document(UploadFile(filename='same.txt', file=BytesIO(b'Concurrent fixture')), 'alice'))
        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = list(pool.map(lambda _: submit(), range(2)))
        self.assertEqual(a['document_id'], b['document_id'])
        self.assertEqual(sum(r['duplicate'] for r in (a, b)), 1)
        self.assertEqual(self.store()._collection.count(), a['chunks'])

    def test_same_filename_different_contents_are_independent(self):
        a = self.upload('same.txt', b'Alpha content').json()
        b = self.upload('same.txt', b'Beta content').json()
        self.assertNotEqual(a['document_id'], b['document_id'])
        self.assertEqual(len(self.records()), 2)
        self.assertEqual(self.client.delete('/documents/alice/same.txt').status_code, 404)
        self.assertEqual(self.client.delete(f"/documents/alice/{a['document_id']}").status_code, 200)
        self.assertEqual([r['document_id'] for r in self.records()], [b['document_id']])

    def test_replacement_preserves_identity_and_retires_old_chunks(self):
        old = self.upload().json()
        result = self.client.put(f"/documents/alice/{old['document_id']}", files={'file': ('replacement.txt', b'The new codename is Birch.')})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()['document_id'], old['document_id'])
        docs = self.store().similarity_search('codename', k=100)
        self.assertTrue(any('Birch' in d.page_content for d in docs))
        self.assertFalse(any('Cedar' in d.page_content for d in docs))
        self.assertEqual(len(self.records()), 1)
        # The original bytes may be uploaded as a separate document afterwards.
        restored = self.upload().json()
        self.assertNotEqual(restored['document_id'], old['document_id'])

    def test_failed_index_and_failed_cleanup_hide_partial_vectors_then_retry(self):
        real_add = ManagedChroma.add_documents
        def partial(store, documents, **kwargs):
            real_add(store, documents[:1], ids=kwargs['ids'][:1])
            raise RuntimeError('private failure details')
        with patch.object(ManagedChroma, 'add_documents', partial), patch.object(ManagedChroma, 'delete', side_effect=RuntimeError('cleanup unavailable')):
            response = self.upload()
            self.assertEqual(response.status_code, 503)
            self.assertNotIn('private failure', response.text)
            self.assertGreater(self.store()._collection.count(), 0)
            self.assertEqual(self.store().similarity_search('Cedar', k=100), [])
        failed_id = self.records()[0]['document_id']
        self.assertEqual(self.records()[0]['status'], 'failed')
        response = self.upload()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['document_id'], failed_id)
        self.assertEqual(self.store()._collection.count(), response.json()['chunks'])
        self.assert_no_uploads()

    def test_failed_replacement_keeps_previous_version(self):
        original = self.upload().json()
        real_add = ManagedChroma.add_documents
        def partial(store, documents, **kwargs):
            real_add(store, documents, **kwargs)
            raise RuntimeError('embedding publication failed')
        with patch.object(ManagedChroma, 'add_documents', partial), patch.object(ManagedChroma, 'delete', side_effect=RuntimeError('cleanup failed')):
            response = self.client.put(f"/documents/alice/{original['document_id']}", files={'file': ('new.txt', b'Unpublished Birch version')})
            self.assertEqual(response.status_code, 503)
            docs = self.store().similarity_search('codename', k=100)
            self.assertTrue(any('Cedar' in d.page_content for d in docs))
            self.assertFalse(any('Birch' in d.page_content for d in docs))
        self.assertEqual(self.records()[0]['status'], 'ready')

    def test_successful_replacement_with_cleanup_failure_hides_retired_chunks(self):
        original = self.upload().json()
        with patch.object(ManagedChroma, 'delete', side_effect=RuntimeError('cleanup failed')):
            response = self.client.put(f"/documents/alice/{original['document_id']}", files={'file': ('new.txt', b'Published Birch version')})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertTrue(response.json()['cleanup_pending'])
            docs = self.store().similarity_search('version', k=100)
            self.assertTrue(any('Birch' in d.page_content for d in docs))
            self.assertFalse(any('Cedar' in d.page_content for d in docs))
        self.records()  # a subsequent management request finishes deferred cleanup
        self.assertEqual(self.store()._collection.count(), response.json()['chunks'])

    def test_interrupted_attempt_recovers_on_next_management_request(self):
        class SimulatedCrash(BaseException):
            pass
        real_add = ManagedChroma.add_documents
        def interrupted(store, documents, **kwargs):
            real_add(store, documents, **kwargs)
            raise SimulatedCrash()
        with patch.object(ManagedChroma, 'add_documents', interrupted):
            with self.assertRaises(SimulatedCrash):
                asyncio.run(self.processor.process_and_store_document(UploadFile(filename='crash.txt', file=BytesIO(b'Interrupted upload')), 'alice'))
        self.assertEqual(self.store().similarity_search('upload', k=100), [])
        restarted = DocumentProcessor(self.config)
        records = restarted.list_user_documents('alice')
        self.assertEqual(records[0]['status'], 'failed')
        self.assertEqual(records[0]['last_error'], 'interrupted_processing')
        self.assertEqual(self.store()._collection.count(), 0)
        self.assert_no_uploads()

    def test_failed_deletion_is_hidden_and_retryable(self):
        result = self.upload().json()
        with patch.object(ManagedChroma, 'delete', side_effect=RuntimeError('disk unavailable')):
            response = self.client.delete(f"/documents/alice/{result['document_id']}")
            self.assertEqual(response.status_code, 503)
            self.assertEqual(self.store().similarity_search('Cedar', k=100), [])
        response = self.client.delete(f"/documents/alice/{result['document_id']}")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.records(), [])

    def test_list_failure_is_not_an_empty_knowledge_base(self):
        self.upload()
        with patch.object(self.processor, '_store', side_effect=sqlite3.OperationalError('private path')):
            response = self.client.get('/documents/list/alice')
        self.assertEqual(response.status_code, 503)
        self.assertNotIn('private path', response.text)
        self.assertEqual(self.records('unknown-user'), [])

    def test_limits_reject_oversized_upload_and_cleanup(self):
        self.config.max_upload_bytes = 16
        response = self.upload(data=b'A' * 17)
        self.assertEqual(response.status_code, 413, response.text)
        self.assert_no_uploads()

    def test_upload_reads_in_bounded_chunks_and_closes_input(self):
        class BoundedUpload(UploadFile):
            async def read(self, size=-1):
                if size <= 0 or size > 64 * 1024:
                    raise AssertionError('Unbounded upload read')
                return await super().read(size)
        source = BoundedUpload(filename='stream.txt', file=BytesIO(b'Bounded stream input'))
        result = asyncio.run(self.processor.process_and_store_document(source, 'alice'))
        self.assertEqual(result['status'], 'success')
        self.assertTrue(source.file.closed)
        self.assert_no_uploads()

    def test_mime_mismatch_and_client_paths(self):
        response = self.client.post('/documents/upload', files={'file': ('fake.pdf', b'fake', 'image/png')})
        self.assertEqual(response.status_code, 415)
        response = self.upload('C:\\fakepath\\notes.txt', b'Path fixture')
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['document_name'], 'notes.txt')

    def test_management_does_not_need_embeddings(self):
        uploaded = self.upload().json()
        with patch.object(storage, '_load_embeddings', side_effect=RuntimeError('offline model')):
            self.assertEqual(len(self.records()), 1)
            response = self.client.delete(f"/documents/alice/{uploaded['document_id']}")
            self.assertEqual(response.status_code, 200, response.text)

    def test_request_limit_checks_content_length_and_chunked_stream(self):
        self.config.max_upload_bytes = 16
        response = self.client.post('/documents/upload', headers={'Content-Length': '70000'}, content=b'x')
        self.assertEqual(response.status_code, 413)
        boundary = 'test-boundary'
        def body():
            yield f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="x.txt"\r\n\r\n'.encode()
            yield b'x' * 70000
            yield f'\r\n--{boundary}--\r\n'.encode()
        response = self.client.post('/documents/upload', headers={'Content-Type': f'multipart/form-data; boundary={boundary}'}, content=body())
        self.assertEqual(response.status_code, 413, response.text)
        self.assert_no_uploads()

    def test_invalid_empty_corrupt_and_binary_inputs(self):
        for name, data, code in [('x.exe', b'not allowed', 415), ('empty.txt', b'', 400),
                                 ('blank.txt', b' \n\t', 400), ('bad.pdf', b'not pdf', 400),
                                 ('bad.docx', b'not zip', 400), ('binary.txt', b'abc\x00def', 400),
                                 ('blank.pdf', pdf_bytes([None]), 400)]:
            with self.subTest(name=name):
                response = self.upload(name, data)
                self.assertEqual(response.status_code, code, response.text)
                self.assert_no_uploads()

    def test_encrypted_pdf_is_rejected(self):
        from PyPDF2 import PdfWriter
        writer = PdfWriter()
        writer.add_blank_page(width=612, height=792)
        writer.encrypt('fixture-password')
        output = BytesIO()
        writer.write(output)
        response = self.upload('encrypted.pdf', output.getvalue())
        self.assertEqual(response.status_code, 400, response.text)
        self.assertIn('Encrypted', response.text)
        self.assert_no_uploads()

    def test_encoding_fallback_and_utf16(self):
        for name, data in [('latin.txt', 'Caf\u00e9'.encode('latin-1')), ('utf16.txt', 'Snowman \u2603'.encode('utf-16'))]:
            self.assertEqual(self.upload(name, data).status_code, 200)
        self.assertEqual(len(self.records()), 2)

    def test_extraction_page_chunk_and_archive_limits(self):
        self.config.max_extracted_chars = 8
        self.assertEqual(self.upload(data=b'long document text').status_code, 413)
        self.config.max_extracted_chars = 1_000_000
        self.config.max_document_pages = 1
        self.assertEqual(self.upload('pages.pdf', pdf_bytes(['one', 'two'])).status_code, 413)
        self.config.max_docx_uncompressed_bytes = 100
        self.assertEqual(self.upload('large.docx', docx_bytes()).status_code, 413)
        self.config.max_document_chunks = 1
        self.assertEqual(self.upload('chunks.txt', b'Words and spaces. ' * 200).status_code, 413)
        self.assert_no_uploads()

    def test_bulk_results_count_and_limit(self):
        response = self.client.post('/documents/upload-multiple', params={'user_id': 'alice'},
                                    files=[('files', ('good.txt', b'good')), ('files', ('bad.exe', b'bad'))])
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['successful_uploads'], 1)
        self.assertEqual(response.json()['failed_uploads'], 1)
        self.assertEqual(response.json()['results'][1]['status_code'], 415)
        self.config.max_batch_files = 1
        response = self.client.post('/documents/upload-multiple', files=[('files', ('a.txt', b'a')), ('files', ('b.txt', b'b'))])
        self.assertEqual(response.status_code, 413)
        self.assert_no_uploads()

    def test_clear_requires_confirmation_and_preserves_other_scope(self):
        self.upload()
        self.upload(owner='bob')
        self.assertEqual(self.client.post('/documents/clear/alice').status_code, 400)
        self.assertEqual(len(self.records()), 1)
        self.assertEqual(self.client.post('/documents/clear/alice?confirm=true').status_code, 200)
        self.assertEqual(self.store().similarity_search('Cedar', k=100), [])
        self.assertEqual(self.records(), [])
        self.assertEqual(len(self.records('bob')), 1)
        self.assertEqual(self.client.post('/documents/clear/alice?confirm=true').json()['deleted_documents'], 0)
        # Store remains open and reusable; no Windows directory deletion is needed.
        self.assertEqual(self.upload().status_code, 200)

    def test_failed_clear_hides_documents_and_can_be_retried(self):
        self.upload('a.txt', b'First document')
        self.upload('b.txt', b'Second document')
        with patch.object(ManagedChroma, 'delete', side_effect=RuntimeError('unavailable')):
            response = self.client.post('/documents/clear/alice?confirm=true')
            self.assertEqual(response.status_code, 503)
            self.assertEqual(self.store().similarity_search('document', k=100), [])
        response = self.client.post('/documents/clear/alice?confirm=true')
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.records(), [])

    def test_owner_binding_and_invalid_path(self):
        result = self.upload().json()
        self.assertEqual(self.client.delete(f"/documents/bob/{result['document_id']}").status_code, 404)
        self.assertEqual(self.upload(owner='../outside').status_code, 422)
        self.assertEqual(self.upload(owner='a' * 129).status_code, 422)
        self.assertEqual(len(self.records()), 1)

    def test_legacy_vectors_get_identity_without_reembedding(self):
        store = self.store()
        store.add_documents([Chunk(page_content='Historical fixture', metadata={'source': 'old.txt'})], ids=['legacy-vector'])
        records = self.records()
        self.assertTrue(records[0]['legacy'])
        self.assertIsNone(records[0]['content_hash'])
        self.assertEqual(self.client.delete(f"/documents/alice/{records[0]['document_id']}").status_code, 200)
        self.assertEqual(store.similarity_search('historical'), [])

    def test_default_markdown_indexer_is_idempotent(self):
        import create_vector_store
        self.config.raw_docs_dir.joinpath('seed.md').write_text('# Setup\nA seed document.', encoding='utf-8')
        self.assertTrue(asyncio.run(create_vector_store.index_raw_documents(self.config)))
        self.assertTrue(asyncio.run(create_vector_store.index_raw_documents(self.config)))
        store = storage.open_vectorstore(self.config.data_dir, self.config)
        self.assertEqual(len(store.catalog.all()), 1)
        self.assertEqual(store._collection.count(), len(store.catalog.all()[0]['chunk_ids']))


if __name__ == '__main__':
    unittest.main()
