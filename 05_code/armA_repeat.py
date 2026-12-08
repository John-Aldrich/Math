# -*- coding: utf-8 -*-
"""A v1: 120 supplemental calls, randomized paired blocks, no API until --execute."""
import argparse,csv,json,hashlib,os,random,time,urllib.request
from pathlib import Path
from datetime import datetime,timezone
SYSTEM='你是一名严谨的数学解题助手。请一步一步推理，最后单独一行输出「答案：<数值>」。'
def read_csv(p):
    with p.open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))
def hash_obj(x):
    return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--root',type=Path,default=Path.cwd())
    ap.add_argument('--execute',action='store_true',help='Allow paid API calls; default only validates plan')
    ap.add_argument('--p052-only',action='store_true',help='Three new calls for the replacement real P052, separate batch')
    ap.add_argument('--seed',type=int,default=20261208)
    ap.add_argument('--output',type=Path,default=None)
    a=ap.parse_args()
    source=a.root/'04_templates'/'A臂_A0A1_30题.csv'
    rows=read_csv(source)
    old=read_csv(a.root/'06_results'/'raw_armA_60.csv')
    bank={(r['题号'],r['版本']):r for r in rows}
    assert len(rows)==len(bank)==60 and len({r['题号'] for r in rows})==30
    assert set(bank)=={(r['题号'].rsplit('_',1)[0],r['题号'].rsplit('_',1)[1]) for r in old}
    assert len(old)==60 and all(r['rep']=='1' and r['model']=='deepseek-chat' for r in old)
    for r in old:
        q,v=r['题号'].rsplit('_',1)
        assert float(r['expect_ans'])==float(bank[q,v]['答案'])
    model='deepseek-chat'
    base=os.environ.get('LLM_BASE_URL','https://api.deepseek.com/v1').rstrip('/')
    rng=random.Random(a.seed)
    schedule=[]
    if a.p052_only:
        real=read_csv(a.root/'07_rdag'/'D_B复核表_60题_已填.csv')
        row=next(r for r in real if r['题号']=='P052')
        assert row['题目文本']==bank['P052','A0']['prompt_text'] and float(row['参考答案'])==370
        schedule=[('P052','A0',r) for r in (1,2,3)]
    else:
        for rep in (2,3):
            ids=sorted({q for q,v in bank});rng.shuffle(ids)
            # Exactly 15 pairs in each order within each round.
            orders=[('A0','A1')]*15+[('A1','A0')]*15;rng.shuffle(orders)
            for q,order in zip(ids,orders):
                schedule.extend((q,v,rep) for v in order)
    plan=[]
    for q,v,rep in schedule:
        r=bank[q,v]
        payload={'model':model,'messages':[{'role':'system','content':SYSTEM},{'role':'user','content':r['prompt_text']}],'temperature':0.0,'max_tokens':2048}
        plan.append({'qid':q if a.p052_only else q+'_'+v,'rep':rep,'expect_ans':r['答案'],'payload':payload,'payload_sha256':hash_obj(payload)})
    batch='P052_replacement' if a.p052_only else 'armA_v1_supplement'
    output=a.output or a.root/'06_results'/f'{batch}_20261208.jsonl'
    conf={'batch':batch,'seed':a.seed,'endpoint':base,'plan_sha256':hash_obj(plan)}
    print('Mode:',batch,'calls:',len(plan),'output:',output,'plan sha256:',conf['plan_sha256'])
    if not a.execute:
        print('DRY RUN: no request sent, no output written. Use --execute only after checking credentials and budget.')
        return
    key=os.environ.get('LLM_API_KEY')
    if not key: raise SystemExit('LLM_API_KEY absent; do not put API keys into Git or chat.')
    output.parent.mkdir(parents=True,exist_ok=True)
    done=set()
    if output.exists():
        with output.open(encoding='utf-8') as f:
            for line in f:
                row=json.loads(line)
                if row['config']!=conf: raise SystemExit('Existing batch configuration differs. Choose a new output path.')
                ident=(row['qid'],row['rep'])
                if ident in done: raise SystemExit('Duplicate existing record; audit before continuing.')
                done.add(ident)
    assert done<={ (r['qid'],r['rep']) for r in plan}
    with output.open('a',encoding='utf-8') as f:
        for i,r in enumerate(plan,1):
            if (r['qid'],r['rep']) in done: continue
            payload=r['payload']
            req=urllib.request.Request(base+'/chat/completions',data=json.dumps(payload,ensure_ascii=False).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
            t=time.monotonic()
            # Stop on failure rather than silently skipping or retrying paid requests.
            with urllib.request.urlopen(req,timeout=180) as res:
                response=json.loads(res.read().decode())
            usage=response.get('usage') or {}
            record={**r,'config':conf,'order':i,'timestamp_utc':datetime.now(timezone.utc).isoformat(),'latency_s':round(time.monotonic()-t,3),'response':response}
            f.write(json.dumps(record,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
            print(i,r['qid'],r['rep'],usage.get('completion_tokens'))
            if not isinstance(usage.get('completion_tokens'),int) or usage['completion_tokens']<=0:
                raise SystemExit('Missing or invalid usage; inspect preserved response before continuing.')
    print('Complete:',output)
if __name__=='__main__':main()
