# -*- coding: utf-8 -*-
import sys, os, json, csv
sys.path.insert(0, r"D:\Research\05_code")
import rdag, _pro
data = json.load(open(rdag.GSM8K, encoding="utf-8"))
for uid in [8210, 8238]:
    d = data[uid]
    print("="*20, "uid", uid)
    print(d["answer"][:1200])
    st = _pro.parse_pro(d["answer"])
    print("--steps", len(st))
    for s in st: print("  ", s["kind"], "|", s["expr"][:50], "->", s["result"], s["operands"])
