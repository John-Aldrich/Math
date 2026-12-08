# -*- coding: utf-8 -*-
"""verify_padded.py —— 花钱开跑之前，先把「等长题库」验一遍（0 元，不调 API）

它回答四个问题：
  1. 75 道题是不是**每一道**都恰好 400 字？（有一条不是，配对的 ΔlnPT 就不干净）
  2. 去掉填充物后，是不是逐字等于 v2 题库的原文？（配对的"同一道题"是否成立）
  3. 填充物是不是**全部由完整的中性句**组成、不含任何数字？
  4. 填充剂量与 (D,B) 格子的关系有多强？（剂量不均会压低 b1/b2，必须量化）

用法：
  runtime\\python.exe 05_code\\verify_padded.py
  runtime\\python.exe 05_code\\verify_padded.py --pad 04_templates\\受控实验题库_等长L400.csv

输出：屏幕报告 + 06_results\\_padded_bank_check.txt
退出码：0 全部通过；1 有问题（开跑前必须修）
"""
import argparse
import csv
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_problems import PAD_BANNER, PAD_POOL, GAP_PHRASES      # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V2 = os.path.join(ROOT, "04_templates", "受控实验题库_v2.csv")
PAD = os.path.join(ROOT, "04_templates", "受控实验题库_等长L400.csv")
OUT = os.path.join(ROOT, "06_results", "_padded_bank_check.txt")

KEY_COLS = ["D_depth", "B_branch", "n_steps", "n_steps_core", "q_chars", "expect_ans"]


