# -*- coding: utf-8 -*-
r"""merge_rdag_60.py —— 把「真实 60 题」的模型跑数记录和 R-DAG 结构特征合并，
                     并直接给出弹性回归，用来回答：真实题上是不是也"加宽比加长贵"。

为什么要它：原来生成 07_rdag/_merge_60.csv 的脚本没有留存，而且 _make_final.py /
_recalc.py 里写死了 D:\Research（换到 U 盘后跑不了）。本脚本全用相对路径（相对本文件
所在目录的上一级），随时可重建，杜绝"数据在、脚本没了"。

输入
  1) 记录文件（默认 06_results/raw_real60.csv，即 run_experiment.py --bank real 的输出）
  2) 结构特征（二选一）
     --db auto   07_rdag/rdag_60题.csv          （R-DAG 全自动特征，depth/width 列）
     --db final  07_rdag/D_B_改进版_60题.csv     （自动+人工回判后的最终特征，新D/新B）

口径（重要，别混）
  --metric comp   每题「完成 token 的均值」      ← 与受控实验的分析口径一致，推荐
  --metric total  每题「总 token 的中位数」      ← 旧 _merge_60.csv 用的口径（含题面，被长度混杂）

用法
  runtime\\python.exe 05_code\\merge_rdag_60.py
  runtime\\python.exe 05_code\\merge_rdag_60.py --metric total --db auto --out 07_rdag/_merge_60_legacy.csv
  runtime\\python.exe 05_code\\merge_rdag_60.py --in 06_results/raw_real60.csv --db final
"""
import argparse
import collections
import csv
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_IN = os.path.join(ROOT, "06_results", "raw_real60.csv")
DB_PATHS = {
    "auto": os.path.join(ROOT, "07_rdag", "rdag_60题.csv"),
    "final": os.path.join(ROOT, "07_rdag", "D_B_改进版_60题.csv"),
}


def rd(p):
    with open(p, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def median(v):
    v = sorted(v)
    n = len(v)
    if not n:
        return 0.0
    return v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2])


def feats(path, db):
    """返回 {题号: (D, B, N)}"""
    out = {}
    for r in rd(path):
        if db == "auto":
            out[r["题号"]] = (int(r["depth"]), int(r["width"]), int(r["n_steps"]))
        else:
            out[r["题号"]] = (int(r["新D"]), int(r["新B"]), int(r["新N"]))
    return out


