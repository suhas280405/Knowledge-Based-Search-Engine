"""Reproducible built-in sample preparation, without live generation or deletion."""
import hashlib
from fastapi import UploadFile
from .config import PROJECT_ROOT, settings
from .document_processor import DocumentProcessor

SAMPLE_NAMES = ('sample-v1-cedar.md', 'sample-v1-atlas.md')
SAMPLE_QUESTIONS = (
    ('Supported fact', 'Who manages the Cedar project?', 'Gemini'),
    ('Two documents', 'Who manages Cedar, and when does the Atlas support desk close on weekdays?', 'Gemini'),
    ('Missing evidence', "What is Maya Rao's annual salary?", 'Gemini'),
    ('Compare providers', 'When does Cedar launch?', 'Compare both'),
)


def samples_ready(config=settings):
    from .document_catalog import DocumentCatalog
    if config.storage_provider == 'local' and not config.data_dir.exists():
        return False
    if config.storage_provider == 'supabase':
        from .supabase_storage import PostgresCatalog
        records = PostgresCatalog(config, '__default__').all('__default__')
    else:
        records = DocumentCatalog(config.data_dir, config.vector_collection).all('__default__')
    pipeline = DocumentProcessor(config).pipeline_hash
    return all(any(r['filename'] == name and r['status'] == 'ready'
                   and r['pipeline_hash'] == pipeline and r['chunk_ids']
                   and r['content_hash'] == hashlib.sha256(
                       (PROJECT_ROOT / 'examples' / 'demo' / name).read_bytes()).hexdigest()
                   for r in records) for name in SAMPLE_NAMES)


async def prepare_demo_samples(config=settings):
    from .document_catalog import DocumentCatalog
    processor = DocumentProcessor(config)
    results = []
    for name in SAMPLE_NAMES:
        path = PROJECT_ROOT / 'examples' / 'demo' / name
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if config.storage_provider == 'supabase':
            from .supabase_storage import PostgresCatalog
            records = PostgresCatalog(config, '__default__').all('__default__')
        else:
            records = DocumentCatalog(config.data_dir, config.vector_collection).all('__default__')
        stale = next((r for r in records if r['content_hash'] == digest
                      and r['file_type'] == path.suffix.lower() and r['status'] == 'ready'
                      and r['pipeline_hash'] != processor.pipeline_hash), None)
        # The normal processor closes UploadFile and removes its own staging copy.
        with path.open('rb') as handle:
            results.append(await processor.process_and_store_document(
                UploadFile(filename=name, file=handle),
                replace_id=stale['document_id'] if stale else None))
    return results
