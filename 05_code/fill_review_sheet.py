# -*- coding: utf-8 -*-
"""
把人工复核结果写回复核表（fill_review_sheet.py）

用途
----
读 07_rdag/D_B复核表_60题.csv（WPS 存成 GBK 也能读），按下面的 LABELS 表
填充「人工步数N / 人工深度D / 人工宽度B / 是否有干扰信息 / 备注」，
输出 UTF-8-SIG 的新文件 07_rdag/D_B复核表_60题_已填.csv，并打印
与 R-DAG / 旧列 / 改进版 的一致率。

LABELS 的判读口径（见 07_rdag/D_B复核表_说明.md）：
  N = 参考答案里实际写出的算术步数（同一运算符的连算算一步）
  D = 从已知量到答案最长路径上的运算个数（含最后的汇总/比较；不含叙述）
  B = 最宽一层的并行运算数（取最大层宽）

运行
----
    D:\\Research\\runtime\\python.exe 05_code\\fill_review_sheet.py
"""
import csv
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "07_rdag", "D_B复核表_60题.csv")
DST = os.path.join(ROOT, "07_rdag", "D_B复核表_60题_已填.csv")

EQ = "方程题，按系数合并+求解+回代计"

# 题号: (N, D, B, 备注)
LABELS = {
    "P001": (2, 2, 1, ""),
    "P002": (2, 2, 1, "反向题"),
    "P003": (2, 2, 1, ""),
    "P004": (2, 2, 1, ""),
    "P005": (2, 2, 1, ""),
    "P006": (2, 2, 1, ""),
    "P007": (2, 2, 1, ""),
    "P008": (2, 2, 1, EQ),
    "P009": (2, 2, 1, "第二步是取倒数，自动解析漏边"),
    "P010": (3, 3, 1, EQ + "（系数合并 1+2+3=6 计一步）"),
    "P011": (2, 2, 1, "以标准答案路径为准（加法+减法两步）"),
    "P012": (2, 2, 1, "1.5 由“延长50%”直接改写，按百分比改写不计步（若把 1+0.5 记为系数步则 N=3、B=2）"),
    "P013": (3, 2, 2, "比较/选最大算一步"),
    "P014": (4, 2, 3, "第三组 3×0 隐含在 +0 中"),
    "P015": (3, 3, 1, ""),
    "P016": (5, 3, 3, "标签 6*60+4*40 打包了两步"),
    "P017": (3, 2, 2, "首行 40*.25=10 无标记，R-DAG 漏一步"),
    "P018": (4, 3, 2, "末步 27-7=20 无标记；24-5-10-2 按一次四元减法"),
    "P019": (3, 3, 1, EQ + "（15÷2、+15、1125÷22.5）"),
    "P020": (4, 4, 1, "标签 8*12+4 打包两步；8×12→+4→−10→÷9"),
    "P021": (5, 3, 3, ""),
    "P022": (5, 4, 2, EQ),
    "P023": (4, 4, 1, EQ),
    "P024": (5, 4, 2, EQ),
    "P025": (4, 2, 3, ""),
    "P026": (4, 4, 1, "卖 11 套得 165 − 买游戏 160 = 剩 5，自洽"),
    "P027": (4, 2, 3, "3 次取整按判断步、未计入 N"),
    "P028": (4, 2, 3, ""),
    "P029": (4, 2, 3, ""),
    "P030": (4, 4, 1, ""),
    "P031": (5, 3, 3, "标签 700+5*100 打包两步"),
    "P032": (4, 2, 3, ""),
    "P033": (4, 4, 1, ""),
    "P034": (4, 4, 1, ""),
    "P035": (5, 4, 2, EQ),
    "P036": (4, 3, 2, ""),
    "P037": (5, 3, 2, ""),
    "P038": (4, 3, 2, EQ),
    "P039": (5, 4, 2, ""),
    "P040": (4, 3, 2, EQ),
    "P041": (4, 3, 2, EQ),
    "P042": (7, 4, 3, ""),
    "P043": (5, 4, 2, EQ),
    "P044": (5, 3, 3, ""),
    "P045": (5, 2, 4, ""),
    "P046": (5, 3, 3, ""),
    "P047": (5, 2, 4, ""),
    "P048": (5, 4, 2, EQ),
    "P049": (6, 4, 3, ""),
    "P050": (7, 4, 4, ""),
    "P051": (7, 4, 2, ""),
    "P052": (6, 3, 4, ""),
    "P053": (5, 4, 2, EQ),
    "P054": (7, 3, 4, ""),
    "P055": (7, 3, 5, "原填 B=3 改为 5：吹走的那行 5+6+4+7 是第 5 条并行分支"),
    "P056": (7, 3, 3, "参考解的 100-50=50 是废算式、不计"),
    "P057": (8, 5, 2, ""),
    "P058": (8, 4, 5, ""),
    "P059": (8, 3, 4, ""),
    "P060": (8, 4, 3, ""),
}


