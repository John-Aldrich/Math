# -*- coding: utf-8 -*-
"""基础模型在真实题库上的拟合 + 「残差式膨胀」演示。

回答三件事：
  1) 受控库拟合出来的幂律（lnT = a + b1 lnD + b2 lnB）搬到真实题库上，拟合得怎么样？
  2) 用受控幂律当基线，真实题的「膨胀」= lnT - (a + b1 lnD_R + b2 lnB_R) 有多大、
     其中多少能被题面长度解释？
  3) 探针：真实题 trace 里算式行的比例（G-DAG 可解析性），决定 G-DAG 路线要不要走。

只读 csv，只写报告。口径与 token_analysis.m 一致：y = ln(completion_tokens)，X = [1, lnD, lnB]。

用法：
  runtime\\python.exe 05_code\\fit_real_baseline.py
  runtime\\python.exe 05_code\\fit_real_baseline.py --in 06_results\\raw_real60.csv
"""
import argparse
import csv
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W = 96


# ---------------- 线性代数（小矩阵，纯 Python） ----------------
def _solve(A, b):
    n = len(A)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-12:
            raise ValueError("矩阵奇异")
        M[c], M[p] = M[p], M[c]
        pv = M[c][c]
        for r in range(c + 1, n):
            f = M[r][c] / pv
            if f:
                for k in range(c, n + 1):
                    M[r][k] -= f * M[c][k]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (M[i][n] - sum(M[i][j] * x[j] for j in range(i + 1, n))) / M[i][i]
    return x


def _inv(A):
    n = len(A)
    I = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    cols = [_solve([row[:] for row in A], [I[i][j] for i in range(n)]) for j in range(n)]
    return [[cols[j][i] for j in range(n)] for i in range(n)]


def ols(X, y):
    k = len(X[0])
    n = len(X)
    XtX = [[sum(X[i][a] * X[i][b] for i in range(n)) for b in range(k)] for a in range(k)]
    Xty = [sum(X[i][a] * y[i] for i in range(n)) for a in range(k)]
    inv = _inv(XtX)
    beta = [sum(inv[a][b] * Xty[b] for b in range(k)) for a in range(k)]
    res = [y[i] - sum(X[i][a] * beta[a] for a in range(k)) for i in range(n)]
    sse = sum(e * e for e in res)
    ym = sum(y) / n
    sst = sum((v - ym) ** 2 for v in y)
    dof = n - k
    mse = sse / dof if dof > 0 else float("nan")
    se = [math.sqrt(max(mse * inv[a][a], 0)) for a in range(k)]
    r2 = 1 - sse / sst if sst > 0 else float("nan")
    return beta, se, r2, res, inv, mse, dof


def cluster_se(X, res, inv, groups, nccols=3):
    """按题聚类（同一道题 3 次重复不独立）。"""
    n = len(X)
    G = len(set(groups))
    k = len(X[0])
    meat = [[0.0] * k for _ in range(k)]
    for g in set(groups):
        idx = [i for i in range(n) if groups[i] == g]
        s = [sum(X[i][a] * res[i] for i in idx) for a in range(k)]
        for a in range(k):
            for b in range(k):
                meat[a][b] += s[a] * s[b]
    corr = (G / (G - 1.0)) * ((n - 1.0) / (n - k)) if G > 1 else 1.0
    V = [[corr * sum(inv[a][c] * meat[c][d] * inv[d][b] for c in range(k) for d in range(k))
          for b in range(k)] for a in range(k)]
    return [math.sqrt(max(V[a][a], 0)) for a in range(k)]


def tstat(b, se):
    return b / se if se else float("nan")


