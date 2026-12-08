#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_bank.py - health check for the question banks and the GSM8K_zh source.

Console output is English (safe on any code page); the report file is Chinese.

Usage:
  python check_bank.py                 # all banks in 04_templates + source audit
  python check_bank.py --list
  python check_bank.py --bank 3        # one bank (number from --list)
  python check_bank.py --out 06_results\report.md --max-rows 200
"""

import os
import sys
import io
import csv
import re
import json
import glob
import datetime
import argparse
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TPL = os.path.join(ROOT, "04_templates")
SRC = os.path.join(ROOT, "02_datasets", "gsm8k_zh", "GSM8K_zh.json")
DEF_OUT = os.path.join(ROOT, "08_题库答案体检报告.md")

TRUTH_KEYS = ("expect_ans", "answer_only", "正确答案", "答案", "answer", "ground_truth", "gt")
Q_KEYS = ("题目文本", "question_zh", "question")
D_KEYS = ("depth", "D_depth", "嵌套深度_人工")
B_KEYS = ("width", "B_branch", "广度")
S_KEYS = ("n_steps", "最少步数_人工")

NUM_RE = re.compile(r"\d+(?:[.,]\d+)?(?:/\d+)?")
ZH_FRAC_RE = re.compile(r"([\d.零一二三四五六七八九十百两]+)分之([\d.零一二三四五六七八九十百两]+)")
CN = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
      "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}

SERIOUS = ("答案为空", "答案与GSM8K源不一致", "中文题干为空", "题干重复",
           "题号重复", "找不到题目列", "找不到答案列")
SUSPICIOUS = ("分数线倒写",)
HINT = ("数字不一致（多为误报）", "分数在中文里表述不同")


def cn2num(s):
    s = (s or "").strip()
    if not s:
        return None
    if s in CN:
        return CN[s]
    if re.match(r"^[\d.]+$", s):
        try:
            return float(s)
        except ValueError:
            return None
    if all(ch in CN or ch == "十" for ch in s):
        total, cur = 0, 0
        for ch in s:
            if ch == "十":
                cur = (cur or 1) * 10
                total += cur
                cur = 0
            else:
                cur = CN.get(ch, 0)
        return total + cur
    return None


def ascii_label(name):
    return re.sub(r"[^\x20-\x7e]", "?", name)


def num_key(x):
    try:
        return "%g" % float(str(x).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def same_answer(a, b):
    ka, kb = num_key(a), num_key(b)
    if ka is not None and kb is not None:
        return ka == kb
    return str(a).strip() == str(b).strip()


def numbers(text):
    out = Counter()
    for m in NUM_RE.findall(text or ""):
        t = m.replace(",", "")
        if "/" in t:
            a, b = t.split("/", 1)
            try:
                out["n%g" % (float(a) / float(b))] += 1
            except (ValueError, ZeroDivisionError):
                pass
        else:
            try:
                out["n%g" % float(t)] += 1
            except ValueError:
                pass
    for a, b in ZH_FRAC_RE.findall(text or ""):
        va, vb = cn2num(a), cn2num(b)
        if va and vb:
            out["n%g" % (float(vb) / va)] += 1
    return out


def frac_pairs(text):
    out = []
    for m in NUM_RE.findall(text or ""):
        if "/" in m:
            a, b = m.replace(",", "").split("/", 1)
            try:
                out.append((float(a), float(b)))
            except ValueError:
                pass
    for a, b in ZH_FRAC_RE.findall(text or ""):
        va, vb = cn2num(a), cn2num(b)
        if va and vb:
            out.append((float(vb), float(va)))
    return out


def frac_value(p):
    try:
        return "%g" % (p[0] / p[1])
    except ZeroDivisionError:
        return None


def has_half(text):
    return "半" in (text or "")


def norm_txt(s):
    return re.sub(r"\s+", "", s or "")


def read_csv(path):
    with io.open(path, "r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.reader(fh))
    if not rows:
        return [], []
    return rows[0], rows[1:]


def pick(header, keys):
    for k in keys:
        if k in header:
            return header.index(k)
    return None


def cell(row, idx):
    if idx is None or idx >= len(row):
        return ""
    return (row[idx] or "").strip()


def audit_source():
    data = json.load(io.open(SRC, encoding="utf-8"))
    res = {"n": len(data), "dup_en": 0, "dup_zh": 0,
           "empty_zh": [], "ans_comment": [], "frac": []}
    en_seen, zh_seen = set(), set()
    for i, r in enumerate(data):
        en = (r.get("question") or "").strip()
        zh = (r.get("question_zh") or "").strip()
        ans = str(r.get("answer_only", "")).strip()
        full = r.get("answer") or ""
        split = r.get("split")
        if en in en_seen:
            res["dup_en"] += 1
        en_seen.add(en)
        if zh:
            if zh in zh_seen:
                res["dup_zh"] += 1
            zh_seen.add(zh)
        else:
            res["empty_zh"].append((i, split, en[:100], ans))
        m = re.findall(r"####\s*([^\n]+)", full)
        if m and not same_answer(ans, m[-1]):
            res["ans_comment"].append((i, split, ans, m[-1].strip()))
        zh_pairs = frac_pairs(zh)
        for p in frac_pairs(en):
            if p in zh_pairs:
                continue
            if (p[1], p[0]) in zh_pairs:
                res["frac"].append((i, split, "inverted", p, zh[:90]))
                continue
            if any(frac_value(q) == frac_value(p) for q in zh_pairs):
                continue
            v = frac_value(p)
            if v and ("n" + v) in numbers(zh):
                continue
            if v == "0.5" and has_half(zh):
                continue
            res["frac"].append((i, split, "missing", p, zh[:90]))
    return data, res


def audit_bank(path, src_index, src_prefix=None):
    header, rows = read_csv(path)
    q_i = pick(header, Q_KEYS)
    t_i = pick(header, TRUTH_KEYS)
    d_i = pick(header, D_KEYS)
    b_i = pick(header, B_KEYS)
    s_i = pick(header, S_KEYS)
    issues = []
    texts, ids = Counter(), Counter()
    n_ans = n_src = 0
    if q_i is None:
        issues.append((0, "", "找不到题目列", "现有列：" + ", ".join(header)[:120], ""))
    if t_i is None:
        issues.append((0, "", "找不到答案列", "现有列：" + ", ".join(header)[:120], ""))
    for k, r in enumerate(rows, start=2):
        q = cell(r, q_i)
        a = cell(r, t_i)
        rid = cell(r, 0)
        if not q:
            issues.append((k, rid, "中文题干为空", "", ""))
        else:
            texts[norm_txt(q)] += 1
        ids[rid] += 1
        if a:
            n_ans += 1
        else:
            issues.append((k, rid, "答案为空", "判分时只能算作没答案", q[:70]))
        key = norm_txt(q)
        src = src_index.get(key)
        if src is None and src_prefix:
            cands = src_prefix.get(key[:24]) or []
            if len(cands) == 1:
                src = cands[0]
        if src is not None:
            n_src += 1
            if not same_answer(a, src.get("answer_only")):
                issues.append((k, rid, "答案与GSM8K源不一致",
                                "题库=%s，源=%s" % (a, src.get("answer_only")), q[:70]))
            en = src.get("question") or ""
            if numbers(en) != numbers(q):
                issues.append((k, rid, "数字不一致（多为误报）",
                                "英文与中文的数字不同，需要扫一眼", q[:70]))
            zh_pairs = frac_pairs(q)
            for p in frac_pairs(en):
                if p in zh_pairs:
                    continue
                if (p[1], p[0]) in zh_pairs:
                    issues.append((k, rid, "分数线倒写",
                                   "英文 %g/%g，中文写成 %g/%g" % (p[0], p[1], p[1], p[0]),
                                   q[:70]))
                    continue
                if any(frac_value(x) == frac_value(p) for x in zh_pairs):
                    continue
                v = frac_value(p)
                if v and ("n" + v) in numbers(q):
                    continue
                if v == "0.5" and has_half(q):
                    continue
                issues.append((k, rid, "分数在中文里表述不同",
                               "英文分数 %g/%g，中文里找不到同样写法" % (p[0], p[1]), q[:70]))
    for txt, c in texts.items():
        if c > 1:
            issues.append((0, "", "题干重复", "同一题干出现 %d 次" % c, txt[:60]))
    for rid, c in ids.items():
        if c > 1 and rid:
            issues.append((0, rid, "题号重复", "出现 %d 次" % c, ""))
    struct_ok = None not in (d_i, b_i, s_i)
    struct_bad = 0
    if struct_ok:
        for r in rows:
            try:
                ns = int(float(cell(r, s_i)))
                d = int(float(cell(r, d_i)))
                b = int(float(cell(r, b_i)))
            except ValueError:
                struct_bad += 1
                continue
            if ns != d * b + (1 if b > 1 else 0):   # n_steps = D*B + [B>1]（合并节点）
                struct_bad += 1
    kinds = Counter(x[2] for x in issues)
    return {"path": path, "name": os.path.basename(path), "n": len(rows),
            "answers": n_ans, "n_src": n_src, "issues": issues, "kinds": kinds,
            "struct_ok": struct_ok, "struct_bad": struct_bad}


def count_kind(r, kinds):
    return sum(r["kinds"].get(k, 0) for k in kinds)


def list_banks():
    return [p for p in sorted(glob.glob(os.path.join(TPL, "*.csv")))
            if ".bak" not in os.path.basename(p)]


def write_report(results, src, out_path, max_rows):
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    total_rows = sum(r["n"] for r in results)
    n_serious = sum(count_kind(r, SERIOUS) for r in results)
    n_susp = sum(count_kind(r, SUSPICIOUS) for r in results)
    n_hint = sum(count_kind(r, HINT) for r in results)
    L = []
    A = L.append
    A("# 题库答案体检报告")
    A("")
    A("生成时间：%s ｜ 脚本：05_code/check_bank.py ｜ 数据源：02_datasets/gsm8k_zh/GSM8K_zh.json（%d 条）" % (now, src["n"]))
    A("")
    A("## 一、结论速览")
    A("")
    A("- 检查了 **%d 个题库**，合计 **%d 道题**。" % (len(results), total_rows))
    A("- 致命问题（答案为空 / 答案与源冲突 / 中文题干为空 / 重复）：**%d 处**。" % n_serious)
    A("- 可疑问题（分数被写成倒数）：**%d 处**。" % n_susp)
    A("- 只作提示（中英数字写法不同、分数表述不同）：%d 处，绝大多数是误报，见第五节。" % n_hint)
    A("")
    if n_serious == 0 and n_susp == 0:
        A("**判断：题库现在可以放心用。**先前发现的 uid 7653（英文 3/4 被机翻成中文 4/4）已经改正，这次没有查出新问题。")
    elif n_serious == 0:
        A("**判断：没有致命问题；有 %d 处分数写反，建议按第三节改完再跑正式实验。**" % n_susp)
    else:
        A("**判断：有 %d 处致命问题，先按第三节清单处理，再跑正式实验。**" % n_serious)
    A("")
    A("## 二、逐库结果")
    A("")
    A("| # | 题库文件 | 题数 | 有答案 | 能对上源文件 | 致命 | 可疑 | 提示 | 结构列 |")
    A("|---|---|---|---|---|---|---|---|---|")
    for i, r in enumerate(results, start=1):
        if r["struct_ok"] is None:
            struct = "缺列（自制题库正常）"
        elif r["struct_bad"]:
            struct = "齐全（%d 题 n_steps≠D×B）" % r["struct_bad"]
        else:
            struct = "齐全"
        A("| %d | %s | %d | %d | %d | %d | %d | %d | %s |" % (
            i, r["name"], r["n"], r["answers"], r["n_src"],
            count_kind(r, SERIOUS), count_kind(r, SUSPICIOUS), count_kind(r, HINT), struct))
    A("")
    A("读表提示：")
    A("")
    A("- **能对上源文件**：题干能在 GSM8K_zh.json 里按文本找到。自制题库（受控实验题库*.csv）对不上是正常的，它们不是从 GSM8K 抽的。")
    A("- **结构列**：GSM8K 真题里约 57% 的题恰好满足 n_steps = 深度 × 广度，不相等是正常的（有汇总步或支线步），这里只给个数。")
    A("")
    A("## 三、需要本人确认的题")
    A("")
    blocks = 0
    for i, r in enumerate(results, start=1):
        key = [x for x in r["issues"] if x[2] in SERIOUS or x[2] in SUSPICIOUS]
        if not key:
            continue
        blocks += 1
        A("### 3.%d %s —— %d 条" % (blocks, r["name"], len(key)))
        A("")
        A("| CSV 行号 | 题号 | 类型 | 说明 | 题干片段 |")
        A("|---|---|---|---|---|")
        for row_no, rid, kind, detail, snippet in key[:max_rows]:
            A("| %s | %s | %s | %s | %s |" % (row_no or "-", rid or "-", kind, detail,
                                              (snippet or "").replace("|", "/")))
        if len(key) > max_rows:
            A("")
            A("（还有 %d 条未列出，可调大 --max-rows 重跑。）" % (len(key) - max_rows))
        A("")
    if blocks == 0:
        A("所有题库都没有致命或可疑问题。")
        A("")
    A("## 四、只作提示的问题（不用改，但要能解释）")
    A("")
    for i, r in enumerate(results, start=1):
        hint = [x for x in r["issues"] if x[2] in HINT]
        if not hint:
            continue
        A("### 4.%d %s —— %d 条" % (i, r["name"], len(hint)))
        A("")
        A("| CSV 行号 | 题号 | 类型 | 题干片段 |")
        A("|---|---|---|---|")
        for row_no, rid, kind, detail, snippet in hint[:20]:
            A("| %s | %s | %s | %s |" % (row_no or "-", rid or "-", kind,
                                         (snippet or "").replace("|", "/")))
        if len(hint) > 20:
            A("")
            A("（共 %d 条，此处只列前 20 条。）" % len(hint))
        A("")
    A("## 五、GSM8K_zh 源数据审计")
    A("")
    A("| 检查项 | 结果 |")
    A("|---|---|")
    A("| 记录数 | %d |" % src["n"])
    A("| 英文题干重复 | %d |" % src["dup_en"])
    A("| 中文题干重复 | %d |" % src["dup_zh"])
    A("| 中文题干为空 | %d |" % len(src["empty_zh"]))
    A("| answer_only 与解答里的 #### 不一致 | %d |" % len(src["ans_comment"]))
    A("| 分数写反或丢失 | %d |" % len(src["frac"]))
    A("")
    if src["empty_zh"]:
        A("中文为空的记录：")
        A("")
        A("| 序号 | 分区 | 英文题干 | 答案 |")
        A("|---|---|---|---|")
        for i, split, en, ans in src["empty_zh"][:20]:
            A("| %d | %s | %s | %s |" % (i, split, en.replace("|", "/"), ans))
        A("")
    if src["frac"]:
        inv = [x for x in src["frac"] if x[2] == "inverted"]
        mis = [x for x in src["frac"] if x[2] != "inverted"]
        A("分数写反的记录（分子分母互换，共 %d 条）：" % len(inv))
        A("")
        A("| 序号 | 分区 | 英文分数 | 中文题干片段 |")
        A("|---|---|---|---|")
        for i, split, kind, pair, zh in inv[:20]:
            A("| %d | %s | %g/%g | %s |" % (i, split, pair[0], pair[1], zh.replace("|", "/")))
        A("")
        A("分数在中文里找不到的记录（共 %d 条，其中多数只是换了个说法）：" % len(mis))
        A("")
        A("| 序号 | 分区 | 英文分数 | 中文题干片段 |")
        A("|---|---|---|---|")
        for i, split, kind, pair, zh in mis[:20]:
            A("| %d | %s | %g/%g | %s |" % (i, split, pair[0], pair[1], zh.replace("|", "/")))
        if len(mis) > 20:
            A("")
            A("（还有 %d 条未列出。）" % (len(mis) - 20))
        A("")
    A("## 六、怎么判断“数字不一致”是真错还是误报")
    A("")
    A("中文题干和英文题干里的数字对不上，绝大多数不是错，常见原因：")
    A("")
    A("1. 汉字数字：英文 two boxes 写成中文“两箱”，一边有 2 一边没有。")
    A("2. 写法差异：40.00 写成 40，$.5 写成 0.5。")
    A("3. 英文用单词：four boxes of candy 写成中文“4 盒”，英文里没有阿拉伯数字。")
    A("4. 语序不同：数字还是那些数字，只是出现的先后不一样。")
    A("")
    A("真正要改的只有三种：分数被写成倒数、分数整句丢失、中文题干把条件删掉。")
    A("第三节里标成“分数线倒写 / 答案与 GSM8K 源不一致”的都属于这一类。")
    A("")
    A("## 七、怎么复查")
    A("")
    A("~~~")
    A("python 05_code/check_bank.py                     # 全部题库 + 源文件，重写本报告")
    A("python 05_code/check_bank.py --list              # 只看有哪些题库")
    A("python 05_code/check_bank.py --bank 3            # 只查第 3 个题库")
    A("python 05_code/check_bank.py --bank 3 --max-rows 200")
    A("~~~")
    A("")
    A("本脚本只读题库、不改题库。改题库前先备份成 xxx.csv.bak。")
    A("")
    A("## 八、已经修过的记录（留档）")
    A("")
    A("| 位置 | 改前 | 改后 | 为什么 |")
    A("|---|---|---|---|")
    A("| 题库_候选60题.csv（uid 7653） | 获胜者得到了 4/4 的选票 | 获胜者得到了 3/4 的选票 | 英文原文 the winner got 3/4 of the votes；答案 20 等于 (1-3/4)x80，与 4/4 矛盾 |")
    A("| 题库_全量_1319题_带结构特征.csv（uid 7653） | 同上 | 同上 | 同上 |")
    A("")
    A("改前的备份：题库_候选60题.csv.bak_20261126_234448、题库_全量_1319题_带结构特征.csv.bak_20261126_234448。")
    A("")
    A("注意：02_datasets/gsm8k_zh/GSM8K_zh.json 是原始下载件，故意保持不动，所以第五节源数据审计里 7653 仍然会以“中文 4/4”出现。")
    A("看到这一条不代表题库还有错，它只是提醒你：题库已修、源文件没修。如果哪天从 JSON 重新生成题库，这条会复发，重跑本脚本就能发现。")
    A("")
    io.open(out_path, "w", encoding="utf-8").write("\n".join(L))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bank", default="")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--out", default=DEF_OUT)
    ap.add_argument("--max-rows", type=int, default=60)
    a = ap.parse_args()

    banks = list_banks()
    if a.list:
        for i, p in enumerate(banks, start=1):
            print("[%d] %s (%d bytes)" % (i, ascii_label(os.path.basename(p)), os.path.getsize(p)))
        return
    if a.bank:
        if a.bank.isdigit() and 1 <= int(a.bank) <= len(banks):
            banks = [banks[int(a.bank) - 1]]
        else:
            hit = [p for p in banks if a.bank in os.path.basename(p)]
            if not hit:
                print("Bank not found:", ascii_label(a.bank))
                sys.exit(2)
            banks = hit

    print("Checking %d bank(s) ..." % len(banks))
    data, src = audit_source()
    src_index = {}
    src_prefix = {}
    for r in data:
        k = norm_txt(r.get("question_zh"))
        src_index[k] = r
        src_prefix.setdefault(k[:24], []).append(r)

    results = [audit_bank(p, src_index, src_prefix) for p in banks]

    print("Source GSM8K_zh: records=%d empty_zh=%d dup=%d ans_vs_comment=%d frac=%d" % (
        src["n"], len(src["empty_zh"]), src["dup_en"] + src["dup_zh"],
        len(src["ans_comment"]), len(src["frac"])))
    print()
    for i, r in enumerate(results, start=1):
        print("[%d] %s | rows=%d ans=%d src=%d serious=%d susp=%d hint=%d" % (
            i, ascii_label(r["name"]), r["n"], r["answers"], r["n_src"],
            count_kind(r, SERIOUS), count_kind(r, SUSPICIOUS), count_kind(r, HINT)))
    print()
    print("Serious=%d  Suspicious=%d  Hint=%d" % (
        sum(count_kind(r, SERIOUS) for r in results),
        sum(count_kind(r, SUSPICIOUS) for r in results),
        sum(count_kind(r, HINT) for r in results)))
    write_report(results, src, a.out, a.max_rows)
    print("Report: %s (%d bytes)" % (ascii_label(a.out), os.path.getsize(a.out)))


if __name__ == "__main__":
    main()
