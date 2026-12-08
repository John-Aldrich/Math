# -*- coding: utf-8 -*-
"""analyze.py —— 把原始结果变成论文里能用的表（纯标准库，零依赖）

输出 4 张表 + 一份 _summary.md：
  表1 各结构组合 (D,B) 的 token 均值/中位数/标准差/正确率
  表2 每步平均成本（看有没有规模效应）
  表3 弹性模型 ln(T) = a + b1*ln(D) + b2*ln(B)，含标准误、R²、以及 b1=b2 的检验
  表4 正确率

用法：
  python analyze.py --in ..\06_results\raw_controlled.csv
  python analyze.py --in ..\06_results\raw_controlled.csv --csv    (额外导出 表1 为 csv)
"""
import argparse
import csv
import math
import os
import sys

class _ConWriter(object):
    """把输出交给 Windows 的 Unicode 接口，不看控制台代码页，中文/箭头都能显示"""

    def __init__(self, handle, fallback):
        self.handle = handle
        self.fallback = fallback

    def write(self, text):
        if not text:
            return 0
        try:
            import ctypes
            n = ctypes.c_uint(0)
            units = len(text.encode("utf-16-le")) // 2
            ok = ctypes.windll.kernel32.WriteConsoleW(
                ctypes.c_void_p(self.handle), text, units, ctypes.byref(n), None)
            if ok:
                return len(text)
        except Exception:
            pass
        try:
            self.fallback.write(text.encode("ascii", "replace").decode("ascii"))
        except Exception:
            pass
        return len(text)

    def flush(self):
        try:
            self.fallback.flush()
        except Exception:
            pass

    def isatty(self):
        return True

    def fileno(self):
        return self.fallback.fileno()

    def reconfigure(self, **kw):
        return None


def _fix_console():
    """Windows 控制台改用 WriteConsoleW 输出，彻底绕开代码页（936/437/65001 都一样）"""
    try:
        if not sys.stdout.isatty():
            return
        import ctypes
        k32 = ctypes.windll.kernel32
        k32.GetStdHandle.restype = ctypes.c_void_p
        k32.GetStdHandle.argtypes = [ctypes.c_int]
        h_out = k32.GetStdHandle(-11)
        h_err = k32.GetStdHandle(-12)
        if not h_out or h_out == ctypes.c_void_p(-1).value:
            return
        sys.stdout = _ConWriter(h_out, sys.stdout)
        sys.stderr = _ConWriter(h_err or h_out, sys.stderr)
    except Exception:
        pass


def _log_console(info):
    """把控制台环境写进 05_code\\_console.txt，出问题时能据此定位"""
    try:
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_console.txt")
        with open(p, "w", encoding="utf-8") as f:
            f.write(info + "\n")
    except Exception:
        pass


def _probe():
    """试写一个中文字符，确认 Unicode 通道真的通"""
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        n = ctypes.c_uint(0)
        ok = k32.WriteConsoleW(ctypes.c_void_p(sys.stdout.handle), "中", 1, ctypes.byref(n), None)
        return "WriteConsoleW ok=%d written=%d" % (ok, n.value)
    except Exception as e:
        return "WriteConsoleW failed: %r" % (e,)


_fix_console()
_log_console("isatty=%r  console_cp=%r  stdout_enc=%r  writer=%s  probe: %s" % (
    sys.stdout.isatty(),
    (lambda: __import__("ctypes").windll.kernel32.GetConsoleOutputCP())() if sys.stdout.isatty() else None,
    getattr(sys.stdout, "encoding", None),
    type(sys.stdout).__name__,
    _probe() if sys.stdout.isatty() else "n/a (not a console)"))



ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def to_float(x, default=None):
    try:
        if x is None or str(x).strip() == "":
            return default
        return float(x)
    except (TypeError, ValueError):
        return default


def to_bool01(x):
    s = str(x).strip().lower()
    if s == "":
        return None                    # 没有标准答案 -> 不计入正确率（不能当答错）
    if s in ("true", "1", "yes", "y", "t"):
        return 1.0
    if s in ("false", "0", "no", "n", "f"):
        return 0.0
    v = to_float(x)
    return 1.0 if v else 0.0


