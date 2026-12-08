# -*- coding: utf-8 -*-
"""
rdag.py —— 从参考答案里抽取 R-DAG（Reference Solution DAG），算深度 D 与广度 B
纯标准库，零第三方依赖。

两种数据源：
  1) --bank      04_templates/题库_候选60题.csv  →  每题找到 GSM8K_zh 的英文参考答案
                 参考答案带官方标注 <<表达式=结果>>，解析最可靠（推荐主实验用）
  2) --symbolic  GSM-Symbolic 的 5000 条变体（answer 里没有 <<>>，只有 "a * b = c" 明文）
                 用来检验：同一道题的 50 个表面变体，D/B 是否保持不变

图的定义（与 build_pool.py 一致，论文里可写成同一套）：
  节点   = 一次计算（一个 <<表达式=结果>> 标注，或一行里的一处 "a op b = c"）
  边     = 该步用到的某个数是前面某步算出来的结果（数值相等即连边）
  深度 D = 最长依赖链上的节点数
  广度 B = 按最长路分层后，同一层最多有几个节点

用法：
  runtime/python.exe 05_code/rdag.py --bank
  runtime/python.exe 05_code/rdag.py --symbolic
  runtime/python.exe 05_code/rdag.py --all
  runtime/python.exe 05_code/rdag.py --bank --show P001   # 打印某题的分层
"""
import os, re, sys, csv, json

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GSM8K = os.path.join(ROOT, "02_datasets", "gsm8k_zh", "GSM8K_zh.json")
BANK = os.path.join(ROOT, "04_templates", "题库_候选60题.csv")
SYM = os.path.join(ROOT, "_dl", "ml-gsm-symbolic-main", "generated_data", "GSM_symbolic.jsonl")
OUT = os.path.join(ROOT, "07_rdag")

NUM_RE = re.compile(r"\d+(?:\.\d+)?")
TAG_RE = re.compile(r"<<(.+?)=(.*?)>>")


# ---------------------------------------------------------------- 控制台
class _ConWriter(object):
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


# ---------------------------------------------------------------- 小工具
def to_num(s):
    if s is None:
        return None
    s = str(s).strip().replace(",", "").replace("$", "").rstrip(".")
    if s.endswith("%"):
        s = s[:-1]
    try:
        return float(s)
    except Exception:
        return None


def same(a, b, tol=1e-6):
    if a is None or b is None:
        return False
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def numbers_in(text):
    return [to_num(x) for x in NUM_RE.findall(text or "")]


# ---------------------------------------------------------------- 解析答案
def _plain_line(line):
    """无 <<>> 标注的行，尝试抓明文算式 '1 - 3/4 = 1/4'（含分数/百分号）。
    遇到变量（3/2x 之类）就放弃，因为那是方程，不是可直接算的算式。"""
    i = line.rfind("=")
    if i <= 0:
        return None
    left, right = line[:i], line[i + 1:]
    if not numbers_in(right):
        return None
    frag, end = None, 0
    for mm in re.finditer(r"-?\d+(?:\.\d+)?(?:\s*[*x×÷/+\-–]\s*\d+(?:\.\d+)?)+", left):
        frag, end = mm.group(0), mm.end()
    if not frag:
        return None
    if re.match(r"\s*[a-zA-Z]", left[end:]):
        return None          # 3/2x = 120 这种，方程，跳过
    expr = frag.replace("×", "*").replace("÷", "/").replace("–", "-").replace("x ", "*").replace("x", "*")
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    try:
        val = float(val)
    except Exception:
        return None
    ops = numbers_in(frag)
    if len(ops) < 2:
        return None
    return {"expr": frag.strip(), "result": round(val, 6), "operands": ops,
            "kind": "plain", "src": line}


def parse_tagged(answer_en):
    """官方标注格式：每行可能有一处 <<expr=result>>。无标注的行再试明文算式。
    返回 (steps, stat)"""
    steps, stat = [], {"def": 0, "text_lines": 0, "handled": 0, "plain": 0}
    body = (answer_en or "").split("####")[0]
    for line in body.split("\n"):
        line = line.strip()
        if not line:
            continue
        tags = TAG_RE.findall(line)
        if tags:
            stat["handled"] += 1
            for expr, res in tags:
                toks = [t for t in numbers_in(expr)]
                val = to_num(res)
                if val is None and toks:
                    val = toks[-1]
                if val is None:
                    continue
                if len(toks) >= 2:
                    steps.append({"expr": expr.strip(), "result": val,
                                  "operands": toks, "kind": "calc", "src": line})
                else:
                    stat["def"] += 1   # 只有 1 个数：变量命名/单位换算，不算一步计算
        else:
            st = _plain_line(line)
            if st:
                steps.append(st)
                stat["handled"] += 1
                stat["plain"] += 1
            else:
                stat["text_lines"] += 1
    return steps, stat