def read_csv(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def parse_filler(filler):
    """把填充文本切回句池里的整句。

    返回 (ok, 句子数, 未匹配的尾巴, 是否用了兜底标记)
    生成器 _pack() 是按句池原顺序挑句子的，所以从左到右贪心匹配即可还原。
    """
    if filler.startswith(PAD_BANNER):
        filler = filler[len(PAD_BANNER):]
    pos, used, j = 0, 0, 0
    while pos < len(filler):
        hit = None
        for k in range(j, len(PAD_POOL)):
            if filler.startswith(PAD_POOL[k], pos):
                hit = k
                break
        if hit is None:
            break
        pos += len(PAD_POOL[hit])
        used += 1
        j = hit + 1
    tail = filler[pos:]
    return (tail == ""), used, tail, tail in set(GAP_PHRASES.values())


def ols_simple(X, y):
    """最小二乘（含截距，X 不含常数列），返回 (beta, se, r2)"""
    n, p = len(X), len(X[0]) + 1
    Xf = [[1.0] + list(r) for r in X]
    XtX = [[sum(Xf[k][i] * Xf[k][j] for k in range(n)) for j in range(p)] for i in range(p)]
    Xty = [sum(Xf[k][i] * y[k] for k in range(n)) for i in range(p)]
    # 高斯消元
    M = [XtX[i][:] + [Xty[i]] for i in range(p)]
    for c in range(p):
        piv = max(range(c, p), key=lambda r: abs(M[r][c]))
        if abs(M[piv][c]) < 1e-12:
            return None, None, None
        M[c], M[piv] = M[piv], M[c]
        pv = M[c][c]
        for j in range(c, p + 1):
            M[c][j] /= pv
        for r in range(p):
            if r != c and M[r][c]:
                f = M[r][c]
                for j in range(c, p + 1):
                    M[r][j] -= f * M[c][j]
    beta = [M[i][p] for i in range(p)]
    resid = [y[k] - sum(Xf[k][i] * beta[i] for i in range(p)) for k in range(n)]
    ssr = sum(r * r for r in resid)
    ybar = sum(y) / n
    sst = sum((v - ybar) ** 2 for v in y)
    s2 = ssr / max(n - p, 1)
    se = []
    for i in range(p):
        # 求逆的对角元：解 XtX z = e_i
        e = [1.0 if k == i else 0.0 for k in range(p)]
        Mi = [XtX[r][:] + [e[r]] for r in range(p)]
        for c in range(p):
            piv = max(range(c, p), key=lambda r: abs(Mi[r][c]))
            Mi[c], Mi[piv] = Mi[piv], Mi[c]
            pv = Mi[c][c]
            for j in range(c, p + 1):
                Mi[c][j] /= pv
            for r in range(p):
                if r != c and Mi[r][c]:
                    f = Mi[r][c]
                    for j in range(c, p + 1):
                        Mi[r][j] -= f * Mi[c][j]
        se.append(math.sqrt(max(s2 * Mi[i][p], 0.0)))
    r2 = 1 - ssr / sst if sst > 0 else float("nan")
    return beta, se, r2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pad", default=PAD)
    ap.add_argument("--v2", default=V2)
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()

    L = []                                   # 报告行
    fails, warns = [], []

    def say(s=""):
        L.append(s)
        print(s)

    if not os.path.exists(a.pad):
        sys.exit("找不到等长题库：%s" % a.pad)
    v2 = read_csv(a.v2)
    pad = read_csv(a.pad)

    say("=" * 78)
    say(" 等长题库体检（P0-3 开跑前，0 元）")
    say(" 原始：%s  (%d 题)" % (os.path.basename(a.v2), len(v2)))
    say(" 等长：%s  (%d 题)" % (os.path.basename(a.pad), len(pad)))
    say("=" * 78)

    # ---------- 1. 题号集合 ----------
    q2 = [r["题号"] for r in v2]
    qp = [r["题号"] for r in pad]
    say("\n[1] 题号是否一一对应")
    if q2 != qp:
        only2 = sorted(set(q2) - set(qp))
        onlyp = sorted(set(qp) - set(q2))
        fails.append("题号集合/顺序不一致：只在 v2=%s；只在等长版=%s" % (only2[:8], onlyp[:8]))
        say("  FAIL  v2=%d 题，等长=%d 题，只在 v2：%s，只在等长：%s"
            % (len(q2), len(qp), only2[:8], onlyp[:8]))
    else:
        say("  OK    %d 个题号，文本顺序完全一致" % len(qp))

    v2map = {r["题号"]: r for r in v2}

    # ---------- 2. 逐题检查 ----------
    say("\n[2] 逐题检查（长度 / 原文可还原 / 结构与答案一致）")
    bad_len, bad_suffix, bad_feat, bad_filler = [], [], [], []
    target_lens, pad_amounts = set(), []
    seg_counts = []
    for r in pad:
        qid = r["题号"]
        txt = r.get("题目文本", "")
        src = v2map.get(qid)
        if src is None:
            continue
        try:
            target = int(float(r.get("target_len") or 0))
            pad_chars = int(float(r.get("pad_chars") or 0))
        except ValueError:
            bad_feat.append("%s: target_len/pad_chars 不是数字" % qid)
            continue
        target_lens.add(target)
        pad_amounts.append(pad_chars)

        # 2a 长度
        if len(txt) != target:
            bad_len.append("%s: len=%d, target=%d" % (qid, len(txt), target))
        if str(r.get("q_chars_padded", "")).strip() not in (str(target), str(float(target))):
            bad_feat.append("%s: q_chars_padded=%r != %d" % (qid, r.get("q_chars_padded"), target))

        # 2b 原文逐字还原
        orig = src["题目文本"]
        if pad_chars < 0 or pad_chars > len(txt) or txt[pad_chars:] != orig:
            bad_suffix.append(qid)
        if pad_chars != len(txt) - len(orig):
            bad_suffix.append("%s(长度差=%d, pad_chars=%d)" % (qid, len(txt) - len(orig), pad_chars))

        # 2c 结构与答案不变
        for col in KEY_COLS:
            if str(r.get(col, "")).strip() != str(src.get(col, "")).strip():
                bad_feat.append("%s: %s 变了（%r -> %r）" % (qid, col, src.get(col), r.get(col)))

        # 2d 填充物可切回整句、不含数字
        filler = txt[:pad_chars]
        ok, nseg, tail, gap = parse_filler(filler)
        seg_counts.append(nseg)
        if not ok and not gap:
            bad_filler.append("%s: 填充尾部无法还原成整句（%r）" % (qid, tail[-20:]))
        if re.search(r"[0-9]", filler):
            bad_filler.append("%s: 填充物里出现了阿拉伯数字" % qid)
        if pad_chars >= len(PAD_BANNER) + 6 and not filler.startswith(PAD_BANNER):
            bad_filler.append("%s: 缺「%s」标签" % (qid, PAD_BANNER))
        if str(r.get("variant", "")).strip() != "padded":
            bad_feat.append("%s: variant=%r" % (qid, r.get("variant")))

    def _fail(title, items, show=5):
        if items:
            fails.append("%s：%d 处，例如 %s" % (title, len(items), items[:show]))
            say("  FAIL  %s：%d 处" % (title, len(items)))
            for x in items[:show]:
                say("        - %s" % x)
        else:
            say("  OK    %s" % title)

    _fail("每道题都恰好等于 target_len", bad_len)
    _fail("去掉填充后与 v2 原文逐字一致", bad_suffix)
    _fail("D/B/n_steps/答案/q_chars 与 v2 完全一致", bad_feat)
    _fail("填充物=完整中性句（无半截话、无数字、有标签）", bad_filler)

    say("      目标长度集合：%s" % sorted(target_lens))
    if seg_counts:
        say("      每题填充句数：%d ~ %d 句（平均 %.1f 句）"
            % (min(seg_counts), max(seg_counts), sum(seg_counts) / len(seg_counts)))

    # ---------- 3. 剂量分布（会不会和格子共线） ----------
    say("\n[3] 填充剂量（pad_chars）与 (D,B) 格子的关系")
    cells = {}
    for r in pad:
        try:
            key = (int(float(r["D_depth"])), int(float(r["B_branch"])))
            cells.setdefault(key, []).append(int(float(r["pad_chars"])))
        except (KeyError, ValueError):
            continue
    say("      %-6s %6s %8s %8s %8s" % ("D,B", "n", "min", "mean", "max"))
    for key in sorted(cells):
        v = cells[key]
        say("      %-6s %6d %8d %8.1f %8d"
            % ("%d,%d" % key, len(v), min(v), sum(v) / len(v), max(v)))
    within = max((max(v) - min(v)) for v in cells.values() if len(v) > 1)
    between = max(sum(v) / len(v) for v in cells.values()) - min(sum(v) / len(v) for v in cells.values())
    say("      格内极差最大 %d 字；格间均值极差 %d 字" % (within, between))
    if between > 10 * max(within, 1):
        say("      注意：填充量与格子几乎完全共线（格间差 %d 倍于格内差）"
            % int(between / max(within, 1)))
        say("            => 不能把 pad_chars 当协变量去校正长度效应；")
        say("               若结果不显著，只能加「同一题不同填充量」的剂量校准臂。")
        warns.append("pad_chars 与格子共线，不能当协变量")

    # 填充量与 lnD/lnB 的拟合度
    X, y, w = [], [], []
    for r in pad:
        try:
            d = float(r["D_depth"]); b = float(r["B_branch"])
            p = float(r["pad_chars"])
        except (KeyError, ValueError):
            continue
        X.append([math.log(d), math.log(b)])
        y.append(p)
        w.append(1.0)
    beta, se, r2 = ols_simple(X, y)
    if beta:
        say("      pad_chars = %.1f + %.1f·lnD + %.1f·lnB   R²=%.3f" % (beta[0], beta[1], beta[2], r2))
        say("      （R² 越接近 1，说明「补多少」几乎完全由结构决定，剂量不均越严重）")
        if r2 > 0.9:
            warns.append("pad_chars ~ lnD+lnB 的 R²=%.3f，剂量不均严重（偏保守）" % r2)

    # ---------- 汇总 ----------
    say("\n" + "=" * 78)
    if fails:
        say("结论：有 %d 类问题，先修题库再开跑（现在跑出来的数据配不成对）" % len(fails))
        for f in fails:
            say("  ✗ " + f)
    else:
        say("结论：全部通过，可以开跑（任选其一）")
        say("  runtime\\python.exe 05_code\\run_experiment.py --bank padded --reps 3 --provider deepseek --model deepseek-chat")
        say("  runtime\\python.exe 05_code\\run_experiment.py --bank padded --reps 3 --provider openai    # 用环境变量里的 Key")
    if warns:
        say("提醒（不阻塞）：")
        for w in warns:
            say("  ! " + w)
    say("=" * 78)

    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("报告已写入：%s" % os.path.relpath(a.out, ROOT))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
