"""Capture real Gemini calls for five fictional stress questions; no credentials logged."""
import asyncio, json, os, sys
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', ANONYMIZED_TELEMETRY='False')
from fastapi import UploadFile
from ragchallenge.api.config import settings
from ragchallenge.api.document_processor import DocumentProcessor
from ragchallenge.api.storage import open_vectorstore
from ragchallenge.api.rag import prompt_template
from ragchallenge.api.interfaces.ragmodelexpanded import QuestionAnsweringWithQueryExpansion
from ragchallenge.api import llm
import csv

stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
out = ROOT / 'testing_data' / 'stress_corpus' / 'results' / ('gemini_trace_' + stamp)
out.mkdir(parents=True)
work = ROOT / 'tmp' / ('gemini-trace-' + stamp)
config = settings.model_copy(update={'storage_root': work, 'data_dir': work / 'vectorstore'})
processor = DocumentProcessor(config)
path = ROOT / 'testing_data/stress_corpus/northstar_010_blocks.docx'
async def index():
    with path.open('rb') as f:
        return await processor.process_and_store_document(UploadFile(filename=path.name, file=f), 'benchmark')
indexed = asyncio.run(index())
store = open_vectorstore(config.user_vectorstore_path('benchmark'), config)
model = QuestionAnsweringWithQueryExpansion(llm.LLM, prompt_template, store)
cases = json.loads((ROOT / 'testing_data/stress_corpus/answer_manifest.json').read_text(encoding='utf-8'))['cases']
selected = [c for c in cases if c['id'] in {'Q001','Q022','Q035','Q047','Q052'}]
original = llm.raw_answer
calls = []
def capture(provider, value):
    entry = {'provider': provider, 'messages': [{'role': m.type, 'content': m.content} for m in value.to_messages()]}
    calls.append(entry)
    try:
        response = original(provider, value)
        entry['response'] = str(response.text)
        return response
    except Exception as exc:
        entry['error'] = str(exc)
        raise
llm.raw_answer = capture
rows = []
for case in selected:
    calls = []
    candidates = [{'section': d.metadata.get('section'), 'passage': d.page_content, 'distance': float(score)} for d, score in store.similarity_search_with_score(case['question'], k=settings.rag_top_k)]
    row = {'case': case, 'candidates': candidates, 'calls': calls}
    try:
        row['result'] = model.answer_question(case['question'], model=llm.get_answer_llm('google'))
    except Exception as exc:
        row['error'] = str(exc)
    rows.append(row)
    (out / 'trace.json').write_text(json.dumps({'indexed': indexed, 'cases': rows}, indent=2, ensure_ascii=False), encoding='utf-8')
    print(case['id'], 'calls', len(calls), row.get('error', 'completed'), flush=True)
questions = [['ID','Category','Question','Reference answer','Actual answer or error','Review needed']]
for row in rows:
    c=row['case']; questions.append([c['id'],c['category'],c['question'],str(c.get('reference_answer','')),row.get('result',{}).get('answer',row.get('error','')), 'Compare answer and evidence'])
passages = [['ID','Rank','Section','Distance (lower is closer)','Passage']]
for row in rows:
    for i,c in enumerate(row['candidates'],1): passages.append([row['case']['id'],i,c['section'],c['distance'],c['passage']])
messages = [['ID','Call number','Message role','Exact message sent','Raw response','Error']]
for row in rows:
    for i,call in enumerate(row['calls'],1):
        for m in call['messages']:
            messages.append([row['case']['id'],i,m['role'],m['content'],call.get('response',''),call.get('error','')])
for name, data in [('questions',questions),('retrieved_passages',passages),('gemini_calls',messages)]:
    with (out/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        csv.writer(f).writerows(data)
print('OUTPUT',out,flush=True)
