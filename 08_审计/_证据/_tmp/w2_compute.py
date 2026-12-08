# -*- coding: utf-8 -*-
r"""
W2 审计：统计复算（独立实现，零依赖，只用标准库）
只用只读方式读 06_results / 07_rdag / 04_templates，所有输出写 08_审计\_证据。

用法：
  runtime\python.exe 08_审计\_证据\_tmp\w2_compute.py --json 08_审计\_证据\_tmp\w2_numbers.json

口径（用户已定）：
  y = ln(completion_tokens)（token_analysis.m 第 52 行）
  主分析：题级均值（每题先对 rep 取均值再 ln）；逐调用仅敏感性
  逐调用 SE 同时给普通 OLS 与按题号聚类稳健 SE（CR1: G/(G-1)*(n-1)/(n-k)）
"""
import argparse
import csv
import io
import json
import math
import os
import re
import sys

ROOT = r"D:\Research"
CTRL = os.path.join(ROOT, "06_results", "raw_controlled.csv")
PAD = os.path.join(ROOT, "06_results", "raw_padded.csv")
PAD3 = os.path.join(ROOT, "06_results", "_archive", "旧结果_20261129", "raw_padded_reps3_backup.csv")
REAL = os.path.join(ROOT, "06_results", "raw_real60.csv")
REALR = os.path.join(ROOT, "06_results", "raw_real60_rdag.csv")
HUMAN = os.path.join(ROOT, "07_rdag", "D_B复核表_60题_已填.csv")
C0F = os.path.join(ROOT, "06_results", "_cnum_C0.csv")
C1F = os.path.join(ROOT, "06_results", "_cnum_C1.csv")
BANK = os.path.join(ROOT, "04_templates", "题库_候选60题.csv")


# ---------------------------------------------------------------- 基础工具
def rcsv(path):
    """读 csv；编码先 utf-8-sig，失败再 gbk。"""
    last = None
    for enc in ("utf-8-sig", "gbk", "utf-8"):
        try:
            with io.open(path, "r", encoding=enc, newline="") as f:
                return list(csv.DictReader(f))
        except UnicodeDecodeError as e:
            last = e
    raise last


def fnum(s):
    try:
        v = float(s)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def mean(v):
    return sum(v) / len(v) if v else float("nan")


def sd(v):
    if len(v) < 2:
        return float("nan")
    m = mean(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))


def median(v):
    s = sorted(v)
    n = len(s)
    if not n:
        return float("nan")
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])


def quantile(v, p):
    s = sorted(v)
    h = (len(s) - 1) * p
    lo = int(math.floor(h))
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (h - lo) * (s[hi] - s[lo])


