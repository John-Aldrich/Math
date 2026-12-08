# -*- coding: utf-8 -*-
"""paired_check.py —— P0-3 等长对照的**配对**分析（设计文档 §2.4 承诺的 p04_paired_check.csv）

为什么必须是"配对"而不是"再跑一遍回归"：
  等长版的 75 道题与原题库**逐题同源**（同一份题面，只多了中性填充），
  所以 (等长 − 原始) 这道差分把题目难度、题型、答案都消掉了，
  剩下的只有"同样的题、更长的描述"这一个变量。
  这在统计上比两批独立样本强得多，也是审稿人唯一会认可的长度混杂检验。

本脚本做 7 件事：
  检验0 等长版自身：(D,B) 全模型（type III）+ 幂律回归，与原始版同口径对齐
  检验0b 合并样本：加 version 哑变量与交互，直接检验"b1/b2 是否随长度变化"
  检验1 主预注册：逐题 ΔlnT ~ ΔlnPT，斜率 c = 纯长度弹性
  检验2 结构残余：ΔlnT ~ lnD + lnB（差分里不该再有结构信号）
  检验3 中介恒等式：b2(原始) ≈ c·(∂lnPT/∂lnB) + 结构残余
  检验4 填充物回声：答案里有没有把背景资料抄回去（抄了 = 字符数变了、信息没变）
  检验5 同 N 对比在等长版上复现（与报告表 2 对照）
  检验6 剂量：ΔlnT 是否随"补了多少字"变（共线时它只是描述性证据）
最后按预注册决策表自动给出判读。

用法：
  runtime\\python.exe 05_code\\paired_check.py
  runtime\\python.exe 05_code\\paired_check.py --orig 06_results\\raw_controlled.csv --pad 06_results\\raw_padded.csv
输出：06_results\\p04_report.txt、06_results\\p04_paired_check.csv
"""
import argparse
import csv
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_problems import PAD_POOL      # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIG = os.path.join(ROOT, "06_results", "raw_controlled.csv")
PAD = os.path.join(ROOT, "06_results", "raw_padded.csv")
REPORT = os.path.join(ROOT, "06_results", "p04_report.txt")
PAIRTBL = os.path.join(ROOT, "06_results", "p04_paired_check.csv")
BANK = os.path.join(ROOT, "04_templates", "受控实验题库_等长L400.csv")

W = 92


# ---------------------------------------------------------------- 统计工具
def _gauss_solve(A, bvec):
    """解 A x = b（A 为方阵，部分主元）。返回 (x, A^-1)；奇异返回 (None, None)"""
    p = len(A)
    M = [A[i][:] + [bvec[i]] + [1.0 if j == i else 0.0 for j in range(p)] for i in range(p)]
    for c in range(p):
        piv = max(range(c, p), key=lambda r: abs(M[r][c]))
        if abs(M[piv][c]) < 1e-12:
            return None, None
        M[c], M[piv] = M[piv], M[c]
        pv = M[c][c]
        for j in range(c, 2 * p + 1):
            M[c][j] /= pv
        for r in range(p):
            if r != c and M[r][c]:
                f = M[r][c]
                for j in range(c, 2 * p + 1):
                    M[r][j] -= f * M[c][j]
    return [M[i][p] for i in range(p)], [row[p + 1:] for row in M]


def fit(X, y):
    """OLS。X 含截距列。返回 dict(beta, se, r2, ssr, df, s2, inv)"""
    n, p = len(X), len(X[0])
    XtX = [[sum(X[k][i] * X[k][j] for k in range(n)) for j in range(p)] for i in range(p)]
    Xty = [sum(X[k][i] * y[k] for k in range(n)) for i in range(p)]
    beta, inv = _gauss_solve(XtX, Xty)
    if beta is None:
        return None
    yh = [sum(X[k][i] * beta[i] for i in range(p)) for k in range(n)]
    ssr = sum((y[k] - yh[k]) ** 2 for k in range(n))
    ybar = sum(y) / n
    sst = sum((v - ybar) ** 2 for v in y)
    df = max(n - p, 1)
    s2 = ssr / df
    se = [math.sqrt(max(s2 * inv[i][i], 0.0)) for i in range(p)]
    return dict(beta=beta, se=se, r2=1 - ssr / sst if sst > 0 else float("nan"),
                ssr=ssr, df=df, s2=s2, inv=inv, n=n, p=p)


