# -*- coding: utf-8 -*-
import csv, os, sys, statistics as st
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from show_structure import parse, metrics

rows = list(csv.DictReader(open(r"D:\Research\06_results\raw_controlled.csv", encoding="utf-8-sig")))
rec=[]
for r in rows:
    raw=(r.get("raw_output") or "").replace("\\n","\n")
    steps,edges=parse(raw); m=metrics(steps,edges)
    D=int(r["D_depth"]); B=int(r["B_branch"])
    rec.append({"D":D,"B":B,"T":float(r["completion_tokens"]),"Rn":m["n_steps"],"Rd":m["depth"],"Rw":m["width"],
                "Ln2":D*B+(1 if B>1 else 0)})
T=np.array([x["T"] for x in rec]); Rn=np.array([x["Rn"] for x in rec],float)
print("r(实现步数, token) = %.3f" % np.corrcoef(Rn,T)[0,1])
print("r(标注步数, token) = %.3f" % np.corrcoef([x["Ln2"] for x in rec],T)[0,1])

print()
print("=== 合并/拆分倾向：按深度 D 汇总（放宽到每个 D 的所有 B）===")
for D in [1,2,3,4,5]:
    g=[x for x in rec if x["D"]==D]
    d=[x["Rn"]-x["Ln2"] for x in g]
    print("  D=%d: 一致 %.0f%%，合并(少步) %.0f%%，拆分(多步) %.0f%%" % (
        D, 100*sum(1 for v in d if v==0)/len(d), 100*sum(1 for v in d if v<0)/len(d), 100*sum(1 for v in d if v>0)/len(d)))

print()
print("=== 例：模型把长链合并的实例（D=5,B=1 中实现步数=4 的）===")
cnt=0
for r in rows:
    if int(r["D_depth"])==5 and int(r["B_branch"])==1:
        raw=(r.get("raw_output") or "").replace("\\n","\n")
        steps,_=parse(raw)
        if len(steps)==4 and cnt<2:
            print("---")
            print(raw[:500].replace("\n"," / "))
            cnt+=1
