"""Repeat two Groq questions using recorded evidence after citation repair changes."""
import json
import argparse
import sys
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from ragchallenge.api import llm,rag
from ragchallenge.api.evidence import prompt_context

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('folder', type=Path, help='Groq trace directory from check_evidence.py')
parser.add_argument('--output', type=Path, required=True)
args=parser.parse_args()
folder=args.folder
rows=json.loads((folder/'trace.json').read_text(encoding='utf8'))['rows']
original=llm.raw_answer
results=[]
for row in rows:
    if row['id'] not in ('Q032','Q050'):
        continue
    calls=[]
    def capture(provider,value):
        call={'messages':[m.content for m in value.to_messages()]}
        calls.append(call)
        response=original(provider,value)
        call['response']=response.text
        return response
    prompt=rag.prompt_template.invoke({'question':row['question'],'context':prompt_context(row['sources'])})
    item={'id':row['id'],'calls':calls}
    try:
        with patch.object(llm,'raw_answer',capture):
            item['answer']=llm.reliable_answer('groq',prompt).text
    except llm.ModelUnavailableError as exc:
        item['error']=str(exc)
        item['error_code']=exc.code
    results.append(item)
    args.output.write_text(json.dumps(results,indent=2,ensure_ascii=False),encoding='utf8')
    print(row['id'],item.get('error','ok'),len(calls),flush=True)
    if item.get('error_code') in ('rate_limit','quota_exhausted','provider_auth','provider_unavailable'):
        break
