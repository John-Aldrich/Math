# -*- coding: utf-8 -*-
"""
run_experiment.py —— 批量调用大模型并记录 token 消耗（零依赖，只用标准库）

做法：把题库里的每道题发给模型 N 次，记录 API 返回的 usage 字段。
      "输出 token 数" 直接取 usage.completion_tokens（最准确，不要自己数）。

准备（Windows PowerShell 示例）：
  $env:LLM_BASE_URL = "https://api.deepseek.com/v1"
  $env:LLM_API_KEY  = "sk-xxxx"
  $env:LLM_MODEL    = "deepseek-chat"

  python run_experiment.py --problems "..\04_templates\受控实验题库.csv" ^
         --out "..\06_results\raw_controlled.csv" --reps 5 --temperature 0

常用服务商 base_url（都是 OpenAI 兼容接口）：
  DeepSeek   https://api.deepseek.com/v1            deepseek-chat / deepseek-reasoner
  阿里百炼    https://dashscope.aliyuncs.com/compatible-mode/v1   qwen-plus / qwen3-235b-a22b
  智谱GLM    https://open.bigmodel.cn/api/paas/v4   glm-4-flash（有免费额度）
  月之暗面    https://api.moonshot.cn/v1             moonshot-v1-8k
  本地 Ollama http://localhost:11434/v1             qwen2.5:7b

先跑空转自检（不花钱，验证流程）：  python run_experiment.py --provider mock --limit 5
"""
import argparse, csv, json, os, re, sys, time, urllib.request, urllib.error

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



SYSTEM_PROMPT = "你是一名严谨的数学解题助手。请一步一步推理，最后单独一行输出「答案：<数值>」。"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 题库预设名 -> 文件名（中文名由 Python 拼，.bat 里只写英文/数字）
PRESETS = {
    "controlled": "受控实验题库_v2.csv",
    "real":       "题库_候选60题.csv",
    "padded":     "受控实验题库_等长L400.csv",
}
OUT_NAMES = {
    "controlled": "raw_controlled.csv",
    "real":       "raw_real60.csv",
    "padded":     "raw_padded.csv",
}


def bank_dir():
    return os.path.join(ROOT, "04_templates")


def list_bank_files():
    """04_templates 里所有 .csv，按文件名排序（序号从 1 开始）"""
    try:
        return sorted(f for f in os.listdir(bank_dir()) if f.lower().endswith(".csv"))
    except OSError:
        return []


def bank_info(path):
    """返回 (题数, 答案列, 有答案的条数, 错误信息)"""
    try:
        rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    except Exception as e:
        return 0, None, 0, "%s: %s" % (type(e).__name__, e)
    col = next((k for k in TRUTH_KEYS if rows and k in rows[0]), None)
    n = sum(1 for r in rows if col and str(r.get(col, "")).strip())
    return len(rows), col, n, None


def _dw(s):
    """显示宽度：中文/全角算 2 格，用来对齐列表"""
    import unicodedata
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def _pad(s, width):
    return s + " " * max(0, width - _dw(s))


LABELS = [
    ("受控实验题库_v2.csv", "controlled-v2", "MAIN EXPERIMENT - use this"),
    ("受控实验题库.csv",    "controlled-v1", "old version, skip"),
    ("题库_候选60题.csv",   "real-60",       "generalization check - USE THIS"),
    ("受控实验题库_等长L400.csv", "padded-L400", "P0-3 equal-length control"),
]


def bank_label(fname):
    """给每个题库一个纯英文标签，控制台显示不了中文也能选对"""
    for name, label, note in LABELS:
        if fname == name:
            return label, note
    if "全量" in fname or "1319" in fname:
        return "full-bank", "expensive, big"
    return "other", ""


