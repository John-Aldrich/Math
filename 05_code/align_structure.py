# -*- coding: utf-8 -*-
"""align_structure.py —— 检验"模型实际推理结构" vs "参考答案标注结构"是否一致。

做法：把同一个解析器（show_structure.parse）套用到模型的 raw_output 上，
得到"实现的步数/深度/广度"，再和题库里标注的 n_steps/depth/width 对比。
"""
import csv, os, sys, statistics as st
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from show_structure import parse, metrics

CSV = r"D:\Research\06_results\raw_controlled.csv"
rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))

rec = []
for r in rows:
    raw = (r.get("raw_output") or "").replace("\\n", "\n")
    steps, edges = parse(raw)
    m = metrics(steps, edges)
    labeled_n = int(r["n_steps"]); labeled_d = int(r["D_depth"]); labeled_w = int(r["B_branch"])
    rec.append({"题": r["题号"], "D": labeled_d, "B": labeled_w, "Ln": labeled_n,
                "Rn": m["n_steps"], "Rd": m["depth"], "Rw": m["width"],
                "out_pairs": len(steps)})

print("样本:", len(rec))
print("模型输出里能解析出的'等式行'数量分布:", dict(sorted(Counter(x["Rn"] for x in rec).items())))
print()
print("%-6s %-6s %-8s %8s %8s %8s" % ("D", "B", "标注步数", "实现步数均值", "相等比例", "差值均值"))
by = defaultdict(list)
for x in rec:
    by[(x["D"], x["B"])].append(x)
for k in sorted(by):
    g = by[k]
    eq = sum(1 for x in g if x["Rn"] == x["Ln"]) / len(g)
    diff = sum(x["Rn"] - x["Ln"] for x in g) / len(g)
    print("%-6d %-6d %8d %8.2f %11.0f%% %9.2f" % (k[0], k[1], g[0]["Ln"], st.mean([x["Rn"] for x in g]), 100*eq, diff))

tot = len(rec)
same = sum(1 for x in rec if x["Rn"] == x["Ln"])
fewer = sum(1 for x in rec if x["Rn"] < x["Ln"])
more = sum(1 for x in rec if x["Rn"] > x["Ln"])
print()
print("完全一致: %d (%.0f%%)   比标注少: %d (%.0f%%)   比标注多: %d (%.0f%%)" % (
    same, 100*same/tot, fewer, 100*fewer/tot, more, 100*more/tot))
print("平均实现步数 %.2f vs 平均标注步数 %.2f" % (st.mean([x["Rn"] for x in rec]), st.mean([x["Ln"] for x in rec])))

# 深度/广度是否一致
dsame = sum(1 for x in rec if x["Rd"] == x["D"])
wsame = sum(1 for x in rec if x["Rw"] == x["B"])
print("深度与标注 D 相同: %.0f%%   广度与标注 B 相同: %.0f%%" % (100*dsame/tot, 100*wsame/tot))

# 看几个例子：标注 15 步（D5B3）模型实际写了多少
print()
print("=== D=5,B=3（标注 15 步）的 15 次调用，模型实际写了多少步 ===")
g = [x for x in rec if x["D"] == 5 and x["B"] == 3]
print("  ", [x["Rn"] for x in g])
print("=== D=5,B=1（标注 5 步）===")
g = [x for x in rec if x["D"] == 5 and x["B"] == 1]
print("  ", [x["Rn"] for x in g])