def _betacf(a, b, x):
    MAXIT, EPS, FPMIN = 300, 3e-16, 1e-300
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
    """正则化不完全 Beta 函数 I_x(a,b)"""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbt = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    bt = math.exp(lbt + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def p_t(t, df):
    """双侧 p"""
    if df <= 0:
        return float("nan")
    return betai(df / 2.0, 0.5, df / (df + t * t))


def p_f(F, df1, df2):
    if F <= 0:
        return 1.0
    return betai(df2 / 2.0, df1 / 2.0, df2 / (df2 + df1 * F))


# ---------------------------------------------------------------- 读数据
def read_csv(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def fnum(s, d=float("nan")):
    try:
        return float(s)
    except (TypeError, ValueError):
        return d


def load_runs(path, need_pt=False):
    """→ (rows_by_qid, n_raw, n_dropped)  只保留 finish_reason≠length 且 total>0"""
    rows = read_csv(path)
    keep, drop = [], 0
    for r in rows:
        fr = (r.get("finish_reason") or "").strip().lower()
        pt = fnum(r.get("prompt_tokens"), 0.0)
        ct = fnum(r.get("completion_tokens"), 0.0)
        # total_tokens 缺失时用 prompt+completion 兜底（mock 与部分网关会留空）
        if not str(r.get("total_tokens", "")).strip():
            r["total_tokens"] = "%g" % (pt + ct)
        tt = fnum(r.get("total_tokens"), 0.0)
        if fr == "length" or tt <= 0 or (need_pt and pt <= 0):
            drop += 1
            continue
        keep.append(r)
    by = {}
    for r in keep:
        by.setdefault(r["题号"].strip(), []).append(r)
    return by, len(rows), drop


def qmean(by, field):
    out = {}
    for qid, rs in by.items():
        vals = [fnum(r.get(field)) for r in rs]
        vals = [v for v in vals if v == v]
        if vals:
            out[qid] = sum(vals) / len(vals)
    return out


def meta(by):
    """题号 → (D, B, n_steps, 预期答案)"""
    m = {}
    for qid, rs in by.items():
        r = rs[0]
        m[qid] = (int(fnum(r.get("D_depth"), 0)), int(fnum(r.get("B_branch"), 0)),
                  r.get("n_steps", "").strip(), r.get("expect_ans", "").strip())
    return m


def effect_cols(vals):
    """效应编码（sum-to-zero），返回 k-1 列"""
    uniq = sorted(set(vals))
    cols = []
    for lv in uniq[1:]:
        cols.append([1.0 if v == lv else (-1.0 if v == uniq[0] else 0.0) for v in vals])
    return cols, uniq


def anova2(recs):
    """两因素全模型（D,B,D×B）的 type III；recs=[(D,B,lnT)]"""
    y = [r[2] for r in recs]
    D = [r[0] for r in recs]
    B = [r[1] for r in recs]
    dcols, _ = effect_cols(D)
    bcols, _ = effect_cols(B)
    icols = [[a * b for a, b in zip(dc, bc)] for dc in dcols for bc in bcols]
    X = [[1.0] * len(y)] + dcols + bcols + icols
    n, p = len(y), len(X)
    full = fit([[X[j][k] for j in range(p)] for k in range(n)], y)
    if full is None:
        return None
    blocks = [("D", list(range(1, 1 + len(dcols)))),
              ("B", list(range(1 + len(dcols), 1 + len(dcols) + len(bcols)))),
              ("D×B", list(range(1 + len(dcols) + len(bcols), p)))]
    res = {}
    for name, idx in blocks:
        keepc = [j for j in range(p) if j not in idx]
        red = fit([[X[j][k] for j in keepc] for k in range(n)], y)
        if red is None:
            continue
        F = ((red["ssr"] - full["ssr"]) / len(idx)) / full["s2"]
        res[name] = (F, len(idx), full["df"], p_f(F, len(idx), full["df"]))
    return res


# ---------------------------------------------------------------- 报告工具
class Report:
    def __init__(self):
        self.lines = []

    def __call__(self, s=""):
        self.lines.append(s)
        print(s)

    def save(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(self.lines) + "\n")


def fp(p):
    if p != p:
        return "  n/a "
    if p < 0.001:
        return "<0.001"
    return "%.3f " % p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--orig", default=ORIG)
    ap.add_argument("--pad", default=PAD)
    ap.add_argument("--report", default=REPORT)
    ap.add_argument("--pair", default=PAIRTBL)
    ap.add_argument("--bank", default=BANK)
    ap.add_argument("--y", default="completion", choices=["completion", "total"],
                    help="因变量：completion（默认，与 token_analysis.m 一致）或 total")
    a = ap.parse_args()
    YF = "total_tokens" if a.y == "total" else "completion_tokens"

    for path in (a.orig, a.pad):
        if not os.path.exists(path):
            sys.exit("缺文件：%s\n（等长实验还没跑，先跑 run_experiment.py --bank padded）" % path)

    say = Report()
    orig_by, orig_n, orig_drop = load_runs(a.orig)
    pad_by, pad_n, pad_drop = load_runs(a.pad)
    oT, oPT, oCT = qmean(orig_by, YF), qmean(orig_by, "prompt_tokens"), qmean(orig_by, "completion_tokens")
    pT, pPT, pCT = qmean(pad_by, YF), qmean(pad_by, "prompt_tokens"), qmean(pad_by, "completion_tokens")
    mo, mp = meta(orig_by), meta(pad_by)

    say("=" * W)
    say(" P0-3 等长对照 · 配对分析")
    say("   因变量：%s  （token_analysis.m 用的是 completion_tokens，即模型生成量）" % YF)
    say("   原始：%s  （有效行 %d/%d，剔除 %d）" % (os.path.basename(a.orig), sum(len(v) for v in orig_by.values()), orig_n, orig_drop))
    say("   等长：%s  （有效行 %d/%d，剔除 %d）" % (os.path.basename(a.pad), sum(len(v) for v in pad_by.values()), pad_n, pad_drop))
    say("   每格重复：原始 %.1f 次；等长 %.1f 次"
        % (sum(len(v) for k, v in orig_by.items()) / max(len(orig_by), 1),
           sum(len(v) for k, v in pad_by.items()) / max(len(pad_by), 1)))
    say("=" * W)

    # ---------- 0. 配对是否合法 ----------
    say("\n[0] 配对合法性")
    common = sorted(set(oT) & set(pT))
    only_o = sorted(set(oT) - set(pT))
    only_p = sorted(set(pT) - set(oT))
    ok_pair = True
    if only_o or only_p:
        ok_pair = False
        say("  FAIL  不是同一批题：只在原始 %s；只在等长 %s" % (only_o[:6], only_p[:6]))
    same_struct = [q for q in common if mo.get(q, (None,))[0:2] != mp.get(q, (None,))[0:2]]
    same_ans = [q for q in common if mo.get(q, (0, 0, "", ""))[3] != mp.get(q, (0, 0, "", ""))[3]]
    if same_struct:
        ok_pair = False
        say("  FAIL  结构与原始版不一致的题：%s" % same_struct[:6])
    if same_ans:
        ok_pair = False
        say("  FAIL  预期答案不一致的题：%s" % same_ans[:6])
    if ok_pair:
        say("  OK    %d 道题逐题同源（题号、D/B、答案全一致）—— 差分有效" % len(common))
    acc_pad = [r.get("is_correct", "") for rs in pad_by.values() for r in rs]
    acc_pad = sum(1 for x in acc_pad if str(x).strip().lower() in ("true", "1", "yes")) / max(len(acc_pad), 1)
    say("  等长版准确率：%.1f%%  （原始版 100.0%%；掉下来说明填充干扰了理解，是重要发现）" % (100 * acc_pad))

    if not common or len(common) < 8:
        say("  FAIL  可用于配对的题太少（%d 道），分析终止" % len(common))
        say.save(a.report)
        sys.exit(2)
    recs_o = [(mo[q][0], mo[q][1], math.log(oT[q])) for q in common]
    recs_p = [(mp[q][0], mp[q][1], math.log(pT[q])) for q in common]

    def recs_rows(by, mm, field):
        """每一行（每一次重复）一个观测——与 MATLAB 脚本同口径"""
        out = []
        for qid, rs in by.items():
            if qid not in mm:
                continue
            for r in rs:
                tt = fnum(r.get(field), 0.0)
                if tt > 0:
                    out.append((mm[qid][0], mm[qid][1], math.log(tt)))
        return out

    recs_o_rows, recs_p_rows = recs_rows(orig_by, mo, YF), recs_rows(pad_by, mp, YF)
    samples = [("原始·全部行", recs_o_rows), ("原始·题均", recs_o), ("等长·题均", recs_p)]
    if len(recs_p_rows) > len(recs_p) * 1.2:
        samples.append(("等长·全部行", recs_p_rows))

    # ---------- 1. 检验0：两个版本各自的结构效应 ----------
    say("\n[1] 检验0 · 结构效应：原始 vs 等长（同一个模型、同一口径）")
    say("    lnT = a + b1·lnD + b2·lnB")
    say("    %-10s %8s %8s %8s %8s %8s %8s" % ("样本", "b1", "SE", "b2", "SE", "R²", "n"))
    fits = {}
    for tag, recs in samples:
        X = [[1.0, math.log(r[0]), math.log(r[1])] for r in recs]
        y = [r[2] for r in recs]
        f = fit(X, y)
        fits[tag] = f
        say("    %-10s %8.3f %8.3f %8.3f %8.3f %8.3f %8d"
            % (tag, f["beta"][1], f["se"][1], f["beta"][2], f["se"][2], f["r2"], f["n"]))
    b1o, b1p = fits["原始·题均"]["beta"][1], fits["等长·题均"]["beta"][1]
    b2o, b2p = fits["原始·题均"]["beta"][2], fits["等长·题均"]["beta"][2]
    se2o, se2p = fits["原始·题均"]["se"][2], fits["等长·题均"]["se"][2]
    say("      b1: 原始 %.3f → 等长 %.3f  （差 %+.3f）" % (b1o, b1p, b1p - b1o))
    say("      b2: 原始 %.3f → 等长 %.3f  （差 %+.3f）" % (b2o, b2p, b2p - b2o))
    if "原始·全部行" in fits:
        rr = fits["原始·全部行"]
        say("      校验：原始版按「全部行」拟合 = b1 %.3f / b2 %.3f / R² %.3f（应与 MATLAB 报告的 0.526/0.886/0.916 一致）"
            % (rr["beta"][1], rr["beta"][2], rr["r2"]))
        say("            两者不等只说明「题均 vs 逐行」口径不同，配对分析统一用题均。")

    say("\n    (D,B) 全模型 type III（与 MATLAB anovan 同口径；这里可核对文档里的 df 疑点）")
    say("    %-10s %-6s %9s %5s %5s %8s" % ("样本", "项", "F", "df1", "df2", "p"))
    anov = {}
    for tag, recs in samples:
        r = anova2(recs)
        anov[tag] = r
        if not r:
            say("    %-10s 拟合失败（样本或设计不足）" % tag)
            continue
        for name in ("D", "B", "D×B"):
            if name in r:
                F, d1, d2, p = r[name]
                say("    %-10s %-6s %9.2f %5d %5d %8s" % (tag, name, F, d1, d2, fp(p)))

    say("\n    (D,B) 15 格均值（%s）" % YF)
    cells_o, cells_p = {}, {}
    for q in common:
        cells_o.setdefault((mo[q][0], mo[q][1]), []).append(oT[q])
        cells_p.setdefault((mp[q][0], mp[q][1]), []).append(pT[q])
    say("    %-6s %9s %9s %9s %7s" % ("D,B", "原始", "等长", "Δ", "Δ%"))
    for key in sorted(cells_o):
        a1 = sum(cells_o[key]) / len(cells_o[key])
        a2 = sum(cells_p.get(key, [0])) / max(len(cells_p.get(key, [1])), 1)
        say("    %-6s %9.1f %9.1f %9.1f %6.1f%%" % ("%d,%d" % key, a1, a2, a2 - a1, 100 * (a2 - a1) / a1))

    # ---------- 2. 检验0b：合并样本的交互项 ----------
    say("\n[2] 检验0b · 合并样本检验「b1/b2 是否随长度变化」（最强的一个检验）")
    say("    lnT = a + b1·lnD + b2·lnB + γ·1[等长] + δ1·1[等长]lnD + δ2·1[等长]lnB")
    both = [(r[0], r[1], r[2], 0.0) for r in recs_o] + [(r[0], r[1], r[2], 1.0) for r in recs_p]
    y = [r[2] for r in both]
    X0 = [[1.0, math.log(r[0]), math.log(r[1]), r[3], r[3] * math.log(r[0]), r[3] * math.log(r[1])] for r in both]
    X1 = [[1.0, math.log(r[0]), math.log(r[1]), r[3]] for r in both]
    f0, f1 = fit(X0, y), fit(X1, y)
    if f0 and f1:
        dss = f1["ssr"] - f0["ssr"]
        F = (dss / 2) / f0["s2"]
        p = p_f(F, 2, f0["df"])
        say("    γ(仅长度平移)   = %+.3f  (SE %.3f, t=%+.2f, p=%s)"
            % (f0["beta"][3], f0["se"][3], f0["beta"][3] / f0["se"][3], fp(p_t(f0["beta"][3] / f0["se"][3], f0["df"]))))
        say("    δ1(lnD 斜率变化) = %+.4f  (SE %.3f, t=%+.2f, p=%s)"
            % (f0["beta"][4], f0["se"][4], f0["beta"][4] / f0["se"][4], fp(p_t(f0["beta"][4] / f0["se"][4], f0["df"]))))
        say("    δ2(lnB 斜率变化) = %+.4f  (SE %.3f, t=%+.2f, p=%s)"
            % (f0["beta"][5], f0["se"][5], f0["beta"][5] / f0["se"][5], fp(p_t(f0["beta"][5] / f0["se"][5], f0["df"]))))
        say("    联合检验 δ1=δ2=0：F(%d,%d)=%.2f, p=%s" % (2, f0["df"], F, fp(p)))
        say("    读法：交互项不显著 ⇒ b1/b2 与长度无关 ⇒ 原始 b2 不是长度混杂造成的")
        say("         交互项显著为负 ⇒ 补长之后 b2 变小 ⇒ 原始 b2 里确实掺了长度")
    else:
        say("    合并样本拟合失败")

    # ---------- 3. 检验1：主预注册（配对差分） ----------
    say("\n[3] 检验1 · 主预注册：逐题差分 ΔlnT ~ ΔlnPT  （c = 纯长度弹性）")
    c_hat, c_se = float("nan"), float("nan")
    dT = {q: math.log(pT[q]) - math.log(oT[q]) for q in common}
    has_pt = all(oPT[q] > 0 and pPT[q] > 0 for q in common)
    if not has_pt:
        say("    跳过：prompt_tokens 有 0 值（mock 跑没有真实 prompt token；真跑不会有这问题）")
    else:
        dPT = {q: math.log(pPT[q]) - math.log(oPT[q]) for q in common}
        say("    每段描述平均加了 %+.0f 个 prompt token（等长设计，本应≈0）"
            % (sum(pPT[q] - oPT[q] for q in common) / len(common)))
        say("    长度差分 ΔlnPT：%.3f ± %.3f（90%% 分位 %.3f~%.3f）"
            % (sum(dPT.values()) / len(dPT),
               math.sqrt(sum((dPT[q] - sum(dPT.values()) / len(dPT)) ** 2 for q in common) / max(len(common) - 1, 1)),
               sorted(dPT.values())[int(0.05 * len(dPT))], sorted(dPT.values())[int(0.95 * len(dPT))]))
        X1 = [[1.0, dPT[q]] for q in common]
        y1 = [dT[q] for q in common]
        f = fit(X1, y1)
        if f:
            tg = sum(dT.values()) / len(dT)
            say("    ΔlnT 均值 %+.3f（若长度是唯一通道，应≈0）" % tg)
            say("    c = %+.3f  (SE %.3f, t=%+.2f, p=%s)"
                % (f["beta"][1], f["se"][1], f["beta"][1] / f["se"][1],
                   fp(p_t(f["beta"][1] / f["se"][1], f["df"]))))
            tc = (f["beta"][1] - 1.0) / f["se"][1]
            say("    c 与 1 的差（纯长度时应为 1）：t=%+.2f, p=%s" % (tc, fp(p_t(tc, f["df"]))))
            ti = f["beta"][0] / f["se"][0]
            say("    截距（结构性位移）= %+.3f (SE %.3f, t=%+.2f, p=%s)"
                % (f["beta"][0], f["se"][0], ti, fp(p_t(ti, f["df"]))))
            c_hat, c_se = f["beta"][1], f["se"][1]
        else:
            say("    差分回归失败")

    # ---------- 4. 检验2：差分里的结构残余 ----------
    say("\n[4] 检验2 · 差分 ΔlnT ~ lnD + lnB（若结构效应全是长度，这两项应为 0）")
    if has_pt:
        X2 = [[1.0, math.log(mo[q][0]), math.log(mo[q][1])] for q in common]
        f2 = fit(X2, [dT[q] for q in common])
    else:
        f2 = None
        say("    跳过：无有效 prompt token")
    if f2:
        for i, nm in ((1, "lnD"), (2, "lnB")):
            say("    %s: %+.4f  (SE %.3f, t=%+.2f, p=%s)"
                % (nm, f2["beta"][i], f2["se"][i], f2["beta"][i] / f2["se"][i], fp(p_t(f2["beta"][i] / f2["se"][i], f2["df"]))))
        F = ((fit([[1.0] for _ in common], [dT[q] for q in common])["ssr"] - f2["ssr"]) / 2) / f2["s2"]
        say("    联合检验（差分里有结构信号？）F(%d,%d)=%.2f, p=%s" % (2, f2["df"], F, fp(p_f(F, 2, f2["df"]))))

    # ---------- 5. 检验3：中介恒等式 ----------
    say("\n[5] 检验3 · 中介恒等式  b2(原始) ≟ c·(∂lnPT/∂lnB) + 结构残余")
    if not has_pt:
        say("    跳过：无有效 prompt token")
        f_pt = None
    else:
        Xpt = [[1.0, math.log(mo[q][0]), math.log(mo[q][1])] for q in common]
        f_pt = fit(Xpt, [math.log(oPT[q]) for q in common])
    if f_pt and c_hat == c_hat:
        gb = f_pt["beta"][2]
        implied = c_hat * gb
        say("    原始版 ∂lnPT/∂lnB = %.4f（每翻倍 B，长度涨 %.1f%%）" % (gb, 100 * (2 ** gb - 1)))
        say("    纯长度可解释的 b2 = c·∂lnPT/∂lnB = %+.3f × %.4f = %+.3f" % (c_hat, gb, implied))
        say("    原始 b2 = %.3f  ⇒ 扣掉长度后结构自身贡献 = %+.3f" % (b2o, b2o - implied))
        say("    交叉验证：等长版实测 b2 = %.3f（两者应落在同一区间，否则说明长度/结构不是可加分离）" % b2p)

    # ---------- 6. 检验4：填充物回声 ----------
    say("\n[6] 检验4 · 填充物回声（答案有没有把背景资料抄回去）")
    pool = [s for s in PAD_POOL if len(s) >= 8]
    hit, hit_q = 0, set()
    for qid, rs in pad_by.items():
        for r in rs:
            out = r.get("raw_output", "") or ""
            out = out.replace("\\n", "\n")
            if any(s in out for s in pool):
                hit += 1
                hit_q.add(qid)
    tot = sum(len(v) for v in pad_by.values())
    say("    含「完整背景句」的跑次：%d/%d = %.1f%%；涉及 %d/%d 道题"
        % (hit, tot, 100 * hit / max(tot, 1), len(hit_q), len(pad_by)))
    say("    （<5%% 视为干净；>20%% 说明出现模仿，需在论文里说明并做敏感性分析）")
    cxo = sum(oCT[q] for q in common) / len(common)
    cxp = sum(pCT[q] for q in common) / len(common)
    say("    输出长度：原始 %.1f token → 等长 %.1f token（%+.1f%%，负值=背景资料的压缩作用）"
        % (cxo, cxp, 100 * (cxp - cxo) / cxo))

    # ---------- 7. 检验5：同 N 对比在等长版上 ----------
    say("\n[7] 检验5 · 同 N 对比（等长版；与报告表 2 对照：结构效应还在不在）")
    say("    表意：同 N 的两格之间，原始版差多少、等长版还差多少。保留率≈1 ⇒ 结构效应没被长度改写。")
    cell_q = {}
    for q in common:
        cell_q.setdefault((mo[q][0], mo[q][1]), []).append(q)
    byN = {}
    for (d, b), qs in cell_q.items():
        ns = d * b + (1 if b > 1 else 0)
        byN.setdefault(ns, []).append(
            (d, b, sum(oT[q] for q in qs) / len(qs), sum(pT[q] for q in qs) / len(qs)))
    say("    %-5s %-11s %10s %10s %8s %8s" % ("N", "格子对", "原始比", "等长比", "Δlog", "保留率"))
    for ns in sorted(byN):
        cs = byN[ns]
        if len(cs) != 2:
            continue
        (d1, b1, o1, p1), (d2, b2, o2, p2) = cs
        r_o, r_p = math.log(o1 / o2), math.log(p1 / p2)
        keeprate = r_p / r_o if abs(r_o) > 1e-9 else float("nan")
        say("    %-5d %-11s %+9.1f%% %+9.1f%% %+8.3f %7.2f"
            % (ns, "%d,%d vs %d,%d" % (d1, b1, d2, b2), 100 * (o1 / o2 - 1), 100 * (p1 / p2 - 1),
               r_p - r_o, keeprate))

    # ---------- 8. 检验6：剂量 ----------
    say("\n[8] 检验6 · 剂量（ΔlnT 是否随「补了多少字」变；共线时只作描述性证据）")
    padchars = {}
    # raw_padded.csv 不含 pad_chars 列（run_experiment 的固定字段里没有它），
    # 所以真跑时必须从题库文件取剂量
    if os.path.exists(a.bank):
        for r in read_csv(a.bank):
            try:
                padchars[r["题号"].strip()] = int(float(r.get("pad_chars") or 0))
            except (KeyError, TypeError, ValueError):
                pass
    else:
        say("    找不到题库文件 %s，剂量表只能用 raw 里的 pad_chars 列（通常为空）" % a.bank)
    for qid, rs in pad_by.items():
        try:
            v = int(float(rs[0].get("pad_chars") or 0))
            if v:
                padchars[qid] = v
        except (TypeError, ValueError):
            pass
    have = [q for q in common if q in padchars]
    if len(have) > 10:
        Xd = [[1.0, padchars[q]] for q in have]
        fd = fit(Xd, [dT[q] for q in have])
        # 相关
        xs = [padchars[q] for q in have]; ys = [dT[q] for q in have]
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        sx = math.sqrt(sum((v - mx) ** 2 for v in xs)); sy = math.sqrt(sum((v - my) ** 2 for v in ys))
        rr = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy) if sx and sy else float("nan")
        if fd:
            say("    ΔlnT = %+.4f + %+.6f·pad_chars   r=%.3f  (t=%+.2f, p=%s)"
                % (fd["beta"][0], fd["beta"][1], rr, fd["beta"][1] / fd["se"][1],
                   fp(p_t(fd["beta"][1] / fd["se"][1], fd["df"]))))
            say("    读法：r>0 且显著 ⇒ 填充越多、省得越多 ⇒ 字符长度本身有压缩效应")
            say("          r≈0 ⇒ 省下来的不是「字符数」而是别的东西（信息冗余/注意力）")

    # ---------- 9. 配对明细表 ----------
    fields = ["题号", "D_depth", "B_branch", "n_steps", "pad_chars",
              "orig_total", "pad_total", "dlnT", "dlnPT",
              "orig_prompt", "pad_prompt", "orig_completion", "pad_completion", "pad_correct"]
    rows = []
    for q in common:
        rs = pad_by.get(q, [])
        okv = sum(1 for r in rs if str(r.get("is_correct", "")).strip().lower() in ("true", "1")) / max(len(rs), 1)
        rows.append([q, mo[q][0], mo[q][1], mo[q][2], padchars.get(q, ""),
                     round(oT[q], 1), round(pT[q], 1), round(dT[q], 4), round(dPT[q], 4),
                     round(oPT[q], 1), round(pPT[q], 1), round(oCT[q], 1), round(pCT[q], 1),
                     round(okv, 3)])
    os.makedirs(os.path.dirname(a.pair), exist_ok=True)
    with open(a.pair, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(fields)
        for r in rows:
            w.writerow(r)
    say("\n  逐题配对明细 → %s（%d 行）" % (os.path.relpath(a.pair, ROOT), len(rows)))

    # ---------- 10. 自动判读 ----------
    say("\n" + "=" * W)
    say(" 判读（按预注册决策表自动匹配）")
    say("=" * W)
    verdict = []
    sig_b2 = b2p > 0 and (b2p / se2p) > 2.0
    inter = f0["beta"][5] if f0 else float("nan")
    inter_p = p_t(inter / f0["se"][5], f0["df"]) if f0 else float("nan")
    if sig_b2 and not (inter_p < 0.05):
        verdict.append(("①", "等长版 b2=%.3f (t=%.1f) 仍显著，且 δ2 交互 p=%s 不显著" % (b2p, b2p / se2p, fp(inter_p)),
                        "结构效应不是长度造成的。论文里这是**最硬的一条**，可以写成「即便把描述长度完全拉平，广度每翻一倍仍多 %.0f%% 的 token」。"
                        % (100 * (2 ** b2p - 1))))
    if not sig_b2:
        lo = max(b2p - 1.96 * se2p, 0.0)
        verdict.append(("②", "等长版 b2=%.3f (t=%.1f) 不显著" % (b2p, b2p / se2p),
                        "原始 b2=0.886 至少有一大半是长度混杂。论文必须改口：受控部分只能声称「净结构效应 ≤ %.3f」，"
                        "把 b2 的大头归给「描述长度」这条通道。" % lo))
    if c_hat == c_hat:
        if abs(c_hat) < 0.1:
            ctxt = ("c=%.3f 与 0 无实质差别：**掺中性填充物几乎不改变生成量**。"
                    "也就是说「篇幅」本身不是通道，真正花钱的是步数与分支。" % c_hat)
        elif c_hat > 0.5:
            ctxt = ("长度每多 1%%，token 多 %.2f%%——篇幅是一条真实通道。" % c_hat)
        else:
            ctxt = "c=%.3f：篇幅有影响但远弱于 1:1（真实描述里的信息比中性填充更值钱，留给第二部分）。" % c_hat
        verdict.append(("③", "纯长度弹性 c=%.3f (SE %.3f)" % (c_hat, c_se), ctxt))
    if acc_pad < 0.9:
        verdict.append(("④", "等长版准确率掉到 %.1f%%" % (100 * acc_pad),
                        "填充干扰了理解。这本身是可写的发现（「冗余背景会挤占推理预算」），但要检查是不是个别题坏掉。"))
    if verdict:
        for tag, what, how in verdict:
            say("  %s %s" % (tag, what))
            say("     → %s" % how)
    else:
        say("  数据不足以自动判读（样本或差分异常），先看上面各项。")
    say("=" * W)

    # ---------- 11. 论文可直接引用的数字 ----------
    say("\n" + "=" * W)
    say(" 论文可直接引用的数字")
    say("=" * W)
    if all(fits.get(k) for k in ("原始·题均", "等长·题均")):
        fo, fpp = fits["原始·题均"], fits["等长·题均"]
        for tag, f in (("原始", fo), ("等长L400", fpp)):
            b1, s1 = f["beta"][1], f["se"][1]
            b2, s2 = f["beta"][2], f["se"][2]
            say("  %-8s b1=%.3f [%.3f,%.3f]  D 翻倍 → ×%.2f（%+.0f%%）"
                % (tag, b1, b1 - 1.96 * s1, b1 + 1.96 * s1, 2 ** b1, 100 * (2 ** b1 - 1)))
            say("  %-8s b2=%.3f [%.3f,%.3f]  B 翻倍 → ×%.2f（%+.0f%%）  R²=%.3f"
                % (tag, b2, b2 - 1.96 * s2, b2 + 1.96 * s2, 2 ** b2, 100 * (2 ** b2 - 1), f["r2"]))
        d = fpp["beta"][2] - fo["beta"][2]
        sd_ = math.sqrt(fpp["se"][2] ** 2 + fo["se"][2] ** 2)
        say("  Δb2（等长−原始）= %+.3f，95%%CI [%+.3f, %+.3f]，p=%s"
            % (d, d - 1.96 * sd_, d + 1.96 * sd_, fp(p_t(d / sd_, 144))))
        say("  结论句式：把描述长度拉平后，广度指数从 %.3f 变成 %.3f（差 %+.3f，p=%s），"
            % (fo["beta"][2], fpp["beta"][2], d, fp(p_t(d / sd_, 144))))
        say("            幂律关系原样保留（R² %.3f → %.3f）—— b2 不是篇幅的替身。"
            % (fo["r2"], fpp["r2"]))
    if oPT and pPT:
        def cv(dd):
            v = list(dd.values())
            m = sum(v) / len(v)
            return 100 * math.sqrt(sum((x - m) ** 2 for x in v) / max(len(v) - 1, 1)) / m
        say("  提示词长度的离散度（CV）：原始 %.1f%% → 等长 %.1f%%（操作检查：长度变量被按住了）"
            % (cv(oPT), cv(pPT)))
        say("  提示词长度均值：原始 %.0f → 等长 %.0f token（等长版整体更长，但格子间几乎不差）"
            % (sum(oPT.values()) / len(oPT), sum(pPT.values()) / len(pPT)))
    say("=" * W)

    say.save(a.report)
    print("\n报告已写入：%s" % os.path.relpath(a.report, ROOT))


if __name__ == "__main__":
    main()
