# -*- coding: utf-8 -*-
"""W1 数学定义审计：逐题实测计算节点数（受控题库 v2 / 等长L400）。

节点判定（与 07_rdag/D_B复核表_说明.md 判据一致）：
  1 句运算叙述 = 1 个计算节点（add / sub / mul / div 各算 1 次运算）；
  连续同种运算合并为一步：题库模板每句都是单一运算，天然 1 句 = 1 步；
  常数不作为独立操作数；"随后数量没有变化。"= 没有发生运算 = 0 个节点；
  B>1 时问句"最后这 B 个仓库里一共有多少个零件？"必须把 B 个末端结果相加 = 1 个合并节点。
实测节点数 = Σ每支实际运算句数 + (1 if B>1 else 0)
"""
import csv
import os
import re
import sys
import json

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))   # D:\Research
OUTDIR = os.path.join(ROOT, "08_审计", "_证据")

BANK_V2 = os.path.join(ROOT, "04_templates", "受控实验题库_v2.csv")
BANK_L400 = os.path.join(ROOT, "04_templates", "受控实验题库_等长L400.csv")


def read_csv_any(path):
    """utf-8-sig 读不了就退回 gbk（两套编码都要能读）。"""
    last = None
    for enc in ("utf-8-sig", "gbk"):
        try:
            with open(path, "r", encoding=enc, newline="") as f:
                return list(csv.DictReader(f)), enc
        except UnicodeDecodeError as e:
            last = e
    raise last


RE_START = re.compile(r"^(甲|乙|丙)仓库开始时(?:有)?\s*(\d+)\s*个零件")
RE_ADD = re.compile(r"随后该仓库又运来\s*(\d+)\s*个")
RE_SUB = re.compile(r"随后该仓库用掉了\s*(\d+)\s*个")
RE_MUL = re.compile(r"随后该仓库的数量变为当前数量的\s*(\d+)\s*倍")
RE_DIV = re.compile(r"随后该仓库把当前零件平均分成\s*(\d+)\s*份")
RE_DEAD = re.compile(r"随后数量没有变化")


def parse_row(text):
    """把题面解析成 [(起始值, [(op, x, 原句), ...]), ...]；返回 (branches, 死句list)"""
    sents = [s for s in text.split("。") if s.strip()]
    branches = []
    dead = []
    cur = None
    for s in sents:
        s = s.strip()
        m = RE_START.match(s)
        if m:
            cur = (int(m.group(2)), [])
            branches.append(cur)
            continue
        m = RE_ADD.search(s)
        if m:
            cur[1].append(("add", int(m.group(1)), s))
            continue
        m = RE_SUB.search(s)
        if m:
            cur[1].append(("sub", int(m.group(1)), s))
            continue
        m = RE_MUL.search(s)
        if m:
            cur[1].append(("mul", int(m.group(1)), s))
            continue
        m = RE_DIV.search(s)
        if m:
            cur[1].append(("div", int(m.group(1)), s))
            continue
        if RE_DEAD.search(s):
            dead.append(s)
            continue
        # 问句
    return branches, dead


def eval_chain(start, ops):
    q = start
    trace = [q]
    ok = True
    for op, x, _ in ops:
        if op == "add":
            q = q + x
        elif op == "sub":
            q = q - x
        elif op == "mul":
            q = q * x
        elif op == "div":
            if x == 0 or q % x != 0:
                ok = False
            q = q // x if x else None
        trace.append(q)
    return q, trace, ok


