# -*- coding: utf-8 -*-
"""
gen_problems.py —— 生成"结构可控"的数学应用题（受控对照实验题库）

核心思想（这是本方案最关键的一步）：
  用真实数据集（GSM8K）做题，你只能"观察"，步数/深度/难度/文字长度全都纠缠在一起，
  无法分离因果。于是我们反过来：自己造题，让"算术工作量"与"依赖结构"分离开。

两个因子（完全正交，由程序控制）：
  D = 依赖链深度：同一个量要连续经过几步运算才能得到（1..5）
  B = 并行主体个数：有几个彼此独立、最后才汇总的对象（1..3）
总计算步数 N = D * B，所以 N 与 (D,B) 的映射是一张表格，回归时可以用 D、B 分别解释。

每道题只改一件事，其余（句式、运算种类、数字量级、问法）全部固定 —— 这就是"控制变量"。

用法:
  python gen_problems.py                 # 生成默认设计 (D=1..5, B=1..3, 每题5个实例) -> 75题
  python gen_problems.py --reps 10       # 每题10个实例
输出: 04_templates/受控实验题库.csv
"""
import csv, os, random, argparse, sys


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
OUT = os.path.join(ROOT, "04_templates", "受控实验题库.csv")


# ---------- 运算符模板：语句 + 数值变化 ----------
# 每个运算保证结果为正整数（除法前先挑能整除的除数）
def op_add(q, rng):
    x = rng.choice([5, 8, 12, 15, 20, 24, 30])
    return q + x, f"随后该仓库又运来 {x} 个"


def op_sub(q, rng):
    x = rng.choice([3, 5, 7, 9, 11, 14, 18])
    x = min(x, max(1, q - 1))
    return q - x, f"随后该仓库用掉了 {x} 个"


def op_mul(q, rng):
    x = rng.choice([2, 3, 4])
    return q * x, f"随后该仓库的数量变为当前数量的 {x} 倍"