def print_banks():
    files = list_bank_files()
    print("04_templates problem banks  (type the NUMBER; a name also works):")
    for i, f in enumerate(files, 1):
        label, note = bank_label(f)
        total, col, n, err = bank_info(os.path.join(bank_dir(), f))
        if err:
            print("  [%d] %-14s %-22s READ FAILED: %s" % (i, label, note, err))
            continue
        print("  [%d] %-14s %-22s %4d problems   answers:%-11s %d/%d"
              % (i, label, note, total, col or "-", n, total))
        print("      file: %s" % f)
    if not files:
        print("  (no .csv found in 04_templates)")
    return files


def out_name_for(fname):
    """输出文件名：预设题库沿用 raw_controlled / raw_real60，其它用 raw_<题库名>.csv"""
    base = os.path.basename(fname)
    for k, v in PRESETS.items():
        if v == base:
            return OUT_NAMES[k]
    return "raw_%s.csv" % os.path.splitext(base)[0]


def resolve_bank(spec):
    """把 --bank 的值解释成 (题库绝对路径, 建议输出文件名)"""
    files = list_bank_files()
    s = (spec or "").strip()
    if not s:
        sys.exit("--bank is empty")
    if s in PRESETS:
        return os.path.join(bank_dir(), PRESETS[s]), OUT_NAMES[s]
    if s.isdigit():
        i = int(s)
        if not (1 <= i <= len(files)):
            sys.exit("Bank number %d is out of range (1~%d). Run with --list-banks first." % (i, len(files)))
        f = files[i - 1]
        return os.path.join(bank_dir(), f), out_name_for(f)
    if s.lower().endswith(".csv") or os.sep in s or "/" in s:
        p = s if os.path.isabs(s) else os.path.join(ROOT, s)
        if not os.path.exists(p):
            p2 = os.path.join(bank_dir(), os.path.basename(s))
            if not os.path.exists(p2):
                sys.exit("Bank file not found: %s" % s)
            p = p2
        return p, out_name_for(p)
    hits = [f for f in files if s in f]
    if len(hits) == 1:
        return os.path.join(bank_dir(), hits[0]), out_name_for(hits[0])
    if not hits:
        sys.exit("No bank name contains '%s'. Available:\n  " % s + "\n  ".join(files))
    sys.exit("'%s' matches several banks: %s\nBe more specific, or use the number." % (s, " / ".join(hits)))

def call_api(base, key, model, prompt, temperature, max_tokens, timeout=180):
    url = base.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                     {"role": "user", "content": prompt}],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer " + key,
    })
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = json.loads(r.read().decode("utf-8"))
    dt = time.time() - t0
    choice = (body.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    text = msg.get("content") or ""
    usage = body.get("usage") or {}
    # 不同厂商把"思考 token"放在不同字段，全部捞出来
    rt = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens")
    if rt is None:
        rt = usage.get("reasoning_tokens")
    if rt is None and msg.get("reasoning_content"):
        rt = "present_not_counted"
    return {
        "completion_tokens": usage.get("completion_tokens"),
        "prompt_tokens": usage.get("prompt_tokens"),
        "total_tokens": usage.get("total_tokens"),
        "reasoning_tokens": rt,
        "latency_s": round(dt, 2),
        "finish_reason": choice.get("finish_reason"),
        "raw_output": text,
    }

def mock_call(prompt, seed):
    # 空转模式：按字数粗略模拟，仅用于验证流程，数值没有任何意义
    import random
    rng = random.Random(seed)
    steps = prompt.count("。")
    est = int((len(prompt) * 0.55) + steps * rng.uniform(45, 75) + rng.gauss(0, 12))
    est = max(30, est)
    return {"completion_tokens": est, "prompt_tokens": int(len(prompt) * 0.6),
            "total_tokens": None, "reasoning_tokens": None, "latency_s": 0.01,
            "finish_reason": "stop", "raw_output": "（mock 输出）答案：0"}

# ---------- 标准答案识别与自动判分 ----------
# 不同题库的"答案列"叫法不一样：受控题库是 expect_ans，GSM8K 子集是 answer_only。
# 这里按顺序找第一个非空列，找不到就明确报告"本题库无标准答案"，而不是默默全空。
TRUTH_KEYS = ("expect_ans", "answer_only", "正确答案", "答案", "answer", "ground_truth", "gt")

def get_truth(p):
    for k in TRUTH_KEYS:
        v = p.get(k)
        if v is not None and str(v).strip() != "":
            return str(v).strip()
    return ""

def to_num(s):
    """把 '1,234' / '$12.5' / '3/4' / '25%' / '12.0' 统一成 float；转不了返回 None"""
    if s is None:
        return None
    t = str(s).strip()
    if not t:
        return None
    t = t.replace(",", "").replace("，", "").replace("$", "").replace("＄", "")
    t = t.replace("美元", "").replace("元", "").strip()
    pct = t.endswith("%") or t.endswith("％")
    if pct:
        t = t.rstrip("%％").strip()
    m = re.fullmatch(r"-?\d+(?:\.\d+)?", t)
    if m:
        v = float(t)
        return v / 100.0 if pct else v
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)", t)
    if m and float(m.group(2)) != 0:
        return float(m.group(1)) / float(m.group(2))
    m = re.search(r"-?\d+(?:\.\d+)?", t)
    if m:
        v = float(m.group(0))
        return v / 100.0 if pct else v
    return None

