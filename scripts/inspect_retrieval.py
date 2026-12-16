"""Inspect extraction/embeddings/retrieval in disposable storage; never call an LLM.

Example: python -B scripts/inspect_retrieval.py file.pdf --query "certifications?"
Output contains scores and locations, not document text. Source files are read-only.
"""
import argparse
import asyncio
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from verify_startup import fixture_directory
import numpy as np
from fastapi import UploadFile
from langchain_core.runnables import RunnableLambda
from ragchallenge.api.config import settings
from ragchallenge.api.document_processor import DocumentProcessor
from ragchallenge.api.storage import open_vectorstore
from ragchallenge.api.rag import prompt_template
from ragchallenge.api.interfaces.ragmodelexpanded import QuestionAnsweringWithQueryExpansion, INSUFFICIENT


async def inspect(path, questions):
    (ROOT / 'tmp').mkdir(exist_ok=True)
    with fixture_directory() as root:
        config = settings.model_copy(update={'storage_root':root/'data', 'data_dir':root/'data/vectorstore'})
        try:
            processor = DocumentProcessor(config)
            segments = processor.extract_segments(path, path.suffix.lower())
            with path.open('rb') as handle:
                upload = await processor.process_and_store_document(UploadFile(filename=path.name,file=handle), 'inspection')
            store = open_vectorstore(config.user_vectorstore_path('inspection'),config)
            vectors = np.asarray(store.get(include=['embeddings'])['embeddings'])
            assert vectors.ndim == 2 and len(vectors) and np.isfinite(vectors).all()
            norms = np.linalg.norm(vectors,axis=1)
            assert (norms > 0).all(), 'Zero embeddings'
            if config.embedding_normalize:
                assert np.allclose(norms, 1, atol=.01), 'Embedding normalization mismatch'
            report = dict(generation='not tested; offline selection only', extracted_characters=sum(len(s.page_content) for s in segments),
                          segments=len(segments), chunks=upload['chunks'], embedding_shape=list(vectors.shape), queries=[])
            model = QuestionAnsweringWithQueryExpansion(RunnableLambda(lambda _: INSUFFICIENT),prompt_template,store)
            for question in questions:
                row = dict(question=question, candidates=[dict(distance=float(distance),page=doc.metadata.get('page'))
                           for doc,distance in store.similarity_search_with_score(question,k=config.rag_top_k)])
                with patch.object(settings,'rag_query_expansion',False):
                    for enabled in (False,True):
                        with patch.object(settings,'rag_pdf_page_context',enabled):
                            result=model.answer_question(question)
                        row['page_context_on' if enabled else 'strict_cutoff'] = dict(
                            selected_count=len(result['sources']),selected_chunks=[s['chunk_id'] for s in result['sources']])
                report['queries'].append(row)
            print(json.dumps(report,indent=2))
        finally:
            from chromadb.api.shared_system_client import SharedSystemClient
            for key,system in list(SharedSystemClient._identifier_to_system.items()):
                if Path(str(key)).resolve().is_relative_to(root):
                    system.stop()
                    del SharedSystemClient._identifier_to_system[key]


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('document',type=Path)
    parser.add_argument('--query',action='append',required=True)
    args=parser.parse_args()
    asyncio.run(inspect(args.document.resolve(),args.query))
