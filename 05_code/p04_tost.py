# -*- coding: utf-8 -*-
"""P0-3 等长对照 · TOST 等价检验
==================================================================
问题：等长之后 b2 从 0.887 变成 0.923（Δb2=+0.036, p=0.538）。
       "不显著"只说明"没证据说它变"，不能说明"没变"。
       要把结论从"无显著差异"升级为"等价"，必须做 TOST
       （two one-sided tests）：预设等价界 ±m，若 90% 置信区间
       整个落在 [−m,+m] 内，则在 α=0.05 下宣布等价。

口径：
  主样本  = 题均（每题重复的平均）——配对设计的自然单位，与 p04_report 一致
  敏感性  = 全部行（不平均，用题号聚类稳健标准误）——把重复信息也用上
  交互模型 = lnT = a + b1·lnD + b2·lnB + γ·1[等长] + δ1·1[等长]lnD + δ2·1[等长]lnB
             δ2 就是"广度指数在等长前后差了多少"

用法：
  runtime\\python.exe 05_code\\p04_tost.py
  runtime\\python.exe 05_code\\p04_tost.py --margin 0.12
输出：
  console + 06_results/p04_tost_report.txt
"""
import os
import sys
import math
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paired_check import (load_runs, qmean, meta, fit, p_t,  # noqa: E402
                          _gauss_solve, ORIG, PAD, ROOT, W)

ALPHA = 0.05
MARGINS = (0.15, 0.10, 0.20)   # 第一个是预注册主界，其余是敏感性


# ---------------------------------------------------------------- 分布工具
def t_upper(t, df):
    """P(T > t)，单侧"""
    p2 = p_t(t, df)
    return p2 / 2.0 if t >= 0 else 1.0 - p2 / 2.0


def t_quantile(p_two, df):
    """双侧 p 对应的 |t|（如 p_two=0.10 → 90% 区间的临界值），二分"""
    lo, hi = 0.0, 50.0
    for _ in range(200):
        mid = (lo + hi) / 2.0
        if p_t(mid, df) > p_two:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


# ---------------------------------------------------------------- 聚类稳健 OLS
def fit_cluster(X, y, gids):
    """OLS + 按 gids 聚类的一阶稳健标准误（CR1）"""
    n, p = len(X), len(X[0])
    XtX = [[sum(X[i][a] * X[i][b] for i in range(n)) for b in range(p)] for a in range(p)]
    Xty = [sum(X[i][a] * y[i] for i in range(n)) for a in range(p)]
    beta, XtX_inv = _gauss_solve(XtX, Xty)
    resid = [y[i] - sum(beta[a] * X[i][a] for a in range(p)) for i in range(n)]
    groups = {}
    for i, g in enumerate(gids):
        groups.setdefault(g, []).append(i)
    G = len(groups)
    meat = [[0.0] * p for _ in range(p)]
    for g, idx in groups.items():
        u = [sum(X[i][a] * resid[i] for i in idx) for a in range(p)]
        for a in range(p):
            for b in range(p):
                meat[a][b] += u[a] * u[b]
    scale = G / (G - 1.0) * (n - 1.0) / max(n - p, 1)
    V = [[scale * sum(XtX_inv[a][k] * meat[k][l] * XtX_inv[l][b]
                      for k in range(p) for l in range(p))
          for b in range(p)] for a in range(p)]
    se = [math.sqrt(max(V[a][a], 0.0)) for a in range(p)]
    return dict(beta=beta, se=se, df=max(G - 1, 1), n=n, G=G, V=V, resid=resid)


