import csv,io,re
bank={r["题号"]:r for r in csv.DictReader(io.open(r"04_templates\题库_候选60题.csv",encoding="utf-8-sig"))}
sel={r["题号"]:r for r in csv.DictReader(io.open(r"04_templates\A臂_选题表_30题.csv",encoding="utf-8-sig"))}
def comp(t):
    s=[x for x in re.split(r"[。！？；]",t) if x.strip()]
    n=len(re.findall(r"\d+(?:\.\d+)?",t))
    return round(n/max(1,len(s)),2)
cells={}
for q,r in {(q,r) for q,r in []}: pass
for q,r in bank.items():
    pass
for q,r in sel.items():
    pass
by={}
for q in bank:
    r=sel.get(q)
    if not r: continue
    by.setdefault((int(r["人工D"]),int(r["人工B"])),[]).append((q,int(r["压缩指数"]*100),q in sel))
for k in sorted(by):
    un=[x for x in by[k] if not x[2]]
    if un: print(k,"unselected:",[(x[0],x[1]) for x in sorted(un,key=lambda z:-z[1])][:4])
