# -*- coding: utf-8 -*-
import sys, os, json, csv
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import rdag, _pro
data = json.load(open(rdag.GSM8K, encoding="utf-8"))
rows = list(csv.DictReader(open(os.path.join(ROOT, "04_templates", "题库_候选60题.csv"), encoding="utf-8-sig")))

MANUAL = {
 "P001":(2,2,1),"P002":(2,2,1),"P003":(2,2,1),"P004":(2,2,1),"P005":(2,2,1),"P006":(2,2,1),
 "P007":(2,2,1),"P008":(2,2,1),"P009":(2,1,2),"P010":(1,1,1),"P011":(2,2,1),"P012":(1,1,1),
 "P013":(2,1,2),"P014":(3,2,2),"P015":(3,3,1),"P016":(3,2,2),"P017":(3,2,2),"P018":(2,1,2),
 "P020":(1,1,1),"P021":(5,3,3),"P023":(1,1,1),
}
EQ = {"P007","P019","P022","P024","P040","P048"}

out = []
for r in rows:
    pid = r["题号"]; uid = int(r["uid"]); d = data[uid]
    st = _pro.parse_pro(d["answer"])
    g = rdag.build_dag(st, [d["question"], d["question_zh"]]) if st else None
    if g:
        nn, nd, nb, src = g["n_steps"], g["depth"], g["width"], "auto"
    else:
        nn, nd, nb, src = int(r["n_steps"]), int(r["depth"]), int(r["width"]), "eq_fallback"
    if pid in MANUAL:
        nn, nd, nb, src = MANUAL[pid][0], MANUAL[pid][1], MANUAL[pid][2], "manual"
    conf = "high" if src == "manual" else ("low" if src == "eq_fallback" else "mid")
    out.append({"题号":pid,"uid":uid,"旧N":r["n_steps"],"旧D":r["depth"],"旧B":r["width"],
                "新N":nn,"新D":nd,"新B":nb,"来源":src,"可信度":conf})

with open(os.path.join(ROOT, "07_rdag", "D_B_改进版_60题.csv"),"w",encoding="utf-8-sig",newline="") as f:
    w = csv.DictWriter(f, fieldnames=["题号","uid","旧N","旧D","旧B","新N","新D","新B","来源","可信度"])
    w.writeheader(); w.writerows(out)

from collections import Counter
print("n=",len(out), Counter(x["来源"] for x in out), Counter(x["可信度"] for x in out))
sameD = sum(1 for x in out if int(x["旧D"])==x["新D"])
sameB = sum(1 for x in out if int(x["旧B"])==x["新B"])
sameN = sum(1 for x in out if int(x["旧N"])==x["新N"])
print("与旧列相同: N %d/60 D %d/60 B %d/60" % (sameN,sameD,sameB))
