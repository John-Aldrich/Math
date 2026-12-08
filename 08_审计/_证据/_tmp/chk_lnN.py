import csv, io, math, statistics
def rd(p):
    for enc in ("utf-8-sig","gbk"):
        try: return list(csv.DictReader(io.open(p,encoding=enc)))
        except Exception: pass
raw = rd(r"06_results/raw_real60.csv")
ann = {r["题号"]: r for r in rd(r"07_rdag/D_B复核表_60题_已填.csv")}
by = {}
for r in raw:
    if not r.get("completion_tokens"): continue
    by.setdefault(r["题号"], []).append(float(r["completion_tokens"]))
prob = [q for q in by]
def ols(X,y):
    n=len(X); k=len(X[0])
    XtX=[[sum(X[i][a]*X[i][b] for i in range(n)) for b in range(k)] for a in range(k)]
    Xty=[sum(X[i][a]*y[i] for i in range(n)) for a in range(k)]
    # gauss
    A=[XtX[i][:]+[Xty[i]] for i in range(k)]
    for c in range(k):
        p=max(range(c,k),key=lambda r:abs(A[r][c])); A[c],A[p]=A[p],A[c]
        for r in range(k):
            if r!=c and A[c][c]:
                f=A[r][c]/A[c][c]
                A[r]=[A[r][j]-f*A[c][j] for j in range(k+1)]
    b=[A[i][k]/A[i][i] for i in range(k)]
    yh=[sum(X[i][j]*b[j] for j in range(k)) for i in range(n)]
    ybar=sum(y)/n; ssr=sum((yh[i]-ybar)**2 for i in range(n)); sst=sum((y[i]-ybar)**2 for i in range(n))
    return b, ssr/sst
ys=[]; lnN=[]; lnD=[]; lnB=[]; lnPT=[]
for q in prob:
    a=ann.get(q); 
    if not a: continue
    try: N=int(a["人工步数N"]); D=int(a["人工深度D"]); B=int(a["人工宽度B"])
    except: continue
    t=statistics.mean(by[q]); pt=statistics.mean([float(r["prompt_tokens"]) for r in raw if r["题号"]==q and r.get("prompt_tokens")])
    ys.append(math.log(t)); lnN.append(math.log(N)); lnD.append(math.log(D)); lnB.append(math.log(B)); lnPT.append(math.log(pt))
n=len(ys)
def fit(cols):
    X=[[1.0]+[c[i] for c in cols] for i in range(n)]
    return ols(X, ys)
for name,cols in [("lnN only",[lnN]),("lnD+lnB",[lnD,lnB]),("lnPT only",[lnPT]),("lnD+lnB+lnPT",[lnD,lnB,lnPT])]:
    b,r2=fit(cols); print(name,"n=%d"%n, ["%.4f"%x for x in b], "R2=%.4f"%r2)