def mean(v):
    return sum(v) / len(v) if v else float("nan")


def acc_mean(rs):
    """只对'能判定对错'的行求正确率；一条都没有就返回 nan（显示 -）"""
    v = [r["correct"] for r in rs if r.get("correct") is not None]
    return mean(v) if v else float("nan")


def median(v):
    if not v:
        return float("nan")
    s = sorted(v)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def sd(v):
    if len(v) < 2:
        return float("nan")
    m = mean(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))


def solve(A, b):
    """高斯消元解 A x = b（小矩阵够用），返回 list """
    n = len(A)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(M[r][col]))
        if abs(M[piv][col]) < 1e-12:
            return None
        M[col], M[piv] = M[piv], M[col]
        pv = M[col][col]
        for j in range(col, n + 1):
            M[col][j] /= pv
        for r in range(n):
            if r == col:
                continue
            f = M[r][col]
            if f == 0:
                continue
            for j in range(col, n + 1):
                M[r][j] -= f * M[col][j]
    return [M[i][n] for i in range(n)]


def invert(A):
    n = len(A)
    cols = [solve(A, [1.0 if i == j else 0.0 for i in range(n)]) for j in range(n)]
    if any(c is None for c in cols):
        return None
    return [[cols[j][i] for j in range(n)] for i in range(n)]


def ols(X, y):
    """返回 beta, se, r2, cov。X 是 list of list（含截距列）。"""
    n, p = len(X), len(X[0])
    XtX = [[sum(X[k][i] * X[k][j] for k in range(n)) for j in range(p)] for i in range(p)]
    Xty = [sum(X[k][i] * y[k] for k in range(n)) for i in range(p)]
    inv = invert(XtX)
    if inv is None:
        return None
    beta = [sum(inv[i][j] * Xty[j] for j in range(p)) for i in range(p)]
    resid = [y[k] - sum(X[k][i] * beta[i] for i in range(p)) for k in range(n)]
    ssr = sum(r * r for r in resid)
    ybar = mean(y)
    sst = sum((v - ybar) ** 2 for v in y)
    dof = max(n - p, 1)
    s2 = ssr / dof
    cov = [[s2 * inv[i][j] for j in range(p)] for i in range(p)]
    se = [math.sqrt(max(cov[i][i], 0)) for i in range(p)]
    r2 = 1 - ssr / sst if sst > 0 else float("nan")
    return beta, se, r2, cov


def fmt(x, nd=2):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "-"
    return ("%." + str(nd) + "f") % x


# 记录文件的中文说明（--list 里显示，避免选错文件）
LABELS = {
    "raw_controlled.csv":              "<= 默认  受控主实验 (v2 文本, 75题x3, 225行)",
    "raw_padded.csv":                  "P0-3 等长补长版 (400字, 75题)",
    "raw_real60_rdag.csv":             "真实题 (仅 60 题自动 R-DAG 特征)",
    "raw_real60.csv":                  "真实题-旧跑 (含旧 P052 错题, 勿与受控混用)",
    "raw_real60_clean.csv":            "真实题-旧跑去 P052 (174行)",
    "raw_real60_round1_oldP052.csv":   "旧 P052 副本 (作废, 与 raw_real60 相同)",
}


