import csv,io
bank={r["题号"]:r for r in csv.DictReader(io.open(r"04_templates\题库_候选60题.csv",encoding="utf-8-sig"))}
sel={r["题号"]:r for r in csv.DictReader(io.open(r"04_templates\A臂_选题表_30题.csv",encoding="utf-8-sig"))}
by={}
for q,r in sel.items():
    by.setdefault((int(r["人工D"]),int(r["人工B"])),[]).append((q,float(r["压缩指数"])))
for k in sorted(by):
    un=[x for x in by[k] if x[0] not in []]
    chosen={x[0] for x in by[k]}
    allp=[(q,round(len([s for s in __import__('re').split(r'[。！？；]',bank[q]['题目文本']) if s.strip()]),0)) for q in []]
    # unselected problems of this cell: cell members from raw selection list only, so use 备选
    print(k, [(x[0],x[1]) for x in sorted(by[k],key=lambda z:-z[1])])
