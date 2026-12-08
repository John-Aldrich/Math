import csv,io
rows=list(csv.DictReader(io.open(r"06_results\_armA_等价性审核.csv",encoding="utf-8-sig")))
d=[int(r["Δ字数"]) for r in rows]
print("Δ chars: min",min(d),"max",max(d),"mean",round(sum(d)/len(d),1))
big=[(r["题号"],r["Δ字数"],r["长度变化"]) for r in rows if int(r["Δ字数"])/int(r["A0字数"])>0.15]
print(">15%:",big)
