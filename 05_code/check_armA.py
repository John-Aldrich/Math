# -*- coding: utf-8 -*-
"""
check_armA.py -- A 臂等价性六项审核（2026-12-07）
输入 04_templates/A臂_A0A1_30题.csv，输出 06_results/_armA_等价性审核.csv
判据见 00_文档/论文/A臂实施方案_20261207.md 第 3 节。
"""
import csv, io, os, re
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IN = os.path.join(ROOT, "04_templates", "A臂_A0A1_30题.csv")
OUT = os.path.join(ROOT, "06_results", "_armA_等价性审核.csv")

NUM = re.compile(r"\d+/\d+|\d+(?:\.\d+)?")
CN = re.compile(r"[一二三四五六七八九十百千万两半]+")
OPS = ["倍", "%", "每", "剩", "共", "总", "平均", "一半", "翻倍", "少", "多",
       "如果", "然后", "接着", "最后", "分别", "其中"]
TARGET = ["多少", "几", "多长", "多远", "多大", "多高"]


def qsplit(t):
    """返回 (题干, 最后问句)"""
    idx = t.rfind("？")
    if idx < 0:
        return t, ""
    start = max(t.rfind("。", 0, idx), t.rfind("！", 0, idx), -1)
    return t[: start + 1], t[start + 1: idx + 1]


def sig(t):
    return [w for w in OPS if w in t], Counter(NUM.findall(t)), Counter(CN.findall(t))


def main():
    rows = list(csv.DictReader(io.open(IN, encoding="utf-8-sig")))
    by = {}
    for r in rows:
        by.setdefault(r["题号"], {})[r["版本"]] = r
    out, bad = [], 0
    for q, d in sorted(by.items()):
        a0, a1 = d["A0"]["prompt_text"], d["A1"]["prompt_text"]
        n0, n1 = Counter(NUM.findall(a0)), Counter(NUM.findall(a1))
        c0, c1 = Counter(CN.findall(a0)), Counter(CN.findall(a1))
        q0, q1 = qsplit(a0)[1], qsplit(a1)[1]
        o0, o1 = sig(a0)[0], sig(a1)[0]
        t0 = sorted(set(w for w in TARGET if w in q0))
        t1 = sorted(set(w for w in TARGET if w in q1))
        ans = d["A0"]["答案"]
        leak = (str(ans) in n1) and (str(ans) not in n0)
        checks = []
        c1_ok = n1 == n0; checks.append(("数值一致", c1_ok, f"A0 {sum(n0.values())} 个 / A1 {sum(n1.values())} 个" if not c1_ok else ""))
        c2_ok = c1 == c0; checks.append(("中文数字一致", c2_ok, "" if c2_ok else f"{c0} vs {c1}"))
        c3_ok = q0 == q1 and q0 != ""; checks.append(("问句逐字", c3_ok, "" if c3_ok else f"A0={q0} | A1={q1}"))
        c4_ok = t0 == t1; checks.append(("求解目标", c4_ok, "" if c4_ok else f"{t0} vs {t1}"))
        c5_ok = o0 == o1; checks.append(("关系词序列", c5_ok, "" if c5_ok else f"{o0} vs {o1}"))
        c6_ok = not leak; checks.append(("答案未泄露", c6_ok, "" if c6_ok else "A1 新增了答案数字"))
        ok = all(x[1] for x in checks)
        if not ok:
            bad += 1
        dch = len(a1) - len(a0)
        out.append(dict(题号=q,
                        数值="✓" if c1_ok else "✗",
                        中文数字="✓" if c2_ok else "✗",
                        问句="✓" if c3_ok else "✗",
                        目标="✓" if c4_ok else "✗",
                        关系词=("✓" if c5_ok else "人工"),
                        答案="✓" if c6_ok else "✗",
                        强度=d["A1"]["改写强度"],
                        A0字数=len(a0), A1字数=len(a1), Δ字数=dch,
                        长度变化=f"{dch / max(1, len(a0)):+.0%}",
                        结论="通过" if ok else "退回",
                        备注="; ".join(f"{n}:{m}" for n, _, m in checks if m)))
    with io.open(OUT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader(); w.writerows(out)
    print("checked", len(out), "pass", len(out) - bad, "fail", bad)
    for r in out:
        if r["结论"] != "通过":
            print("  FAIL", r["题号"], r["备注"])
    over = [r["题号"] for r in out if r["Δ字数"] / max(1, r["A0字数"]) > 0.4]
    print("A1 超长>40%:", over or "无")


if __name__ == "__main__":
    main()