# 是否有干扰信息：口径 = 题干中给出了「解题用不到的数字」。
# 逐题把题干数字与解算路径对照后的结果：60 题全部用得上，0 处真干扰。
# （P047 的 7 个绿气球参与最后求和 15+7+6+6=34，不是干扰；P026 的"剩 5 美元"
#   对应"卖 11 套得 165 − 买游戏 160"，自洽。）
DISTRACT = {}


def _fix_console():
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.kernel32.SetConsoleOutputCP(65001)
    except Exception:
        pass


def read_rows(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "gbk", "utf-8"):
        try:
            txt = raw.decode(enc)
            return list(csv.reader(io.StringIO(txt))), enc
        except UnicodeDecodeError:
            continue
    raise SystemExit("无法识别编码：%s" % path)


def main():
    _fix_console()
    rows, enc = read_rows(SRC)
    hdr = rows[0]
    ix = {h: i for i, h in enumerate(hdr)}
    out = [hdr]
    for r in rows[1:]:
        pid = r[0]
        r = list(r) + [""] * (len(hdr) - len(r))
        if pid in LABELS:
            n, d, b, note = LABELS[pid]
            r[ix["人工步数N"]] = str(n)
            r[ix["人工深度D"]] = str(d)
            r[ix["人工宽度B"]] = str(b)
            r[ix["是否有干扰信息"]] = DISTRACT.get(pid, "否")
            r[ix["备注"]] = note
        out.append(r)
    with open(DST, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows(out)
    print("源文件编码：%s" % enc)
    print("已写：%s（%d 行数据）" % (DST, len(out) - 1))

    # ---- 一致率 ----
    def num(x):
        try:
            return int(float(x))
        except Exception:
            return None

    mine, rdag, old, imp = [], [], [], []
    for r in out[1:]:
        mine.append((num(r[ix["人工深度D"]]), num(r[ix["人工宽度B"]]), num(r[ix["人工步数N"]])))
        rdag.append((num(r[ix["R-DAG深度D"]]), num(r[ix["R-DAG宽度B"]]), num(r[ix["R-DAG步数"]])))
        old.append((num(r[ix["旧D"]]), num(r[ix["旧B"]]), None))
        imp.append((num(r[ix["改进版D"]]), num(r[ix["改进版B"]]), num(r[ix["改进版步数"]]) if "改进版步数" in ix else None))
    n = len(mine)
    for name, arr in (("R-DAG", rdag), ("旧列", old), ("改进版", imp)):
        same_d = sum(1 for a, b in zip(mine, arr) if a[0] is not None and a[0] == b[0])
        same_b = sum(1 for a, b in zip(mine, arr) if a[1] is not None and a[1] == b[1])
        same_n = sum(1 for a, b in zip(mine, arr) if a[2] is not None and b[2] is not None and a[2] == b[2])
        print("%-4s  D 一致 %2d/%d (%.0f%%)   B 一致 %2d/%d (%.0f%%)   N 一致 %2d/%d"
              % (name, same_d, n, 100.0 * same_d / n, same_b, n, 100.0 * same_b / n,
                 same_n, n))


if __name__ == "__main__":
    main()
