#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
a_effect.py — A 臂（结构显性化）效应分析
--------------------------------------------------------------------------------
用法：
    python 05_code/a_effect.py [--in 06_results/raw_armA_60.csv]

输入：run_experiment.py 的输出，题号形如 P008_A0 / P008_A1
输出：
    逐题 ΔlnT = lnT(A1) − lnT(A0)
    均值/中位/SE/t/p/CI、正确率、按改写强度分组、长度变化相关性
纯标准库。
"""
import csv, io, math, os, sys, statistics

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "06_results")


def fnum(x):
    try:
        return float(x)
    except Exception:
        return None


def tstat(b, se):
    return b / se if se else 0.0


def norm_sf(z):
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def clean(rows):
    keep = []
    for r in rows:
        if (r.get("finish_reason") or "").strip().lower() == "length":
            continue
        y = fnum(r.get("completion_tokens"))
        if y is None or y <= 0:
            y = (fnum(r.get("prompt_tokens")) or 0) + (fnum(r.get("completion_tokens")) or 0)
        if not y or y <= 0:
            continue
        r["_y"] = y
        keep.append(r)
    return keep


def main():
    path = os.path.join(OUT, "raw_armA_60.csv")
    if "--in" in sys.argv:
        path = sys.argv[sys.argv.index("--in") + 1]
    rows = clean(list(csv.DictReader(io.open(path, encoding="utf-8-sig"))))
    print("== A 臂 结果：%s ==" % path)
    print("有效调用 %d" % len(rows))

    by = {}
    for r in rows:
        q = r["题号"]
        base, ver = (q.rsplit("_", 1) + ["?"])[:2] if "_" in q else (q, "?")
        by.setdefault(base, {}).setdefault(ver, []).append(r)

    diffs, lens, pairs = [], [], []
    acc = {"A0": [0, 0], "A1": [0, 0]}
    for base, d in sorted(by.items()):
        a0, a1 = d.get("A0", []), d.get("A1", [])
        for ver, rs in (("A0", a0), ("A1", a1)):
            for r in rs:
                if (r.get("finish_reason") or "") != "length":
                    acc[ver][0] += 1
                    acc[ver][1] += 1 if str(r.get("is_correct")) in ("1", "True", "true") else 0
        if not a0 or not a1:
            continue
        l0 = statistics.mean([math.log(r["_y"]) for r in a0])
        l1 = statistics.mean([math.log(r["_y"]) for r in a1])
        p0 = statistics.mean([fnum(r.get("prompt_tokens")) or 0 for r in a0])
        p1 = statistics.mean([fnum(r.get("prompt_tokens")) or 0 for r in a1])
        diffs.append(l1 - l0)
        lens.append((p0, p1))
        pairs.append((base, math.exp(l1), math.exp(l0), math.exp(l1 - l0), p1 - p0))
    n = len(diffs)
    if not n:
        print("没有配对"); return
    m = statistics.mean(diffs)
    sd = statistics.stdev(diffs) if n > 1 else 0.0
    se = sd / math.sqrt(n) if n else 0.0
    t = tstat(m, se)
    p = 2 * norm_sf(abs(t))
    print("\n逐题配对 ΔlnT = lnT(A1) − lnT(A0)（n=%d 题）" % n)
    print("  mean = %+.4f  (≈%+.1f%%)" % (m, 100 * (math.exp(m) - 1)))
    print("  median = %+.4f" % statistics.median(diffs))
    print("  SD = %.4f   SE = %.4f   t = %.2f   p = %.4f" % (sd, se, t, p))
    print("  95%% CI (t 近似) = [%+.4f, %+.4f]" % (m - 1.96 * se, m + 1.96 * se))
    print("  |Δ|>5%% 的题：%d 题" % sum(1 for x in diffs if abs(x) > 0.05))
    print("  A 变长（A1 更长）：%d / %d" % (sum(1 for x in diffs if x > 0), n))

    print("\n正确率：A0 %d/%d、A1 %d/%d" % (acc["A0"][1], acc["A0"][0], acc["A1"][1], acc["A1"][0]))

    # 长度变化 vs token 变化
    dl = [math.log(l[1] / max(1.0, l[0])) for l in lens]
    mm = statistics.mean(dl)
    ss = sum((x - mm) ** 2 for x in dl) or 1e-12
    cov = sum((dl[i] - mm) * (diffs[i] - m) for i in range(n))
    beta = cov / ss
    print("\n长度变化对 token 变化的斜率（ΔlnT ~ Δln 题面长度）：%.4f" % beta)
    print("  实测题面长度变化均值：%+.1f%%" % (100 * (math.exp(mm) - 1)))

    print("\n逐题 ΔlnT（按 Δ 排序，前 10 / 后 5）：")
    pairs.sort(key=lambda z: z[3])
    for base, a1, a0, r, dp in pairs[:10] + pairs[-5:]:
        print("  %-7s  A0=%.0f A1=%.0f  比值=%+.1f%%  Δprompt=%+.0f" % (base, a0, a1, 100 * (r - 1), dp))

    print("\n结论读法：")
    print("  - 若 mean 显著为正（CI 不含 0），结构显性化未降本（与教授假设相反，同样是结果）")
    print("  - 若 mean 显著为负，结构显性化降本 %.1f%%" % (100 * (math.exp(m) - 1)))


if __name__ == "__main__":
    main()
