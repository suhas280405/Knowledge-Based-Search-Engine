"""Idempotently index Markdown inputs from the configured raw-documents folder."""
import asyncio
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / 'src'))
from fastapi import HTTPException, UploadFile
from ragchallenge.api.config import settings
from ragchallenge.api.document_processor import DocumentProcessor


async def index_raw_documents(config=settings):
    processor = DocumentProcessor(config)
    files = sorted(config.raw_docs_dir.glob('*.md'))
    if not files:
        print('No Markdown files in the configured raw-documents directory.')
        return False
    failed = 0
    for path in files:
        try:
            result = await processor.process_and_store_document(UploadFile(filename=path.name, file=path.open('rb')))
            print(f"{path.name}: {result['document_id']} ({'duplicate' if result['duplicate'] else 'indexed'})")
        except HTTPException as exc:
            failed += 1
            print(f'{path.name}: failed ({exc.status_code})')
    return failed == 0


def create_vector_store():
    return asyncio.run(index_raw_documents())


if __name__ == '__main__':
    raise SystemExit(0 if create_vector_store() else 1)
