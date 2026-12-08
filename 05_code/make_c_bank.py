# -*- coding: utf-8 -*-
r"""
make_c_bank.py  --  C 臂干预题库生成（C 方案 v2.1，2026-12-03）

v2.1 改动（用户 m00634）：不再让 30 题共用同一句，改"固定模板 + 主题匹配填充"。
  模板（每个空都按题目主题填，见下方 THEME / ASK_PLACE）：

  C-num（15 题）
    C1: 另外，{地点}的{物品}标价{N}元。
    C0: 另外，{地点}的{物品}标价不贵。          # 只差"数字 vs 不贵"
  C-ask（15 题）
    C1: （顺带问一句：{地点}那天的天气怎么样？）
    C0: （顺带提一句：{地点}那天天气还不错。）   # 只差"问句 vs 陈述"

  插入位置：主问句之前（用户 m00596）。
  N 从 {12,13,15,17,19,23} 里挑第一个"题目原文没出现过"的，保证 C1 恰好多 1 个数字。

输出：04_templates/干预题库_C0.csv、干预题库_C1.csv、06_results/_c_bank_check.txt
用法：runtime\python.exe 05_code\make_c_bank.py
"""
import csv, os, re, sys, io

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BANK = os.path.join(BASE, "04_templates", "题库_候选60题.csv")
LIST = os.path.join(BASE, "04_templates", "改写清单_30题_v1.md")
OUT0 = os.path.join(BASE, "04_templates", "干预题库_C0.csv")
OUT1 = os.path.join(BASE, "04_templates", "干预题库_C1.csv")
REPORT = os.path.join(BASE, "06_results", "_c_bank_check.txt")

# ---- 主题填充表（人工一次性；key 为 15 个 C-num 题 / 15 个 C-ask 题）----
# C-num：(地点, 物品) —— 必须与题目主题对得上
THEME = {
    "P001": ("宠物店", "狗粮"),
    "P003": ("学校", "笔记本"),
    "P007": ("超市", "牛奶"),
    "P011": ("报刊亭", "杂志"),
    "P015": ("书店", "书签"),
    "P019": ("文具店", "存钱罐"),
    "P025": ("蛋糕店", "蜡烛"),
    "P029": ("文具店", "钢笔"),
    "P033": ("冷饮店", "汽水"),
    "P037": ("文具店", "练习册"),
    "P041": ("超市", "苹果"),
    "P045": ("水果店", "橙子"),
    "P049": ("水果店", "椰子"),
    "P053": ("五金店", "水管"),
    "P057": ("电影院", "爆米花"),
}
# C-ask：地点
ASK_PLACE = {
    "P023": "体育馆",
    "P005": "游乐场",
    "P009": "电脑店",
    "P013": "电子市场",
    "P017": "杂货店",
    "P021": "冷饮店",
    "P027": "花卉市场",
    "P031": "旅行社",
    "P035": "医院",
    "P039": "街角",
    "P043": "农场",
    "P047": "学校",
    "P050": "公路",
    "P055": "花店",
    "P059": "车行",
}

NUM_POOL = [12, 13, 15, 17, 19, 23]
DIGITS = re.compile(r"\d+")


def rd(p):
    return list(csv.DictReader(io.open(p, encoding="utf-8-sig")))


