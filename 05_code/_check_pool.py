# -*- coding: utf-8 -*-
import csv
pool = {r["题号"]: r for r in csv.DictReader(open(r"D:\Research\04_templates\受控实验题库_v2.csv", encoding="utf-8-sig"))}
raw  = list(csv.DictReader(open(r"D:\Research\06_results\raw_controlled.csv", encoding="utf-8-sig")))
bad = 0
for r in raw:
    p = pool[r["题号"]]
    if p["expect_ans"] != r["expect_ans"]:
        bad += 1
        if bad <= 5: print("答案不一致:", r["题号"], r["expect_ans"], p["expect_ans"])
print("答案不一致条数:", bad, "/", len(raw))
print("旧n_steps vs 新n_steps 差异条数:", sum(1 for r in raw if r["n_steps"] != pool[r["题号"]]["n_steps"]))
print("例:", [(k, pool[k]["D_depth"], pool[k]["B_branch"], pool[k]["n_steps_core"], pool[k]["n_steps"]) for k in ["S001","S006","S011","S075"]])