def op_div(q, rng):
    divs = [d for d in (2, 3, 4, 5) if q % d == 0 and q // d >= 1]
    if not divs:
        return None, None
    x = rng.choice(divs)
    return q // x, f"随后该仓库把当前零件平均分成 {x} 份，只保留其中 1 份"


OPS = [op_add, op_sub, op_mul, op_div]

NAMES = ["甲仓库", "乙仓库", "丙仓库"]
VERB = ["开始时", "开始时", "开始时"]


def build_one(D, B, rng):
    """返回 (题目文本, 结构特征dict)"""
    ops_plan = [[rng.choice(OPS) for _ in range(D)] for _ in range(B)]
    starts = [rng.choice([60, 72, 84, 96, 108, 120, 144]) for _ in range(B)]
    final = []
    sentences_per_entity = []
    for b in range(B):
        q = starts[b]
        sents = [f"{NAMES[b]}{VERB[b]}有 {q} 个零件。"]
        for f in ops_plan[b]:
            for _ in range(20):
                nq, s = f(q, rng)
                if nq is not None and 0 < nq < 10**6:
                    q = nq
                    sents.append(s + "。")
                    break
            else:
                sents.append("随后数量没有变化。")
        final.append(q)
        sentences_per_entity.append(sents)

    # 组织成文：B=1 时连续叙述；B>1 时按主体分段
    if B == 1:
        body = "".join(sentences_per_entity[0])
        ask = "最后这个仓库里有多少个零件？"
    else:
        body = "".join("".join(s) for s in sentences_per_entity)
        ask = f"最后这 {B} 个仓库里一共有多少个零件？"
    q_text = body + ask

    feats = {
        # n_steps = 各分支的运算步 + 最终的汇总步（B>1 时题目要求"一共多少"，必须加一步）
        # 这一步以前漏标了，导致标注步数系统性少 1；实测模型输出几乎每次都写了它。
        "D_depth": D, "B_branch": B, "n_steps": D * B + (1 if B > 1 else 0),
        "n_steps_core": D * B,
        "q_chars": len(q_text),
        "expect_ans": sum(final) if B > 1 else final[0],
    }
    return q_text, feats


# ---------------------------------------------------------------------------
# P0-3 等长对照：把每道题补长到同一个字数（默认 400 字），只让结构变、不让长度变。
# 填充物是与题目无关的中性背景句，不含任何数量关系，放在题面最前面并加标签。
# 见 11_P0-3_等长对照_设计.md
# ---------------------------------------------------------------------------
PAD_BANNER = "【背景资料，仅供参考】"
PAD_POOL = [
    "某车间负责组装一批玩具零件，工序沿流水线依次进行。",
    "所有数量均按整数处理，不考虑损耗与返工。",
    "工人分成白班与夜班轮流上岗，交接时清点物料。",
    "原材料由同一供应商按期配送，仓库位于厂区东侧。",
    "生产记录由生产科负责，每日汇总后存档备查。",
    "运输由厂内叉车完成，路线固定，不经过外部道路。",
    "质检在每道工序结束后进行，不合格品单独隔离存放。",
    "为便于叙述，题目中的计量单位一律省略。",
    "设备定期保养，保养期间该工位暂停作业。",
    "包装材料统一由后勤部门调配，按批次领用。",
    "各工位之间以传送带衔接，物料不落地周转。",
    "如遇临时调整，以生产科当日通知为准。",
    "以上流程为车间常规做法，与本题数值无关。",
    "统计口径以完工验收数量为准，半成品不计入。",
    "厂区实行门禁管理，外来人员须登记后方可进入。",
    "作业指导书张贴在工位旁的看板上，随用随查。",
    "照明与通风由后勤统一维护，异常时及时报修。",
    "成品按型号分区码放，标识朝外，便于清点。",
    "当日产量与入库量分别记账，月末核对一次。",
    "车间实行轮岗培训，各岗位的操作规程一致。",
    "本段文字仅为排版需要，不构成任何已知条件。",
    "本段仅为背景。",
    "计量单位从略。",
    "工序按顺序进行。",
    "物料按时入库。",
    "运输由叉车完成。",
    "该流程与本题无关。",
    "所有数据均为整数。",
    "记录由生产科保存。",
]

# 兜底用的编辑标记，长度 1~10 各一条（只在凑不出整句和时才用，正常情况一句都不用）
GAP_PHRASES = {
    1: "。",
    2: "略。",
    3: "从略。",
    4: "内容略。",
    5: "此处从略。",
    6: "以下内容略。",
    7: "以下内容从略。",
    8: "以下背景内容略。",
    9: "以下背景资料从略。",
    10: "以下背景资料均从略。",
}
assert min(len(s) for s in PAD_POOL) >= 7, "句池里最短的句子不能少于 7 字，否则兜底表不够用"
assert all(len(k) == v for v, k in GAP_PHRASES.items()), "GAP_PHRASES 的键必须等于字符串长度"


def _pack(target, pool):
    """在句池里挑一组句子（每句最多用一次），使字数之和恰好等于 target。

    返回下标元组，凑不出返回 None。宁可多花一点算力，也不要在题面里留半截话。
    """
    n = len(pool)

    def dfs(i, rem, memo):
        if rem == 0:
            return ()
        if i >= n or rem < 0:
            return None
        key = (i, rem)
        if key in memo:
            return None
        if rem >= len(pool[i]):                 # 先用这句（读起来更贴近句池顺序）
            r = dfs(i + 1, rem - len(pool[i]), memo)
            if r is not None:
                return (i,) + r
        r = dfs(i + 1, rem, memo)               # 再考虑跳过
        if r is not None:
            return r
        memo.add(key)
        return None

    return dfs(0, target, set())


def make_filler(need, pool=PAD_POOL, banner=PAD_BANNER):
    """生成恰好 need 字的填充文本：标签 + 若干整句，字数分毫不差。

    保证：①总字数精确等于 need；②全部由完整句子组成（兜底才用「从略」标记）；
    ③不含任何数量关系，读起来是中性背景资料。
    """
    if need <= 0:
        return ""
    out = []
    if need >= len(banner) + 6:                # 太短就不挂标签，免得只剩半句标签
        out.append(banner)
    rem = need - sum(len(x) for x in out)
    idx = _pack(rem, pool)
    if idx is not None:
        out += [pool[i] for i in idx]
        txt = "".join(out)
        assert len(txt) == need, (len(txt), need)
        return txt
    for g in range(1, min(len(s) for s in pool)):
        idx = _pack(rem - g, pool)
        if idx is not None:
            out += [pool[i] for i in idx]
            out.append(GAP_PHRASES[g])
            txt = "".join(out)
            assert len(txt) == need, (len(txt), need)
            return txt
    raise AssertionError("凑不出恰好 %d 字的填充文本" % need)


def pad_text(q_text, target_len):
    """把题面补到恰好 target_len 字；返回 (新题面, 填充字数)。"""
    need = target_len - len(q_text)
    if need <= 0:
        raise ValueError("target_len=%d 不够长：这道题本身就有 %d 字，请加大 --target-len"
                         % (target_len, len(q_text)))
    filler = make_filler(need)
    new = filler + q_text
    assert len(new) == target_len
    assert new[need:] == q_text          # 原文必须原封不动
    return new, need


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--dmax", type=int, default=5)
    ap.add_argument("--bmax", type=int, default=3)
    ap.add_argument("--out", default=OUT, help="输出 CSV 路径")
    ap.add_argument("--pad", action="store_true",
                    help="P0-3 等长对照：把每题题面补长到 --target-len 字")
    ap.add_argument("--target-len", type=int, default=400,
                    help="--pad 时的目标字数（须大于最长题面 364 字，默认 400）")
    a = ap.parse_args()
    rng = random.Random(20261125)
    rows = []
    k = 0
    for D in range(1, a.dmax + 1):
        for B in range(1, a.bmax + 1):
            for r in range(a.reps):
                k += 1
                q, f = build_one(D, B, rng)
                rows.append({
                    "题号": f"S{k:03d}", "D_depth": D, "B_branch": B,
                    "n_steps": f["n_steps"], "n_steps_core": f["n_steps_core"],
                    "q_chars": f["q_chars"],
                    "expect_ans": f["expect_ans"], "题目文本": q,
                })
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    if a.pad:
        if a.target_len <= max(r["q_chars"] for r in rows):
            ap.error("--target-len 必须大于最长题面 %d 字，否则有的题补不了"
                     % max(r["q_chars"] for r in rows))
        for r in rows:
            q0 = r["题目文本"]
            new, need = pad_text(q0, a.target_len)
            r["target_len"] = a.target_len
            r["pad_chars"] = need
            r["q_chars_padded"] = len(new)
            r["variant"] = "padded"
            r["题目文本"] = new
        lens = {len(r["题目文本"]) for r in rows}
        assert lens == {a.target_len}, lens
        print("补长完成：%d 题全部为 %d 字（填充 %d~%d 字）"
              % (len(rows), a.target_len,
                 min(r["pad_chars"] for r in rows), max(r["pad_chars"] for r in rows)))
    with open(a.out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print("写出:", a.out, len(rows), "题")
    print("设计矩阵: D=1..%d × B=1..%d × %d 实例" % (a.dmax, a.bmax, a.reps))
    print("\n--- 样例 (D=1,B=1) ---")
    print(rows[0]["题目文本"][:200])
    print("\n--- 样例 (D=3,B=2) ---")
    for r in rows:
        if r["D_depth"] == 3 and r["B_branch"] == 2:
            print(r["题目文本"][:300])
            break


if __name__ == "__main__":
    main()