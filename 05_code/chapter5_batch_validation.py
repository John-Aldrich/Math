# -*- coding: utf-8 -*-
"""Chapter 5: freeze batch allocation before calls, then score against measured output tokens.
Standard library only. Run after gsm8k_external_validation.py run (dry run first).
"""
import argparse
import csv
import hashlib
import json
import math
import statistics
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows):
    with path.open("x", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def positive(value):
    x = float(value)
    if not math.isfinite(x) or x <= 0:
        raise ValueError("Expected positive finite token estimate or observation")
    return x


def index(rows):
    out = {r["qid"]: r for r in rows}
    if not out or len(out) != len(rows):
        raise ValueError("Empty input or duplicate qid")
    return out


def allocate(group, field):
    """Greedy descending estimates, equal cardinality (difference at most one)."""
    caps = [(len(group)+1)//2, len(group)//2]
    bins, loads = [[], []], [0., 0.]
    for r in sorted(group, key=lambda x: (-positive(x[field]), x["qid"])):
        j = min((i for i in range(2) if len(bins[i]) < caps[i]),
                key=lambda i: (loads[i], len(bins[i]), i))
        bins[j].append(r["qid"])
        loads[j] += positive(r[field])
    return bins


def make_plan(rows, group_size):
    # CSV order is the seeded random sample order, fixed before observing output.
    index(rows)
    if group_size < 2 or group_size % 2 or len(rows) % group_size:
        raise ValueError("Group size must be even and divide the sample size (e.g. 10 for 30 or 200)")
    groups = []
    for offset in range(0, len(rows), group_size):
        g = rows[offset:offset+group_size]
        ids = [r["qid"] for r in g]
        groups.append({
            "group": offset//group_size+1, "qids": ids,
            "methods": {
                "equal_count_alternating": [ids[::2], ids[1::2]],
                "M3_length_only": allocate(g, "M3_pred_tokens_pre_call"),
                "M8_structure_length": allocate(g, "M8_pred_tokens_pre_call"),
            },
        })
    return groups


def plan(args):
    rows = read_csv(args.pre)
    for r in rows:
        for name in ("M0", "M3", "M8"):
            positive(r[name+"_pred_tokens_pre_call"])
    obj = {"schema": 1, "pre_sha256": digest(args.pre),
           "group_size": args.group_size, "groups": make_plan(rows, args.group_size)}
    args.plan.parent.mkdir(parents=True, exist_ok=True)
    with args.plan.open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    print("Frozen allocation plan:", args.plan, "| SHA256:", digest(args.plan))
    print("Groups:", len(obj["groups"]), "| no observed output tokens used")


def evaluate(args):
    pre = index(read_csv(args.pre))
    pred = index(read_csv(args.predictions))
    obj = json.loads(args.plan.read_text(encoding="utf-8"))
    if obj.get("schema") != 1 or obj["pre_sha256"] != digest(args.pre):
        raise ValueError("Frozen pre-call prediction hash mismatch")
    if obj["groups"] != make_plan(list(pre.values()), obj["group_size"]):
        raise ValueError("Frozen group or allocation differs from deterministic pre-call plan")
    if set(pre) != set(pred):
        raise ValueError("Prediction/result question sets differ")
    for qid in pre:
        for k in ("D_actual", "L_estimated_before_call", "M0_pred_tokens_pre_call",
                  "M3_pred_tokens_pre_call", "M8_pred_tokens_pre_call"):
            if not math.isclose(float(pre[qid][k]), float(pred[qid][k]), rel_tol=1e-10):
                raise ValueError("Pre-call/analysis prediction mismatch: "+qid+" "+k)
    actual = {q: positive(r["T_completion_tokens_mean"]) for q, r in pred.items()}
    l_errors = [positive(pre[q]["L_estimated_before_call"])-positive(pred[q]["L_prompt_tokens_mean"]) for q in pre]
    l_mae = statistics.mean(map(abs, l_errors))
    l_rmse = math.sqrt(statistics.mean(e*e for e in l_errors))
    details, balances = [], []
    for g in obj["groups"]:
        ids = g["qids"]
        a = sum(actual[q] for q in ids)
        for m in ("M0", "M3", "M8"):
            p = sum(positive(pre[q][m+"_pred_tokens_pre_call"]) for q in ids)
            details.append(dict(group=g["group"], n=len(ids), model=m,
                                predicted_total=p, actual_total=a,
                                signed_error_percent=100*(p-a)/a,
                                absolute_error_percent=100*abs(p-a)/a))
        for method, (left, right) in g["methods"].items():
            a1, a2 = sum(actual[q] for q in left), sum(actual[q] for q in right)
            p1, p2 = (sum(positive(pre[q]["M8_pred_tokens_pre_call"]) for q in ids)
                      for ids in (left, right))
            balances.append(dict(group=g["group"], method=method,
                                 n_a=len(left), n_b=len(right),
                                 qids_a=";".join(left), qids_b=";".join(right),
                                 M8_predicted_a=p1, M8_predicted_b=p2,
                                 actual_a=a1, actual_b=a2, actual_gap=abs(a1-a2),
                                 gap_percent_total=100*abs(a1-a2)/(a1+a2),
                                 max_batch_tokens=max(a1,a2)))
    summaries = []
    for m in ("M0", "M3", "M8"):
        ds = [r for r in details if r["model"] == m]
        at, pt = sum(r["actual_total"] for r in ds), sum(r["predicted_total"] for r in ds)
        summaries.append(dict(model=m, groups=len(ds), predicted_total=pt, actual_total=at,
                              overall_signed_error_percent=100*(pt-at)/at,
                              group_MAPE_percent=statistics.mean(r["absolute_error_percent"] for r in ds)))
    comparison = []
    baseline = {r["group"]: r["actual_gap"] for r in balances if r["method"]=="equal_count_alternating"}
    for m in ("equal_count_alternating", "M3_length_only", "M8_structure_length"):
        rs = [r for r in balances if r["method"]==m]
        delta = [r["actual_gap"]-baseline[r["group"]] for r in rs]
        comparison.append(dict(method=m, groups=len(rs),
                               mean_actual_gap=statistics.mean(r["actual_gap"] for r in rs),
                               mean_gap_percent_total=statistics.mean(r["gap_percent_total"] for r in rs),
                               mean_max_batch_tokens=statistics.mean(r["max_batch_tokens"] for r in rs),
                               better=sum(d < -1e-9 for d in delta),
                               worse=sum(d > 1e-9 for d in delta),
                               tied=sum(abs(d)<=1e-9 for d in delta)))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    outputs = {"group_total_details.csv": details, "group_total_summary.csv": summaries,
               "allocation_details.csv": balances, "allocation_summary.csv": comparison}
    paths = [args.output_dir/name for name in (*outputs, "chapter5_batch_report.md")]
    if any(p.exists() for p in paths):
        raise FileExistsError("Output already exists. Choose a new directory to avoid overwriting results.")
    for name, rows in outputs.items():
        write_csv(args.output_dir/name, rows)
    lines = ["# 第五章：新题题组总量与负载分配验证", "",
             f"- 样本数：{len(pre)}；每组 {obj['group_size']} 题；共 {len(obj['groups'])} 组。",
             f"- 调用前预测 SHA256：{digest(args.pre)}；分配方案 SHA256：{digest(args.plan)}。",
             f"- 新题输入长度估计误差：MAE={l_mae:.2f}，RMSE={l_rmse:.2f} Token。",
             "- 所有组与分配均在观测实际输出前按固定规则确定；实际负载为每题重复调用的平均输出 Token 之和。",
             "- 未重新拟合任何参数。负载分配是对同一批独立新题的离线回放，不是实际并发时延测试。",
             "", "## 题组总量", "",
             "| 模型 | 实际总量 | 预测总量 | 整体有符号误差 | 组级 MAPE |",
             "|---|---:|---:|---:|---:|"]
    for r in summaries:
        lines.append(f"| {r['model']} | {r['actual_total']:.2f} | {r['predicted_total']:.2f} | {r['overall_signed_error_percent']:+.2f}% | {r['group_MAPE_percent']:.2f}% |")
    lines += ["", "## 负载均衡", "",
              "| 分配规则 | 平均实际两批差值 | 平均相对差值 | 平均较大批负载 | 优于/差于/持平交替 |",
              "|---|---:|---:|---:|---:|"]
    for r in comparison:
        lines.append(f"| {r['method']} | {r['mean_actual_gap']:.2f} | {r['mean_gap_percent_total']:.2f}% | {r['mean_max_batch_tokens']:.2f} | {r['better']}/{r['worse']}/{r['tied']} |")
    lines += ["", "差值、组级误差越小越好；总量误差有正负，不能替代组级 MAPE。M8 并不保证优于基线。小样本结果仅作应用验证；Token 负载不等于耗时或实付费用。"]
    (args.output_dir/"chapter5_batch_report.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    print("Batch validation complete:", args.output_dir)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("plan")
    a.add_argument("--pre", type=Path, required=True)
    a.add_argument("--plan", type=Path, required=True)
    a.add_argument("--group-size", type=int, default=10)
    a.set_defaults(func=plan)
    a = sub.add_parser("evaluate")
    a.add_argument("--pre", type=Path, required=True)
    a.add_argument("--plan", type=Path, required=True)
    a.add_argument("--predictions", type=Path, required=True)
    a.add_argument("--output-dir", type=Path, required=True)
    a.set_defaults(func=evaluate)
    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