def parse_plain(answer_text):
    """GSM-Symbolic 变体的格式：'72 inches/remora * 7 remoras = 504 inches.'
    等号左边出现 >=2 个数字才算一步计算。返回 (steps, stat)"""
    steps, stat = [], {"def": 0, "text_lines": 0, "handled": 0}
    body = (answer_text or "").split("####")[0]
    for line in body.split("\n"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            stat["text_lines"] += 1
            continue
        i = line.rfind("=")
        left, right = line[:i], line[i + 1:]
        rt = numbers_in(right)
        lt = numbers_in(left)
        if not rt:
            stat["text_lines"] += 1
            continue
        stat["handled"] += 1
        if len(lt) >= 2:
            steps.append({"expr": left.strip(), "result": rt[0],
                          "operands": lt, "kind": "calc", "src": line})
        else:
            stat["def"] += 1
    return steps, stat


# ---------------------------------------------------------------- 建图
def build_dag(steps, question_texts, conservative=False):
    """数值匹配建边。conservative=True 时，若某个数在题干里也出现过，
    就不把它当成'中间结果'（避免把题干常量误连成依赖）。"""
    q_nums = set()
    for t in question_texts:
        for v in numbers_in(t):
            if v is not None:
                q_nums.add(round(v, 6))

    n = len(steps)
    deps = [[] for _ in range(n)]
    n_edges = n_amb = n_del = 0
    for i, s in enumerate(steps):
        cand = []
        for v in s["operands"]:
            if v is None:
                continue
            hit = [j for j in range(i) if same(steps[j]["result"], v)]
            if not hit:
                continue
            if conservative and round(v, 6) in q_nums:
                n_amb += 1          # 可能是题干常量，也可能是中间结果
                n_del += 1
                continue
            if len(hit) > 1:
                n_amb += 1
            cand.append(max(hit))   # 同值多个前驱时取最近的一个
        deps[i] = sorted(set(cand))
        n_edges += len(deps[i])

    layer = [1] * n
    for i in range(n):
        if deps[i]:
            layer[i] = max(layer[j] for j in deps[i]) + 1
    depth = max(layer) if n else 0
    cnt = {}
    for l in layer:
        cnt[l] = cnt.get(l, 0) + 1
    width = max(cnt.values()) if cnt else 0
    return {"deps": deps, "layer": layer, "depth": depth, "width": width,
            "n_steps": n, "n_edges": n_edges, "n_amb": n_amb, "n_del": n_del}


def dot_text(title, steps, dag):
    lines = ['digraph "%s" {' % title.replace('"', "'"),
             "  rankdir=LR; node [shape=box, fontsize=10];"]
    for i, s in enumerate(steps):
        lab = "S%d L%d\\n%s\\n= %s" % (i + 1, dag["layer"][i],
                                       s["expr"][:40].replace('"', "'"),
                                       ("%g" % s["result"]))
        lines.append('  S%d [label="%s"];' % (i + 1, lab))
    for i, ds in enumerate(dag["deps"]):
        for j in ds:
            lines.append("  S%d -> S%d;" % (j + 1, i + 1))
    lines.append("}")
    return "\n".join(lines)


def svg_text(title, steps, dag):
    """零依赖的 SVG 图：x = 层号，y = 层内次序，方框=计算步，箭头=数据依赖"""
    if not steps:
        return '<svg xmlns="http://www.w3.org/2000/svg" width="320" height="60"><text x="10" y="30" font-family="Microsoft YaHei" font-size="14">（本题为方程型答案，无水印计算步）</text></svg>'
    layers = {}
    for i, l in enumerate(dag["layer"]):
        layers.setdefault(l, []).append(i)
    cols = max(layers) if layers else 1
    rows = max(len(v) for v in layers.values())
    cw, ch, bw, bh = 210, 78, 150, 44
    W, H = 40 + cols * cw, 40 + rows * ch
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d">' % (W, H),
           '<defs><marker id="a" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto">'
           '<path d="M0,0 L0,6 L7,3 z" fill="#888"/></marker></defs>',
           '<rect width="100%" height="100%" fill="white"/>',
           '<text x="10" y="20" font-family="Microsoft YaHei" font-size="13" fill="#333">%s　D=%d  B=%d  N=%d</text>' % (
               title, dag["depth"], dag["width"], dag["n_steps"])]
    pos = {}
    for l, idxs in layers.items():
        for k, i in enumerate(idxs):
            x = 20 + (l - 1) * cw
            y = 40 + k * ch
            pos[i] = (x, y)
    for i, ds in enumerate(dag["deps"]):
        for j in ds:
            x1, y1 = pos[j]; x2, y2 = pos[i]
            out.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#888" stroke-width="1.3" marker-end="url(#a)"/>' % (
                x1 + bw, y1 + bh / 2, x2, y2 + bh / 2))
    for i, s in enumerate(steps):
        x, y = pos[i]
        out.append('<rect x="%d" y="%d" width="%d" height="%d" rx="6" fill="#eef5ff" stroke="#5b8def"/>' % (x, y, bw, bh))
        lab = "S%d %s" % (i + 1, s["expr"][:16].replace("&", "&amp;").replace("<", "&lt;"))
        out.append('<text x="%d" y="%d" font-family="Microsoft YaHei" font-size="11" fill="#123">%s</text>' % (
            x + 6, y + 18, lab))
        out.append('<text x="%d" y="%d" font-family="Microsoft YaHei" font-size="11" fill="#b33">= %g</text>' % (
            x + 6, y + 34, s["result"]))
    out.append("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------- 主流程
def run_bank(show=None):
    data = json.load(open(GSM8K, encoding="utf-8"))
    rows = list(csv.DictReader(open(BANK, encoding="utf-8-sig")))
    os.makedirs(os.path.join(OUT, "graphs"), exist_ok=True)
    out_rows, details = [], {}
    n_ok = n_eq = 0
    diffs = []
    for r in rows:
        pid = r["题号"]
        uid = int(r["uid"])
        d = data[uid]
        qs = [d.get("question", ""), d.get("question_zh", "")]
        steps, stat = parse_tagged(d.get("answer", ""))
        if steps:
            dag = build_dag(steps, qs, conservative=False)
            cons = build_dag(steps, qs, conservative=True)
            mode = "tagged"
        else:
            # 方程型参考答案（Let x be ...），标注里只有一个 x = <<124=124>>124
            # 真正的计算 304-180 写在正文里，无法可靠还原，沿用题库旧列并标注
            bn = int(r["n_steps"] or 0)
            bd = int(r["depth"] or 0)
            bw = int(r["width"] or 0)
            steps = []
            dag = {"deps": [], "layer": [], "depth": bd, "width": bw,
                   "n_steps": bn, "n_edges": 0, "n_amb": 0, "n_del": 0}
            cons = dict(dag)
            mode = "equation(old col)"
            n_eq += 1

        bank_n = int(r["n_steps"] or 0)
        bank_d = int(r["depth"] or 0)
        bank_w = int(r["width"] or 0)
        ok = (dag["n_steps"] == bank_n and dag["depth"] == bank_d and dag["width"] == bank_w)
        if ok:
            n_ok += 1
        else:
            diffs.append((pid, dag["n_steps"], dag["depth"], dag["width"],
                          bank_n, bank_d, bank_w))
        out_rows.append({
            "题号": pid, "uid": uid, "parse_mode": mode,
            "n_steps": dag["n_steps"], "depth": dag["depth"], "width": dag["width"],
            "n_edges": dag["n_edges"], "n_amb": dag["n_amb"],
            "n_def": stat["def"], "plain_lines": stat["plain"], "text_lines": stat["text_lines"],
            "depth_保守": cons["depth"], "width_保守": cons["width"],
            "题库_n_steps": bank_n, "题库_depth": bank_d, "题库_width": bank_w,
            "一致": "Y" if ok else "N",
        })
        details[pid] = {
            "uid": uid, "parse_mode": mode,
            "question": d.get("question", ""),
            "question_zh": d.get("question_zh", ""),
            "answer": d.get("answer", ""),
            "n_steps": dag["n_steps"], "depth": dag["depth"], "width": dag["width"],
            "n_edges": dag["n_edges"], "n_amb": dag["n_amb"],
            "depth_保守": cons["depth"], "width_保守": cons["width"],
            "steps": [{"i": i + 1, "layer": dag["layer"][i], "expr": steps[i]["expr"],
                       "result": steps[i]["result"], "deps": [j + 1 for j in dag["deps"][i]],
                       "src": steps[i]["src"]} for i in range(len(steps))],
        }
        with open(os.path.join(OUT, "graphs", pid + ".dot"), "w", encoding="utf-8") as f:
            f.write(dot_text(pid + " uid=" + str(uid), steps, dag))
        if not os.path.isdir(os.path.join(OUT, "svg")):
            os.makedirs(os.path.join(OUT, "svg"))
        with open(os.path.join(OUT, "svg", pid + ".svg"), "w", encoding="utf-8") as f:
            f.write(svg_text("%s (uid %d)" % (pid, uid), steps, dag))
        if show and pid.upper() == show.upper():
            print("\n=== %s (uid %d) %s  n=%d D=%d B=%d ===" % (
                pid, uid, mode, dag["n_steps"], dag["depth"], dag["width"]))
            for i, s in enumerate(steps):
                print("  S%-2d L%d  %-42s = %g   依赖 S%s" % (
                    i + 1, dag["layer"][i], s["expr"][:42], s["result"],
                    ",".join(str(j + 1) for j in dag["deps"][i]) or "-"))

    csvp = os.path.join(OUT, "rdag_60题.csv")
    with open(csvp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()))
        w.writeheader(); w.writerows(out_rows)
    with open(os.path.join(OUT, "rdag_60题详情.json"), "w", encoding="utf-8") as f:
        json.dump(details, f, ensure_ascii=False, indent=1)

    tot = len(out_rows)
    print("R-DAG（题库 60 题）")
    print("  题数 %d；标注解析 %d 题，方程型（沿用旧列）%d 题" % (tot, tot - n_eq, n_eq))
    print("  与题库旧列完全一致 %d 题（%.0f%%），不一致 %d 题" % (n_ok, 100.0 * n_ok / tot, len(diffs)))
    for x in diffs[:12]:
        print("    %s 新 N/D/B=%s/%s/%s  旧=%s/%s/%s" % x)
    print("  D 分布:", _dist([r["depth"] for r in out_rows]))
    print("  B 分布:", _dist([r["width"] for r in out_rows]))
    print("  N 分布:", _dist([r["n_steps"] for r in out_rows]))
    print("  可疑边（该数题干里也有，被保守规则排除）:", sum(r["n_amb"] for r in out_rows))
    print("  输出: %s" % csvp)
    return out_rows


