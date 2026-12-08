# -*- coding: utf-8 -*-
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rdag, _pro
data = json.load(open(rdag.GSM8K, encoding="utf-8"))
for uid in [7525, 7531, 7889, 8210]:
    d = data[uid]
    st = _pro.parse_pro(d["answer"])
    print("uid", uid, "steps", len(st))
    for s in st:
        print("   ", s["kind"], "|", s["expr"][:60], "->", s["result"], "ops", s["operands"])