# ---------------- 统计小工具 ----------------
def _betacf(a, b, x):
    MAXIT, EPS, FPMIN = 200, 3e-12, 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    if abs(d) < FPMIN:
        d = FPMIN
    d = 1.0 / d
    h = d
    for m in range(1, MAXIT + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        de = d * c
        h *= de
        if abs(de - 1.0) < EPS:
            break
    return h


def _betai(a, b, x):
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
    if x < (a + 1) / (a + b + 2):
        return math.exp(lbeta) * _betacf(a, b, x) / a
    return 1.0 - math.exp(lbeta) * _betacf(b, a, 1 - x) / b


def p_t(t, dof):
    if not (dof > 0) or not math.isfinite(t):
        return float("nan")
    return _betai(dof / 2.0, 0.5, dof / (dof + t * t))


def fp(p):
    if not math.isfinite(p):
        return "NA"
    return "<0.001" if p < 0.001 else ("%.3f" % p)


# ---------------- 数据 ----------------
def rcsv(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def fnum(s):
    try:
        v = float(s)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def load_runs(path):
    """读跑数记录，返回 [{qid, D, B, n, pt, ct, rep}]"""
    out = []
    for r in rcsv(path):
        ct = fnum(r.get("completion_tokens"))
        pt = fnum(r.get("prompt_tokens"))
        D = fnum(r.get("D_depth"))
        B = fnum(r.get("B_branch"))
        if ct is None or ct <= 0 or D is None or B is None or D < 1 or B < 1:
            continue
        out.append({"qid": r["题号"], "D": D, "B": B, "pt": pt, "ct": ct,
                    "rep": r.get("rep", ""), "n": fnum(r.get("n_steps"))})
    return out


def text_of_real_bank():
    path = os.path.join(ROOT, "04_templates", "题库_候选60题.csv")
    d = {}
    for r in rcsv(path):
        d[r["题号"]] = r["题目文本"]
    return d


def text_feats(t):
    """真实题的题面特征：字符数、数字个数、百分比、各类触发词。"""
    digits = re.findall(r"\d+(?:\.\d+)?", t)
    return {
        "chars": len(t),
        "ndigits": len(digits),
        "pct": t.count("%"),
        "per": t.count("每") + t.count("平均"),
        "cmp": t.count("比") + t.count("多") + t.count("少"),
        "cond": t.count("如果") + t.count("若") + t.count("折"),
        "frac": t.count("分之") + t.count("一半"),
    }


# ---------------- 探针：trace 里"算式行"的比例 ----------------
NUM = re.compile(r"[-+]?\d+(?:\.\d+)?")


def probe_trace(raw):
    """返回 (eq_lines, lines, parse_rate)。算式行 = 含 '=' 且左边至少两个数。"""
    if not raw:
        return 0, 0, 0.0
    txt = raw.replace("\\n", "\n")
    lines = [ln.strip() for ln in txt.split("\n") if ln.strip()]
    eq = 0
    for ln in lines:
        if "=" not in ln:
            continue
        left = ln.rsplit("=", 1)[0]
        if len(NUM.findall(left)) >= 2:
            eq += 1
    return eq, len(lines), (eq / len(lines) if lines else 0.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", default=os.path.join(ROOT, "06_results", "raw_real60_rdag.csv"))
    ap.add_argument("--old", dest="old", default=os.path.join(ROOT, "06_results", "raw_real60.csv"))
    ap.add_argument("--controlled", default=os.path.join(ROOT, "06_results", "raw_controlled.csv"))
    ap.add_argument("--report", default=os.path.join(ROOT, "06_results", "real_baseline_report.txt"))
    a = ap.parse_args()

    lines = []

    def say(s=""):
        print(s)
        lines.append(s)

    # ---------- 0. 受控库基线 ----------
    ctl = load_runs(a.controlled)
    Xc = [[1.0, math.log(r["D"]), math.log(r["B"])] for r in ctl]
    yc = [math.log(r["ct"]) for r in ctl]
    bc, sec, r2c, _, _, _, dofc = ols(Xc, yc)
    say("=" * W)
    say(" 0. 受控库基线（作为真实题的预测锚）")
    say("=" * W)
    say("  n=%d 题=%d  a=%.3f  b1=%.3f (t=%.1f)  b2=%.3f (t=%.1f)  R²=%.3f"
        % (len(ctl), len({r['qid'] for r in ctl}), bc[0], bc[1], tstat(bc[1], sec[1]),
           bc[2], tstat(bc[2], sec[2]), r2c))

    # ---------- 1. 真实库：基础模型 ----------
    runs = load_runs(a.inp)
    qid_txt = text_of_real_bank()
    say("\n" + "=" * W)
    say(" 1. 基础模型 lnT = a + b1·lnD + b2·lnB 在真实题库上的拟合")
    say("    数据：%s" % os.path.basename(a.inp))
    say("    口径：y=ln(completion_tokens)，与 token_analysis.m 一致")
    say("=" * W)
    say("  %-26s %6s %8s %8s %8s %8s %8s"
        % ("拟合方式", "n", "b1", "t(b1)", "b2", "t(b2)", "R²"))

    def fit_block(tag, recs, Dkey, Bkey):
        X = [[1.0, math.log(r[Dkey]), math.log(r[Bkey])] for r in recs]
        y = [math.log(r["ct"]) for r in recs]
        b, se, r2, res, inv, mse, dof = ols(X, y)
        gs = [r["qid"] for r in recs]
        sec_ = cluster_se(X, res, inv, gs)
        say("  %-26s %6d %8.3f %8.2f %8.3f %8.2f %8.3f"
            % (tag + " [聚类SE]", len(recs), b[1], tstat(b[1], sec_[1]), b[2], tstat(b[2], sec_[2]), r2))
        # 题均聚合（每题的 ln 均值）
        per = {}
        for r, yy in zip(recs, y):
            per.setdefault(r["qid"], []).append((r[Dkey], r[Bkey], yy))
        P = [(v[0][0], v[0][1], sum(x[2] for x in v) / len(v)) for v in per.values()]
        Xq = [[1.0, math.log(p[0]), math.log(p[1])] for p in P]
        yq = [p[2] for p in P]
        bq, seq, r2q, _, _, _, dofq = ols(Xq, yq)
        say("  %-26s %6d %8.3f %8.2f %8.3f %8.2f %8.3f"
            % (tag + " [题均]", len(P), bq[1], tstat(bq[1], seq[1]), bq[2], tstat(bq[2], seq[2]), r2q))
        return b, se, r2, res, dof, bq, seq, r2q

    fit_block("R-DAG 口径", runs, "D", "B")
    old = load_runs(a.old)
    fit_block("旧启发式口径", old, "D", "B")

    # 加长度
    say("  %-26s %6s %8s %8s %8s %8s %8s" % ("R-DAG + 题面长度", "", "b1", "t", "b2", "t", "R²"))
    X2 = [[1.0, math.log(r["D"]), math.log(r["B"]), math.log(r["pt"])] for r in runs]
    y2 = [math.log(r["ct"]) for r in runs]
    b2f, se2f, r22, res2, inv2, _, dof2 = ols(X2, y2)
    se2c = cluster_se(X2, res2, inv2, [r["qid"] for r in runs])
    say("  %-26s %6d %8.3f %8.2f %8.3f %8.2f %8.3f"
        % ("(池化)", len(runs), b2f[1], tstat(b2f[1], se2c[1]), b2f[2], tstat(b2f[2], se2c[2]), r22))
    say("  其中 lnPT 系数 = %.3f (t=%.2f)" % (b2f[3], tstat(b2f[3], se2c[3])))

    # ---------- 2. 残差式膨胀 ----------
    say("\n" + "=" * W)
    say(" 2. 用受控幂律当基线：真实题的「表述膨胀」= lnT − (a + b1 lnD_R + b2 lnB_R)")
    say("=" * W)
    per_q = {}
    for r in runs:
        per_q.setdefault(r["qid"], []).append(r)
    rows = []
    for q, v in sorted(per_q.items()):
        D = v[0]["D"]
        B = v[0]["B"]
        lnT = sum(math.log(x["ct"]) for x in v) / len(v)
        lnPT = sum(math.log(x["pt"]) for x in v) / len(v)
        mu = bc[0] + bc[1] * math.log(D) + bc[2] * math.log(B)
        rows.append({"qid": q, "D": D, "B": B, "lnT": lnT, "lnPT": lnPT,
                     "delta": lnT - mu, "ct": math.exp(lnT), "pred": math.exp(mu)})
    ds = [r["delta"] for r in rows]
    ds_sorted = sorted(ds)
    mean_d = sum(ds) / len(ds)
    med_d = (ds_sorted[len(ds) // 2] if len(ds) % 2 else
             0.5 * (ds_sorted[len(ds) // 2 - 1] + ds_sorted[len(ds) // 2]))
    sd_d = math.sqrt(sum((d - mean_d) ** 2 for d in ds) / (len(ds) - 1))
    say("  每题一行（60 行）：")
    say("    平均 Δ = %+.3f 对数点  → 实际 token 是结构基线的 %.2f 倍（%+.0f%%）"
        % (mean_d, math.exp(mean_d), 100 * (math.exp(mean_d) - 1)))
    say("    中位 Δ = %+.3f （%.2f 倍）  标准差 %.3f" % (med_d, math.exp(med_d), sd_d))
    say("    Δ>0 的题占 %d/60（%.0f%%）" % (sum(1 for d in ds if d > 0), 100 * sum(1 for d in ds if d > 0) / len(ds)))
    say("    基线预测均值 %.0f token  vs  实测均值 %.0f token"
        % (sum(r["pred"] for r in rows) / len(rows), sum(r["ct"] for r in rows) / len(rows)))

    # 用长度解释膨胀
    Xd = [[1.0, r["lnPT"]] for r in rows]
    yd = [r["delta"] for r in rows]
    bd, sed, rd2, _, _, _, dofd = ols(Xd, yd)
    say("\n  膨胀能被题面长度解释多少：")
    say("    Δ = %+.3f + %.3f·lnPT   (t=%.2f, R²=%.3f, n=60)"
        % (bd[0], bd[1], tstat(bd[1], sed[1]), rd2))
    say("    → 长度一项解释 %.0f%% 的膨胀方差；剩下的 %.0f%% 才是「长度之外」的部分"
        % (100 * rd2, 100 * (1 - rd2)))

    # 题面特征回归
    feats = [("chars", 0), ("ndigits", 0), ("pct", 0), ("per", 0),
             ("cmp", 0), ("cond", 0), ("frac", 0)]
    say("\n  题面特征与膨胀的相关（Spearman，n=60）：")
    vals = {}
    for k, _ in feats:
        vals[k] = [text_feats(qid_txt.get(r["qid"], ""))[k] for r in rows]

    def rank(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        rk = [0.0] * len(v)
        for pos, i in enumerate(order):
            rk[i] = pos
        return rk

    def spearman(x, y):
        rx, ry = rank(x), rank(y)
        mx = sum(rx) / len(rx)
        my = sum(ry) / len(ry)
        num = sum((a_ - mx) * (b_ - my) for a_, b_ in zip(rx, ry))
        den = math.sqrt(sum((a_ - mx) ** 2 for a_ in rx) * sum((b_ - my) ** 2 for b_ in ry))
        return num / den if den else float("nan")

    for k, _ in feats:
        say("    %-8s ρ=%+.3f" % (k, spearman(vals[k], yd)))

    # 端点检查：最简 / 最繁
    say("\n  极端格子的膨胀（Δ，对数点）：")
    for (d, b) in [(1, 1), (1, 2), (2, 1), (3, 3), (4, 3)]:
        sub = [r["delta"] for r in rows if r["D"] == d and r["B"] == b]
        if sub:
            say("    (D=%d,B=%d) n=%d  平均 Δ=%+.3f" % (d, b, len(sub), sum(sub) / len(sub)))

    # ---------- 3. 探针：trace 可解析性 ----------
    say("\n" + "=" * W)
    say(" 3. 探针：trace 里「算式行」比例（决定 G-DAG 路线可不可行）")
    say("=" * W)
    for tag, path in (("受控 raw_controlled", a.controlled),
                      ("等长 raw_padded", os.path.join(ROOT, "06_results", "raw_padded.csv")),
                      ("真实 raw_real60", a.old)):
        recs = rcsv(path)
        rates = []
        eqs = []
        for r in recs:
            e, ln, rt = probe_trace(r.get("raw_output", ""))
            rates.append(rt)
            eqs.append(e)
        rates_sorted = sorted(rates)
        say("  %-22s n=%4d  parse_rate 中位数 %.2f（最低 %.2f，最高 %.2f）  eq_lines 中位数 %.0f"
            % (tag, len(recs), rates_sorted[len(rates) // 2], rates_sorted[0], rates_sorted[-1],
               sorted(eqs)[len(eqs) // 2]))

    say("\n" + "=" * W)
    say(" 写完了。报告：%s" % os.path.relpath(a.report, ROOT))
    say("=" * W)

    with open(a.report, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
