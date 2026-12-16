"""Evaluate the 10-block DOCX through real indexing, retrieval and mounted API.

--live explicitly enables both configured providers (up to 120 answer requests).
Uses isolated storage and a larger evaluation-only attempt allowance. Production
limits and the running user application are unchanged. No external judge calls.
"""
import argparse
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
sys.path.insert(0,str(ROOT/'scripts'))
sys.path.insert(0,str(ROOT))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live',action='store_true')
    parser.add_argument('--providers',nargs='+',choices=['google','groq'],default=['google','groq'])
    parser.add_argument('--start-case',type=int,default=1)
    parser.add_argument('--end-case',type=int,default=60)
    parser.add_argument('--interval-seconds',type=float,default=0,
                        help='Pause between question pairs, 0–60 seconds; report batch and paced runs separately.')
    args=parser.parse_args()
    if not 1 <= args.start_case <= args.end_case <= 60:
        parser.error('Case range must satisfy 1 <= start-case <= end-case <= 60')
    if not 0 <= args.interval_seconds <= 60:
        parser.error('--interval-seconds must be between 0 and 60')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    output=ROOT/'testing_data'/'stress_corpus'/'results'/stamp
    output.mkdir(parents=True)
    work=ROOT/'tmp'/f'stress-{stamp}'
    work.mkdir(parents=True)
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',
        ANONYMIZED_TELEMETRY='False',OMP_NUM_THREADS='2',TOKENIZERS_PARALLELISM='false')
    import httpx
    import numpy as np
    from fastapi import UploadFile
    from langchain_core.runnables import RunnableLambda
    from ragchallenge.api.config import settings
    from ragchallenge.api.document_processor import DocumentProcessor
    from ragchallenge.api.storage import open_vectorstore
    from ragchallenge.api.rag import prompt_template
    from ragchallenge.api.interfaces.ragmodelexpanded import QuestionAnsweringWithQueryExpansion,INSUFFICIENT
    from verify_startup import free_port,wait_http
    from start_enhanced_app import stop_process
    manifest=json.loads((ROOT/'testing_data/stress_corpus/answer_manifest.json').read_text(encoding='utf-8'))
    path=ROOT/'testing_data/stress_corpus/northstar_010_blocks.docx'
    config=settings.model_copy(update={'storage_root':work/'offline','data_dir':work/'offline/vectorstore'})
    processor=DocumentProcessor(config)
    async def index():
        with path.open('rb') as handle:
            return await processor.process_and_store_document(UploadFile(filename=path.name,file=handle),'benchmark')
    started=time.perf_counter()
    indexed=asyncio.run(index())
    indexing_seconds=time.perf_counter()-started
    store=open_vectorstore(config.user_vectorstore_path('benchmark'),config)
    embeddings=np.asarray(store.get(include=['embeddings'])['embeddings'])
    assert np.isfinite(embeddings).all() and np.allclose(np.linalg.norm(embeddings,axis=1),1,atol=.01)
    selector=QuestionAnsweringWithQueryExpansion(RunnableLambda(lambda _:INSUFFICIENT),prompt_template,store)
    rows=[]
    for case in manifest['cases'][args.start_case-1:args.end_case]:
        started=time.perf_counter()
        raw=store.similarity_search_with_score(case['question'],k=settings.rag_top_k)
        result=selector.answer_question(case['question'])
        def section_ids(sources):
            return sorted({sid for sid in case['support_sections'] for s in sources if (s.get('section') or '').startswith(sid+' ')})
        candidates=[dict(section=d.metadata.get('section'),passage=d.page_content,distance=float(score)) for d,score in raw]
        rows.append(dict(**case,candidates=candidates,selected_sources=result['sources'],
            candidate_support=section_ids(candidates),selected_support=section_ids(result['sources']),
            selection_seconds=round(time.perf_counter()-started,3),live={}))
    report=dict(timestamp_utc=stamp,dataset_version=manifest['version'],document=path.name,
        interval_seconds=args.interval_seconds,
        providers=args.providers,case_range=[args.start_case,args.end_case],
        live=args.live,indexing=indexed,indexing_seconds=round(indexing_seconds,3),
        embedding_shape=list(embeddings.shape),normalized_finite_embeddings=True,
        config={k:getattr(settings,k) for k in ['embedding_model','document_chunk_size','document_chunk_overlap','rag_top_k','rag_context_chars','rag_max_distance','rag_pdf_page_context','rag_query_expansion','chat_model','groq_chat_model','llm_temperature','llm_max_retries']},
        grading_note='Support-section coverage is a coarse retrieval measure, not proof that every answer fact is present. Reference matching and correctness require review. Provider abstentions are checked against the exact application refusal.',cases=rows)
    def save():
        (output/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    save()
    print('OFFLINE',len(rows),'cases;',indexed['chunks'],'chunks;',output,flush=True)
    if not args.live: return
    # Shut down the offline DB before starting the separate mounted service.
    from chromadb.api.shared_system_client import SharedSystemClient
    for key,system in list(SharedSystemClient._identifier_to_system.items()):
        if str(work) in str(key):
            system.stop();del SharedSystemClient._identifier_to_system[key]
    port=free_port()
    env=os.environ.copy()
    env.update(PORT=str(port),STORAGE_ROOT=str(work/'server'),DATA_DIR=str(work/'server/vectorstore'),
        API_BASE_URL=f'http://127.0.0.1:{port}',GRADIO_TEMP_DIR=str(work/'gradio'),
        MAX_SESSION_PROVIDER_ATTEMPTS_PER_DAY='720',MAX_GLOBAL_PROVIDER_ATTEMPTS_PER_DAY='1000',
        GRADIO_ANALYTICS_ENABLED='false',PYTHONIOENCODING='utf-8')
    report['evaluation_only_limits']={'workspace_attempts':720,'global_attempts':1000}
    base=f'http://127.0.0.1:{port}'
    process=None
    try:
        with (work/'server.log').open('w',encoding='utf-8') as log:
            process=subprocess.Popen([sys.executable,'-B',str(ROOT/'deploy.py')],cwd=ROOT,env=env,stdout=log,stderr=log)
            with httpx.Client(timeout=240,trust_env=False) as client:
                wait_http(client,base+'/health',process)
                ready=client.get(base+'/ready');ready.raise_for_status()
                report['ready']=ready.json()
                session=client.post(base+'/sessions').json()
                headers={'Authorization':'Bearer '+session['token']}
                try:
                    started=time.perf_counter()
                    with path.open('rb') as handle:
                        upload=client.post(base+'/documents/upload',headers=headers,files={'file':(path.name,handle,'application/vnd.openxmlformats-officedocument.wordprocessingml.document')})
                    upload.raise_for_status()
                    report['api_upload']={'response':upload.json(),'seconds':round(time.perf_counter()-started,3)}
                    assert upload.json()['chunks']==indexed['chunks']
                    def ask(provider,row):
                        started=time.perf_counter()
                        try:
                            response=client.post(base+'/generate-answer',headers=headers,params={'user_id':session['user_id'],'provider':provider},json={'messages':[{'role':'user','content':row['question']}]})
                            data=response.json()
                            answer=data.get('messages',[{}])[-1].get('content','')
                            return dict(http_status=response.status_code,seconds=round(time.perf_counter()-started,3),
                                answer=answer,abstained=answer.strip()==INSUFFICIENT,response=data)
                        except httpx.HTTPError as exc:
                            return dict(http_status=None,seconds=round(time.perf_counter()-started,3),error=type(exc).__name__)
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        for i,row in enumerate(rows):
                            if i and args.interval_seconds:
                                time.sleep(args.interval_seconds)
                            futures={p:pool.submit(ask,p,row) for p in args.providers}
                            for p,future in futures.items(): row['live'][p]=future.result()
                            save()
                            print(row['id'],row['category'],'support',len(row['selected_support']), '/',len(row['support_sections']),[(p,r['http_status'],'abstain' if r.get('abstained') else 'answer' if r.get('answer') else 'error') for p,r in row['live'].items()],flush=True)
                    # Smoke the Gradio callback against the same isolated mounted app.
                    from gradio_client import Client,handle_file
                    gui=Client(base,verbose=False,httpx_kwargs={'trust_env':False})
                    gui.predict(api_name='/initialize_workspace')
                    gui.predict([handle_file(str(path))],api_name='/add_documents')
                    report['gradio']={}
                    for provider in [('Gemini' if p=='google' else 'Groq') for p in args.providers]:
                        result=gui.predict(rows[0]['question'],'personal',provider,api_name='/ask')
                        report['gradio'][provider]=result
                        print('GRADIO',provider,str(result[0])[:200],flush=True)
                finally:
                    client.delete(base+'/sessions/current',headers=headers)
    finally:
        if process is not None: stop_process(process)
        save()
    print('REPORT',output/'report.json',flush=True)


if __name__=='__main__': main()
