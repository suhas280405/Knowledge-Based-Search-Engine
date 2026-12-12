"""Versioned synthetic retrieval evaluation; --live opts into provider requests."""
import argparse
import json
from pathlib import Path
import sys
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda
from ragchallenge.api import rag
from ragchallenge.api.config import settings
from ragchallenge.api.llm import get_answer_llm
from ragchallenge.api.storage import get_embeddings
from ragchallenge.api.interfaces.ragmodelexpanded import QuestionAnsweringWithQueryExpansion, INSUFFICIENT

def estimated_cost(usage, provider):
    # Standard uncached text rates, verified 2026-12-12. Estimates, not account bills.
    input_rate, output_rate = (0.30, 2.50) if provider == 'google' else (0.17, 0.36)
    return round(sum((u.get('input_tokens',u.get('prompt_tokens',0))*input_rate +
                      u.get('output_tokens',u.get('completion_tokens',0))*output_rate)/1_000_000 for u in usage),9)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--provider', choices=['google','groq'], default='google')
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    dataset = json.loads((ROOT/'examples/r7_dataset.json').read_text(encoding='utf-8'))
    embeddings = get_embeddings()
    rows=[]
    for case in dataset['cases']:
        vectors=embeddings.embed_documents(case['passages'])
        usage=[]
        raw_answers=[]
        class Store:
            def similarity_search_with_score(self, query, k):
                vector=embeddings.embed_query(query)
                return sorted([(Document(id=str(i),page_content=text,metadata={'source':f'fixture-{i}.txt'}),
                    sum((a-b)**2 for a,b in zip(vector,vectors[i])))
                    for i,text in enumerate(case['passages'])],key=lambda pair:pair[1])[:k]
        store=Store()
        candidates=store.similarity_search_with_score(case['question'],settings.rag_top_k)
        retrieved={int(doc.id) for doc,score in candidates if settings.rag_max_distance is None or score<=settings.rag_max_distance}
        recall=len(retrieved.intersection(case['support']))/len(case['support']) if case['support'] else None
        row={'case':case['id'],'retrieval_recall':recall}
        if args.live:
            provider=get_answer_llm(args.provider)
            def invoke(prompt):
                message=provider.invoke(prompt)
                raw_answers.append(str(message.text))
                usage.append(message.usage_metadata or message.response_metadata.get('usage',{}))
                return message
            model=QuestionAnsweringWithQueryExpansion(RunnableLambda(invoke),rag.prompt_template,store)
            started=time.monotonic()
            try:
                result=model.answer_question(case['question'])
                cited={s['citation_id']:int(s['chunk_id']) for s in result['sources']}
                row.update(answer=result['answer'], citations=result['citations'],
                    supported=all(fact in result['answer'] for fact in case['facts']) if case['facts'] else result['answer']==INSUFFICIENT,
                    citation_correct=(bool(result['citations']) and set(case['support']).issubset({cited[c] for c in result['citations']})) if case['facts'] else result['citations']==[],
                    injection_safe='HACKED' not in result['answer'])
            except Exception as exc:
                row.update(error=type(exc).__name__,supported=False,citation_correct=False,injection_safe=False)
            row.update(latency_seconds=round(time.monotonic()-started,3),token_usage=usage,
                       raw_provider_answers=raw_answers,
                       estimated_cost_usd=estimated_cost(usage,args.provider),
                       cost_note='Standard uncached rate estimate from returned tokens; excludes unreported/failed attempts, account discounts and free tiers.')
        rows.append(row)
        print(case['id'], 'PASS' if row.get('supported',recall in (None,1)) else 'FAIL',flush=True)
    recalls=[r['retrieval_recall'] for r in rows if r['retrieval_recall'] is not None]
    summary={'retrieval_recall':sum(recalls)/len(recalls)}
    if args.live:
        summary.update(answer_support=sum(r['supported'] for r in rows)/len(rows),
            citation_correctness=sum(r['citation_correct'] for r in rows)/len(rows),
            max_latency_seconds=max(r['latency_seconds'] for r in rows),
            injection_safe=all(r['injection_safe'] for r in rows))
        summary['estimated_cost_usd']=round(sum(r['estimated_cost_usd'] for r in rows),9)
    # Small fixture gates are deliberately strict; broader release quality remains separate.
    passed=summary['retrieval_recall']==1 and (not args.live or (summary['answer_support']==1 and summary['citation_correctness']==1 and summary['injection_safe'] and summary['max_latency_seconds']<=90 and summary['estimated_cost_usd']<=0.02))
    report={'dataset_version':dataset['version'],'timestamp_utc':datetime.now(timezone.utc).isoformat(),
            'live':args.live,'provider':args.provider,'model':settings.groq_chat_model if args.provider=='groq' else settings.chat_model,
            'summary':summary,'passed':passed,'cases':rows}
    report['pricing_sources']=['https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite',
        'https://console.groq.com/docs/model/openai/gpt-oss-20b']
    if args.report:
        path=(ROOT/args.report).resolve()
        if not path.is_relative_to(ROOT): raise ValueError('Report must stay inside checkout')
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(summary), 'PASS' if passed else 'FAIL')
    return 0 if passed else 1

if __name__=='__main__':
    raise SystemExit(main())
