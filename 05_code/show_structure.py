# -*- coding: utf-8 -*-
"""show_structure.py —— 展示 GSM8K 题目的"结构特征"是怎么从参考答案里反解出来的。

用法：
  python show_structure.py --uid 7485      # 详细展示一道题（含 ASCII 依赖图）
  python show_structure.py --audit 8       # 随机抽 8 道，紧凑打印，人工核对用
  python show_structure.py --stats         # 全量统计（标注覆盖率、误连风险指标）
"""
import argparse, json, os, random, re, sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "02_datasets", "gsm8k_zh", "GSM8K_zh.json")

def to_num(s):
    try:
        return round(float(s), 6)
    except Exception:
        return None

def parse(answer_en, keep_text=False):
    """把参考答案切成步骤 + 建依赖图。返回 (steps, edges)"""
    steps = []
    for line in (answer_en or "").split("\n"):
        line = line.strip()
        if not line or line.startswith("####") or "=" not in line:
            continue
        i = line.rfind("=")
        lhs, rhs = line[:i], line[i + 1:]
        m = re.search(r"-?\d[\d,\.]*", rhs)
        if not m:
            continue
        val = m.group(0).replace(",", "").rstrip(".")
        nums = [n.replace(",", "").rstrip(".") for n in re.findall(r"-?\d[\d,\.]*", lhs)]
        nums = [n for n in nums if n.strip(".") != ""]
        if len(nums) < 2:
            continue
        steps.append({
            "line": line,
            "lhs": lhs.strip()[-60:],
            "val": val,
            "num": to_num(val),
            "nums": nums,
            "annotated": "<<" in line,
        })
    produced, edges = {}, []
    for idx, s in enumerate(steps):
        for n in s["nums"]:
            v = to_num(n)
            if v is not None and v in produced and produced[v] < idx:
                edges.append((produced[v], idx, v))
        if s["num"] is not None:
            produced.setdefault(s["num"], idx)
    return steps, sorted(set((a, b) for a, b, _ in edges))

def metrics(steps, edges):
    n = len(steps)
    adj = defaultdict(list)
    for a, b in edges:
        adj[a].append(b)
    depth = [1] * n
    for i in range(n):
        for j in adj[i]:
            if depth[i] + 1 > depth[j]:
                depth[j] = depth[i] + 1
    lv = defaultdict(int)
    for i in range(n):
        lv[depth[i]] += 1
    return {"n_steps": n, "depth": max(depth) if n else 0, "width": max(lv.values()) if lv else 0}

def draw(steps, edges):
    n = len(steps)
    adj = defaultdict(list); indeg = [0] * n
    for a, b in edges:
        adj[a].append(b); indeg[b] += 1
    lvl = [0] * n
    changed = True
    for _ in range(n):
        for a, b in edges:
            if lvl[a] + 1 > lvl[b]:
                lvl[b] = lvl[a] + 1
    by = defaultdict(list)
    for i in range(n):
        by[lvl[i]].append(i)
    out = []
    for L in sorted(by):
        out.append("   " + "   ".join("[s%d]" % (i + 1) for i in by[L]))
    return "\n".join(out)

def load():
    return json.load(open(SRC, encoding="utf-8"))

def detail(uid):
    data = load(); d = data[uid]
    steps, edges = parse(d["answer"], True)
    mt = metrics(steps, edges)
    print("=" * 78)
    print("uid =", uid, "  n_steps =", mt["n_steps"], " depth =", mt["depth"], " width =", mt["width"])
    print("-" * 78)
    print("【题目】", d["question_zh"][:200])
    print("-" * 78)
    print("【参考答案（英文原文，每行一步）】")
    for i, s in enumerate(steps):
        tag = "<<标注>>" if s["annotated"] else "纯文字  "
        print("  s%d %s %s" % (i + 1, tag, s["line"][:110]))
    print("-" * 78)
    print("【解析出的步骤】")
    for i, s in enumerate(steps):
        print("  s%d: 算子 %-28s -> 结果 %s" % (i + 1, str(s["nums"])[:28], s["val"]))
    print("-" * 78)
    print("【依赖边】", ", ".join("s%d->s%d" % (a + 1, b + 1) for a, b in edges) or "无（全并行）")
    print("【分层】")
    print(draw(steps, edges))
    print("-" * 78)
    print("解读：depth = 最长链 = %d；width = 同层最多并行 = %d" % (mt["depth"], mt["width"]))

def audit(k, seed=2026):
    data = load()
    rnd = random.Random(seed)
    idxs = rnd.sample(range(len(data)), k)
    for uid in idxs:
        d = data[uid]
        steps, edges = parse(d["answer"], True)
        mt = metrics(steps, edges)
        print("=" * 78)
        print("uid=%d  n_steps=%d depth=%d width=%d" % (uid, mt["n_steps"], mt["depth"], mt["width"]))
        print("题:", d["question_zh"][:120])
        for i, s in enumerate(steps):
            print("  s%d(%s): %s" % (i + 1, "A" if s["annotated"] else "-", s["line"][:95]))
        print("  边:", ", ".join("s%d->s%d" % (a + 1, b + 1) for a, b in edges) or "无")

def stats():
    data = load()
    tot = ann_tot = plain_tot = 0
    small_edges = 0; all_edges = 0
    any_ann = 0; n_ok = 0
    for d in data:
        q = (d.get("question_zh") or "").strip()
        if not q:
            continue
        steps, edges = parse(d.get("answer", ""))
        if not steps:
            continue
        n_ok += 1
        tot += len(steps)
        ann_tot += sum(1 for s in steps if s["annotated"])
        plain_tot += sum(1 for s in steps if not s["annotated"])
        if any(s["annotated"] for s in steps):
            any_ann += 1
        all_edges += len(edges)
        for a, b in edges:
            v = steps[a]["num"]
            if v is not None and abs(v) <= 10:
                small_edges += 1
    print("可解析题目:", n_ok)
    print("总步数:", tot, " 其中 <<>> 标注的步:", ann_tot, "(%.1f%%)" % (100 * ann_tot / tot),
          " 纯文字推出来的步:", plain_tot, "(%.1f%%)" % (100 * plain_tot / tot))
    print("至少含一个 <<>> 标注的题: %d (%.1f%%)" % (any_ann, 100 * any_ann / n_ok))
    print("依赖边总数:", all_edges, " 其中引用的结果值 ≤10 的:", small_edges,
          "(%.1f%%，这些最可能是巧合误连)" % (100 * small_edges / max(all_edges, 1)))

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--uid", type=int)
    ap.add_argument("--audit", type=int, default=0)
    ap.add_argument("--stats", action="store_true")
    a = ap.parse_args()
    if a.uid is not None:
        detail(a.uid)
    elif a.audit:
        audit(a.audit)
    elif a.stats:
        stats()