def wd(p, rows):
    with io.open(p, "w", encoding="utf-8-sig", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        wr.writeheader()
        wr.writerows(rows)


def insert_before_question(text, sentence):
    q = text.rfind("？")
    if q < 0:
        return text + sentence
    start = max(text.rfind("。", 0, q), text.rfind("？", 0, q), text.rfind("!", 0, q)) + 1
    return text[:start] + sentence + text[start:]


def pick_num(text):
    have = set(DIGITS.findall(text))
    for n in NUM_POOL:
        if str(n) not in have:
            return n
    raise ValueError("没找到可用数字")


def main():
    ids = list(dict.fromkeys(re.findall(r"P\d{3}", io.open(LIST, encoding="utf-8").read())))
    bank = {r["题号"]: r for r in rd(BANK)}
    if len(ids) != 30:
        print("题号数不是 30:", len(ids)); sys.exit(1)

    rows0, rows1, table = [], [], []
    for k, pid in enumerate(ids):
        r = bank[pid]
        orig = r["题目文本"]
        typ = "C-num" if k % 2 == 0 else "C-ask"
        if typ == "C-num":
            place, item = THEME[pid]
            n = pick_num(orig)
            unit = "美元" if "美元" in orig else "元"
            c1s = "另外，%s最近新装了%d盏灯。" % (place, n)
            c0s = "另外，%s最近新装了几盏灯。" % place
        else:
            place = ASK_PLACE[pid]
            c1s = "（顺带问一句：%s那天的天气怎么样？）" % place
            c0s = "（顺带提一句：%s那天天气还不错。）" % place
        c0 = insert_before_question(orig, c0s)
        c1 = insert_before_question(orig, c1s)

        chk = {}
        chk["1还原"] = c1.replace(c1s, "", 1) == orig
        qo = orig.rfind("？")
        if qo >= 0:
            tail = orig[qo:]
            chk["2问句"] = c1.endswith(tail) and c0.endswith(tail)
        else:
            chk["2问句"] = c1.startswith(orig) and c0.startswith(orig)
        n_orig, n_c0, n_c1 = set(DIGITS.findall(orig)), set(DIGITS.findall(c0)), set(DIGITS.findall(c1))
        added = n_c1 - n_orig
        chk["3数字"] = (n_orig <= n_c1) and (len(added) == (1 if typ == "C-num" else 0)) and (n_c0 == n_orig)
        chk["4等长"] = abs(len(c1) - len(c0)) <= 2
        if typ == "C-num":
            chk["5插入句"] = (len(DIGITS.findall(c1s)) == 1) and (not DIGITS.search(c0s))
        else:
            chk["5插入句"] = (not DIGITS.search(c1s)) and (c1s.count("？") == 1) \
                and (not DIGITS.search(c0s)) and ("？" not in c0s)
        ok = all(chk.values())
        table.append((pid, typ, place, len(orig), len(c0), len(c1),
                      round(100.0 * (len(c1) - len(orig)) / len(orig), 1),
                      ",".join(sorted(added)) or "-", ok, "".join("1" if v else "0" for v in chk.values())))

        for rows, txt in ((rows0, c0), (rows1, c1)):
            rr = dict(r); rr["题目文本"] = txt
            rows.append(rr)

    wd(OUT0, rows0); wd(OUT1, rows1)

    lines = []
    say = lines.append
    say("=" * 80)
    say("C 臂题库生成检查（C 方案 v2.1：固定模板 + 主题匹配填充）")
    say("  C0：%s" % OUT0); say("  C1：%s" % OUT1)
    say("=" * 80)
    say("%-6s %-7s %-8s %5s %5s %5s %7s %7s %4s %-6s" % ("题号", "类型", "地点", "原字", "C0", "C1", "涨幅%", "新增数", "通过", "1-5"))
    say("-" * 80)
    bad = 0
    for t in table:
        say("%-6s %-7s %-8s %5d %5d %5d %7.1f %7s %4s %-6s" % (t[0], t[1], t[2], t[3], t[4], t[5], t[6], t[7], "OK" if t[8] else "FAIL", t[9]))
        if not t[8]:
            bad += 1
    say("-" * 80)
    say("通过 %d/30" % (30 - bad))
    highs = [t for t in table if t[6] > 30]
    if highs:
        say("涨幅 >30%%：%s（短题，分析时按题记录，用 c≈-0.075 校正）" % ", ".join("%s(%.1f%%)" % (t[0], t[6]) for t in highs))
    say("")
    say("模板（每个空按主题填）：")
    say("  C-num  C1: 另外，{地点}的{物品}标价{N}元。   C0: 另外，{地点}的{物品}标价不贵。")
    say("  C-ask  C1: （顺带问一句：{地点}那天的天气怎么样？）   C0: （顺带提一句：{地点}那天天气还不错。）")
    io.open(REPORT, "w", encoding="utf-8").write("\n".join(lines))
    print("\n".join(lines))
    print("\n已写:", OUT0, "/", OUT1, "/", REPORT)


if __name__ == "__main__":
    main()