def list_results():
    """列出 06_results 里所有 raw*.csv（原始调用记录），返回文件列表"""
    d = os.path.join(ROOT, "06_results")
    try:
        files = sorted(f for f in os.listdir(d)
                       if f.lower().startswith("raw") and f.lower().endswith(".csv")
                       and "_groups" not in f.lower())
    except OSError:
        files = []
    print("Record files in 06_results  (type the NUMBER):")
    for i, f in enumerate(files, 1):
        p = os.path.join(d, f)
        try:
            n = sum(1 for _ in open(p, encoding="utf-8-sig")) - 1
        except Exception:
            n = -1
        tag = LABELS.get(f, "")
        print("  [%d] %-34s %5d rows  %s" % (i, f, max(n, 0), tag))
    if not files:
        print("  (no record file yet - run step 3 first)")
    return files


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", default=os.path.join(ROOT, "06_results", "raw_controlled.csv"))
    ap.add_argument("--csv", action="store_true", help="额外导出表1为 csv")
    ap.add_argument("--list", action="store_true", help="列出 06_results 里的记录文件后退出")
    ap.add_argument("--pick", type=int, default=0, help="按 --list 的序号选择记录文件")
    a = ap.parse_args()

    if a.list:
        list_results()
        return

    if a.pick:
        files = list_results()
        if not (1 <= a.pick <= len(files)):
            sys.exit("Pick %d is out of range (1~%d)" % (a.pick, len(files)))
        a.inp = os.path.join(ROOT, "06_results", files[a.pick - 1])
        print("picked: %s" % a.inp)

    if not os.path.exists(a.inp):
        sys.exit("Record file not found: %s\nRun step 3 first, or use --list to see what exists." % a.inp)

    with open(a.inp, "r", encoding="utf-8-sig", newline="") as f:
        raw = list(csv.DictReader(f))
    rows = []
    for r in raw:
        tok = to_float(r.get("completion_tokens"))
        if not tok or tok <= 0:
            continue
        if str(r.get("finish_reason", "")).strip() == "length":
            continue                       # 剔除被截断的回答
        d = to_float(r.get("D_depth")); b = to_float(r.get("B_branch"))
        # 步数优先用记录里的 n_steps（受控题库 v2 已含汇总步；真实题库的 depth/width 套 D*B 公式会算错）
        ns = to_float(r.get("n_steps"))
        if ns is None and d and b:
            ns = d * b + (1.0 if b > 1 else 0.0)
        rows.append({
            "tok": tok, "D": d, "B": b, "n_steps": ns,
            "correct": to_bool01(r.get("is_correct")),
            "model": (r.get("model") or "").strip(),
        })
    if not rows:
        sys.exit("No valid rows: completion_tokens is empty or truncated everywhere. Is this file really from step 3?")
    models = sorted({x["model"] for x in rows if x["model"]})
    print("Valid rows: %d   model(s): %s" % (len(rows), ", ".join(models) or "?"))
    n_db = sum(1 for x in rows if x["D"] is not None and x["B"] is not None)
    if n_db == 0:
        print("!! WARNING: D_depth / B_branch are empty in these rows.")
        print("   Cause: most likely produced by an older version of the script (no structure columns).")
    
        print("   Effect: Table 1 / 3 / 4 cannot be built, only Table 2 tokens. Rerun step 3 to fix.")
    elif n_db < len(rows):
        print("   Note: %d/%d rows lack the structure columns; they are excluded from Table 1/3/4." % (len(rows) - n_db, len(rows)))
    lines = ["# Analysis results", "", "Valid rows: %d   model(s): %s" % (len(rows), ", ".join(models) or "?"), ""]

    # ---------- 表1 ----------
    groups = {}
    for r in rows:
        if r["D"] is None or r["B"] is None:
            continue
        groups.setdefault((r["D"], r["B"]), []).append(r)
    t1 = ["=== Table 1: tokens by structure (D, B) ===",
          "%6s %8s %5s %10s %10s %9s %6s %10s" % ("D", "B", "n", "mean", "median", "sd", "acc", "per_step")]
    for key in sorted(groups):
        g = groups[key]
        toks = [x["tok"] for x in g]
        acc = acc_mean(g)
        steps = key[0] * key[1] + (1 if key[1] > 1 else 0)   # n_steps = D*B + [B>1]（合并节点）
        t1.append("%6d %8d %5d %10s %10s %9s %6s %10s" % (
            key[0], key[1], len(g), fmt(mean(toks)), fmt(median(toks)), fmt(sd(toks)),
            fmt(acc), fmt(mean(toks) / steps if steps else None)))
    print(); print("\n".join(t1))

    # ---------- 表2 ----------
    by_step = {}
    for r in rows:
        if r["n_steps"]:
            by_step.setdefault(r["n_steps"], []).append(r["tok"] / r["n_steps"])
    t2 = ["", "=== Table 2: cost per step (scale effect) ===",
          "%8s %10s %10s %6s" % ("n_steps", "mean", "median", "n")]
    for k in sorted(by_step):
        v = by_step[k]
        t2.append("%8.0f %10s %10s %6d" % (k, fmt(mean(v)), fmt(median(v)), len(v)))
    print("\n".join(t2))

    # ---------- 表3 ----------
    sub = [r for r in rows if r["D"] and r["B"] and r["D"] > 0 and r["B"] > 0]
    t3 = ["", "=== Table 3: elasticity model ln(T) = a + b1*ln(D) + b2*ln(B) ==="]
    if len(sub) >= 5:
        y = [math.log(r["tok"]) for r in sub]
        X = [[1.0, math.log(r["D"]), math.log(r["B"])] for r in sub]
        res = ols(X, y)
        if res is None:
            t3.append("  Fit failed: D or B is nearly constant in this sample (singular matrix).")
            t3.append("  Fix: make sure D=1..5 and B=1..3 both have enough rows, then rerun.")
        else:
            beta, se, r2, cov = res
            t3.append("  a  (intercept) = %7.3f  +- %.3f" % (beta[0], 1.96 * se[0]))
            t3.append("  b1 (depth)     = %7.3f  +- %.3f   t=%.2f" % (beta[1], 1.96 * se[1], beta[1] / se[1] if se[1] else 0))
            t3.append("  b2 (width)     = %7.3f  +- %.3f   t=%.2f" % (beta[2], 1.96 * se[2], beta[2] / se[2] if se[2] else 0))
            t3.append("  R^2 = %.3f" % r2)
            t3.append("  meaning: depth x2 -> tokens x%.2f ; width x2 -> tokens x%.2f" % (2 ** beta[1], 2 ** beta[2]))
            var_diff = cov[1][1] + cov[2][2] - 2 * cov[1][2]
            if var_diff > 0:
                se_diff = math.sqrt(var_diff)
                tstat = (beta[1] - beta[2]) / se_diff
                verdict = "significantly different (depth and width are not the same thing)" if abs(tstat) > 1.99 else "not distinguishable (the gap may be noise)"
                t3.append("  test H0: b1=b2 -> diff=%.3f +- %.3f, t=%.2f  => %s" % (
                    beta[1] - beta[2], se_diff, tstat, verdict))
            if beta[1] > beta[2]:
                t3.append("  direction: going deeper costs more than going wider")
            else:
                t3.append("  direction: going wider costs more than going deeper (needs an explanation)")
    else:
        t3.append("  Not enough rows to fit the model.")
    print("\n".join(t3))

    # ---------- 表4 ----------
    by_d = {}
    for r in rows:
        if r["D"] is not None:
            by_d.setdefault(r["D"], []).append(r)
    t4 = ["", "=== Table 4: accuracy by depth ===", "%8s %10s %6s %6s" % ("D", "acc", "n", "judged")]
    for k in sorted(by_d):
        g = by_d[k]
        t4.append("%8.0f %10s %6d %6d" % (k, fmt(acc_mean(g), 3), len(g),
                                          sum(1 for x in g if x["correct"] is not None)))
    print("\n".join(t4))

    # ---------- 写文件 ----------
    base = os.path.splitext(a.inp)[0]
    with open(base + "_summary.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines + t1 + t2 + t3 + t4) + "\n")
    print("\nSummary written: %s_summary.md" % base)

    if a.csv:
        out = base + "_groups.csv"
        with open(out, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["D_depth", "B_branch", "n", "mean", "median", "sd", "acc", "per_step"])
            for key in sorted(groups):
                g = groups[key]
                toks = [x["tok"] for x in g]
                steps = key[0] * key[1] + (1 if key[1] > 1 else 0)
                w.writerow([key[0], key[1], len(g), round(mean(toks), 3), round(median(toks), 3),
                            round(sd(toks), 3) if len(toks) > 1 else "",
                            ("" if acc_mean(g) != acc_mean(g) else round(acc_mean(g), 3)),
                            round(mean(toks) / steps, 3) if steps else ""])
        print("Groups table written: %s_groups.csv" % base)


if __name__ == "__main__":
    main()
