# -*- coding: utf-8 -*-
import sys, os, json, csv, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rdag

WORD_OP = [("multiplied by", "*"), ("divided by", "/"), ("times", "*"), ("plus", "+"), ("minus", "-")]
NUM = r"(\d*\.?\d+(?:/\d+)?)"
WORD_RE = re.compile(NUM + r"\s*(multiplied by|divided by|times|plus|minus)\s*" + NUM +
                     r"(?:\s*(multiplied by|divided by|times|plus|minus)\s*" + NUM + r")?\s*(?:equals?|is|=)\s*" + NUM)
EXPR_RE = re.compile(r"-?\d*\.?\d+(?:/\d+)?(?:\s*[*x×÷/+\-–]\s*\d*\.?\d+(?:/\d+)?)+")

def _op(s):
    s = s.lower()
    for k, v in WORD_OP:
        if k in s:
            return v
    return "*"

def _val(expr):
    e = expr.replace("×", "*").replace("÷", "/").replace("–", "-")
    e = re.sub(r"\bx\b", "*", e).replace("x ", "* ")
    try:
        v = eval(e, {"__builtins__": {}}, {})
        return float(v)
    except Exception:
        return None

def _plain2(line):
    i = line.rfind("=")
    if i <= 0:
        return None
    left, right = line[:i], line[i + 1:]
    if not rdag.numbers_in(right):
        return None
    if not EXPR_RE.search(left):
        return None
    frag, end = None, 0
    for mm in EXPR_RE.finditer(left):
        frag, end = mm.group(0), mm.end()
    if not frag:
        return None
    if re.match(r"\s*[a-zA-Z]", left[end:]):
        return None
    v = _val(frag)
    if v is None:
        return None
    ops = rdag.numbers_in(frag)
    if len(ops) < 2:
        return None
    return {"expr": frag.strip(), "result": round(v, 6), "operands": ops, "kind": "plain", "src": line}

def _assign(line):
    m = re.match(r"^\s*[a-zA-Z]\w*\s*=\s*(.+)$", line)
    if not m:
        return None
    rhs = m.group(1).strip().rstrip(".")
    if not EXPR_RE.fullmatch(rhs.replace(" ", "")) and not re.fullmatch(r"-?\d*\.?\d+(?:/\d+)?(?:\s*[*+\-/×÷]\s*\d*\.?\d+(?:/\d+)?)+", rhs):
        return None
    v = _val(rhs)
    if v is None:
        return None
    ops = rdag.numbers_in(rhs)
    if len(ops) < 2:
        return None
    return {"expr": rhs.strip(), "result": round(v, 6), "operands": ops, "kind": "assign", "src": line}

def word_steps(line):
    out = []
    for m in WORD_RE.finditer(line):
        a, op1, b, op2, c, r = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5), m.group(6)
        try:
            if op2:
                val = eval("%s%s%s%s%s" % (a, _op(op1), b, _op(op2), c))
                ops = [float(a), float(b), float(c)]
                expr = "%s %s %s %s %s" % (a, op1, b, op2, c)
            else:
                val = eval("%s%s%s" % (a, _op(op1), b))
                ops = [float(a), float(b)]
                expr = "%s %s %s" % (a, op1, b)
        except Exception:
            continue
        if abs(val - float(r)) > 1e-6 * max(1.0, abs(val)):
            continue
        out.append({"expr": expr, "result": round(float(r), 6), "operands": ops, "kind": "word", "src": line})
    return out

def parse_pro(answer_en):
    steps = []
    body = (answer_en or "").split("####")[0]
    for line in body.split("\n"):
        line = line.strip()
        if not line:
            continue
        tags = rdag.TAG_RE.findall(line)
        if tags:
            head = line[:line.find("<<")]
            for expr, res in tags:
                toks = rdag.numbers_in(expr)
                val = rdag.to_num(res)
                if val is None and toks:
                    val = toks[-1]
                if val is None:
                    continue
                if len(toks) >= 2:
                    steps.append({"expr": expr.strip(), "result": val, "operands": toks, "kind": "calc", "src": line})
                    continue
                st = _plain2(head + " = " + str(res))
                if st and abs(st["result"] - val) < 1e-6 * max(1.0, abs(val)):
                    steps.append(st)
                    continue
                ws = word_steps(head)
                if ws:
                    steps.extend(ws)
        else:
            st = _plain2(line)
            if st:
                steps.append(st)
                continue
            st = _assign(line)
            if st:
                steps.append(st)
                continue
            ws = word_steps(line)
            if ws:
                steps.extend(ws)
    return steps

if __name__ == "__main__":
    BASE = os.path.dirname(os.path.abspath(__file__))
    data = json.load(open(rdag.GSM8K, encoding="utf-8"))
    rows = list(csv.DictReader(open(os.path.join(BASE, "..", "04_templates", "题库_候选60题.csv"), encoding="utf-8-sig")))
    print("%-5s %-14s %-14s %-14s" % ("题", "旧(N,D,B)", "rdag", "pro"))
    diff = 0
    for r in rows:
        uid = int(r["uid"]); d = data[uid]
        st1, _ = rdag.parse_tagged(d["answer"])
        g1 = rdag.build_dag(st1, [d["question"], d["question_zh"]]) if st1 else None
        st2 = parse_pro(d["answer"])
        g2 = rdag.build_dag(st2, [d["question"], d["question_zh"]]) if st2 else None
        f = lambda g: "%d,%d,%d" % (g["n_steps"], g["depth"], g["width"]) if g else "-"
        a1, a2 = f(g1), f(g2)
        if a1 != a2: diff += 1
        print("%-5s %-14s %-14s %-14s" % (r["题号"], "%s,%s,%s" % (r["n_steps"], r["depth"], r["width"]), a1, a2))
    print("changed:", diff)