def instrument_dead_ops(bank_rows):
    """重放原始生成器随机流，定位每题哪个计划运算无解 -> {题号: [(op名, q), ...]}。

    旧版 build_one 对无解运算是"同一 op 同一 q 重试 20 次 -> 追加死句"，
    这里把 OPS 包一层，只记录新出现的 (op, q) 失败对；不改随机流。
    """
    import random
    sys.path.insert(0, HERE)
    import gen_problems_orig as G
    rng = random.Random(20261125)
    detail = {}       # 题号 -> [(op名, q), ...]（一个元素 = 一个被死句顶掉的计算步）
    cur = [None]
    orig = G.OPS[:]
    run = {"key": None, "n": 0}      # 连续相同的失败调用；旧版对每个失败步重试 20 次

    def flush():
        if run["key"] is not None:
            detail.setdefault(cur[0], []).extend([run["key"]] * (run["n"] // 20))
            run["key"], run["n"] = None, 0

    def wrap(f):
        def g(q, _rng):
            nq, s = f(q, _rng)
            if nq is None:
                key = (f.__name__, q)
                if run["key"] == key:
                    run["n"] += 1
                else:
                    flush()
                    run["key"], run["n"] = key, 1
            else:
                flush()
            return nq, s
        return g

    G.OPS = [wrap(f) for f in orig]
    try:
        for r in bank_rows:
            flush()                    # 先结算上一题末尾的失败 run，再切题号
            cur[0] = r["题号"].strip()
            G.build_one(int(r["D_depth"]), int(r["B_branch"]), rng)
        flush()
    finally:
        G.OPS = orig
    return detail


def analyse(rows, tag, dead_detail=None):
    out = []
    for r in rows:
        pid = r["题号"].strip()
        D = int(r["D_depth"])
        B = int(r["B_branch"])
        ncol = int(r["n_steps"])
        ncore = int(r["n_steps_core"]) if r.get("n_steps_core") not in (None, "") else None
        branches, dead = parse_row(r["题目文本"])
        per_branch = [len(b[1]) for b in branches]
        actual_core = sum(per_branch)
        merge = 1 if B > 1 else 0
        actual = actual_core + merge
        finals = []
        traces = []
        eval_ok = True
        for start, ops in branches:
            q, tr, ok = eval_chain(start, ops)
            finals.append(q)
            traces.append(tr)
            eval_ok = eval_ok and ok
        calc_ans = sum(finals) if B > 1 else (finals[0] if finals else None)
        exp = r.get("expect_ans", "")
        exp_ok = (str(calc_ans) == str(exp).strip())
        formula = D * B + (1 if B > 1 else 0)
        formula_core = D * B
        consistent = (actual == ncol)
        dd = (dead_detail or {}).get(pid, [])
        cnt = {}
        for n, q in dd:
            cnt[(n, q)] = cnt.get((n, q), 0) + 1
        reason = "; ".join(
            "%s 在 q=%d 下无解%s" % (n, q, (" ×%d" % c) if c > 1 else "")
            for (n, q), c in cnt.items()) if cnt else ""
        out.append(dict(
            题号=pid, D=D, B=B, n_steps列=ncol, n_steps_core列=ncore,
            Dxb=formula_core, Dxb_merge=formula,
            实测节点数=actual, 实测核心=actual_core, 合并节点=merge,
            列减实测=ncol - actual,
            是否一致="是" if consistent else "否",
            每支实测="/".join(str(x) for x in per_branch),
            每支设计="/".join([str(D)] * len(per_branch)),
            无变化句数=len(dead), 反例原因=reason,
            分支末端=",".join(str(x) for x in finals),
            expect_ans列=str(exp).strip(), 末端重算=calc_ans,
            expect一致="是" if exp_ok else "否",
            n_steps_eq_formula="是" if ncol == formula else "否",
            n_steps_eq_core="是" if ncol == formula_core else "否",
            题面=r["题目文本"],
        ))
    return out


def verify_generator(bank_rows):
    """用原始 gen_problems.py 的 build_one 重放随机流，逐题比对题面/特征。"""
    sys.path.insert(0, os.path.join(HERE))
    import importlib
    import gen_problems_orig as G
    import random
    rng = random.Random(20261125)
    mism = []
    feats_mism = []
    for idx, r in enumerate(bank_rows):
        D = int(r["D_depth"]); B = int(r["B_branch"])
        q, f = G.build_one(D, B, rng)
        if q != r["题目文本"]:
            mism.append(r["题号"])
            continue
        for key in ("D_depth", "B_branch", "n_steps", "n_steps_core", "q_chars", "expect_ans"):
            if str(f[key]) != str(r[key]).strip():
                feats_mism.append((r["题号"], key, f[key], r[key]))
    return mism, feats_mism


def verify_strict(path=None):
    """校验改后的 05_code/gen_problems.py 生成的严格版题库（任务5）。"""
    path = path or os.path.join(ROOT, "04_templates", "_gen_strict_test.csv")
    rows, enc = read_csv_any(path)
    v2, _ = read_csv_any(BANK_V2)
    res = analyse(rows, "strict")
    changed = [r["题号"] for r, x in zip(rows, v2) if r["题目文本"] != x["题目文本"]]
    return dict(enc=enc, n=len(res),
                bad=[(r["题号"], r["n_steps列"], r["实测节点数"])
                     for r in res if r["是否一致"] != "是"],
                dead=[r["题号"] for r in res if r["无变化句数"] > 0],
                form=[r["题号"] for r in res if r["n_steps_eq_formula"] != "是"],
                exp=[r["题号"] for r in res if r["expect一致"] != "是"],
                changed=changed, first_changed=changed[0] if changed else None,
                keep_head=all(r["题目文本"] == x["题目文本"] for r, x in zip(rows[:31], v2[:31])),
                dist_same=[int(r["n_steps"]) for r in rows] == [int(x["n_steps"]) for x in v2])


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    rows_v2, enc_v2 = read_csv_any(BANK_V2)
    print("v2 编码:", enc_v2, "行数:", len(rows_v2))
    dead_detail = instrument_dead_ops(rows_v2)
    res = analyse(rows_v2, "v2", dead_detail)
    # umlaut-free variable names for CSV
    fieldnames = ["题号", "D", "B", "n_steps列", "n_steps_core列", "Dxb", "Dxb_merge",
                  "实测节点数", "实测核心", "合并节点", "列减实测", "是否一致",
                  "每支实测", "每支设计", "无变化句数", "反例原因", "分支末端",
                  "expect_ans列", "末端重算", "expect一致",
                  "n_steps_eq_formula", "n_steps_eq_core", "题面"]
    out_csv = os.path.join(OUTDIR, "W1_75题节点核对.csv")
    with open(out_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in res:
            w.writerow({k: r[k] for k in fieldnames})
    print("写出:", out_csv)

    # ---- 统计 ----
    bad = [r for r in res if r["是否一致"] != "是"]
    holes = [r for r in res if r["无变化句数"] > 0]
    bad_exp = [r for r in res if r["expect一致"] != "是"]
    print("\n=== 汇总 ===")
    print("总题数:", len(res))
    print("n_steps列 == D×B+[B>1] 的题数:", sum(1 for r in res if r["n_steps_eq_formula"] == "是"))
    print("n_steps列 == D×B 的题数:", sum(1 for r in res if r["n_steps_eq_core"] == "是"))
    print("n_steps列 == 实测节点数 的题数:", len(res) - len(bad))
    print("反例(实测≠n_steps列):", len(bad))
    for r in bad:
        print("   ", r["题号"], "D=%d B=%d" % (r["D"], r["B"]),
              "n_steps列=%d 实测=%d 每支实测=%s 无变化句数=%d 末端=%s"
              % (r["n_steps列"], r["实测节点数"], r["每支实测"], r["无变化句数"], r["分支末端"]))
    print("含'随后数量没有变化。'的题:", len(holes), [r["题号"] for r in holes])
    print("expect_ans 重算不一致:", bad_exp)

    # 公式行（n_steps列 == D×B+[B>1] 恒成立？）
    print("\n每格(D,B) n_steps列 取值:", sorted({(r["D"], r["B"], r["n_steps列"]) for r in res}))
    print("每格(D,B) 实测节点数 取值:", sorted({(r["D"], r["B"], r["实测节点数"]) for r in res}))

    # ---- 生成器重放验证 ----
    print("\n=== 生成器重放（原始 gen_problems.py build_one, seed=20261125）===")
    mism, feats_mism = verify_generator(rows_v2)
    print("题面文本完全一致:", len(rows_v2) - len(mism), "/", len(rows_v2), "不一致:", mism)
    print("特征列不一致:", feats_mism[:20], "共", len(feats_mism))

    # ---- 等长版抽查 ----
    print("\n=== 等长L400 抽查 ===")
    rows_l, enc_l = read_csv_any(BANK_L400)
    print("L400 编码:", enc_l, "行数:", len(rows_l), "列数:", len(rows_l[0]))
    key_l = {r["题号"].strip(): r for r in rows_l}
    diff = []
    for r in rows_v2:
        o = key_l.get(r["题号"].strip())
        if o is None:
            diff.append((r["题号"], "缺行"))
            continue
        for k in ("D_depth", "B_branch", "n_steps", "n_steps_core", "q_chars", "expect_ans"):
            if str(o.get(k, "")).strip() != str(r[k]).strip():
                diff.append((r["题号"], k, o.get(k), r[k]))
    print("L400 与 v2 结构列差异:", diff[:10], "共", len(diff))
    # L400 题面去掉填充后是否仍含原题面
    missing = [r["题号"] for r in rows_v2
               if r["题目文本"] not in key_l[r["题号"].strip()]["题目文本"]]
    print("L400 题面包含 v2 原题面的题数:", len(rows_v2) - len(missing), "/", len(rows_v2),
          "缺失:", missing)
    # 对 L400 单独重新数节点，确认节点数不变
    res_l = analyse(rows_l, "L400")
    bad_l = [r for r in res_l if r["实测节点数"] != next(x["实测节点数"] for x in res if x["题号"] == r["题号"])]
    print("L400 重数节点数与 v2 不一致:", [(r["题号"], r["实测节点数"]) for r in bad_l])
    print("L400 n_steps列 == v2 n_steps列:", all(
        next(x["n_steps列"] for x in res if x["题号"] == r["题号"]) == r["n_steps列"] for r in res_l))

    # ---- 严格版生成器验证（任务5）----
    print("\n=== 改后 gen_problems.py 生成 _gen_strict_test.csv 验证 ===")
    st = verify_strict()
    print("编码:", st["enc"], "行数:", st["n"])
    print("n_steps列 != 实测节点数:", st["bad"])
    print("死句题:", st["dead"])
    print("n_steps列 != D×B+[B>1]:", st["form"])
    print("expect_ans 重算不符:", st["exp"])
    print("与 v2 题面不同的题数:", len(st["changed"]), "首题:", st["first_changed"],
          "S001–S031 全部不变:", st["keep_head"],
          "n_steps 分布与 v2 相同:", st["dist_same"])

    # 机器可读摘要
    summary = {
        "n_rows": len(res),
        "n_steps_eq_formula": sum(1 for r in res if r["n_steps_eq_formula"] == "是"),
        "n_steps_eq_core": sum(1 for r in res if r["n_steps_eq_core"] == "是"),
        "n_steps_eq_actual": len(res) - len(bad),
        "mismatch": [
            {"题号": r["题号"], "D": r["D"], "B": r["B"], "n_steps": r["n_steps列"],
             "actual": r["实测节点数"], "per_branch": r["每支实测"],
             "dead": r["无变化句数"], "reason": r["反例原因"], "finals": r["分支末端"]}
            for r in bad],
        "holes": [{"题号": r["题号"], "dead": r["无变化句数"], "per_branch": r["每支实测"],
                   "D": r["D"], "B": r["B"]} for r in holes],
        "gen_text_mismatch": mism,
        "gen_feat_mismatch": feats_mism,
        "strict_regen": {k: st[k] for k in ("n", "bad", "dead", "form", "exp",
                                           "first_changed", "keep_head", "dist_same")},
        "strict_changed_rows": st["changed"],
    }
    with open(os.path.join(HERE, "_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    print("\nsummary -> _summary.json")


if __name__ == "__main__":
    main()
