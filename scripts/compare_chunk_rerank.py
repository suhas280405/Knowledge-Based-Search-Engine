"""Experimental Gemini-only five-question chunk/reranking comparison."""
import asyncio, csv, json, os, re, sys, time
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', ANONYMIZED_TELEMETRY='False', OMP_NUM_THREADS='2')
from fastapi import UploadFile
from ragchallenge.api.config import settings
from ragchallenge.api.document_processor import DocumentProcessor
from ragchallenge.api.storage import open_vectorstore
from ragchallenge.api.rag import prompt_template
from ragchallenge.api.interfaces.ragmodelexpanded import QuestionAnsweringWithQueryExpansion
from ragchallenge.api import llm

stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
out=ROOT/'testing_data/stress_corpus/results'/('chunk_comparison_'+stamp); out.mkdir(parents=True)
doc=ROOT/'testing_data/stress_corpus/northstar_010_blocks.docx'
cases=[c for c in json.loads((ROOT/'testing_data/stress_corpus/answer_manifest.json').read_text(encoding='utf-8'))['cases'] if c['id'] in {'Q001','Q022','Q035','Q047','Q052'}]
stop=set('who what when where how is are the a an and or of to for on in under can be does do production'.split())
def words(s): return set(re.findall(r'[a-z0-9]+',s.lower()))-stop
class Reranked:
    def __init__(self,store): self.store=store; self.trace=[]
    def similarity_search_with_score(self,query,k):
        raw=self.store.similarity_search_with_score(query,k=8)
        eligible=[(d,float(dist),i) for i,(d,dist) in enumerate(raw) if settings.rag_max_distance is None or dist<=settings.rag_max_distance]
        q=words(query)
        # Reciprocal-rank fusion of vector ranking and simple unique-token overlap.
        lex=sorted(eligible,key=lambda item: (-len(q & words(item[0].page_content)),item[2]))
        lexrank={id(item[0]):i for i,item in enumerate(lex)}
        ranked=sorted(eligible,key=lambda item: -(1/(60+item[2]+1)+1/(60+lexrank[id(item[0])]+1)))[:k]
        self.trace=[{'section':d.metadata.get('section'),'distance':dist,'semantic_rank':rank+1,'lexical_rank':lexrank[id(d)]+1,'passage':d.page_content} for d,dist,rank in ranked]
        # The application sorts by distance. Experimental rank scores preserve our order;
        # real distances and thresholding are retained in trace above.
        return [(d,0.01+i*0.001) for i,(d,_,_) in enumerate(ranked)]
original=llm.raw_answer
calls=[]
def capture(provider,value):
    entry={'provider':provider,'messages':[{'role':m.type,'content':m.content} for m in value.to_messages()]}; calls.append(entry)
    try:
        result=original(provider,value); entry['response']=str(result.text); return result
    except Exception as e:
        entry['error']=str(e); raise
llm.raw_answer=capture
rows=[]
def save(): (out/'results.json').write_text(json.dumps({'note':'Rerank distance in prompt is synthetic rank score; true distances are in ranked_candidates. Direct backend pipeline; no UI/API.','cases':rows},indent=2,ensure_ascii=False),encoding='utf-8')
for size,overlap in [(500,100),(1000,200),(1500,200)]:
    work=ROOT/'tmp'/('chunk-comparison-'+stamp)/str(size)
    cfg=settings.model_copy(update={'storage_root':work,'data_dir':work/'vectorstore','document_chunk_size':size,'document_chunk_overlap':overlap})
    processor=DocumentProcessor(cfg)
    async def index():
        with doc.open('rb') as f: return await processor.process_and_store_document(UploadFile(filename=doc.name,file=f),'benchmark')
    indexed=asyncio.run(index()); store=open_vectorstore(cfg.user_vectorstore_path('benchmark'),cfg)
    for method in ('baseline','hybrid_rerank'):
        for case in cases:
            calls=[]; wrapped=Reranked(store) if method=='hybrid_rerank' else store
            model=QuestionAnsweringWithQueryExpansion(llm.LLM,prompt_template,wrapped)
            row={'chunk_size':size,'overlap':overlap,'method':method,'indexed_chunks':indexed['chunks'],'case':case,'calls':calls}
            start=time.monotonic()
            try: row['result']=model.answer_question(case['question'],model=llm.get_answer_llm('google'))
            except Exception as e: row['error']=str(e)
            row['seconds']=round(time.monotonic()-start,2)
            if method=='hybrid_rerank': row['ranked_candidates']=wrapped.trace
            rows.append(row); save()
            print(size,method,case['id'],'calls',len(calls),row.get('error','ok'),flush=True)
with (out/'comparison.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f); w.writerow(['chunk_size','overlap','method','id','question','reference','answer','selected sections','passage chars','audit or last raw response','error','seconds'])
    for r in rows:
        result=r.get('result',{}); src=result.get('sources',[])
        w.writerow([r['chunk_size'],r['overlap'],r['method'],r['case']['id'],r['case']['question'],r['case'].get('reference_answer'),result.get('answer'),'; '.join(str(s.get('section')) for s in src),sum(len(s['passage']) for s in src),r['calls'][-1].get('response','') if r['calls'] else '',r.get('error',''),r['seconds']])
with (out/'gemini_calls.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f); w.writerow(['chunk_size','method','id','call','role','exact message','raw response','error'])
    for r in rows:
        for n,call in enumerate(r['calls'],1):
            for msg in call['messages']: w.writerow([r['chunk_size'],r['method'],r['case']['id'],n,msg['role'],msg['content'],call.get('response',''),call.get('error','')])
print('OUTPUT',out,flush=True)
