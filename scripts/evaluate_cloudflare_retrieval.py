"""Calibrate retrieval on fictional fixtures using real Cloudflare embeddings.

The script sends only the bundled synthetic corpus and questions to Workers AI.
It indexes in an isolated, disposable checkout-local directory. By default no
answer model is called; retrieval is not proof that a passage answers a question.
--live-sample also sends five fictional questions and selected evidence to Google.
"""
import argparse
import asyncio
from collections import defaultdict
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
os.environ.setdefault('ANONYMIZED_TELEMETRY', 'False')

from fastapi import UploadFile
from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda
from ragchallenge.api.config import settings
from ragchallenge.api.document_processor import DocumentProcessor
from ragchallenge.api.interfaces.ragmodelexpanded import QuestionAnsweringWithQueryExpansion
from ragchallenge.api.rag import prompt_template
from ragchallenge.api.storage import get_embeddings, open_vectorstore


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, help='Optional output path inside the checkout')
    parser.add_argument('--live-sample', action='store_true', help='Also send five synthetic questions and their selected evidence to Google')
    args = parser.parse_args()
    if settings.embedding_provider != 'cloudflare':
        parser.error('Set EMBEDDING_PROVIDER=cloudflare before running this evaluation')
    if args.report and not (ROOT / args.report).resolve().is_relative_to(ROOT):
        parser.error('Report must stay inside the checkout')

    root = ROOT / 'tmp'
    root.mkdir(exist_ok=True)
    # Windows can hold Chroma files open until process exit. Leave this isolated
    # directory under ignored tmp/ rather than failing cleanup on locked files.
    work = Path(tempfile.mkdtemp(prefix='cloudflare-retrieval-', dir=root))
    cfg = settings.model_copy(update={'storage_root': work, 'data_dir': work / 'vectorstore'})
    processor = DocumentProcessor(cfg)
    path = ROOT / 'testing_data/stress_corpus/northstar_010_blocks.docx'

    async def index():
        with path.open('rb') as handle:
            return await processor.process_and_store_document(UploadFile(filename=path.name, file=handle), 'benchmark')

    indexed = asyncio.run(index())
    store = open_vectorstore(cfg.user_vectorstore_path('benchmark'), cfg)
    data = store.get(include=['documents', 'embeddings', 'metadatas'])
    docs = [Document(id=id_, page_content=text, metadata=meta or {})
            for id_, text, meta in zip(data['ids'], data['documents'], data['metadatas'])]
    vectors = data['embeddings']
    cases = json.loads((ROOT / 'testing_data/stress_corpus/answer_manifest.json').read_text(encoding='utf-8'))['cases']
    queries = get_embeddings(cfg).embed_documents([case['question'] for case in cases])
    thresholds = (0.4, 0.55, 0.7, 0.85, 1.0)
    rows = []
    if args.live_sample:
        from ragchallenge.api.llm import get_answer_llm
        answer_model = get_answer_llm('google')

    class CachedStore:
        def __init__(self, vector):
            self.vector = vector

        def similarity_search_with_score(self, query, k):
            scores = (sum((a - b) ** 2 for a, b in zip(self.vector, v)) for v in vectors)
            return sorted(zip(docs, scores), key=lambda item: item[1])[:k]

    # Verify that the cached exact-distance comparison uses the same metric and
    # ranking as the actual Chroma collection, without another provider call.
    for query in queries[:3]:
        expected = CachedStore(query).similarity_search_with_score('', len(docs))
        actual = store._collection.query(query_embeddings=[query], n_results=len(docs), include=['distances'])
        if ([d.id for d, _ in expected] != actual['ids'][0] or
                any(abs(distance - observed) > 1e-4
                    for (_, distance), observed in zip(expected, actual['distances'][0]))):
            raise ValueError('Cached squared-L2 scores do not match the Chroma collection')

    for case, vector in zip(cases, queries):
        cached = CachedStore(vector)
        selector = QuestionAnsweringWithQueryExpansion(RunnableLambda(lambda _: ''), prompt_template, cached)
        row = {'id': case['id'], 'category': case['category'], 'should_abstain': case['should_abstain'],
               'support_sections': case['support_sections'], 'thresholds': {}}
        for cutoff in thresholds:
            with patch.object(settings, 'rag_max_distance', cutoff), patch.object(settings, 'rag_query_expansion', False):
                _, _, sources, _ = selector.retrieve_evidence(case['question'])
            selected = sorted({section for section in case['support_sections'] for source in sources
                               if (source.get('section') or '').startswith(section + ' ')})
            row['thresholds'][str(cutoff)] = {'selected_support': selected, 'source_count': len(sources)}
        row['nearest_distance'] = round(cached.similarity_search_with_score(case['question'], 1)[0][1], 6)
        if args.live_sample and case['id'] in {'Q022', 'Q025', 'Q039', 'Q052', 'Q053'}:
            with patch.object(settings, 'rag_max_distance', 0.85), patch.object(settings, 'rag_query_expansion', False):
                try:
                    result = selector.answer_question(case['question'], model=answer_model)
                    row['live'] = {'answer': result['answer'], 'citations': result['citations'],
                                   'source_sections': [s['section'] for s in result['sources']]}
                except Exception as exc:
                    row['live'] = {'error': type(exc).__name__}
            print('Live case', case['id'], 'done', flush=True)
        rows.append(row)

    summary = {}
    for cutoff in thresholds:
        key = str(cutoff)
        answerable = [r for r in rows if not r['should_abstain']]
        missing = [r for r in rows if r['should_abstain']]
        categories = defaultdict(lambda: [0, 0])
        for r in answerable:
            categories[r['category']][1] += 1
            categories[r['category']][0] += set(r['support_sections']).issubset(r['thresholds'][key]['selected_support'])
        summary[key] = {
            'all_support_sections_selected': sum(set(r['support_sections']).issubset(r['thresholds'][key]['selected_support']) for r in answerable),
            'answerable_cases': len(answerable),
            'unanswerable_with_selected_evidence': sum(r['thresholds'][key]['source_count'] > 0 for r in missing),
            'unanswerable_cases': len(missing),
            'by_category': dict(categories),
        }
    report = {'timestamp_utc': datetime.now(timezone.utc).isoformat(), 'embedding_model': get_embeddings(cfg).model,
              'metric': 'squared L2', 'chunks': indexed['chunks'], 'summary': summary, 'cases': rows,
              'note': 'Support-section coverage is a coarse retrieval metric. Evidence selected for an unanswerable question may be topical but insufficient; test generation separately.'}
    if args.report:
        output = (ROOT / args.report).resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'chunks': indexed['chunks'], 'summary': summary}, indent=2))


if __name__ == '__main__':
    main()
