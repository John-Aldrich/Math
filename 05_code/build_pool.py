# -*- coding: utf-8 -*-
"""
build_pool.py —— 从 GSM8K_zh 构建"带结构特征的题库"
输出:
  04_templates/题库_全量_1319题_带结构特征.csv    (全量测试集 + 自动结构特征)
  04_templates/题库_候选60题.csv                  (按步数分层抽样的实验题库，含待标注空列)

自动结构特征说明（对应论文"操作化定义"）:
  n_steps    : 参考答案中 <<..>> 的计算步数（= 解题必须完成的最小计算步数）
  depth      : 把每一步看成一个节点、若该步用到之前某步的结果就连边，
               得到计算 DAG；depth = 最长依赖链长度（= "嵌套深度"）
  width      : 同一层级最大并行节点数（= 最大并行度）
  chain_cnt  : DAG 中节点数=n_steps
用法: python build_pool.py
"""
import json, re, os, csv
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "02_datasets", "gsm8k_zh", "GSM8K_zh.json")
OUT_DIR = os.path.join(ROOT, "04_templates")
os.makedirs(OUT_DIR, exist_ok=True)

def to_num(s):
    try:
        return round(float(s), 6)
    except Exception:
        return None

def parse_steps(answer_en):
    """把参考答案切成步骤：一行一句 = 一步（GSM8K 的书写惯例），
    并提取每步的"结果值"与"算子"，据此建立依赖边。
    兼容两种情况：<<表达式=结果>> 标注，和纯文字里写的 "a*b = c"。"""
    eqs = []
    for line in (answer_en or "").split("\n"):
        line = line.strip()
        if not line or line.startswith("####") or "=" not in line:
            continue
        # 取最后一个等号：右边第一个数字就是这步的结果
        i = line.rfind("=")
        lhs, rhs = line[:i], line[i+1:]
        m = re.search(r"-?\d[\d,\.]*", rhs)
        if not m:
            continue
        val = m.group(0).replace(",", "").rstrip(".")
        nums = [n.replace(",", "") for n in re.findall(r"-?\d[\d,\.]*", lhs)]
        nums = [n.rstrip(".") for n in nums if n.strip(".") != ""]
        if len(nums) < 2:      # 左式至少要有两个数才算一次运算
            continue
        eqs.append({"val": val, "num": to_num(val), "nums": nums})
    produced = {}
    edges = []
    for idx, e in enumerate(eqs):
        for n in e["nums"]:
            v = to_num(n)
            if v is not None and v in produced and produced[v] < idx:
                edges.append((produced[v], idx))
        if e["num"] is not None:
            produced.setdefault(e["num"], idx)
    n = len(eqs)
    adj = defaultdict(list)
    for a, b in set(edges):
        adj[a].append(b)
    depth = [1] * n
    for i in range(n):
        for j in adj[i]:
            if depth[i] + 1 > depth[j]:
                depth[j] = depth[i] + 1
    level_cnt = defaultdict(int)
    for i in range(n):
        level_cnt[depth[i]] += 1
    return {"n_steps": n, "depth": max(depth) if n else 0,
            "width": max(level_cnt.values()) if level_cnt else 0,
            "n_edges": len(set(edges))}

def main():
    data = json.load(open(SRC, encoding="utf-8"))
    rows = []
    for i, d in enumerate(data):
        q = (d.get("question_zh") or "").strip()
        if not q:
            continue
        f = parse_steps(d.get("answer", ""))
        rows.append({
            "uid": i,
            "split": d.get("split", ""),
            "question_zh": q,
            "answer_only": d.get("answer_only", ""),
            "n_steps": f["n_steps"],
            "depth": f["depth"],
            "width": f["width"],
            "n_edges": f["n_edges"],
            "q_chars": len(q),
            "q_numbers": len(re.findall(r"\d+(?:\.\d+)?", q)),
        })
    test = [r for r in rows if r["split"] == "test"]
    print("test 题数:", len(test))

    cols = ["uid", "split", "question_zh", "answer_only", "n_steps", "depth",
            "width", "n_edges", "q_chars", "q_numbers"]
    path_all = os.path.join(OUT_DIR, "题库_全量_1319题_带结构特征.csv")
    with open(path_all, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
    print("写出:", path_all, len(rows))

    # 分层抽样: 步数 2, 3, 4, 5, >=6 各取 12 题（优先选 depth<n_steps 的"有并行结构"的题，增加结构变异）
    import random
    random.seed(2026)
    buckets = defaultdict(list)
    for r in test:
        b = min(r["n_steps"], 6)
        if b >= 2:
            buckets[b].append(r)
    picked = []
    for b in sorted(buckets):
        cand = sorted(buckets[b], key=lambda r: (-(r["n_steps"] - r["depth"]), r["uid"]))
        picked += cand[:12]
    picked.sort(key=lambda r: (r["n_steps"], r["uid"]))
    extra_cols = ["题号", "最少步数_人工", "嵌套深度_人工", "是否有干扰信息",
                  "token_1", "token_2", "token_3", "token_4", "token_5",
                  "中位数token", "是否答对", "模型实际推理步数"]
    path_pick = os.path.join(OUT_DIR, "题库_候选60题.csv")
    with open(path_pick, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols + extra_cols)
        w.writeheader()
        for k, r in enumerate(picked, 1):
            row = dict(r); row["题号"] = f"P{k:03d}"
            for c in extra_cols[1:]:
                row[c] = ""
            w.writerow(row)
    print("写出:", path_pick, len(picked))
    from collections import Counter
    print("步数分布:", dict(sorted(Counter(r["n_steps"] for r in picked).items())))

if __name__ == "__main__":
    main()