def ols(rows, xcols, ycol):
    n = len(rows)
    X = [[1.0] + [float(r[c]) for c in xcols] for r in rows]
    y = [float(r[ycol]) for r in rows]
    k = len(X[0])
    XtX = [[sum(X[i][a] * X[i][b] for i in range(n)) for b in range(k)] for a in range(k)]
    Xty = [sum(X[i][a] * y[i] for i in range(n)) for a in range(k)]
    A = [XtX[i][:] + [Xty[i]] for i in range(k)]
    for c in range(k):
        p = max(range(c, k), key=lambda r: abs(A[r][c]))
        A[c], A[p] = A[p], A[c]
        pv = A[c][c]
        for j in range(c, k + 1):
            A[c][j] /= pv
        for r in range(k):
            if r != c and A[r][c]:
                f = A[r][c]
                for j in range(c, k + 1):
                    A[r][j] -= f * A[c][j]
    beta = [A[i][k] for i in range(k)]
    res = [y[i] - sum(beta[j] * X[i][j] for j in range(k)) for i in range(n)]
    ss = sum(e * e for e in res)
    sst = sum((v - sum(y) / n) ** 2 for v in y)
    r2 = 1 - ss / sst if sst else 0.0
    dof = max(n - k, 1)
    s2 = ss / dof
    try:
        inv = []
        # 求 (X'X)^-1 的对角：直接再解 k 次
        for col in range(k):
            e = [1.0 if i == col else 0.0 for i in range(k)]
            B = [XtX[i][:] + [e[i]] for i in range(k)]
            for c in range(k):
                p = max(range(c, k), key=lambda r: abs(B[r][c]))
                B[c], B[p] = B[p], B[c]
                pv = B[c][c]
                for j in range(c, k + 1):
                    B[c][j] /= pv
                for r in range(k):
                    if r != c and B[r][c]:
                        f = B[r][c]
                        for j in range(c, k + 1):
                            B[r][j] -= f * B[c][j]
            inv.append([B[i][k] for i in range(k)])
    except ZeroDivisionError:
        inv = None
    se = [math.sqrt(max(s2 * inv[j][j], 0)) for j in range(k)] if inv else [float("nan")] * k
    return beta, se, r2, n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", default=DEFAULT_IN)
    ap.add_argument("--db", choices=["auto", "final"], default="final")
    ap.add_argument("--metric", choices=["comp", "total"], default="comp")
    ap.add_argument("--out", default=os.path.join(ROOT, "07_rdag", "_merge_60.csv"))
    a = ap.parse_args()

    raw = rd(a.inp)
    agg = collections.defaultdict(list)
    for r in raw:
        agg[r["题号"]].append(r)

    db = feats(DB_PATHS[a.db], a.db)
    rows = []
    miss = []
    for pid in sorted(agg):
        rs = agg[pid]
        if pid not in db:
            miss.append(pid)
            continue
        d, b, ns = db[pid]
        if a.metric == "comp":
            T = sum(float(x["completion_tokens"]) for x in rs) / len(rs)
        else:
            T = median([float(x["total_tokens"]) for x in rs])
        acc = sum(1 for x in rs if str(x["is_correct"]).strip() in ("1", "1.0", "True", "true")) / len(rs)
        oldD = rs[0]["D_depth"]
        oldB = rs[0]["B_branch"]
        rows.append({"题号": pid, "T": T, "Dold": int(float(oldD)), "Bold": int(float(oldB)),
                     "Dnew": d, "Bnew": b, "Nnew": ns, "acc": round(acc, 2)})

    with open(a.out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["题号", "T", "Dold", "Bold", "Dnew", "Bnew", "Nnew", "acc"])
        w.writeheader()
        for r in rows:
            w.writerow({"题号": r["题号"],
                        "T": "%.0f" % r["T"] if float(r["T"]).is_integer() else "%.3f" % r["T"],
                        "Dold": r["Dold"], "Bold": r["Bold"],
                        "Dnew": r["Dnew"], "Bnew": r["Bnew"], "Nnew": r["Nnew"],
                        "acc": "%.2f" % r["acc"]})

    print("in      : %s (%d 行)" % (os.path.relpath(a.inp, ROOT), len(raw)))
    print("features: %s (%s)" % (os.path.relpath(DB_PATHS[a.db], ROOT), a.db))
    print("metric  : %s" % ("每题完成 token 均值" if a.metric == "comp" else "每题总 token 中位数(旧口径)"))
    print("out     : %s (%d 题)" % (os.path.relpath(a.out, ROOT), len(rows)))
    if miss:
        print("注意：以下题号在特征表里找不到，已跳过：%s" % ", ".join(miss))
    if not rows:
        sys.exit("没有可用的题，检查 --db 是否选对、题目编号是否对得上。")

    ok = sum(r["acc"] for r in rows) / len(rows)
    print("平均正确率: %.1f%%" % (100 * ok))

    # 弹性回归（对数-对数）
    reg = []
    for r, pid in zip(rows, [x["题号"] for x in rows]):
        rs = agg[pid]
        if r["T"] <= 0:
            continue
        pt = sum(float(x["prompt_tokens"] or 0) for x in rs) / len(rs)
        reg.append({
            "lnT": math.log(r["T"]),
            "lnDold": math.log(max(r["Dold"], 1)), "lnBold": math.log(max(r["Bold"], 1)),
            "lnDnew": math.log(max(r["Dnew"], 1)), "lnBnew": math.log(max(r["Bnew"], 1)),
            "lnPT": math.log(max(pt, 1)),
        })
    if not reg:
        sys.exit("T 全为 0，无法回归。")

    def show(title, xcols):
        beta, se, r2, n = ols(reg, xcols, "lnT")
        parts = []
        for name, b, s_ in zip(["a"] + xcols, beta, se):
            parts.append("%s=%.3f(%.3f)" % (name, b, s_))
        print("  %-28s %s  R2=%.3f n=%d" % (title, "  ".join(parts), r2, n))
        return beta, se, r2

    print("\n弹性回归 ln(T)：")
    show("旧启发式 D,B", ["lnDold", "lnBold"])
    b2, s2, _ = show("R-DAG 新 D,B", ["lnDnew", "lnBnew"])
    print("    -> 加宽/加长 = %.2f  (差 %.3f ± %.3f, t=%.2f)"
          % (b2[2] / b2[1], b2[2] - b2[1], math.hypot(s2[1], s2[2]), (b2[2] - b2[1]) / math.hypot(s2[1], s2[2])))
    b3, s3, _ = show("新 D,B + 题面长度", ["lnDnew", "lnBnew", "lnPT"])
    print("    -> 控制题面长度后：D=%.3f(t=%.2f)  B=%.3f(t=%.2f)  长度=%.3f(t=%.2f)"
          % (b3[1], b3[1] / s3[1], b3[2], b3[2] / s3[2], b3[3], b3[3] / s3[3]))
    show("题面长度单独", ["lnPT"])
    print("\n提示：这是 %d 题的观测数据，D/B 与题面长度高度相关；口径务必与受控实验一致（--metric comp）。" % len(reg))


if __name__ == "__main__":
    main()
