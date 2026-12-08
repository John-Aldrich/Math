import csv, collections
rows=list(csv.DictReader(open(r"D:\Research\06_results\raw_real60.csv",encoding="utf-8-sig")))
print("行数",len(rows))
print("题号数",len({r["题号"] for r in rows}))
print("rep分布",collections.Counter(r["rep"] for r in rows))
print("model",collections.Counter(r["model"] for r in rows))
print("finish",collections.Counter(r["finish_reason"] for r in rows))
print("列",list(rows[0].keys())[:8])
print("前3题号",[r["题号"] for r in rows[:3]])
