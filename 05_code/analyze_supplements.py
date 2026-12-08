# -*- coding: utf-8 -*-
"""Read and audit the supplemental JSONL; never modify the original CSVs."""
import argparse, csv, json, math, re, statistics
from pathlib import Path
from armA_repeat import read_csv, hash_obj, SYSTEM

def answer(text):
    # Only explicit final numeric answers; ambiguous output is marked for manual review.
    candidates = re.findall(r'(?:最终答案|答案)\s*[:：]\s*(?:\\\(|\\\[|\*\*|\$|\\boxed\{)*\s*(-?\d[\d,]*(?:\.\d+)?(?:/\d+)?)(?![\d.])', text)
    if not candidates:
        return None
    from fractions import Fraction
    try:
        vals = [Fraction(s.replace(',', '')) for s in candidates]
    except (ValueError, ZeroDivisionError):
        return None
    return float(vals[-1]) if all(v == vals[-1] for v in vals) else None

def load_batch(path, bank, p052=False):
    out={}
    with path.open(encoding='utf-8') as f:
        for line in f:
            r=json.loads(line)
            ident=(r['qid'],int(r['rep']))
            if ident in out: raise ValueError(f'Duplicate {ident}')
            q,v=('P052','A0') if p052 else r['qid'].rsplit('_',1)
            want=bank[q,v]
            expected_payload={'model':'deepseek-chat','messages':[{'role':'system','content':SYSTEM},{'role':'user','content':want['prompt_text']}],'temperature':0.0,'max_tokens':2048}
            if r['payload']!=expected_payload or r['payload_sha256']!=hash_obj(expected_payload) or float(r['expect_ans'])!=float(want['答案']):
                raise ValueError(f'Payload or answer mismatch {ident}')
            res=r['response']; usage=res.get('usage') or {}; choices=res.get('choices') or [{}]; choice=choices[0]; text=(choice.get('message') or {}).get('content') or ''
            value=answer(text)
            out[ident]={'题号':r['qid'],'rep':r['rep'],'model':res.get('model',''),'request_model':r['payload']['model'],'prompt_tokens':usage.get('prompt_tokens'),'completion_tokens':usage.get('completion_tokens'),'total_tokens':usage.get('total_tokens'),'finish_reason':choice.get('finish_reason'),'expect_ans':float(want['答案']),'extracted_answer':value,'is_correct':None if value is None else int(math.isclose(value,float(want['答案']),rel_tol=1e-9,abs_tol=1e-9)),'raw_output':text.replace('\n','\\n'),'ts':r['timestamp_utc']}
    expected={('P052',r) for r in (1,2,3)} if p052 else {(q+'_'+v,r) for q,v in bank for r in (2,3)}
    if not set(out)<=expected: raise ValueError('Unexpected record ID or repetition')
    print(path.name, len(out),'/',len(expected),'records; missing:',len(expected-set(out)))
    print('response model names:',sorted({str(x['model']) for x in out.values()}))
    invalid=[k for k,x in out.items() if x['finish_reason']!='stop' or not isinstance(x['completion_tokens'],int) or x['completion_tokens']<=0]
    print('non-stop/invalid usage:',invalid)
    print('correct:',sum(x['is_correct']==1 for x in out.values()),'incorrect:',sum(x['is_correct']==0 for x in out.values()),'manual review:',sum(x['is_correct'] is None for x in out.values()))
    return out, expected, invalid

def paired(label, rows, bank, reps):
    ids=sorted({q for q,v in bank})
    d=[]; unchanged=[]
    for q in ids:
        by_v=[]
        for v in ('A0','A1'):
            by_v.append(statistics.mean(rows[(q+'_'+v,r)]['completion_tokens'] for r in reps))
        delta=math.log(by_v[1]/by_v[0]);d.append(delta)
        if bank[q,'A0']['prompt_text']==bank[q,'A1']['prompt_text']: unchanged.append(delta)
    mean=statistics.mean(d);se=statistics.stdev(d)/math.sqrt(len(d))
    print(label, 'n=',len(d),'mean log ratio=',round(mean,6),'geometric change %=',round(100*math.expm1(mean),3),'SE=',round(se,6))
    print('increase/decrease/tie:',sum(x>0 for x in d),sum(x<0 for x in d),sum(x==0 for x in d),'unchanged prompt n=',len(unchanged))
    if se:
        try:
            from scipy.stats import t
            k=t.ppf(.975,len(d)-1)
            print('95% CI %:',[round(100*math.expm1(x),3) for x in (mean-k*se,mean+k*se)],'p=',round(2*t.sf(abs(mean/se),len(d)-1),6))
        except ImportError:
            print('Install scipy for t-test and confidence interval; descriptive results are valid.')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=Path.cwd())
    p.add_argument('--p052-only',action='store_true')
    p.add_argument('--input',type=Path)
    p.add_argument('--csv-out',type=Path,help='Optional new CSV; refuses to overwrite')
    a=p.parse_args()
    bank={(r['题号'],r['版本']):r for r in read_csv(a.root/'04_templates'/'A臂_A0A1_30题.csv')}
    path=a.input or a.root/'06_results'/('P052_replacement_20261208.jsonl' if a.p052_only else 'armA_v1_supplement_20261208.jsonl')
    if not path.is_file(): raise SystemExit(f'No supplemental results yet: {path}')
    rows,expected,invalid=load_batch(path,bank,a.p052_only)
    if a.csv_out and rows:
        with a.csv_out.open('x',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(next(iter(rows.values()))));w.writeheader();w.writerows(rows.values())
        print('Exported:',a.csv_out)
    if set(rows)!=expected or invalid:
        raise SystemExit('Incomplete or invalid batch; review before statistical analysis.')
    if a.p052_only:
        print('P052 mean completion tokens:',statistics.mean(r['completion_tokens'] for r in rows.values()))
        print('New-date batch; do not silently overwrite or pool with old P052.')
        return
    old={}
    for r in read_csv(a.root/'06_results'/'raw_armA_60.csv'):
        key=(r['题号'],int(r['rep']));q,v=r['题号'].rsplit('_',1)
        if key in old or key[1]!=1 or float(r['expect_ans'])!=float(bank[q,v]['答案']) or r['finish_reason']!='stop' or r['model']!='deepseek-chat': raise ValueError('Original batch mismatch')
        old[key]={'completion_tokens':int(r['completion_tokens'])}
    if set(old)!={(q+'_'+v,1) for q,v in bank}:raise ValueError('Original batch incomplete')
    paired('original rep1',old,bank,(1,))
    paired('new reps2-3',rows,bank,(2,3))
    paired('combined reps1-3 (date sensitivity)',{**old,**rows},bank,(1,2,3))
if __name__=='__main__':main()
