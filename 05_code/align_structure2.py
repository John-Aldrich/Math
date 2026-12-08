# -*- coding: utf-8 -*-
import csv, math, os, sys, statistics as st
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from show_structure import parse, metrics

rows = list(csv.DictReader(open(r"D:\Research\06_results\raw_controlled.csv", encoding="utf-8-sig")))
rec = []
for r in rows:
    raw = (r.get("raw_output") or "").replace("\\n", "\n")
    steps, edges = parse(raw); m = metrics(steps, edges)
    D = int(r["D_depth"]); B = int(r["B_branch"])
    rec.append({"D": D, "B": B, "T": float(r["completion_tokens"]),
                "Ln": D*B, "Ln2": D*B + (1 if B > 1 else 0),   # 修正：B>1 时要多一步汇总
                "Rn": m["n_steps"], "Rd": m["depth"], "Rw": m["width"]})

eq_old = sum(1 for x in rec if x["Rn"] == x["Ln"]) / len(rec)
eq_new = sum(1 for x in rec if x["Rn"] == x["Ln2"]) / len(rec)
print("用旧标注(步数=D*B)对齐率: %.0f%%" % (100*eq_old))
print("用修正标注(步数=D*B+汇总)对齐率: %.0f%%" % (100*eq_new))
print("差值分布(Rn - Ln2):", dict(sorted(__import__("collections").Counter(x["Rn"]-x["Ln2"] for x in rec).items())))

def ols(X, y):
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    yh = X@b; r = y-yh; ssr=float(r@r); sst=float(((y-y.mean())**2).sum())
    n,k = X.shape; inv=np.linalg.pinv(X.T@X); s2=ssr/(n-k)
    se=np.sqrt(np.diag(inv)*s2)
    return b, se, 1-ssr/sst

y = np.log([x["T"] for x in rec])
print()
print("=== 用【标注结构】回归（全部 225 条）===")
X = np.column_stack([np.ones(len(rec)), np.log([x["D"] for x in rec]), np.log([x["B"] for x in rec])])
b,se,r2 = ols(X,y); print("  b1=%.3f±%.3f  b2=%.3f±%.3f  R2=%.3f" % (b[1],1.96*se[1],b[2],1.96*se[2],r2))

print()
print("=== 用【模型实际实现的结构】回归（同一批 225 条）===")
sel = [i for i,x in enumerate(rec) if x["Rd"]>0 and x["Rw"]>0]
X = np.column_stack([np.ones(len(sel)), np.log([rec[i]["Rd"] for i in sel]), np.log([rec[i]["Rw"] for i in sel])])
b2_,se2_,r22 = ols(X, y[sel]); print("  b1(实现深度)=%.3f±%.3f  b2(实现广度)=%.3f±%.3f  R2=%.3f" % (b2_[1],1.96*se2_[1],b2_[2],1.96*se2_[2],r22))

print()
print("=== 只保留'结构与标注一致'的子样本（修正标注）后回归 ===")
sub = [i for i,x in enumerate(rec) if x["Rn"]==x["Ln2"]]
print("  子样本 n=%d" % len(sub))
X = np.column_stack([np.ones(len(sub)), np.log([rec[i]["D"] for i in sub]), np.log([rec[i]["B"] for i in sub])])
b3,se3,r23 = ols(X, y[sub]); print("  b1=%.3f±%.3f  b2=%.3f±%.3f  R2=%.3f" % (b3[1],1.96*se3[1],b3[2],1.96*se3[2],r23))

print()
print("=== 偏离度与结构的关系：实现步数 - 修正标注步数 ===")
for D in [1,2,3,4,5]:
    for B in [1,2,3]:
        g = [x for x in rec if x["D"]==D and x["B"]==B]
        d = [x["Rn"]-x["Ln2"] for x in g]
        print("  D=%d B=%d: 均值 %+.2f  范围 %+d..%+d  一致率 %.0f%%" % (D,B,st.mean(d),min(d),max(d),100*sum(1 for v in d if v==0)/len(d)))
