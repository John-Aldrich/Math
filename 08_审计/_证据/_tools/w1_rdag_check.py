# -*- coding: utf-8 -*-
"""W1 附：核对 05_code/rdag.py 的 B 算法（单层最大节点数）与设计 B 是否等价。

做法：
  1) 用 w1_analyze 的题面解析，按题面反推每题"规范参考解"（每题 B×D 条算式 + B>1 时 1 条汇总）。
  2) 走 rdag.py 的真实管线：parse_tagged() -> build_dag()，取 depth/width。
     同时跑 conservative=False（默认，按数值匹配）与 conservative=True（题干出现过的数不当中间结果）。
  3) 两个合成反例说明"单层最大节点数"与"单次合并的分支数"一般不等价。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import w1_analyze as W          # 同目录
import rdag_copy as R

ROOT = W.ROOT
BANK = os.path.join(ROOT, "04_templates", "受控实验题库_v2.csv")

SYM = {"add": "+", "sub": "-", "mul": "*", "div": "/"}


def solve_steps(branches):
    steps = []
    finals = []
    for bi, (start, ops) in enumerate(branches):
        q = start
        for op, x, _ in ops:
            nq, _, ok = W.eval_chain(q, [(op, x, "")])
            assert ok, (bi, op, x, q)
            steps.append((f"{q} {SYM[op]} {x}", nq, [q, x], bi))
            q = nq
        finals.append(q)
    return steps, finals


def answer_text(steps, finals, B):
    lines = ["<<%s=%s>>" % (e, r) for e, r, _, _ in steps]
    if B > 1:
        lines.append("<<%s=%s>>" % (" + ".join(str(v) for v in finals), sum(finals)))
    return "\n".join(lines)


def run(mode):
    rows, _ = W.read_csv_any(BANK)
    recs = []
    for r in rows:
        pid = r["题号"].strip()
        D = int(r["D_depth"]); B = int(r["B_branch"])
        branches, _ = W.parse_row(r["题目文本"])
        steps, finals = solve_steps(branches)
        parsed, _ = R.parse_tagged(answer_text(steps, finals, B))
        dag = R.build_dag(parsed, [r["题目文本"]], conservative=mode)
        recs.append(dict(pid=pid, D=D, B=B,
                         n_con=len(steps) + (1 if B > 1 else 0), n_parse=len(parsed),
                         depth=dag["depth"], width=dag["width"], amb=dag["n_amb"]))
    return recs


def report(tag, recs):
    bad_parse = [x for x in recs if x["n_parse"] != x["n_con"]]
    bad_w = [x for x in recs if x["width"] != x["B"]]
    bad_d = [x for x in recs if x["depth"] != x["D"] + (1 if x["B"] > 1 else 0)]
    print("=== rdag.py 75 题规范解批量核对（conservative=%s）===" % tag)
    print("解析步数 != 构造步数的题:", [(x["pid"], x["n_parse"], x["n_con"]) for x in bad_parse])
    print("width == 设计 B 的题数: %d/%d" % (len(recs) - len(bad_w), len(recs)),
          "反例:", [(x["pid"], "rdag_B=%d" % x["width"], "设计B=%d" % x["B"]) for x in bad_w])
    print("depth == 设计 D+[B>1] 的题数: %d/%d" % (len(recs) - len(bad_d), len(recs)),
          "反例:", [(x["pid"], "rdag_D=%d" % x["depth"], "设计D=%d" % x["D"],
                     "B=%d" % x["B"]) for x in bad_d])
    print("数值匹配歧义(amb>0)的题:", [(x["pid"], x["amb"]) for x in recs if x["amb"] > 0])
    print()
    return bad_w, bad_d


def main():
    rows, _ = W.read_csv_any(BANK)
    recs0 = run(False)
    bad_w0, bad_d0 = report("False(默认)", recs0)
    recs1 = run(True)
    bad_w1, bad_d1 = report("True", recs1)

    # 失败归因：与"死句"题号交集（库内 9 题有『随后数量没有变化』）
    holes = {r["题号"] for r in rows if "数量没有变化" in r["题目文本"]}
    print("depth 失败且属于死句题(=实测步数<D，题库自身问题):",
          [x["pid"] for x in bad_d0 if x["pid"] in holes])
    print("depth 失败但死句无关(=rdag 数值幽灵边):",
          [x["pid"] for x in bad_d0 if x["pid"] not in holes])
    print("width 失败题号:", [x["pid"] for x in bad_w0], "是否死句题:", [x["pid"] in holes for x in bad_w0])
    print()

    # 端到端展示 2 道题
    by = {r["题号"].strip(): r for r in rows}
    for pid in ["S037", "S031"]:
        r = by[pid]
        D = int(r["D_depth"]); B = int(r["B_branch"])
        branches, _ = W.parse_row(r["题目文本"])
        steps, finals = solve_steps(branches)
        parsed, _ = R.parse_tagged(answer_text(steps, finals, B))
        dag = R.build_dag(parsed, [r["题目文本"]], conservative=True)
        print("---", pid, "设计 D=%d B=%d（conservative=True）" % (D, B))
        for i, s in enumerate(parsed, 1):
            print("    S%-2d L%d  %-24s = %-8g deps=%s"
                  % (i, dag["layer"][i - 1], s["expr"], s["result"], dag["deps"][i - 1]))
        print("  rdag depth=%d width=%d  (期望 depth=%d width=%d)"
              % (dag["depth"], dag["width"], D + (1 if B > 1 else 0), B))
        print()

    print("=== 合成反例：width(单层最大节点数) ≠ 定义 B(单次合并的分支数) ===")
    steps = [
        {"expr": "2*3", "result": 6, "operands": [2, 3]},
        {"expr": "4*5", "result": 20, "operands": [4, 5]},
        {"expr": "6+20", "result": 26, "operands": [6, 20]},
        {"expr": "7*8", "result": 56, "operands": [7, 8]},
        {"expr": "9*10", "result": 90, "operands": [9, 10]},
        {"expr": "56+90", "result": 146, "operands": [56, 90]},
    ]
    d = R.build_dag(steps, [])
    print("反例1 layers=%s depth=%d width=%d -> rdag B=%d；定义 B=2（高估）"
          % (d["layer"], d["depth"], d["width"], d["width"]))
    steps = [
        {"expr": "2*3", "result": 6, "operands": [2, 3]},
        {"expr": "6*4", "result": 24, "operands": [6, 4]},
        {"expr": "24-5", "result": 19, "operands": [24, 5]},
        {"expr": "6+24+19", "result": 49, "operands": [6, 24, 19]},
    ]
    d = R.build_dag(steps, [])
    print("反例2 layers=%s depth=%d width=%d -> rdag B=%d；定义 B=3（低估）"
          % (d["layer"], d["depth"], d["width"], d["width"]))


if __name__ == "__main__":
    main()