def extract_answer(text):
    """优先取「答案：X」，其次「最终答案」「#### X」，最后退回全文最后一个数字"""
    if not text:
        return ""
    for pat in (r"答案\s*[:：]\s*([^\n。；;]{1,40})",
                r"最终答案\s*[:：]?\s*([^\n。；;]{1,40})",
                r"####\s*([^\n]{1,40})"):
        m = re.findall(pat, text)
        if m:
            cand = m[-1].strip()
            n = re.search(r"-?\d[\d,]*(?:\.\d+)?(?:\s*/\s*\d+)?\s*[%％]?", cand)
            if n:
                return n.group(0).replace(",", "").replace(" ", "").replace("％", "%")
            return cand[:40]
    nums = re.findall(r"-?\d[\d,]*(?:\.\d+)?", text)
    return nums[-1].replace(",", "") if nums else ""

def judge(ans, exp):
    """返回 (is_correct, 说明)：1 对 / 0 错 / "" 无法判定"""
    if exp is None or str(exp).strip() == "":
        return "", "no_gt"
    if ans is None or str(ans).strip() == "":
        return 0, "no_answer"
    a, e = to_num(ans), to_num(exp)
    if a is not None and e is not None:
        if abs(a - e) < 1e-6:
            return 1, "num"
        # 百分号口径可能不一致（答案写 25%，标准答案写 25 或 0.25），两种口径都试一次
        for x, y in ((a / 100.0, e), (a, e / 100.0)):
            if abs(x - y) < 1e-6:
                return 1, "num_pct"
        return 0, "num"
    return int(str(ans).strip() == str(exp).strip()), "str"

def _derive_steps(d, b):
    """真实题库只有 depth/width 时，按 n_steps = D*B + [B>1] 推算步数"""
    try:
        d = int(float(d)); b = int(float(b))
    except (TypeError, ValueError):
        return ""
    return d * b + (1 if b > 1 else 0)

