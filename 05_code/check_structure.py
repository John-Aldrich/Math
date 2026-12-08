# -*- coding: utf-8 -*-
"""验证：把"可疑边"（用到的值在题目里也出现过，可能是已知条件被误当依赖）去掉后，
   结构指标会变多少？用来估计自动标注的可靠性。"""
import json, os, re, sys
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from show_structure import parse, metrics

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
data = json.load(open(os.path.join(ROOT, "02_datasets", "gsm8k_zh", "GSM8K_zh.json"), encoding="utf-8"))

def nums_in(text):
    out = set()
    for n in re.findall(r"-?\d[\d,\.]*", text or ""):
        n = n.replace(",", "").rstrip(".")
        try:
            out.add(round(float(n), 6))
        except Exception:
            pass
    return out

kept = 0; changed_d = 0; changed_w = 0; tot = 0; edges_all = 0; edges_suspect = 0
for d in data:
    if not (d.get("question_zh") or "").strip():
        continue
    steps, edges = parse(d.get("answer", ""))
    if not steps:
        continue
    tot += 1
    qn = nums_in(d.get("question", "")) | nums_in(d.get("question_zh", ""))
    kept_edges = []
    for a, b in edges:
        v = steps[a]["num"]
        edges_all += 1
        if v is not None and v in qn:
            edges_suspect += 1     # 这个"结果"在题目里本来就出现过 -> 可能是已知条件
        else:
            kept_edges.append((a, b))
    m1 = metrics(steps, edges)
    m2 = metrics(steps, kept_edges)
    if m1["depth"] != m2["depth"]:
        changed_d += 1
    if m1["width"] != m2["width"]:
        changed_w += 1

print("题目数:", tot)
print("依赖边总数:", edges_all, " 其中'结果值也出现在题干里'的可疑边:", edges_suspect,
      "(%.1f%%)" % (100 * edges_suspect / edges_all))
print("去掉可疑边后: depth 改变的题 %d (%.1f%%)，width 改变的题 %d (%.1f%%)" % (
    changed_d, 100 * changed_d / tot, changed_w, 100 * changed_w / tot))
