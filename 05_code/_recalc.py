# -*- coding: utf-8 -*-
import csv, math, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "07_rdag")
def rd(p): return list(csv.DictReader(open(p, encoding="utf-8-sig")))
m = rd(os.path.join(OUT, "_merge_60.csv"))
fin = {r["题号"]: r for r in rd(os.path.join(OUT, "D_B_改进版_60题.csv"))}
def ols(rows, xcols, ycol):
    n=len(rows); xs=[[1.0]+[float(r[c]) for c in xcols] for r in rows]; y=[float(r[ycol]) for r in rows]
    k=len(xs[0]); XtX=[[sum(xs[i][a]*xs[i][b] for i in range(n)) for b in range(k)] for a in range(k)]
    Xty=[sum(xs[i][a]*y[i] for i in range(n)) for a in range(k)]
    A=[row[:]+[Xty[i]] for i,row in enumerate(XtX)]
    for c in range(k):
        p=max(range(c,k), key=lambda r:abs(A[r][c])); A[c],A[p]=A[p],A[c]
        pv=A[c][c]
        for j in range(c,k+1): A[c][j]/=pv
        for r in range(k):
            if r!=c and A[r][c]!=0:
                f=A[r][c]
                for j in range(c,k+1): A[r][j]-=f*A[c][j]
    beta=[A[i][k] for i in range(k)]
    res=[y[i]-sum(beta[j]*xs[i][j] for j in range(k)) for i in range(n)]
    ss=sum(e*e for e in res); sst=sum((v-sum(y)/n)**2 for v in y)
    return beta, 1-ss/sst, n
rows=[]
for r in m:
    pid=r["题号"]
    if pid in fin:
        rows.append({"lnT":math.log(float(r["T"])),"lnD":math.log(float(fin[pid]["新D"])),
                     "lnB":math.log(float(fin[pid]["新B"])),"oldD":math.log(float(fin[pid]["旧D"])),
                     "oldB":math.log(float(fin[pid]["旧B"]))})
print("rows",len(rows))
b,r2,n=ols(rows,["lnD","lnB"],"lnT"); print("improved a=%.3f b1=%.3f b2=%.3f R2=%.3f n=%d"%(b[0],b[1],b[2],r2,n))
b,r2,n=ols(rows,["oldD","oldB"],"lnT"); print("old      a=%.3f b1=%.3f b2=%.3f R2=%.3f"%(b[0],b[1],b[2],r2))
b,r2,n=ols(rows,["lnD","lnB"],"lnT")