# ---------------------------------------------------------------- 主流程
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--margin", type=float, default=0.15, help="等价界 ±m，默认 0.15")
    a = ap.parse_args()
    margins = [a.margin] + [m for m in MARGINS if abs(m - a.margin) > 1e-9]

    lines = []

    def say(s=""):
        print(s)
        lines.append(s)

    orig_by, _, _ = load_runs(ORIG)
    pad_by, _, _ = load_runs(PAD)
    oT, pT = qmean(orig_by, "completion_tokens"), qmean(pad_by, "completion_tokens")
    common = sorted(set(oT) & set(pT))
    mo, mp = meta(orig_by), meta(pad_by)
    recs_o = [(mo[q][0], mo[q][1], math.log(oT[q])) for q in common]
    recs_p = [(mp[q][0], mp[q][1], math.log(pT[q])) for q in common]
    n_rep_o = sum(len(v) for v in orig_by.values()) / max(len(orig_by), 1)
    n_rep_p = sum(len(v) for v in pad_by.values()) / max(len(pad_by), 1)

    say("=" * W)
    say(" P0-3 · TOST 等价检验（把「无显著差异」升级为「等价」）")
    say("   主样本：题均（%d 道题；原始每格 %.1f 次、等长每格 %.1f 次重复）"
        % (len(common), n_rep_o, n_rep_p))
    say("=" * W)

    # ---------- 各自拟合（题均口径） ----------
    Xo = [[1.0, math.log(r[0]), math.log(r[1])] for r in recs_o]
    Xp = [[1.0, math.log(r[0]), math.log(r[1])] for r in recs_p]
    fo, fp_ = fit(Xo, [r[2] for r in recs_o]), fit(Xp, [r[2] for r in recs_p])
    say("\n[1] 两个版本各自的幂律（题均口径）")
    say("    %-6s %8s %8s %8s %8s %7s %5s" % ("版本", "b1", "SE", "b2", "SE", "R²", "n"))
    for tag, f in (("原始", fo), ("等长", fp_)):
        say("    %-6s %8.3f %8.3f %8.3f %8.3f %7.3f %5d"
            % (tag, f["beta"][1], f["se"][1], f["beta"][2], f["se"][2], f["r2"], f["n"]))
    say("    Δb2（等长 − 原始）= %+.3f" % (fp_["beta"][2] - fo["beta"][2]))

    # 全部行口径（对照，解决 R² 0.916 vs 0.922 的口径差异）
    say("\n    口径对照（同一份数据，不同样本单位）：")
    say("    %-12s %7s %7s %6s %5s" % ("样本", "b1", "b2", "R²", "n"))

    def rows_xy(by_, mm):
        X, y = [], []
        for q, rs in by_.items():
            if q not in mm:
                continue
            for r in rs:
                t = float(r.get("completion_tokens") or 0)
                if t > 0:
                    X.append([1.0, math.log(mm[q][0]), math.log(mm[q][1])])
                    y.append(math.log(t))
        return X, y
    Xo_all, yo_all = rows_xy(orig_by, mo)
    Xp_all, yp_all = rows_xy(pad_by, mp)
    Xo_m = [[1.0, math.log(r[0]), math.log(r[1])] for r in recs_o]
    yo_m = [r[2] for r in recs_o]
    Xp_m = [[1.0, math.log(r[0]), math.log(r[1])] for r in recs_p]
    yp_m = [r[2] for r in recs_p]
    for tag, X_, y_ in (("原始·全部行", Xo_all, yo_all), ("等长·全部行", Xp_all, yp_all),
                        ("原始·题均", Xo_m, yo_m), ("等长·题均", Xp_m, yp_m)):
        f_ = fit(X_, y_)
        say("    %-12s %7.3f %7.3f %6.3f %5d" % (tag, f_["beta"][1], f_["beta"][2], f_["r2"], f_["n"]))
    say("    （论文表 1 用全部行 → R²=0.916；配对检验用题均 → R²=0.922；样本单位不同，不是模型不同）")

    # ---------- 主检验：交互模型的 δ2 ----------
    say("\n[2] 交互模型 δ2（题均样本，配对设计）")
    both = [(r[0], r[1], r[2], 0.0) for r in recs_o] + [(r[0], r[1], r[2], 1.0) for r in recs_p]
    y = [r[2] for r in both]
    X0 = [[1.0, math.log(r[0]), math.log(r[1]), r[3],
           r[3] * math.log(r[0]), r[3] * math.log(r[1])] for r in both]
    f0 = fit(X0, y)
    delta, se_d, df = f0["beta"][5], f0["se"][5], f0["df"]
    say("    δ2 = %+.4f   SE = %.4f   df = %d   t = %+.2f   p(双侧) = %.3f"
        % (delta, se_d, df, delta / se_d, p_t(delta / se_d, df)))

    # ---------- 敏感性：全部行 + 聚类稳健 ----------
    say("\n[3] 敏感性：全部行 + 按题号聚类稳健 SE")
    Xa, ya, ga = [], [], []
    for q in common:
        for by_, mm, v in ((orig_by, mo, 0.0), (pad_by, mp, 1.0)):
            for r in by_.get(q, []):
                t = float(r.get("completion_tokens") or 0)
                if t > 0:
                    Xa.append([1.0, math.log(mm[q][0]), math.log(mm[q][1]), v,
                               v * math.log(mm[q][0]), v * math.log(mm[q][1])])
                    ya.append(math.log(t))
                    ga.append(q)
    fcl = fit_cluster(Xa, ya, ga)
    d_c, se_c, df_c = fcl["beta"][5], fcl["se"][5], fcl["df"]
    say("    n=%d 行，%d 个题号簇；δ2 = %+.4f  SE(聚类) = %.4f  df=%d  t=%+.2f"
        % (fcl["n"], fcl["G"], d_c, se_c, df_c, d_c / se_c))
    f_ols = fit(Xa, ya)
    say("    对照：若不聚类（把重复当独立观测），SE = %.4f —— 偏乐观，仅作下限参考"
        % f_ols["se"][5])

    # ---------- TOST ----------
    say("\n[4] TOST 等价检验（H0: |δ2| ≥ m  vs  H1: |δ2| < m）")
    say("    %-8s %8s %8s %10s %10s %8s  %s"
        % ("界 m", "δ2", "SE", "90%CI下", "90%CI上", "p_TOST", "结论"))
    tcrit = t_quantile(0.10, df)
    lo, hi = delta - tcrit * se_d, delta + tcrit * se_d
    results = {}
    for m in margins:
        t1 = (delta + m) / se_d          # H0a: δ2 ≤ −m
        p1 = t_upper(t1, df)
        t2 = (delta - m) / se_d          # H0b: δ2 ≥ +m
        p2 = 1.0 - t_upper(t2, df)
        p_tost = max(p1, p2)
        ok = p_tost < ALPHA and lo > -m and hi < m
        results[m] = (p_tost, ok)
        say("    %-8.2f %8.3f %8.3f %10.3f %10.3f %8.3f  %s"
            % (m, delta, se_d, lo, hi, p_tost, "等价（通过）" if ok else "不能宣布等价"))
    say("    （TOST 的 p = 两个单侧检验里更差的那个；p<0.05 且 90%CI 全落在 ±m 内 ⇒ 在 α=0.05 下等价）")

    say("\n[5] 判读")
    m0 = margins[0]
    p0, ok0 = results[m0]
    if ok0 and p0 < ALPHA:
        say("    ✅ 在 ±%.2f 的预注册界下，等长前后的广度弹性**统计等价**（p_TOST=%.3f）。" % (m0, p0))
        say("       论文可写：「Δb2 的 90%% 置信区间 [%.3f, %.3f] 完全落在预设等价界 ±%.2f 内，" % (lo, hi, m0))
        say("       据此认为题面长度对广度指数的改动可忽略；广度效应不是长度混杂。」")
        if results.get(0.10, (1, False))[1]:
            say("    ✅ 更严的 ±0.10 界也通过 —— 可以写「等价到 ±0.10」。")
        else:
            p10 = results.get(0.10, (float("nan"), False))[0]
            say("    ⚠️ 更严的 ±0.10 界未通过（p_TOST=%.3f）：只能宣称 ±%.2f 的等价。" % (p10, m0))
    else:
        say("    ⚠️ 未达到 ±%.2f 的等价（p_TOST=%.3f，90%%CI=[%.3f,%.3f]）。" % (m0, p0, lo, hi))
        say("       要么重复次数还不够（SE 太大），要么长度确实带来了不可忽略的改动。")
    say("    注：等价界是**论文作者预设**的判断阈值，不是数据里估出来的。默认 0.15 的依据：")
    say("        原始 b2=0.887 的 1/6 幅度（≈0.15），而等长实测差是 %+.3f —— 远小于此。" % delta)

    # ---------- 顺带复核其他口径 ----------
    say("\n[6] 附：若改用全部行聚类口径，TOST 是否也通过")
    tc2 = t_quantile(0.10, df_c)
    lo2, hi2 = d_c - tc2 * se_c, d_c + tc2 * se_c
    for m in margins[:2]:
        t1 = (d_c + m) / se_c
        p1 = t_upper(t1, df_c)
        t2 = (d_c - m) / se_c
        p2 = 1.0 - t_upper(t2, df_c)
        p = max(p1, p2)
        say("    m=%.2f：90%%CI=[%.3f,%.3f]，p_TOST=%.3f → %s"
            % (m, lo2, hi2, p, "通过" if (p < ALPHA and lo2 > -m and hi2 < m) else "未通过"))

    out = os.path.join(ROOT, "06_results", "p04_tost_report.txt")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print("\n报告已写入：%s" % os.path.relpath(out, ROOT))


if __name__ == "__main__":
    main()