def _permission_exit(path):
    sys.exit(
        "[EXIT] Cannot open result file for writing:\n"
        "       %s\n"
        "  Most likely it is OPEN IN WPS OFFICE or EXCEL (they lock the file),\n"
        "  or the file is read-only / being synced.\n"
        "  Fix: close that file in WPS/Excel, then run this step again.\n"
        "  Rows already recorded are kept and will be skipped automatically,\n"
        "  so you will NOT pay twice for them." % path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--problems", default=os.path.join(ROOT, "04_templates", "题库_候选60题.csv"))
    ap.add_argument("--out", default=os.path.join(ROOT, "06_results", "raw.csv"))
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--max-tokens", type=int, default=2048)
    ap.add_argument("--provider", default="openai", help="openai | mock")
    ap.add_argument("--model", default=os.environ.get("LLM_MODEL", "deepseek-chat"))
    ap.add_argument("--bank", default="",
                    help="题库：序号(1,2,...) | controlled | real | 文件名 | 文件名片段 | 路径")
    ap.add_argument("--list-banks", action="store_true", help="列出 04_templates 里所有题库后退出")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--sleep", type=float, default=0.0)
    a = ap.parse_args()

    if a.list_banks:
        print_banks()
        return

    if a.bank:
        p, outf = resolve_bank(a.bank)
        a.problems = p
        if a.out == os.path.join(ROOT, "06_results", "raw.csv"):
            a.out = os.path.join(ROOT, "06_results", outf)
        print("bank -> %s" % os.path.relpath(p, ROOT))
        total, col, n, _ = bank_info(p)
        print("        %d problems; answer column = %s; %d/%d have answers" % (total, col or "-", n, total))

    base = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com/v1")
    key = os.environ.get("LLM_API_KEY", "")
    if a.provider != "mock" and not key:
        sys.exit("Set LLM_API_KEY first (also LLM_BASE_URL / LLM_MODEL if needed)")

    # 先探一下输出文件能不能写：被 WPS/Excel 占用时，趁还没花任何 token 就退出
    if os.path.exists(a.out):
        try:
            open(a.out, "a", encoding="utf-8-sig").close()
        except PermissionError:
            _permission_exit(a.out)

    if a.provider != "mock":
        # 预检：先花不到 1 分钱确认 Key 能用，避免正式跑 375 次才发现 Key 是错的
        print("Preflight: spending about 1 token to check the key ...")
        try:
            _r = call_api(base, key, a.model, "1+1=?", 0.0, 16)
            print("  Preflight OK: the key works. Starting the real run.")
        except urllib.error.HTTPError as e:
            sys.exit("  Preflight failed: HTTP %s %s\n  Usual causes: key copied incompletely / no balance / network blocked.\n  The run never started and nothing was charged."
                     % (e.code, e.reason))
        except Exception as e:
            sys.exit("  Preflight failed: %s: %s\n  The run never started and nothing was charged." % (type(e).__name__, e))

    probs = list(csv.DictReader(open(a.problems, encoding="utf-8-sig")))
    if a.limit:
        probs = probs[:a.limit]
    for i, p in enumerate(probs):                     # 有的题库用 uid 而不是 题号
        p["题号"] = p.get("题号") or p.get("uid") or ("R%03d" % (i + 1))
    truth_col = next((k for k in TRUTH_KEYS if k in probs[0]), None) if probs else None
    n_truth = sum(1 for x in probs if get_truth(x) != "")
    print("bank %s: %d problems; answer column = %s; %d/%d have answers"
          % (os.path.basename(a.problems), len(probs), truth_col or "-", n_truth, len(probs)))
    if not n_truth:
        print("!! WARNING: no answer column found. is_correct stays empty, Table 4 accuracy is meaningless.")
        print("!! accepted column names: " + " / ".join(TRUTH_KEYS))
    os.makedirs(os.path.dirname(a.out), exist_ok=True)

    fields = ["题号", "D_depth", "B_branch", "n_steps", "model", "rep",
              "prompt_tokens", "completion_tokens", "reasoning_tokens", "total_tokens",
              "latency_s", "finish_reason", "extracted_answer", "expect_ans", "is_correct",
              "raw_output", "ts"]
    done = set()
    if os.path.exists(a.out):
        for row in csv.DictReader(open(a.out, encoding="utf-8-sig")):
            done.add((row["题号"], row["rep"], row["model"]))
        print(f"Resuming: {len(done)} rows already recorded")

    new_file = not os.path.exists(a.out) or os.path.getsize(a.out) == 0
    try:
        f = open(a.out, "a", newline="", encoding="utf-8-sig")
    except PermissionError:
        _permission_exit(a.out)
    except OSError as e:
        sys.exit("[EXIT] Cannot open result file %s for writing: %s" % (a.out, e))
    w = csv.DictWriter(f, fieldnames=fields)
    if new_file:
        w.writeheader()

    total = len(probs) * a.reps
    k = 0
    fail_streak = 0
    n_judged = n_ok = n_no_gt = 0          # 判分统计：判了几条 / 对几条 / 没有标准答案几条
    for p in probs:
        for rep in range(1, a.reps + 1):
            k += 1
            if (p["题号"], str(rep), a.model) in done:
                continue
            prompt = p["题目文本"]
            try:
                if a.provider == "mock":
                    res = mock_call(prompt, hash((p["题号"], rep)) & 0xffff)
                else:
                    res = call_api(base, key, a.model, prompt, a.temperature, a.max_tokens)
            except urllib.error.HTTPError as e:
                if e.code in (401, 403, 402):
                    f.close()
                    sys.exit(f"[{k}/{total}] HTTP {e.code} {e.reason}\n"
                             f"Auth or balance problem, stopped. Finished rows are kept in {a.out}.\n"
                             f"Check the key and the account balance.")
                fail_streak += 1
                print(f"[{k}/{total}] HTTP {e.code} {e.reason} -- skipped (fail streak {fail_streak})")
                if fail_streak >= 5:
                    f.close()
                    sys.exit("5 requests failed in a row, stopped (likely network). Finished rows are kept; rerun to resume.")
                time.sleep(3); continue
            except Exception as e:
                fail_streak += 1
                print(f"[{k}/{total}] error {type(e).__name__}: {e} -- skipped (fail streak {fail_streak})")
                if fail_streak >= 5:
                    f.close()
                    sys.exit("5 requests failed in a row, stopped (likely network). Finished rows are kept; rerun to resume.")
                time.sleep(3); continue
            fail_streak = 0
            ans = extract_answer(res["raw_output"])
            exp = get_truth(p)
            ok, why = judge(ans, exp)
            if why == "no_gt":
                n_no_gt += 1
            else:
                n_judged += 1
                n_ok += int(ok)
            if n_judged <= 5 or why != "num":
                print("      judge: got=%r expect=%r -> %s (%s)" % (ans, exp, ok, why))
            row = {
                "题号": p["题号"],
                "D_depth": p.get("D_depth") or p.get("depth") or "",
                "B_branch": p.get("B_branch") or p.get("width") or "",
                "n_steps": p.get("n_steps") or _derive_steps(p.get("D_depth") or p.get("depth"),
                                                             p.get("B_branch") or p.get("width")),
                "model": a.model, "rep": rep,
                "prompt_tokens": res["prompt_tokens"], "completion_tokens": res["completion_tokens"],
                "reasoning_tokens": res["reasoning_tokens"], "total_tokens": res["total_tokens"],
                "latency_s": res["latency_s"], "finish_reason": res["finish_reason"],
                "extracted_answer": ans, "expect_ans": exp, "is_correct": ok,
                "raw_output": res["raw_output"].replace("\n", "\\n")[:4000],
                "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            w.writerow(row); f.flush()
            print(f"[{k}/{total}] {p['题号']} rep{rep} -> out_tokens={res['completion_tokens']} "
                  f"correct={ok} finish={res['finish_reason']}")
            if a.sleep: time.sleep(a.sleep)
    f.close()
    print("Done. Results written to:", a.out)
    if n_judged:
        print("Scoring: %d rows judged, %d correct (%.1f%%); %d rows have no reference answer"
              % (n_judged, n_ok, 100.0 * n_ok / n_judged, n_no_gt))
    elif n_no_gt:
        print("Scoring: none of the %d rows has a reference answer; is_correct stays empty, so only tokens can be analyzed." % n_no_gt)

if __name__ == "__main__":
    main()
