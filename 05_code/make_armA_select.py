# -*- coding: utf-8 -*-
"""
make_armA_select.py -- A 臂 30 题选题表（2026-12-07）
规则见 00_文档/论文/A臂实施方案_20261207.md 第 1 节。
输出 04_templates/A臂_选题表_30题.csv
"""
import csv, io, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BANK = os.path.join(ROOT, "04_templates", "题库_候选60题.csv")
REVIEW = os.path.join(ROOT, "07_rdag", "D_B复核表_60题_已填.csv")
OUT = os.path.join(ROOT, "04_templates", "A臂_选题表_30题.csv")

TYPES = [
    ("价格", ["元", "买", "卖", "价格", "贵", "便宜", "成本", "售价", "打折", "促销"]),
    ("数量", ["个", "瓶", "箱", "只", "每天", "一共", "总共", "剩余", "还剩"]),
    ("比例", ["百分", "%", "比例", "几分之几", "三分之一", "一半", "折扣"]),
    ("年龄", ["岁", "年龄", "父亲", "母亲", "儿子", "女儿"]),
    ("行程", ["千米", "公里", "米", "小时", "分钟", "速度", "路程"]),
    ("工程", ["工作", "效率", "完成", "工时", "工程", "队"]),
]
NUM = re.compile(r"\d+(?:\.\d+)?")
CN_NUM = re.compile(r"[一二三四五六七八九十百千万]+")
SENT = re.compile(r"[^。！？；]+[。！？；]?")
OPS = ["倍", "每", "平均", "共", "多", "少", "剩", "如果", "否则", "分别"]


def read_csv(path):
    raw = io.open(path, "rb").read()
    for enc in ("utf-8-sig", "gbk"):
        try:
            return list(csv.DictReader(io.StringIO(raw.decode(enc))))
        except Exception:
            pass
    raise SystemExit("cannot decode " + path)


def classify(text):
    best, bestn = "其他", 0
    for name, kws in TYPES:
        n = sum(text.count(k) for k in kws)
        if n > bestn:
            best, bestn = name, n
    return best


def stats(text):
    sents = [s.strip() for s in SENT.findall(text) if s.strip()]
    nums = NUM.findall(text) + [w for w in CN_NUM.findall(text) if len(w) >= 1]
    multi = 0
    for s in sents:
        k = len(NUM.findall(s))
        if k >= 2 or sum(s.count(o) for o in OPS) >= 2:
            multi += 1
    n_sent = max(1, len(sents))
    return dict(chars=len(text), n_sent=len(sents), n_num=len(nums),
                comp=round(len(nums) / n_sent, 2), multi=multi)


def main():
    bank = {r["题号"]: r for r in read_csv(BANK)}
    rev = {r["题号"]: r for r in read_csv(REVIEW)}
    rows = []
    for qid, r in bank.items():
        rr = rev.get(qid)
        if not rr:
            continue
        try:
            D = int(float(rr.get("人工深度D") or "0"))
            B = int(float(rr.get("人工宽度B") or "0"))
            N = int(float(rr.get("人工步数N") or "0"))
        except ValueError:
            continue
        if D <= 0 or B <= 0:
            continue
        st = stats(r["题目文本"])
        rows.append(dict(题号=qid, 类型=classify(r["题目文本"]), D=D, B=B, N=N,
                         **st, text=r["题目文本"]))
    # 排除离群
    rows = [x for x in rows if x["题号"] != "P056"]
    # 每格按压缩指数、字符数降序
    cells = {}
    for x in rows:
        cells.setdefault((x["D"], x["B"]), []).append(x)
    for k in cells:
        cells[k].sort(key=lambda z: (-z["comp"], -z["chars"]))
    out = []
    rest = []
    for (D, B), lst in sorted(cells.items()):
        pick = lst[:2]
        for i, x in enumerate(pick):
            out.append(dict(题号=x["题号"], 类型=x["类型"], 人工D=D, 人工B=B, N=x["N"],
                            字符数=x["chars"], 句数=x["n_sent"], 数字个数=x["n_num"],
                            压缩指数=x["comp"], 长句多关系=x["multi"],
                            入选="是", 理由=f"格({D},{B}) 压缩指数第{i+1}",
                            备选=(lst[2]["题号"] if len(lst) > 2 else ""),
                            备注=("单句短题对照" if x["n_sent"] <= 1 else "")))
        rest.extend(lst[2:])
    # 补足到 30：优先类型缺口（六类各至少 2 题），再按压缩指数
    from collections import Counter
    need = 30 - len(out)
    have = Counter(x["类型"] for x in out)

    def type_gap(t):
        return max(0, 2 - have.get(t, 0))
    rest.sort(key=lambda z: (-type_gap(z["类型"]), -z["comp"], -z["chars"]))
    for x in rest[:need]:
        out.append(dict(题号=x["题号"], 类型=x["类型"], 人工D=x["D"], 人工B=x["B"], N=x["N"],
                        字符数=x["chars"], 句数=x["n_sent"], 数字个数=x["n_num"],
                        压缩指数=x["comp"], 长句多关系=x["multi"],
                        入选="是", 理由=f"格({x['D']},{x['B']}) 补充（类型缺口/压缩指数）",
                        备选="", 备注=""))
    out.sort(key=lambda z: (z["人工D"], z["人工B"], z["题号"]))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    cols = ["题号", "类型", "人工D", "人工B", "N", "字符数", "句数", "数字个数",
            "压缩指数", "长句多关系", "入选", "理由", "备选", "备注"]
    with io.open(OUT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(out)
    # 摘要
    print("selected", len(out), "problems; cells", len(cells))
    from collections import Counter
    print("D:", dict(Counter(x["人工D"] for x in out)))
    print("B:", dict(Counter(x["人工B"] for x in out)))
    print("type:", dict(Counter(x["类型"] for x in out)))
    print("chars mean", round(sum(x["字符数"] for x in out) / len(out), 1))


if __name__ == "__main__":
    main()