# ---------------------------------------------------------------- 线性代数
def matinv(A):
    n = len(A)
    M = [list(map(float, row)) + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(A)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-13:
            raise ValueError("矩阵奇异")
        M[c], M[p] = M[p], M[c]
        pv = M[c][c]
        for k in range(2 * n):
            M[c][k] /= pv
        for r in range(n):
            if r == c:
                continue
            f = M[r][c]
            if f:
                for k in range(2 * n):
                    M[r][k] -= f * M[c][k]
    return [row[n:] for row in M]


def ols(X, y):
    n = len(y)
    k = len(X[0])
    XtX = [[sum(X[i][a] * X[i][b] for i in range(n)) for b in range(k)] for a in range(k)]
    Xty = [sum(X[i][a] * y[i] for i in range(n)) for a in range(k)]
    inv = matinv(XtX)
    beta = [sum(inv[a][b] * Xty[b] for b in range(k)) for a in range(k)]
    res = [y[i] - sum(X[i][a] * beta[a] for a in range(k)) for i in range(n)]
    sse = sum(e * e for e in res)
    ym = mean(y)
    sst = sum((v - ym) ** 2 for v in y)
    dof = n - k
    mse = sse / dof
    cov = [[mse * inv[a][b] for b in range(k)] for a in range(k)]
    se = [math.sqrt(max(cov[a][a], 0.0)) for a in range(k)]
    r2 = 1.0 - sse / sst if sst > 0 else float("nan")
    return {"beta": beta, "se": se, "cov": cov, "res": res, "inv": inv,
            "mse": mse, "dof": dof, "r2": r2, "n": n, "k": k, "sse": sse}


def cluster_vcov(X, res, inv, groups, ddof_k=None):
    """CR1 聚类稳健协方差。ddof_k 默认 = 参数个数（与 05_code 一致）。"""
    n = len(res)
    k = len(X[0])
    G = len(set(groups))
    meat = [[0.0] * k for _ in range(k)]
    for g in set(groups):
        idx = [i for i in range(n) if groups[i] == g]
        s = [sum(X[i][a] * res[i] for i in idx) for a in range(k)]
        for a in range(k):
            for b in range(k):
                meat[a][b] += s[a] * s[b]
    kk = k if ddof_k is None else ddof_k
    corr = (G / (G - 1.0)) * ((n - 1.0) / (n - kk)) if G > 1 else 1.0
    V = [[corr * sum(inv[a][c] * meat[c][d] * inv[d][b] for c in range(k) for d in range(k))
          for b in range(k)] for a in range(k)]
    return V


def cluster_se(X, res, inv, groups, ddof_k=None):
    V = cluster_vcov(X, res, inv, groups, ddof_k)
    return [math.sqrt(max(V[a][a], 0.0)) for a in range(len(X[0]))]


# ---------------------------------------------------------------- 分布函数
def _betacf(a, b, x):
    MAXIT, EPS, FPMIN = 300, 3e-14, 1e-300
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


def betai(a, b, x):
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lb = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
    if x < (a + 1) / (a + b + 2):
        return math.exp(lb) * _betacf(a, b, x) / a
    return 1.0 - math.exp(lb) * _betacf(b, a, 1 - x) / b


def p_t(t, dof):
    if not (dof > 0) or not math.isfinite(t):
        return float("nan")
    return betai(dof / 2.0, 0.5, dof / (dof + t * t))


def p_f(F, d1, d2):
    if not (d1 > 0 and d2 > 0) or not math.isfinite(F) or F <= 0:
        return float("nan")
    return betai(d2 / 2.0, d1 / 2.0, d2 / (d2 + d1 * F))


def t_cdf(t, dof):
    if t == 0:
        return 0.5
    ib = betai(dof / 2.0, 0.5, dof / (dof + t * t))
    return 1.0 - 0.5 * ib if t > 0 else 0.5 * ib


def t_ppf(p, dof):
    lo, hi = -1.0e3, 1.0e3
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if t_cdf(mid, dof) < p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def welch(x1, x2):
    m1, m2 = mean(x1), mean(x2)
    v1, v2 = sd(x1) ** 2, sd(x2) ** 2
    n1, n2 = len(x1), len(x2)
    se = math.sqrt(v1 / n1 + v2 / n2)
    t = (m1 - m2) / se if se > 0 else float("nan")
    dof = (v1 / n1 + v2 / n2) ** 2 / ((v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1))
    return t, dof, p_t(t, dof)


# ---------------------------------------------------------------- 数据装载
TRUE_SET = {"1", "true", "TRUE", "True", "yes", "是"}
FALSE_SET = {"0", "false", "FALSE", "False", "no", "否"}


def parse_acc(s):
    s = (s or "").strip()
    if s in TRUE_SET:
        return 1.0
    if s in FALSE_SET:
        return 0.0
    return None


def load_runs(path, ycol="completion_tokens", drop_length=True):
    """返回有效跑次记录（与 05_code 一致：ct>0 且 finish_reason!=length；D/B>=1）。"""
    out = []
    dropped = {"length": 0, "ct": 0, "dab": 0}
    for r in rcsv(path):
        if drop_length and (r.get("finish_reason") or "") == "length":
            dropped["length"] += 1
            continue
        ct = fnum(r.get(ycol))
        if ct is None or ct <= 0:
            dropped["ct"] += 1
            continue
        D = fnum(r.get("D_depth"))
        B = fnum(r.get("B_branch"))
        if D is None or B is None or D < 1 or B < 1:
            dropped["dab"] += 1
            continue
        out.append({
            "qid": r["题号"], "D": int(round(D)), "B": int(round(B)),
            "ct": ct, "pt": fnum(r.get("prompt_tokens")),
            "rep": r.get("rep", ""), "raw": r.get("raw_output", ""),
            "acc": parse_acc(r.get("is_correct")),
            "finish": r.get("finish_reason", ""),
        })
    return out, dropped


def qlevel(recs):
    """题级聚合，按题号排序。返回 list of dict：
    tm=mean(ct) -> 主口径 y=ln(tm)；tl=mean(ln ct) -> 对照；
    pm=mean(pt) -> lnPT；acc=mean(acc)"""
    d = {}
    for r in recs:
        d.setdefault(r["qid"], []).append(r)
    out = []
    for q in sorted(d):
        v = d[q]
        out.append({
            "qid": q, "D": v[0]["D"], "B": v[0]["B"], "n": len(v),
            "tm": mean([x["ct"] for x in v]),
            "tl": mean([math.log(x["ct"]) for x in v]),
            "tm_med": median([x["ct"] for x in v]),
            "pm": mean([x["pt"] for x in v if x["pt"] is not None]),
            "pl": mean([math.log(x["pt"]) for x in v if x["pt"]]),
            "acc": mean([x["acc"] for x in v if x["acc"] is not None]) if any(
                x["acc"] is not None for x in v) else None,
        })
    return out


def qlevel_y(qs, mode="lnmean"):
    if mode == "lnmean":
        return [math.log(q["tm"]) for q in qs]
    return [q["tl"] for q in qs]


def design(qs, cols=("const", "lnD", "lnB"), dcol="D", bcol="B"):
    X = []
    for q in qs:
        row = []
        for c in cols:
            if c == "const":
                row.append(1.0)
            elif c == "lnD":
                row.append(math.log(q[dcol]))
            elif c == "lnB":
                row.append(math.log(q[bcol]))
            elif c == "lnPT":
                row.append(math.log(q["pm"]))
        X.append(row)
    return X


def fit_ols(qs, mode="lnmean", cols=("const", "lnD", "lnB"), dcol="D", bcol="B"):
    X = design(qs, cols, dcol, bcol)
    y = qlevel_y(qs, mode)
    f = ols(X, y)
    return f


def fit_row(recs, cols=("const", "lnD", "lnB")):
    X = []
    y = []
    for r in recs:
        row = []
        for c in cols:
            if c == "const":
                row.append(1.0)
            elif c == "lnD":
                row.append(math.log(r["D"]))
            elif c == "lnB":
                row.append(math.log(r["B"]))
            elif c == "lnPT":
                row.append(math.log(r["pt"]))
        X.append(row)
        y.append(math.log(r["ct"]))
    return ols(X, y), X


def coef_table(f, names, df=None, cl_vcov=None, cl_df=None):
    """整理系数表：est/se/t/p/CI + 聚类版 t/p/CI。"""
    beta = f["beta"]
    dof = f["dof"] if df is None else df
    tc = t_ppf(0.975, dof)
    out = []
    for j, nm in enumerate(names):
        b = beta[j]
        se = f["se"][j]
        t = b / se if se else float("nan")
        p = p_t(t, dof)
        rec = {"name": nm, "est": b, "se": se, "t": t, "p": p,
               "ci_lo": b - tc * se, "ci_hi": b + tc * se, "dof": dof}
        if cl_vcov is not None:
            sec = math.sqrt(max(cl_vcov[j][j], 0.0))
            tcl = b / sec if sec else float("nan")
            tc2 = t_ppf(0.975, cl_df)
            rec.update({"se_cluster": sec, "t_cluster": tcl, "p_cluster": p_t(tcl, cl_df),
                        "ci_lo_cluster": b - tc2 * sec, "ci_hi_cluster": b + tc2 * sec,
                        "dof_cluster": cl_df})
        out.append(rec)
    return out


def diff_test(f, j1, j2, df, V=None):
    b = f["beta"][j1] - f["beta"][j2]
    if V is None:
        var = f["cov"][j1][j1] + f["cov"][j2][j2] - 2 * f["cov"][j1][j2]
    else:
        var = V[j1][j1] + V[j2][j2] - 2 * V[j1][j2]
    se = math.sqrt(max(var, 0.0))
    t = b / se if se else float("nan")
    return {"diff": b, "se": se, "t": t, "p": p_t(t, df), "dof": df,
            "ci_lo": b - t_ppf(0.975, df) * se, "ci_hi": b + t_ppf(0.975, df) * se}


def effect_codes(idx, k):
    """sum-to-zero 效应编码：基类（第一类）=-1，第 j 类=1（j=1..k-1 对应列号 j-1）。"""
    row = [0.0] * (k - 1)
    if idx == 0:
        return [-1.0] * (k - 1)
    row[idx - 1] = 1.0
    return row


def anova2(cell_recs):
    """cell_recs: list of (D, B, y)。返回 type III ANOVA 表（效应编码全模型，df_err=n-15）。"""
    Ds = sorted({d for d, _, _ in cell_recs})
    Bs = sorted({b for _, b, _ in cell_recs})
    nd, nb = len(Ds), len(Bs)
    rows = []
    for d, b, y in cell_recs:
        ed = effect_codes(Ds.index(d), nd)
        eb = effect_codes(Bs.index(b), nb)
        rows.append([1.0] + ed + eb + [x * z for x in ed for z in eb])
    y = [r[2] for r in cell_recs]
    p = len(rows[0])
    f = ols(rows, y)
    s2 = f["mse"]
    n = len(y)
    d1 = nd - 1
    d2 = nb - 1
    d12 = d1 * d2

    def ssr(sub):
        # 子模型：只保留 cols 子集
        Xr = [[r[c] for c in sub] for r in rows]
        return ols(Xr, y)["sse"]

    allc = list(range(p))
    iD = list(range(1, 1 + d1))
    iB = list(range(1 + d1, 1 + d1 + d2))
    iI = list(range(1 + d1 + d2, p))
    out = {}
    for tag, cols, df1 in (("D", iD, d1), ("B", iB, d2), ("DxB", iI, d12)):
        red = [c for c in allc if c not in cols]
        ssr_red = ssr(red)
        ss = ssr_red - f["sse"]
        F = (ss / df1) / s2
        out[tag] = {"SS": ss, "df1": df1, "df2": n - p, "F": F, "p": p_f(F, df1, n - p)}
    out["_n"] = n
    out["_df2"] = n - p
    return out


# ---------------------------------------------------------------- 各节计算
def section_controlled():
    res = {}
    recs, dropped = load_runs(CTRL)
    res["meta"] = {"file": CTRL, "rows_raw": len(rcsv(CTRL)), "valid": len(recs),
                   "dropped": dropped, "qids": len({r["qid"] for r in recs}),
                   "reps_per_q": sorted({r["rep"] for r in recs})}
    # 表1
    cells = {}
    for r in recs:
        cells.setdefault((r["D"], r["B"]), []).append(r)
    t1 = []
    for key in sorted(cells):
        v = cells[key]
        tok = [x["ct"] for x in v]
        accs = [x["acc"] for x in v if x["acc"] is not None]
        nstep = key[0] * key[1] + (1 if key[1] > 1 else 0)
        t1.append({"D": key[0], "B": key[1], "n": len(v), "mean": mean(tok), "median": median(tok),
                   "sd": sd(tok), "acc": mean(accs) if accs else None,
                   "per_step": mean(tok) / nstep, "nstep": nstep})
    res["table1"] = t1
    # 表2 welch
    by_n = {}
    for c in t1:
        by_n.setdefault(c["nstep"], []).append(c)
    t2 = []
    for N in sorted(by_n):
        if len(by_n[N]) < 2:
            continue
        base = min(by_n[N], key=lambda c: c["mean"])
        btok = [x["ct"] for x in cells[(base["D"], base["B"])]]
        for c in sorted(by_n[N], key=lambda c: c["mean"]):
            if c is base:
                t2.append({"N": N, "D": c["D"], "B": c["B"], "mean": c["mean"], "per_step": c["per_step"],
                           "diffpct": None, "t": None, "p": None, "base": True})
                continue
            tok = [x["ct"] for x in cells[(c["D"], c["B"])]]
            t, dof, p = welch(btok, tok)
            t2.append({"N": N, "D": c["D"], "B": c["B"], "mean": c["mean"], "per_step": c["per_step"],
                       "diffpct": 100 * (c["mean"] / base["mean"] - 1), "t": t, "p": p, "welch_dof": dof,
                       "base": False})
    res["table2"] = t2
    # 表3
    nst = [r["D"] * r["B"] + (1 if r["B"] > 1 else 0) for r in recs]
    t3 = []
    for N in sorted(set(nst)):
        toks = [r["ct"] for r, x in zip(recs, nst) if x == N]
        t3.append({"N": N, "per_step": mean(toks) / N, "n": len(toks)})
    yps = [math.log(r["ct"] / x) for r, x in zip(recs, nst)]
    Xps = [[1.0, math.log(x)] for x in nst]
    fps = ols(Xps, yps)
    tps = fps["beta"][1] / fps["se"][1]
    res["table3"] = {"rows": t3, "slope": fps["beta"][1], "se": fps["se"][1], "t": tps,
                     "p": p_t(tps, fps["dof"]), "r2": fps["r2"], "n": fps["n"]}
    # 表4 逐调用 OLS + 聚类
    f, X = fit_row(recs)
    V = cluster_vcov(X, f["res"], f["inv"], [r["qid"] for r in recs])
    G = len({r["qid"] for r in recs})
    res["fit_row"] = {"coef": coef_table(f, ["a", "b1", "b2"], f["dof"], V, G - 1),
                      "r2": f["r2"], "resid_sd": math.sqrt(f["mse"]), "dof": f["dof"], "n": f["n"],
                      "b12": diff_test(f, 1, 2, f["dof"]),
                      "b12_cluster": diff_test(f, 1, 2, G - 1, V)}
    # 稳健性2：每题中位数
    qs = qlevel(recs)
    for q in qs:
        q["tm"] = q["tm_med"]
    fm = fit_ols(qs)
    res["fit_median_q"] = {"coef": coef_table(fm, ["a", "b1", "b2"]), "r2": fm["r2"],
                           "b12": diff_test(fm, 1, 2, fm["dof"]), "n": fm["n"]}
    # 题级（主口径）三种 y
    res["fit_q"] = {}
    for mode in ("lnmean", "meanlog"):
        qs = qlevel(recs)
        fq = fit_ols(qs, mode)
        res["fit_q"][mode] = {"coef": coef_table(fq, ["a", "b1", "b2"]), "r2": fq["r2"],
                              "resid_sd": math.sqrt(fq["mse"]), "dof": fq["dof"], "n": fq["n"],
                              "b12": diff_test(fq, 1, 2, fq["dof"])}
    # 表5 正确率
    acc = [r["acc"] for r in recs if r["acc"] is not None]
    byd = {}
    for r in recs:
        if r["acc"] is not None:
            byd.setdefault(r["D"], []).append(r["acc"])
    res["table5"] = {"byD": [{"D": d, "acc": mean(byd[d]), "judged": len(byd[d])} for d in sorted(byd)],
                     "overall": mean(acc), "judged": len(acc)}
    # ANOVA 逐调用 & 题级（y=ln 题均）
    res["anova_row"] = anova2([(r["D"], r["B"], math.log(r["ct"])) for r in recs])
    qs = qlevel(recs)
    res["anova_q_lnmean"] = anova2([(q["D"], q["B"], math.log(q["tm"])) for q in qs])
    res["anova_q_meanlog"] = anova2([(q["D"], q["B"], q["tl"]) for q in qs])
    # 预测
    a = f["beta"][0]
    pred = []
    A = math.exp(a)
    for N in [4, 6, 8, 9, 10, 12, 15, 20, 24]:
        best = None
        for d in range(1, N + 1):
            if N % d:
                continue
            bb = N // d
            T = A * d ** f["beta"][1] * bb ** f["beta"][2]
            if best is None or T < best[2]:
                best = (d, bb, T)
        pred.append({"N": N, "D": best[0], "B": best[1], "T": best[2]})
    res["prediction"] = {"A": A, "rows": pred}
    # 15 格均值（供 p04 表对照）
    res["cell_means"] = [{"D": c["D"], "B": c["B"], "mean": c["mean"], "n": c["n"]} for c in t1]
    return res


def section_padded():
    res = {}
    rows = rcsv(PAD)
    recs, dropped = load_runs(PAD)
    res["meta"] = {"file": PAD, "rows_raw": len(rows), "valid": len(recs), "dropped": dropped,
                   "qids": len({r["qid"] for r in recs}),
                   "reps": sorted({r["rep"] for r in recs}),
                   "reps_count": {q: len([r for r in recs if r["qid"] == q]) for q in
                                  sorted({r["qid"] for r in recs})}}
    # 题级
    qs = qlevel(recs)
    res["fit_q"] = {}
    for mode in ("lnmean", "meanlog"):
        fq = fit_ols(qs, mode)
        res["fit_q"][mode] = {"coef": coef_table(fq, ["a", "b1", "b2"]), "r2": fq["r2"],
                              "resid_sd": math.sqrt(fq["mse"]), "dof": fq["dof"], "n": fq["n"],
                              "b12": diff_test(fq, 1, 2, fq["dof"])}
    # 逐调用
    f, X = fit_row(recs)
    V = cluster_vcov(X, f["res"], f["inv"], [r["qid"] for r in recs])
    G = len({r["qid"] for r in recs})
    res["fit_row"] = {"coef": coef_table(f, ["a", "b1", "b2"], f["dof"], V, G - 1),
                      "r2": f["r2"], "resid_sd": math.sqrt(f["mse"]), "dof": f["dof"], "n": f["n"],
                      "b12": diff_test(f, 1, 2, f["dof"]),
                      "b12_cluster": diff_test(f, 1, 2, G - 1, V)}
    # rep<=3 子集（用户口径的“225 行”）
    recs3 = [r for r in recs if fnum(r["rep"]) is not None and fnum(r["rep"]) <= 3]
    qs3 = qlevel(recs3)
    fq3 = fit_ols(qs3)
    res["fit_q_reps3"] = {"coef": coef_table(fq3, ["a", "b1", "b2"]), "r2": fq3["r2"], "n": fq3["n"],
                          "b12": diff_test(fq3, 1, 2, fq3["dof"]), "rows": len(recs3)}
    # ANOVA（题级 + 逐调用）
    res["anova_q"] = anova2([(q["D"], q["B"], math.log(q["tm"])) for q in qs])
    res["anova_row"] = anova2([(r["D"], r["B"], math.log(r["ct"])) for r in recs])
    # 15 格均值
    cells = {}
    for r in recs:
        cells.setdefault((r["D"], r["B"]), []).append(r["ct"])
    res["cell_means"] = [{"D": k[0], "B": k[1], "mean": mean(v), "n": len(v)}
                         for k, v in sorted(cells.items())]
    # ---------- 操作检查：长度 CV ----------
    ctrl_rows = rcsv(CTRL)
    ctrl_recs, _ = load_runs(CTRL)
    cq = qlevel(ctrl_recs)
    pq = qs
    def cv(vals):
        return 100.0 * sd(vals) / mean(vals)
    res["cv"] = {
        "ctrl_q_prompt_mean": [q["pm"] for q in cq],
        "pad_q_prompt_mean": [q["pm"] for q in pq],
        "ctrl_cv": cv([q["pm"] for q in cq]),
        "pad_cv": cv([q["pm"] for q in pq]),
        "ctrl_pt_mean": mean([q["pm"] for q in cq]),
        "pad_pt_mean": mean([q["pm"] for q in pq]),
        "ctrl_cv_rows": cv([r["pt"] for r in ctrl_recs]),
        "pad_cv_rows": cv([r["pt"] for r in recs]),
        "pad_q_prompt_sd": sd([q["pm"] for q in pq]),
        "ctrl_q_prompt_sd": sd([q["pm"] for q in cq]),
    }
    # ---------- 回声检查（byte/字符长度 + 正则） ----------
    sys.path.insert(0, os.path.join(ROOT, "05_code"))
    try:
        import gen_problems as GP
        pool = [s for s in GP.PAD_POOL if len(s) >= 8]
        banner = GP.PAD_BANNER
    except Exception as e:  # 只读导入失败则手工列表兜底
        pool = ["某车间负责组装一批玩具零件，工序沿流水线依次进行。",
                "所有数量均按整数处理，不考虑损耗与返工。",
                "运输由厂内叉车完成，路线固定，不经过外部道路。"]
        banner = "【背景资料，仅供参考】"
        res["echo_import_error"] = repr(e)
    pat = re.compile("|".join(re.escape(s) for s in pool))
    def echo_count(rs):
        hit_runs = 0
        hit_qs = set()
        for r in rs:
            raw = r["raw"] or ""
            if pat.search(raw):
                hit_runs += 1
                hit_qs.add(r["qid"])
        return hit_runs, len(hit_qs)
    hr, hq = echo_count(recs)
    res["echo"] = {"n_runs": len(recs), "hit_runs": hr, "hit_qs": hq, "n_qs": len(qs),
                   "pool_sentences": len(pool), "banner_hit_runs":
                   sum(1 for r in recs if banner in (r["raw"] or "")),
                   "n_runs_reps3": len(recs3),
                   **dict(zip(("hit_runs_reps3", "hit_qs_reps3"), echo_count(recs3)))}
    # 输出长度（字符 / token）
    res["outlen"] = {"ctrl_tok": mean([r["ct"] for r in ctrl_recs]),
                     "pad_tok": mean([r["ct"] for r in recs]),
                     "ctrl_chars": mean([len(r["raw"] or "") for r in ctrl_recs]),
                     "pad_chars": mean([len(r["raw"] or "") for r in recs]),
                     "ctrl_bytes": mean([len((r["raw"] or "").encode("utf-8")) for r in ctrl_recs]),
                     "pad_bytes": mean([len((r["raw"] or "").encode("utf-8")) for r in recs])}
    # ---------- 配对差分（题级） ----------
    ctrl_recs, _ = load_runs(CTRL)
    cq = qlevel(ctrl_recs)
    dmap = {q["qid"]: q for q in cq}
    paired = []
    for q in qs:
        c = dmap[q["qid"]]
        paired.append({"qid": q["qid"], "D": q["D"], "B": q["B"],
                       "dlnT": math.log(q["tm"]) - math.log(c["tm"]),
                       "dlnT_meanlog": q["tl"] - c["tl"],
                       "dlnPT": math.log(q["pm"]) - math.log(c["pm"]),
                       "dlnPT_meanlog": q["pl"] - c["pl"]})
    res["paired_n"] = len(paired)
    res["dlnPT"] = {"mean": mean([p["dlnPT"] for p in paired]),
                    "sd": sd([p["dlnPT"] for p in paired]),
                    "q05": quantile([p["dlnPT"] for p in paired], 0.05),
                    "q95": quantile([p["dlnPT"] for p in paired], 0.95),
                    "mean_dlnT": mean([p["dlnT"] for p in paired])}
    Xc = [[1.0, p["dlnPT"]] for p in paired]
    yc = [p["dlnT"] for p in paired]
    fc = ols(Xc, yc)
    tc = fc["beta"][1] / fc["se"][1]
    tc1 = (fc["beta"][1] - 1.0) / fc["se"][1]
    res["c_test"] = {"c": fc["beta"][1], "se": fc["se"][1], "t": tc, "p": p_t(tc, fc["dof"]),
                     "t_vs1": tc1, "p_vs1": p_t(tc1, fc["dof"]),
                     "intercept": fc["beta"][0], "int_se": fc["se"][0],
                     "int_t": fc["beta"][0] / fc["se"][0],
                     "int_p": p_t(fc["beta"][0] / fc["se"][0], fc["dof"]),
                     "r2": fc["r2"], "dof": fc["dof"], "n": fc["n"],
                     "ci_lo": fc["beta"][1] - t_ppf(0.975, fc["dof"]) * fc["se"][1],
                     "ci_hi": fc["beta"][1] + t_ppf(0.975, fc["dof"]) * fc["se"][1]}
    # 检验2：ΔlnT ~ lnD + lnB（题级）
    X2 = [[1.0, math.log(p["D"]), math.log(p["B"])] for p in paired]
    f2 = ols(X2, yc)
    res["delta_structure"] = {"coef": coef_table(f2, ["const", "lnD", "lnB"]), "r2": f2["r2"], "n": f2["n"]}
    # 联合检验 F(2, n-3)：lnD=lnB=0
    Xr = [[1.0] for p in paired]
    fr = ols(Xr, yc)
    ss = fr["sse"] - f2["sse"]
    F = (ss / 2) / f2["mse"]
    res["delta_structure"]["F_joint"] = F
    res["delta_structure"]["p_joint"] = p_f(F, 2, f2["dof"])
    # 检验0b：合并样本 150 个题点，γ/δ1/δ2
    pooled = []
    for q in cq:
        pooled.append([1.0, math.log(q["D"]), math.log(q["B"]), 0.0,
                       math.log(q["tm"])])
    for q in qs:
        pooled.append([1.0, math.log(q["D"]), math.log(q["B"]), 1.0,
                       math.log(q["tm"])])
    # 列: const, lnD, lnB, pad, pad*lnD, pad*lnB, y -> 重排
    Xp, yp = [], []
    for const, ld, lb, pad, yy in pooled:
        Xp.append([const, ld, lb, pad, pad * ld, pad * lb])
        yp.append(yy)
    fp = ols(Xp, yp)
    names = ["gamma", "delta1", "delta2"]
    ct = coef_table(fp, ["const", "lnD", "lnB", "pad", "pad_lnD", "pad_lnB"])
    res["pooled0b"] = {"coef": ct[3:], "r2": fp["r2"], "n": fp["n"], "dof": fp["dof"]}
    # 联合检验 δ1=δ2=0
    Xr2 = [[1.0, ld, lb, pad] for const, ld, lb, pad, yy in pooled]
    fr2 = ols(Xr2, yp)
    F2 = ((fr2["sse"] - fp["sse"]) / 2) / fp["mse"]
    res["pooled0b"]["F_joint"] = F2
    res["pooled0b"]["p_joint"] = p_f(F2, 2, fp["dof"])
    # 检验3：∂lnPT/∂lnB（题级）
    Xpt = [[1.0, math.log(q["D"]), math.log(q["B"])] for q in cq]
    ypt = [math.log(q["pm"]) for q in cq]
    fpt = ols(Xpt, ypt)
    dlnB = fpt["beta"][2]
    res["mediation"] = {"dlnPT_dlnB": dlnB, "dlnPT_dlnB_se": fpt["se"][2], "r2": fpt["r2"],
                        "c_x": res["c_test"]["c"] * dlnB,
                        "b2_ctrl": None, "residual": None}
    # 检验5：同 N 保留率
    cellmap_c = {}
    for r in ctrl_recs:
        cellmap_c.setdefault((r["D"], r["B"]), []).append(r["ct"])
    cellmap_p = {}
    for r in recs:
        cellmap_p.setdefault((r["D"], r["B"]), []).append(r["ct"])
    pairs = [((3, 1), (1, 2)), ((4, 1), (1, 3)), ((5, 1), (2, 2)), ((3, 2), (2, 3))]
    t5 = []
    for a_, b_ in pairs:
        mc1, mc2 = mean(cellmap_c[a_]), mean(cellmap_c[b_])
        mp1, mp2 = mean(cellmap_p[a_]), mean(cellmap_p[b_])
        dlogc = math.log(mc2 / mc1)
        dlogp = math.log(mp2 / mp1)
        t5.append({"pair": "%d,%d vs %d,%d" % (a_ + b_), "orig_pct": 100 * (mc2 / mc1 - 1),
                   "pad_pct": 100 * (mp2 / mp1 - 1), "dlog": dlogp, "retention": dlogp / dlogc})
    res["sameN"] = t5
    # 检验6：剂量（题级，pad_chars 来自等长题库设计文件）
    padchars = {}
    for r in rcsv(os.path.join(ROOT, "04_templates", "受控实验题库_等长L400.csv")):
        padchars[r["题号"]] = fnum(r.get("pad_chars"))
    dq = []
    for p in paired:
        if padchars.get(p["qid"]) is not None:
            dq.append((padchars[p["qid"]], p["dlnT"]))
    Xd = [[1.0, x] for x, _ in dq]
    yd = [y_ for _, y_ in dq]
    fd = ols(Xd, yd)
    td = fd["beta"][1] / fd["se"][1]
    # pearson r
    xs = [x for x, _ in dq]
    r = sum((x - mean(xs)) * (y_ - mean(yd)) for x, y_ in dq) / math.sqrt(
        sum((x - mean(xs)) ** 2 for x in xs) * sum((y_ - mean(yd)) ** 2 for y_ in yd))
    res["dose"] = {"slope": fd["beta"][1], "se": fd["se"][1], "t": td, "p": p_t(td, fd["dof"]),
                   "intercept": fd["beta"][0], "r": r, "r2": fd["r2"], "n": fd["n"]}
    # Δb2 检验（两独立题级回归）
    cq_fit = fit_ols(cq)
    pq_fit = fit_ols(qs)
    dlt = pq_fit["beta"][2] - cq_fit["beta"][2]
    se_d = math.sqrt(pq_fit["se"][2] ** 2 + cq_fit["se"][2] ** 2)
    df_d = cq_fit["dof"] + pq_fit["dof"]
    tt = dlt / se_d
    tc_ = t_ppf(0.975, df_d)
    res["delta_b2"] = {"d": dlt, "se": se_d, "t": tt, "p": p_t(tt, df_d), "dof": df_d,
                       "ci_lo": dlt - tc_ * se_d, "ci_hi": dlt + tc_ * se_d,
                       "b2_ctrl": cq_fit["beta"][2], "b2_pad": pq_fit["beta"][2]}
    # 供 mediation 的 b2
    res["mediation"]["b2_ctrl"] = cq_fit["beta"][2]
    res["c_test"]["b2_ctrl"] = cq_fit["beta"][2]
    # 题均 prompt token 均值差
    res["pt_gap"] = {"ctrl": mean([q["pm"] for q in cq]), "pad": mean([q["pm"] for q in pq]),
                     "delta": mean([q["pm"] for q in pq]) - mean([q["pm"] for q in cq])}
    return res


def human_map():
    rows = rcsv(HUMAN)
    d = {}
    for r in rows:
        d[r["题号"]] = {"D": fnum(r.get("人工深度D")), "B": fnum(r.get("人工宽度B")),
                        "N": fnum(r.get("人工步数N"))}
    return d


def section_real():
    res = {}
    hmap = human_map()
    # 三套 D/B 来源
    sources = {}
    for tag, path, human in (("human", REAL, True), ("rdag", REALR, False), ("old", REAL, False)):
        recs, dropped = load_runs(path)
        for r in recs:
            if human:
                r["Dh"] = hmap[r["qid"]]["D"]
                r["Bh"] = hmap[r["qid"]]["B"]
            else:
                r["Dh"] = r["D"]
                r["Bh"] = r["B"]
        sources[tag] = {"recs": recs, "dropped": dropped, "n": len(recs)}
    # human 分布 / 格子占用
    hs = {}
    for r in sources["human"]["recs"]:
        hs.setdefault((r["Dh"], r["Bh"]), 0)
        hs[(r["Dh"], r["Bh"])] += 1
    res["human_dist"] = {
        "D": {d: sum(1 for r in hmap.values() if r["D"] == d) for d in sorted({v["D"] for v in hmap.values()})},
        "B": {b: sum(1 for r in hmap.values() if r["B"] == b) for b in sorted({v["B"] for v in hmap.values()})},
        "N": {n: sum(1 for r in hmap.values() if r["N"] == n) for n in sorted({v["N"] for v in hmap.values()})},
        "cells": {"%d,%d" % k: v for k, v in sorted(hs.items())},
        "n_cells": len(hs),
    }
    res["sources"] = {}
    for tag in ("human", "rdag", "old"):
        recs = sources[tag]["recs"]
        item = {"n_rows": len(recs), "n_q": len({r["qid"] for r in recs})}
        # 聚类 SE 逐调用（y=ln ct）
        X = [[1.0, math.log(r["Dh"]), math.log(r["Bh"])] for r in recs]
        y = [math.log(r["ct"]) for r in recs]
        f = ols(X, y)
        groups = [r["qid"] for r in recs]
        V = cluster_vcov(X, f["res"], f["inv"], groups)
        G = len(set(groups))
        item["row"] = {"coef": coef_table(f, ["a", "b1", "b2"], f["dof"], V, G - 1),
                       "r2": f["r2"], "dof": f["dof"], "n": f["n"],
                       "b12": diff_test(f, 1, 2, f["dof"]),
                       "b12_cluster": diff_test(f, 1, 2, G - 1, V)}
        # 题级：两种 y
        qs = []
        dd = {}
        for r in recs:
            dd.setdefault(r["qid"], []).append(r)
        for q in sorted(dd):
            v = dd[q]
            qs.append({"qid": q, "D": v[0]["Dh"], "B": v[0]["Bh"],
                       "tm": mean([x["ct"] for x in v]), "tl": mean([math.log(x["ct"]) for x in v]),
                       "pm": mean([x["pt"] for x in v if x["pt"]])})
        item["q"] = {}
        for mode in ("lnmean", "meanlog"):
            fq = fit_ols(qs, mode)
            item["q"][mode] = {"coef": coef_table(fq, ["a", "b1", "b2"], fq["dof"]),
                               "r2": fq["r2"], "dof": fq["dof"], "n": fq["n"],
                               "b12": diff_test(fq, 1, 2, fq["dof"])}
        item["_qs"] = qs
        # 加 lnPT：逐调用（聚类）+ 题级
        X2 = [[1.0, math.log(r["Dh"]), math.log(r["Bh"]), math.log(r["pt"])] for r in recs]
        f2 = ols(X2, y)
        V2 = cluster_vcov(X2, f2["res"], f2["inv"], groups)
        item["row_lnPT"] = {"coef": coef_table(f2, ["a", "b1", "b2", "lnPT"], f2["dof"], V2, G - 1),
                            "r2": f2["r2"], "dof": f2["dof"], "n": f2["n"]}
        fq2 = fit_ols(qs, "lnmean", cols=("const", "lnD", "lnB", "lnPT"))
        item["q_lnPT"] = {"coef": coef_table(fq2, ["a", "b1", "b2", "lnPT"], fq2["dof"]),
                          "r2": fq2["r2"], "dof": fq2["dof"], "n": fq2["n"]}
        # lnN 单变量（复核报告）
        XN = [[1.0, math.log(r["Dh"] * r["Bh"] + (1 if r["Bh"] > 1 else 0))] for r in recs]
        fN = ols(XN, y)
        item["lnN_row"] = {"b": fN["beta"][1], "se": fN["se"][1], "r2": fN["r2"]}
        res["sources"][tag] = item
    # 供外部使用：human 的 60 题表
    res["human_q"] = res["sources"]["human"]["_qs"]
    for tag in ("human", "rdag", "old"):
        res["sources"][tag].pop("_qs", None)
    # 去 P056
    recs = [r for r in sources["human"]["recs"] if r["qid"] != "P056"]
    X = [[1.0, math.log(r["Dh"]), math.log(r["Bh"])] for r in recs]
    y = [math.log(r["ct"]) for r in recs]
    f = ols(X, y)
    V = cluster_vcov(X, f["res"], f["inv"], [r["qid"] for r in recs])
    res["human_noP056"] = {"coef": coef_table(f, ["a", "b1", "b2"], f["dof"], V, 59),
                           "r2": f["r2"], "n": f["n"]}
    # 改进版（剔 6 行退化：改进版D/B 与人工不同且标记退化？按报告"改进版（剔6行退化）"用 D_B_改进版 列）
    return res


def section_real_inflation():
    """复现 real_baseline_report §2/§3。"""
    res = {}
    ctrl_recs, _ = load_runs(CTRL)
    Xc = [[1.0, math.log(r["D"]), math.log(r["B"])] for r in ctrl_recs]
    yc = [math.log(r["ct"]) for r in ctrl_recs]
    bc = ols(Xc, yc)["beta"]
    recs, _ = load_runs(REALR)
    # 题文本
    txt = {}
    for r in rcsv(BANK):
        txt[r["题号"]] = r["题目文本"]
    per = {}
    for r in recs:
        per.setdefault(r["qid"], []).append(r)
    rows = []
    for q in sorted(per):
        v = per[q]
        lnT = mean([math.log(x["ct"]) for x in v])
        lnPT = mean([math.log(x["pt"]) for x in v])
        mu = bc[0] + bc[1] * math.log(v[0]["D"]) + bc[2] * math.log(v[0]["B"])
        rows.append({"qid": q, "D": v[0]["D"], "B": v[0]["B"], "lnT": lnT, "lnPT": lnPT,
                     "delta": lnT - mu, "ct": math.exp(lnT), "pred": math.exp(mu)})
    ds = [r["delta"] for r in rows]
    res["delta_mean"] = mean(ds)
    res["delta_exp"] = math.exp(mean(ds))
    res["delta_pct"] = 100 * (math.exp(mean(ds)) - 1)
    res["delta_median"] = median(ds)
    res["delta_sd"] = sd(ds)
    res["delta_pos"] = sum(1 for d in ds if d > 0)
    res["pred_mean"] = mean([r["pred"] for r in rows])
    res["ct_mean"] = mean([r["ct"] for r in rows])
    Xd = [[1.0, r["lnPT"]] for r in rows]
    fd = ols(Xd, ds)
    res["reg"] = {"intercept": fd["beta"][0], "slope": fd["beta"][1], "se": fd["se"][1],
                  "t": fd["beta"][1] / fd["se"][1], "p": p_t(fd["beta"][1] / fd["se"][1], fd["dof"]),
                  "r2": fd["r2"], "n": fd["n"]}
    # text feats + spearman（照 fit_real_baseline.py 原样）
    def text_feats(t):
        return {"chars": len(t), "ndigits": len(re.findall(r"\d+(?:\.\d+)?", t)),
                "pct": t.count("%"), "per": t.count("每") + t.count("平均"),
                "cmp": t.count("比") + t.count("多") + t.count("少"),
                "cond": t.count("如果") + t.count("若") + t.count("折"),
                "frac": t.count("分之") + t.count("一半")}

    def rank(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        rk = [0.0] * len(v)
        for pos, i in enumerate(order):
            rk[i] = pos
        return rk

    def spearman(x, y):
        rx, ry = rank(x), rank(y)
        mx, my = mean(rx), mean(ry)
        num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
        den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
        return num / den if den else float("nan")
    vals = {}
    for k in ("chars", "ndigits", "pct", "per", "cmp", "cond", "frac"):
        vals[k] = [text_feats(txt.get(r["qid"], ""))[k] for r in rows]
    res["spearman"] = {k: spearman(vals[k], ds) for k in vals}
    res["cells"] = {}
    for d, b in [(1, 1), (1, 2), (2, 1), (3, 3), (4, 3)]:
        sub = [r["delta"] for r in rows if r["D"] == d and r["B"] == b]
        res["cells"]["%d,%d" % (d, b)] = {"n": len(sub), "mean": mean(sub) if sub else None}
    # 探针
    NUM = re.compile(r"[-+]?\d+(?:\.\d+)?")

    def probe(raw):
        if not raw:
            return 0, 0, 0.0
        t = raw.replace("\\n", "\n")
        lines = [ln.strip() for ln in t.split("\n") if ln.strip()]
        eq = 0
        for ln in lines:
            if "=" not in ln:
                continue
            left = ln.rsplit("=", 1)[0]
            if len(NUM.findall(left)) >= 2:
                eq += 1
        return eq, len(lines), (eq / len(lines) if lines else 0.0)
    res["probe"] = {}
    for tag, path in (("ctrl", CTRL), ("pad", PAD), ("real", REAL)):
        rr = rcsv(path)
        rates, eqs = [], []
        for r in rr:
            e, nl, rt = probe(r.get("raw_output", ""))
            rates.append(rt)
            eqs.append(e)
        sr = sorted(rates)
        res["probe"][tag] = {"n": len(rr), "med_rate": sr[len(sr) // 2], "min": sr[0], "max": sr[-1],
                             "med_eq": sorted(eqs)[len(eqs) // 2]}
    res["_rows"] = len(rows)
    return res


def section_c():
    res = {}
    orig, _ = load_runs(REAL)
    c0, d0 = load_runs(C0F)
    c1, d1 = load_runs(C1F)
    res["meta"] = {"orig_rows": len(orig), "c0_rows": len(c0), "c1_rows": len(c1),
                   "c0_dropped": d0, "c1_dropped": d1,
                   "c0_q": len({r["qid"] for r in c0}), "c1_q": len({r["qid"] for r in c1})}
    oq = {q["qid"]: q for q in qlevel(orig)}
    q0 = {q["qid"]: q for q in qlevel(c0)}
    q1 = {q["qid"]: q for q in qlevel(c1)}
    ids = sorted(set(oq) & set(q0) & set(q1))
    rows = []
    for k in ids:
        a, b, c = oq[k], q0[k], q1[k]
        rows.append({"qid": k, "D": b["D"], "B": b["B"],
                     "orig": a["tm"], "c0": b["tm"], "c1": c["tm"],
                     "d1": math.log(c["tm"] / b["tm"]),
                     "d0": math.log(b["tm"] / a["tm"]),
                     "dlnPT": math.log(b["pm"] / a["pm"]),
                     "acc_orig": a["acc"], "acc_c0": b["acc"], "acc_c1": c["acc"]})
    res["rows"] = rows
    res["n"] = len(rows)
    for tag, key in (("d1", "d1"), ("d0", "d0"), ("dlnPT", "dlnPT")):
        v = [r[key] for r in rows]
        m = mean(v)
        se = sd(v) / math.sqrt(len(v))
        t = m / se
        res[tag] = {"mean": m, "se": se, "t": t, "p": p_t(t, len(v) - 1), "median": median(v),
                    "sd": sd(v), "n": len(v),
                    "ci_lo": m - t_ppf(0.975, len(v) - 1) * se,
                    "ci_hi": m + t_ppf(0.975, len(v) - 1) * se}
    res["c_implied"] = res["d0"]["mean"] / res["dlnPT"]["mean"] if res["dlnPT"]["mean"] else None
    # c 的回归（题级）
    Xc = [[1.0, r["dlnPT"]] for r in rows]
    fc = ols(Xc, [r["d0"] for r in rows])
    res["c_reg"] = {"c": fc["beta"][1], "se": fc["se"][1], "t": fc["beta"][1] / fc["se"][1],
                    "p": p_t(fc["beta"][1] / fc["se"][1], fc["dof"]), "r2": fc["r2"], "n": fc["n"]}
    # 类型
    NUM_TYPES = {"P001", "P003", "P007", "P011", "P015", "P019", "P025", "P029",
                 "P033", "P037", "P041", "P045", "P049", "P053", "P057"}
    res["by_type"] = {}
    for tname, sel in (("C-num", lambda k: k in NUM_TYPES), ("C-ask", lambda k: k not in NUM_TYPES)):
        sub = [r for r in rows if sel(r["qid"])]
        v1 = [r["d1"] for r in sub]
        v0 = [r["d0"] for r in sub]
        if not sub:
            res["by_type"][tname] = {"n": 0}
            continue
        res["by_type"][tname] = {"n": len(sub), "d1_mean": mean(v1),
                                 "d1_se": (sd(v1) / math.sqrt(len(v1))) if len(v1) > 1 else None,
                                 "d1_median": median(v1),
                                 "d0_mean": mean(v0),
                                 "d0_se": (sd(v0) / math.sqrt(len(v0))) if len(v0) > 1 else None,
                                 "d0_median": median(v0)}
    # 正确率
    def accs(rs):
        v = [r["acc"] for r in rs if r["acc"] is not None]
        return (mean(v), len(v)) if v else (None, 0)
    res["acc"] = {"orig": accs(orig), "c0": accs(c0), "c1": accs(c1)}
    res["acc_by_type"] = {}
    for tname, sel in (("C-num", lambda k: k in NUM_TYPES), ("C-ask", lambda k: k not in NUM_TYPES)):
        res["acc_by_type"][tname] = {
            "orig": accs([r for r in orig if sel(r["qid"])]),
            "c0": accs([r for r in c0 if sel(r["qid"])]),
            "c1": accs([r for r in c1 if sel(r["qid"])])}
    # finish_reason 分布
    def frs(path):
        c = {}
        for r in rcsv(path):
            c[r.get("finish_reason", "")] = c.get(r.get("finish_reason", ""), 0) + 1
        return c
    res["finish"] = {"orig": frs(REAL), "c0": frs(C0F), "c1": frs(C1F)}
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=os.path.join(ROOT, "08_审计", "_证据", "_tmp", "w2_numbers.json"))
    a = ap.parse_args()
    out = {}
    out["controlled"] = section_controlled()
    out["padded"] = section_padded()
    out["real"] = section_real()
    out["real_inflation"] = section_real_inflation()
    out["c_arm"] = section_c()
    os.makedirs(os.path.dirname(a.json), exist_ok=True)
    with io.open(a.json, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1, default=float)
    print("JSON ->", a.json)

    # ---------------- 人读摘要 ----------------
    def P(s=""):
        print(s)

    c = out["controlled"]
    P("=" * 90)
    P("受控库 (raw_controlled.csv)  有效行=%d 题=%d" % (c["meta"]["valid"], c["meta"]["qids"]))
    for mode, tag in (("lnmean", "题级 ln(题均) 主口径"), ("meanlog", "题级 mean(ln) 对照")):
        fq = c["fit_q"][mode]
        P("  [%s] n=%d a=%.3f b1=%.3f(se %.3f, t %.2f, CI %.3f~%.3f) b2=%.3f(se %.3f, t %.2f, CI %.3f~%.3f) R2=%.3f" % (
            tag, fq["n"], fq["coef"][0]["est"], fq["coef"][1]["est"], fq["coef"][1]["se"], fq["coef"][1]["t"],
            fq["coef"][1]["ci_lo"], fq["coef"][1]["ci_hi"], fq["coef"][2]["est"], fq["coef"][2]["se"],
            fq["coef"][2]["t"], fq["coef"][2]["ci_lo"], fq["coef"][2]["ci_hi"], fq["r2"]))
        P("       b1=b2: diff=%+.3f se=%.3f t=%.2f p=%.4f" % (
            fq["b12"]["diff"], fq["b12"]["se"], fq["b12"]["t"], fq["b12"]["p"]))
    fr = c["fit_row"]
    P("  [逐调用] n=%d R2=%.3f" % (fr["n"], fr["r2"]))
    for co in fr["coef"]:
        P("      %-3s est=%8.3f se=%7.3f t=%7.2f  | cluster se=%7.3f t=%7.2f" % (
            co["name"], co["est"], co["se"], co["t"], co.get("se_cluster", float("nan")),
            co.get("t_cluster", float("nan"))))
    P("      b1=b2 plain t=%.2f p=%.4f ; cluster t=%.2f p=%.4f" % (
        fr["b12"]["t"], fr["b12"]["p"], fr["b12_cluster"]["t"], fr["b12_cluster"]["p"]))
    P("  ANOVA 逐调用(df2=%d): D F=%.2f p=%.3g | B F=%.2f p=%.3g | DxB F=%.2f p=%.3g" % (
        c["anova_row"]["_df2"], c["anova_row"]["D"]["F"], c["anova_row"]["D"]["p"],
        c["anova_row"]["B"]["F"], c["anova_row"]["B"]["p"],
        c["anova_row"]["DxB"]["F"], c["anova_row"]["DxB"]["p"]))
    P("  ANOVA 题级 ln(题均)(df2=%d): D F=%.2f p=%.3g | B F=%.2f p=%.3g | DxB F=%.2f p=%.3g" % (
        c["anova_q_lnmean"]["_df2"], c["anova_q_lnmean"]["D"]["F"], c["anova_q_lnmean"]["D"]["p"],
        c["anova_q_lnmean"]["B"]["F"], c["anova_q_lnmean"]["B"]["p"],
        c["anova_q_lnmean"]["DxB"]["F"], c["anova_q_lnmean"]["DxB"]["p"]))
    P("  ANOVA 题级 mean(ln)(df2=%d): D F=%.2f | B F=%.2f | DxB F=%.2f p=%.3f" % (
        c["anova_q_meanlog"]["_df2"], c["anova_q_meanlog"]["D"]["F"],
        c["anova_q_meanlog"]["B"]["F"], c["anova_q_meanlog"]["DxB"]["F"],
        c["anova_q_meanlog"]["DxB"]["p"]))
    P("  稳健性2 题级中位数: b1=%.3f b2=%.3f diff=%.3f t=%.2f R2=%.3f" % (
        c["fit_median_q"]["coef"][1]["est"], c["fit_median_q"]["coef"][2]["est"],
        c["fit_median_q"]["b12"]["diff"], c["fit_median_q"]["b12"]["t"], c["fit_median_q"]["r2"]))

    p = out["padded"]
    P("=" * 90)
    P("等长库 (raw_padded.csv) 原始行=%d 有效=%d 题=%d 每题次数=%s" % (
        p["meta"]["rows_raw"], p["meta"]["valid"], p["meta"]["qids"],
        sorted(set(p["meta"]["reps_count"].values()))))
    P("  CV: 原始 %.2f%% -> 等长 %.2f%% (题均 prompt token; 原始均值 %.1f 等长 %.1f)" % (
        p["cv"]["ctrl_cv"], p["cv"]["pad_cv"], p["cv"]["ctrl_pt_mean"], p["cv"]["pad_pt_mean"]))
    P("  回声: %d/%d 跑次 (%.2f%%), 涉及 %d/%d 题; reps<=3 子集 %d/%d" % (
        p["echo"]["hit_runs"], p["echo"]["n_runs"], 100.0 * p["echo"]["hit_runs"] / p["echo"]["n_runs"],
        p["echo"]["hit_qs"], p["echo"]["n_qs"], p["echo"]["hit_runs_reps3"], p["echo"]["n_runs_reps3"]))
    for mode in ("lnmean", "meanlog"):
        fq = p["fit_q"][mode]
        P("  [题级 %s] n=%d a=%.3f b1=%.3f(se %.3f t %.2f) b2=%.3f(se %.3f t %.2f) R2=%.3f" % (
            mode, fq["n"], fq["coef"][0]["est"], fq["coef"][1]["est"], fq["coef"][1]["se"],
            fq["coef"][1]["t"], fq["coef"][2]["est"], fq["coef"][2]["se"], fq["coef"][2]["t"], fq["r2"]))
    fr = p["fit_row"]
    P("  [逐调用] n=%d b1=%.3f(se %.3f, cl %.3f) b2=%.3f(se %.3f, cl %.3f) R2=%.3f" % (
        fr["n"], fr["coef"][1]["est"], fr["coef"][1]["se"], fr["coef"][1]["se_cluster"],
        fr["coef"][2]["est"], fr["coef"][2]["se"], fr["coef"][2]["se_cluster"], fr["r2"]))
    P("  [rep<=3 题级] n=%d b1=%.3f b2=%.3f R2=%.3f" % (
        p["fit_q_reps3"]["n"], p["fit_q_reps3"]["coef"][1]["est"],
        p["fit_q_reps3"]["coef"][2]["est"], p["fit_q_reps3"]["r2"]))
    P("  Δb2 = %+.4f (se %.4f, t %.3f, p %.4f, 95%%CI %.4f~%.4f, df=%d)" % (
        p["delta_b2"]["d"], p["delta_b2"]["se"], p["delta_b2"]["t"], p["delta_b2"]["p"],
        p["delta_b2"]["ci_lo"], p["delta_b2"]["ci_hi"], p["delta_b2"]["dof"]))
    P("  c = %+.4f (se %.4f, t %.2f, p %.4f) ; 截距 %+.4f (se %.4f, t %.2f, p %.4f)" % (
        p["c_test"]["c"], p["c_test"]["se"], p["c_test"]["t"], p["c_test"]["p"],
        p["c_test"]["intercept"], p["c_test"]["int_se"], p["c_test"]["int_t"], p["c_test"]["int_p"]))
    P("  ΔlnPT 均值 %.3f ± %.3f (5%%~95%%: %.3f~%.3f); ΔlnT 均值 %+.3f" % (
        p["dlnPT"]["mean"], p["dlnPT"]["sd"], p["dlnPT"]["q05"], p["dlnPT"]["q95"], p["dlnPT"]["mean_dlnT"]))
    P("  检验0b γ=%+.4f(se %.4f) δ1=%+.4f(se %.4f) δ2=%+.4f(se %.4f) 联合F(2,%d)=%.2f p=%.3f" % (
        p["pooled0b"]["coef"][0]["est"], p["pooled0b"]["coef"][0]["se"],
        p["pooled0b"]["coef"][1]["est"], p["pooled0b"]["coef"][1]["se"],
        p["pooled0b"]["coef"][2]["est"], p["pooled0b"]["coef"][2]["se"],
        p["pooled0b"]["dof"], p["pooled0b"]["F_joint"], p["pooled0b"]["p_joint"]))
    P("  检验2 ΔlnT~lnD+lnB: lnD %+.4f(se %.4f t %.2f p %.3f) lnB %+.4f(se %.4f t %.2f p %.3f) F(2,%d)=%.2f p=%.3f" % (
        p["delta_structure"]["coef"][1]["est"], p["delta_structure"]["coef"][1]["se"],
        p["delta_structure"]["coef"][1]["t"], p["delta_structure"]["coef"][1]["p"],
        p["delta_structure"]["coef"][2]["est"], p["delta_structure"]["coef"][2]["se"],
        p["delta_structure"]["coef"][2]["t"], p["delta_structure"]["coef"][2]["p"],
        p["delta_structure"]["coef"][0]["dof"], p["delta_structure"]["F_joint"],
        p["delta_structure"]["p_joint"]))
    P("  检验6 ΔlnT=%+.4f%+.6f*pad_chars r=%.3f t=%.2f p=%.3f" % (
        p["dose"]["intercept"], p["dose"]["slope"], p["dose"]["r"], p["dose"]["t"], p["dose"]["p"]))
    for s in p["sameN"]:
        # 报告口径 Δlog = ln(等长比值) - ln(原始比值)；保留率 = ln(等长比值)/ln(原始比值)
        delta_log = s["dlog"] - s["dlog"] / s["retention"]
        P("  同N %s: 原始 %+.1f%% 等长 %+.1f%% Δlog %+.3f 保留率 %.2f" % (
            s["pair"], s["orig_pct"], s["pad_pct"], delta_log, s["retention"]))
    P("  输出长度 token: %.1f -> %.1f ; 字符: %.1f -> %.1f" % (
        p["outlen"]["ctrl_tok"], p["outlen"]["pad_tok"], p["outlen"]["ctrl_chars"], p["outlen"]["pad_chars"]))
    P("  ∂lnPT/∂lnB = %.4f ; c*∂ = %.3f ; b2_orig=%.3f 残余=%.3f" % (
        p["mediation"]["dlnPT_dlnB"], p["mediation"]["c_x"], p["mediation"]["b2_ctrl"],
        p["mediation"]["b2_ctrl"] - p["mediation"]["c_x"]))

    r = out["real"]
    P("=" * 90)
    P("真实库 (人工/ R-DAG / 旧)  —  人工分布 D=%s B=%s" % (r["human_dist"]["D"], r["human_dist"]["B"]))
    P("  人工占用格子 %d 个: %s" % (r["human_dist"]["n_cells"], r["human_dist"]["cells"]))
    for tag in ("human", "rdag", "old"):
        s = r["sources"][tag]
        P("  [%s] 逐调用 n=%d b1=%.3f(cl se %.3f t %.2f) b2=%.3f(cl se %.3f t %.2f) R2=%.3f" % (
            tag, s["n_rows"], s["row"]["coef"][1]["est"], s["row"]["coef"][1]["se_cluster"],
            s["row"]["coef"][1]["t_cluster"], s["row"]["coef"][2]["est"],
            s["row"]["coef"][2]["se_cluster"], s["row"]["coef"][2]["t_cluster"], s["row"]["r2"]))
        for mode in ("lnmean", "meanlog"):
            fq = s["q"][mode]
            P("      题%s n=%d b1=%.3f(se %.3f t %.2f) b2=%.3f(se %.3f t %.2f) R2=%.3f" % (
                "ln均" if mode == "lnmean" else "均ln", fq["n"], fq["coef"][1]["est"],
                fq["coef"][1]["se"], fq["coef"][1]["t"], fq["coef"][2]["est"],
                fq["coef"][2]["se"], fq["coef"][2]["t"], fq["r2"]))
        P("      +lnPT 逐调用: b1=%.3f(t%.2f) b2=%.3f(t%.2f) lnPT=%.3f(t%.2f) R2=%.3f" % (
            s["row_lnPT"]["coef"][1]["est"], s["row_lnPT"]["coef"][1]["t_cluster"],
            s["row_lnPT"]["coef"][2]["est"], s["row_lnPT"]["coef"][2]["t_cluster"],
            s["row_lnPT"]["coef"][3]["est"], s["row_lnPT"]["coef"][3]["t_cluster"],
            s["row_lnPT"]["r2"]))
        P("      +lnPT 题级: b1=%.3f(t%.2f) b2=%.3f(t%.2f) lnPT=%.3f(t%.2f) R2=%.3f" % (
            s["q_lnPT"]["coef"][1]["est"], s["q_lnPT"]["coef"][1]["t"],
            s["q_lnPT"]["coef"][2]["est"], s["q_lnPT"]["coef"][2]["t"],
            s["q_lnPT"]["coef"][3]["est"], s["q_lnPT"]["coef"][3]["t"], s["q_lnPT"]["r2"]))
        P("      lnN 逐调用 b=%.3f R2=%.3f" % (s["lnN_row"]["b"], s["lnN_row"]["r2"]))
    P("  人工去P056: b1=%.3f b2=%.3f R2=%.3f" % (
        r["human_noP056"]["coef"][1]["est"], r["human_noP056"]["coef"][2]["est"], r["human_noP056"]["r2"]))

    ri = out["real_inflation"]
    P("=" * 90)
    P("真实库膨胀(real_baseline §2/§3) 均值Δ=%+.3f(%+.0f%%) 中位%+.3f sd=%.3f 正=%d/%d 预测%.0f 实测%.0f" % (
        ri["delta_mean"], ri["delta_pct"], ri["delta_median"], ri["delta_sd"], ri["delta_pos"],
        ri["_rows"], ri["pred_mean"], ri["ct_mean"]))
    P("  Δ=%.3f%+.3f*lnPT t=%.2f R2=%.3f; spearman=%s" % (
        ri["reg"]["intercept"], ri["reg"]["slope"], ri["reg"]["t"], ri["reg"]["r2"],
        {k: round(v, 3) for k, v in ri["spearman"].items()}))
    P("  cells=%s" % {k: (v["n"], round(v["mean"], 3) if v["mean"] is not None else None)
                      for k, v in ri["cells"].items()})
    P("  probe=%s" % ri["probe"])

    ca = out["c_arm"]
    P("=" * 90)
    P("C 臂 n=%d (orig=%d c0=%d c1=%d)" % (ca["n"], ca["meta"]["orig_rows"],
                                          ca["meta"]["c0_rows"], ca["meta"]["c1_rows"]))
    for tag, nm in (("d1", "Δ1=C1-C0"), ("d0", "Δ0=C0-orig"), ("dlnPT", "ΔlnPT")):
        v = ca[tag]
        P("  %s: mean=%+.4f se=%.4f t=%.2f p=%.4f median=%+.4f CI %.4f~%.4f" % (
            nm, v["mean"], v["se"], v["t"], v["p"], v["median"], v["ci_lo"], v["ci_hi"]))
    P("  c_implied=%.4f ; c_reg=%.4f (se %.4f t %.2f p %.3f)" % (
        ca["c_implied"], ca["c_reg"]["c"], ca["c_reg"]["se"], ca["c_reg"]["t"], ca["c_reg"]["p"]))
    P("  by_type=%s" % {k: (v["n"], round(v["d1_mean"], 3), round(v["d0_mean"], 3))
                        for k, v in ca["by_type"].items() if v["n"] > 0})
    P("  acc: orig=%s c0=%s c1=%s" % (ca["acc"]["orig"], ca["acc"]["c0"], ca["acc"]["c1"]))
    P("  acc_by_type=%s" % ca["acc_by_type"])
    P("  finish=%s" % ca["finish"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