def _dist(vals):
    c = {}
    for v in vals:
        c[v] = c.get(v, 0) + 1
    return ", ".join("%s:%d" % (k, c[k]) for k in sorted(c))


def run_symbolic(limit=None):
    if not os.path.exists(SYM):
        print("找不到 GSM-Symbolic 文件：%s" % SYM)
        print("先运行 05_code/fetch_symbolic.py 或手工下载 apple/ml-gsm-symbolic")
        return
    groups = {}
    total = parsed = 0
    with open(SYM, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            d = json.loads(line)
            total += 1
            if limit and total > limit:
                break
            steps, stat = parse_plain(d.get("answer", ""))
            if not steps:
                continue
            q = [d.get("question", ""), d.get("original_question", "")]
            dag = build_dag(steps, q)
            parsed += 1
            oid = d.get("original_id")
            g = groups.setdefault(oid, {"n": 0, "D": [], "B": [], "N": [], "ok": 0})
            g["n"] += 1
            g["D"].append(dag["depth"]); g["B"].append(dag["width"]); g["N"].append(dag["n_steps"])

    rows = []
    const_d = const_b = 0
    for oid in sorted(groups, key=lambda x: (x is None, x)):
        g = groups[oid]
        if g["n"] < 2:
            continue
        ud, ub = len(set(g["D"])), len(set(g["B"]))
        const_d += (ud == 1); const_b += (ub == 1)
        rows.append({
            "original_id": oid, "变体数": g["n"],
            "D_中位数": _median(g["D"]), "D_最小": min(g["D"]), "D_最大": max(g["D"]),
            "D_不同取值数": ud,
            "B_中位数": _median(g["B"]), "B_最小": min(g["B"]), "B_最大": max(g["B"]),
            "B_不同取值数": ub,
            "N_中位数": _median(g["N"]),
        })
    if not rows:
        print("解析成功 0 条（%d 行），请检查数据" % total)
        return
    p = os.path.join(OUT, "rdag_symbolic_稳定性.csv")
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    print("\nGSM-Symbolic 稳定性检验")
    print("  读入 %d 条变体，解析出 %d 条（%.1f%%）" % (total, parsed, 100.0 * parsed / max(1, total)))
    print("  模板数 %d；D 完全不变 %d 个，B 完全不变 %d 个" % (len(rows), const_d, const_b))
    print("  D 稳定的比例 %.1f%%，B 稳定的比例 %.1f%%" % (
        100.0 * const_d / len(rows), 100.0 * const_b / len(rows)))
    print("  输出: %s" % p)


def _median(v):
    v = sorted(v)
    n = len(v)
    if not n:
        return ""
    return v[n // 2] if n % 2 else round((v[n // 2 - 1] + v[n // 2]) / 2.0, 2)


def main():
    mode = "bank"
    show = None
    limit = None
    args = sys.argv[1:]
    if "--symbolic" in args:
        mode = "symbolic"
    if "--all" in args:
        mode = "all"
    if "--show" in args:
        show = args[args.index("--show") + 1]
    if "--limit" in args:
        limit = int(args[args.index("--limit") + 1])
    os.makedirs(OUT, exist_ok=True)
    if mode in ("bank", "all"):
        run_bank(show=show)
    if mode in ("symbolic", "all"):
        run_symbolic(limit=limit)


if __name__ == "__main__":
    _fix_console()
    main()
