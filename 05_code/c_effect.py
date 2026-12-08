# -*- coding: utf-8 -*-
r"""
c_effect.py  --  C 臂效应分析（预实验 / 全量通用）

三个文件：--orig / --c0 / --c1（run_experiment 的输出，需含 题号, rep, completion_tokens, total_tokens, is_correct, finish_reason）

口径（与 06_results/token_analysis.m 一致）：
  主被解释变量 = completion_tokens；--y total 可切到 total_tokens
  每题先对 rep 取均值再算 ln，避免伪重复

输出：
  Δ1 = lnT(C1) - lnT(C0)     纯干扰效应（长度几乎相同，只差一个数字/一个问句）
  Δ0 = lnT(C0) - lnT(orig)   真实题纯长度弹性 c⁺ = Δ0 / ΔlnPT
  按 类型（C-num / C-ask）分组报告 平均、SE（按题）、t
  正确率、finish_reason 分布、填充回声检查（raw_output 是否出现干扰句）

用法：
  runtime\python.exe 05_code\c_effect.py --orig 06_results\_pilot_orig.csv --c0 06_results\_pilot_C0.csv --c1 06_results\_pilot_C1.csv
"""
import argparse, csv, io, math, os, sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NUM_TYPES = {"P001": "C-num", "P003": "C-num", "P007": "C-num", "P011": "C-num", "P015": "C-num",
             "P019": "C-num", "P025": "C-num", "P029": "C-num", "P033": "C-num", "P037": "C-num",
             "P041": "C-num", "P045": "C-num", "P049": "C-num", "P053": "C-num", "P057": "C-num"}


def rd(p):
    return list(csv.DictReader(io.open(p, encoding="utf-8-sig")))


def num(s):
    try:
        return float(s)
    except Exception:
        return None


def mean(v):
    v = [x for x in v if x is not None]
    return sum(v) / len(v) if v else None


def sd(v):
    v = [x for x in v if x is not None]
    if len(v) < 2:
        return None
    m = sum(v) / len(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))


def per_problem(rows, ycol):
    """题号 -> (均值, n, 正确率)"""
    d = {}
    for r in rows:
        if r.get("finish_reason") == "length":
            continue
        v = num(r.get(ycol))
        if v is None or v <= 0:
            continue
        d.setdefault(r["题号"], []).append((v, r.get("is_correct", "")))
    out = {}
    for k, vs in d.items():
        ys = [v for v, _ in vs]
        cs = [1.0 if c in ("1", "True", "true") else 0.0 for _, c in vs]
        out[k] = (sum(ys) / len(ys), len(ys), sum(cs) / len(cs))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--orig", required=True)
    ap.add_argument("--c0", required=True)
    ap.add_argument("--c1", required=True)
    ap.add_argument("--y", default="completion_tokens", choices=["completion_tokens", "total_tokens"])
    a = ap.parse_args()

    A = per_problem(rd(a.orig), a.y)
    B = per_problem(rd(a.c0), a.y)
    C = per_problem(rd(a.c1), a.y)
    ids = [k for k in A if k in B and k in C]

    lines = []
    say = lines.append
    say("=" * 84)
    say("C 臂效应（y=%s）" % a.y)
    say("=" * 84)
    say("%-6s %-6s %8s %8s %8s %8s %8s" % ("题号", "类型", "orig", "C0", "C1", "Δ1(干扰)", "Δ0(长度)"))
    say("-" * 84)
    d1 = {"C-num": [], "C-ask": []}
    d0 = {"C-num": [], "C-ask": []}
    for k in ids:
        t = NUM_TYPES.get(k, "C-ask")
        e1 = math.log(C[k][0] / B[k][0]) if B[k][0] > 0 else None
        e0 = math.log(B[k][0] / A[k][0]) if A[k][0] > 0 else None
        d1[t].append(e1); d0[t].append(e0)
        say("%-6s %-6s %8.1f %8.1f %8.1f %+8.3f %+8.3f" % (k, t, A[k][0], B[k][0], C[k][0], e1, e0))
    say("-" * 84)
    say("")
    say("%-6s %9s %8s %7s %8s" % ("类型", "mean Δ1", "SE", "t", "n"))
    for t in ("C-num", "C-ask"):
        v = [x for x in d1[t] if x is not None]
        if len(v) >= 2:
            m, s = mean(v), sd(v) / math.sqrt(len(v))
            say("%-6s %+9.3f %8.3f %7.2f %8d" % (t, m, s, m / s, len(v)))
        elif v:
            say("%-6s %+9.3f %8s %7s %8d" % (t, mean(v), "-", "-", len(v)))
    allv = [x for t in d1 for x in d1[t] if x is not None]
    if len(allv) >= 2:
        m, s = mean(allv), sd(allv) / math.sqrt(len(allv))
        say("%-6s %+9.3f %8.3f %7.2f %8d" % ("合计", m, s, m / s, len(allv)))
    say("")
    say("长度效应 Δ0（C0-orig，应≈c·ΔlnPT，c≈-0.075）：")
    for t in ("C-num", "C-ask"):
        v = [x for x in d0[t] if x is not None]
        if v:
            say("  %-6s mean Δ0 = %+.3f (n=%d)" % (t, mean(v), len(v)))
    say("")
    ok = dict((k, "%d/%d" % (sum(1 for r in rd(a.c1) if r["题号"] == k and r.get("is_correct") in ("1", "True", "true")),
                             sum(1 for r in rd(a.c1) if r["题号"] == k))) for k in ids)
    say("C1 正确率：" + "  ".join("%s %s" % (k, ok[k]) for k in ids))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
