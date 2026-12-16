"""Capture or replay a local 60-question retrieval baseline; never call providers."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', OMP_NUM_THREADS='2')
from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda
from ragchallenge.api.config import settings
from ragchallenge.api.interfaces.ragmodelexpanded import QuestionAnsweringWithQueryExpansion
from ragchallenge.api.rag import prompt_template


class ReplayStore:
    def __init__(self, candidates):
        self.candidates = candidates

    def similarity_search_with_score(self, query, k):
        return [(Document(**c['document']), c['distance']) for c in self.candidates[:k]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--index-root', type=Path)
    group.add_argument('--baseline', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    config = {k: getattr(settings, k) for k in ('rag_top_k', 'rag_max_distance', 'rag_context_chars', 'rag_query_expansion')}
    previous = None
    if args.baseline:
        previous = json.loads(args.baseline.read_text(encoding='utf-8'))
        if previous['config'] != config:
            raise SystemExit('Retrieval settings differ from the baseline; keep settings fixed for this replay')
        cases = previous['cases']
    else:
        from ragchallenge.api.storage import open_vectorstore
        cfg = settings.model_copy(update={'storage_root': args.index_root,
                                         'data_dir': args.index_root / 'vectorstore'})
        store = open_vectorstore(cfg.user_vectorstore_path('benchmark'), cfg)
        cases = json.loads((ROOT / 'testing_data/stress_corpus/answer_manifest.json').read_text(encoding='utf-8'))['cases']
        cases = [dict(c, candidates=[{'document': {'id': d.id, 'page_content': d.page_content,
                  'metadata': d.metadata}, 'distance': float(score)}
                  for d, score in store.similarity_search_with_score(c['question'], k=settings.rag_top_k * 2)]) for c in cases]
    rows = []
    for case in cases:
        selector = QuestionAnsweringWithQueryExpansion(RunnableLambda(lambda _: ''), prompt_template, ReplayStore(case['candidates']))
        _, _, sources, diagnostics = selector.retrieve_evidence(case['question'])
        present = {sid for sid in case['support_sections'] for s in sources
                   if (s.get('section') or '').startswith(sid + ' ')}
        row = dict(case, sources=sources, missing_sections=sorted(set(case['support_sections']) - present), diagnostics=diagnostics)
        if previous:
            row['before_sections'] = [s['section'] for s in case['sources']]
            row['before_missing_sections'] = case['missing_sections']
        rows.append(row)
    result = {'note': 'Local section coverage is coarse; it does not prove fact completeness or entailment.',
              'baseline': str(args.baseline) if args.baseline else None,
              'config': config,
              'cases': rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    regressions = [c['id'] for c in rows if previous and set(c['missing_sections']) - set(c['before_missing_sections'])]
    print(json.dumps({'cases': len(rows), 'missing_section_cases': [c['id'] for c in rows if c['missing_sections']],
                      'new_missing_section_cases': regressions, 'selected_passages': sum(len(c['sources']) for c in rows),
                      'output': str(args.output)}))
    if regressions:
        raise SystemExit('New missing supporting sections: review before accepting change')


if __name__ == '__main__':
    main()
