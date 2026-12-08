# -*- coding: utf-8 -*-
import sys, os, json, csv, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rdag

def build(steps, q_texts, mode):
    q_nums = set()
    for t in q_texts:
        for v in rdag.numbers_in(t):
            if v is not None:
                q_nums.add(round(v, 6))
    n = len(steps)
    deps = [[] for _ in range(n)]
    for i, s in enumerate(steps):
        cand = []
        for v in s["operands"]:
            if v is None:
                continue
            hit = [j for j in range(i) if rdag.same(steps[j]["result"], v)]
            if not hit:
                continue
            if mode == "cons" and round(v, 6) in q_nums:
                continue
            if mode == "far":
                cand.append(min(hit))
            elif mode == "all":
                cand.extend(hit)
            elif mode == "nq":
                nonq = [j for j in hit if round(steps[j]["result"],6) not in q_nums]
                cand.append(max(nonq) if nonq else max(hit))
            else:
                cand.append(max(hit))
        deps[i] = sorted(set(cand))
    layer = [1] * n
    for i in range(n):
        if deps[i]:
            layer[i] = max(layer[j] for j in deps[i]) + 1
    depth = max(layer) if n else 0
    cnt = {}
    for l in layer:
        cnt[l] = cnt.get(l, 0) + 1
    width = max(cnt.values()) if cnt else 0
    return depth, width, sum(len(d) for d in deps)

data = json.load(open(rdag.GSM8K, encoding="utf-8"))
bank = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "04_templates", "题库_全量_1319题_带结构特征.csv")
rows = list(csv.DictReader(open(bank, encoding="utf-8-sig")))

modes = ["recent", "far", "all", "cons", "nq"]
res = []
for r in rows:
    uid = int(r["uid"])
    d = data[uid] if 0 <= uid < len(data) else None
    if d is None:
        continue
    steps, stat = rdag.parse_tagged(d["answer"])
    if not steps:
        res.append(dict(uid=uid, mode="eq", N=0, D=[], B=[]))
        continue
    ds, bs = [], []
    for m in modes:
        dd, bb, ne = build(steps, [d["question"], d["question_zh"]], m)
        ds.append(dd); bs.append(bb)
    res.append(dict(uid=uid, mode="tagged", N=len(steps), D=ds, B=bs))

eq = sum(1 for x in res if x["mode"] == "eq")
tag = [x for x in res if x["mode"] == "tagged"]
print("total", len(res), "tagged", len(tag), "equation", eq)

def summarize(key):
    stable = 0; one = 0; big = 0
    for x in tag:
        vals = x[key]
        lo, hi = min(vals), max(vals)
        if hi == lo: stable += 1
        elif hi - lo <= 1: one += 1
        else: big += 1
    n = len(tag)
    print("%s: stable %d (%.1f%%) | +-1 %d (%.1f%%) | >1 %d (%.1f%%)" % (
        key, stable, 100.0*stable/n, one, 100.0*one/n, big, 100.0*big/n))

summarize("D")
summarize("B")
print("D spread: mean of (max-min) = %.2f" % (sum(max(x["D"])-min(x["D"]) for x in tag)/len(tag)))
print("B spread: mean of (max-min) = %.2f" % (sum(max(x["B"])-min(x["B"]) for x in tag)/len(tag)))

# 60 题
res60 = [x for x in res if x["uid"] >= 7473]
tag60 = [x for x in res60 if x["mode"] == "tagged"]
print("test>=7473: total", len(res60), "tagged", len(tag60), "eq", len(res60)-len(tag60))
st = sum(1 for x in tag60 if max(x["D"]) == min(x["D"]))
print("60题 D 稳定率 %.1f%%, B 稳定率 %.1f%%" % (
    100.0*st/len(tag60), 100.0*sum(1 for x in tag60 if max(x["B"]) == min(x["B"]))/len(tag60)))

json.dump(res, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "07_rdag", "_uncert_all.json"), "w"))
