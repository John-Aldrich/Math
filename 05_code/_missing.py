import csv
rows=list(csv.DictReader(open(r"D:\Research\06_results\raw_real60.csv",encoding="utf-8-sig")))
have={(r["题号"],r["rep"]) for r in rows}
ids=sorted({r["题号"] for r in rows})
miss=[(i,str(k)) for i in ids for k in (1,2,3) if (i,str(k)) not in have]
print("缺",len(miss),"条:",miss)
