# -*- coding: utf-8 -*-
import sys, os, json, csv
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rdag
BASE = os.path.dirname(os.path.abspath(__file__))
data = json.load(open(rdag.GSM8K, encoding="utf-8"))
bank60 = os.path.join(BASE, "..", "04_templates", "题库_候选60题.csv")
rows = list(csv.DictReader(open(bank60, encoding="utf-8-sig")))
a = int(sys.argv[1]); b = int(sys.argv[2])
out = []
for r in rows[a-1:b]:
    uid = int(r["uid"]); d = data[uid]
    steps, stat = rdag.parse_tagged(d["answer"])
    out.append("=" * 70)
    out.append("%s uid=%s | 旧: N=%s D=%s B=%s" % (r["题号"], uid, r["n_steps"], r["depth"], r["width"]))
    out.append("Q: " + d["question"].replace("\n", " "))
    out.append("A: " + d["answer"].replace("\n", " | "))
open(os.path.join(BASE, "..", "07_rdag", "_review_batch.txt"), "w", encoding="utf-8").write("\n".join(out))
print("written", len(out), "lines")
