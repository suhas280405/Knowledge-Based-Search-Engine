"""Ten local retrieval checks on the fictional DOCX. Live calls require --live."""
import argparse
import asyncio
import csv
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', ANONYMIZED_TELEMETRY='False',
                  RAG_QUERY_EXPANSION='false', OMP_NUM_THREADS='2')
import numpy as np
from fastapi import UploadFile
from ragchallenge.api import llm
from ragchallenge.api.config import settings
from ragchallenge.api.document_processor import DocumentProcessor
from ragchallenge.api.storage import open_vectorstore
from ragchallenge.api.rag import prompt_template
from ragchallenge.api.interfaces.ragmodelexpanded import QuestionAnsweringWithQueryExpansion

DATA = ROOT / 'testing_data/stress_corpus'
DOC = DATA / 'northstar_010_blocks.docx'
BACKUP = 'Production database backups are retained for 35 days'
ACCESS = 'incident commander approves emergency production access'
FACTS = {
    'Q001': [BACKUP],
    'Q033': [BACKUP, 'Customer analytics exports expire after 14 days'],
    'Q035': ['P1 incident must be acknowledged within 10 minutes', ACCESS],
    'Q032': ['checklist does not require security training', 'complete security training before account activation'],
    'Boundary': ['Up to and including 100000 | Department head', 'Above 100000 | Department head and Finance'],
    'Q050': ['before 1 July 2026', 'INR 5000', 'travel date, rather than the date'],
    'Q057': ['PAY-0428 indicates that an invoice has already been settled', 'PAY-0427 means the settlement account currency'],
    'Q052': ['Neither cap applies to international travel'],
    'Q054': [],
    'Partial': [BACKUP],
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', choices=['google', 'groq'])
    parser.add_argument('--blocks', type=int, choices=[10, 50, 100, 200], default=10)
    args = parser.parse_args()
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + f'-{args.blocks:03d}-' + (args.live or 'local')
    out = DATA / 'results' / ('evidence-' + stamp)
    out.mkdir(parents=True)
    print(out, flush=True)
    work = ROOT / 'tmp' / ('evidence-' + stamp)
    document = DATA / f'northstar_{args.blocks:03d}_blocks.docx'
    cfg = settings.model_copy(update={'storage_root': work, 'data_dir': work/'vectorstore'})
    processor = DocumentProcessor(cfg)

    async def index():
        with document.open('rb') as f:
            return await processor.process_and_store_document(UploadFile(filename=document.name, file=f), 'benchmark')

    start = time.perf_counter()
    indexed = asyncio.run(index())
    indexing_seconds = round(time.perf_counter() - start, 3)
    store = open_vectorstore(cfg.user_vectorstore_path('benchmark'), cfg)
    data = store.get(include=['documents','embeddings'])
    vectors = np.asarray(data['embeddings'])
    if not np.isfinite(vectors).all() or not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=.01):
        raise ValueError('Invalid vectors')
    (out/'chunks.json').write_text(json.dumps(dict(zip(data['ids'],data['documents'])), indent=2, ensure_ascii=False), encoding='utf-8')
    questions = {c['id']: c['question'] for c in json.loads((DATA/'answer_manifest.json').read_text(encoding='utf-8'))['cases']}
    questions.update(Boundary='Who approves a purchase of INR 100000 versus INR 100001?',
                     Partial='How long are production database backups retained, and what was company revenue in 2025?')
    model = QuestionAnsweringWithQueryExpansion(llm.LLM, prompt_template, store, store_name='personal')
    rows = []
    def save():
        (out/'trace.json').write_text(json.dumps(dict(provider=args.live, document=document.name, vectors=vectors.shape,
            indexing=indexed, indexing_seconds=indexing_seconds,
            config={k:getattr(settings,k) for k in ['embedding_model','embedding_normalize','document_chunk_size','document_chunk_overlap','rag_top_k','rag_context_chars','rag_max_distance','rag_query_expansion','llm_temperature','llm_max_retries']},
            model=settings.groq_chat_model if args.live == 'groq' else settings.chat_model,
            rows=rows), indent=2, ensure_ascii=False), encoding='utf-8')

    with (out/'passages.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['ID','Question','Local rank','Vector distance','Selected label','Section','Candidate text'])
        for key, facts in FACTS.items():
            question = questions[key]
            trace = []
            started = time.perf_counter()
            _, _, sources, diagnostics = model.retrieve_evidence(question, trace=trace)
            retrieval_seconds = round(time.perf_counter() - started, 3)
            labels = {s['chunk_id']:s['citation_id'] for s in sources}
            for i, item in enumerate(trace, 1):
                writer.writerow([key,question,i,item['distance'],labels.get(item['chunk_id']),item['section'],item['passage']])
            missing = [fact for fact in facts if not any(fact in s['passage'] for s in sources)]
            rows.append(dict(id=key, question=question, sources=sources, missing=missing, diagnostics=diagnostics,
                             retrieval_seconds=retrieval_seconds, calls=[]))
            print(key, [s['section'][:6] for s in sources], missing, flush=True)
    save()
    if args.live and any(row['missing'] for row in rows):
        raise SystemExit('Missing required evidence')
    if not args.live:
        return
    original = llm.raw_answer
    for row in rows:
        def capture(provider, value):
            messages = [m.content for m in value.to_messages()]
            if not row['calls']:
                from ragchallenge.api.evidence import prompt_context
                if prompt_context(row['sources']) not in messages[-1]:
                    raise ValueError('Selection changed')
            call = dict(messages=messages)
            row['calls'].append(call)
            result = original(provider, value)
            call['response'] = result.text
            return result
        with patch.object(llm, 'raw_answer', capture):
            try:
                row['answer'] = model.answer_question(row['question'], model=llm.get_answer_llm(args.live))['answer']
            except llm.ModelUnavailableError as exc:
                row['error'] = exc.code
        save()
        print(row['id'], row.get('error','ok'), len(row['calls']), flush=True)
        if row.get('error') in ('rate_limit','quota_exhausted','provider_auth','provider_unavailable'):
            raise SystemExit('Provider stopped')


if __name__ == '__main__':
    main()
