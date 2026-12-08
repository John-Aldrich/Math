# -*- coding: utf-8 -*-
"""envcheck.py —— 环境自检：Python、标准库、项目文件、网络。只读，不改任何东西。"""
import os
import sys
import urllib.error
import urllib.request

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
NEED = [
    ("04_templates", "受控实验题库.csv", "受控实验题库（gen_problems.py 生成）"),
    ("04_templates", "题库_全量_1319题_带结构特征.csv", "GSM8K 全量结构题库"),
    ("02_datasets/gsm8k_zh", "GSM8K_zh.json", "GSM8K 中文数据集"),
    ("05_code", "run_experiment.py", ""),
    ("05_code", "analyze.py", ""),
]

print("=" * 46)
print(" Environment check")
print("=" * 46)
print()
print("[1] Python engine:", sys.version.split()[0], "|", sys.executable)
try:
    import csv, json, math, random, argparse, statistics, ssl  # noqa: F401
    print("    OK standard library complete (csv/json/math/random/ssl ...)")
except Exception as e:
    print("    missing stdlib module:", e)

print()
print("[2] Project files:")
missing = 0
for d, f, note in NEED:
    p = os.path.join(ROOT, d.replace("/", os.sep), f)
    ok = os.path.exists(p)
    if not ok:
        missing += 1
    size = ("%.1f MB" % (os.path.getsize(p) / 1048576)) if ok else ""
    print("    %s %s  %s" % ("[OK]  " if ok else "[MISS]", f, size))
    if note and not ok:
        print("          note:", note)

print()
print("[3] Network (api.deepseek.com):")
try:
    urllib.request.urlopen("https://api.deepseek.com", timeout=12)
    print("    OK reachable")
except urllib.error.HTTPError as e:
    print("    OK reachable (server said %d, which is normal without a key)" % e.code)
except Exception as e:
    print("    cannot connect:", type(e).__name__, e)
    print("    On a school network / lab machine, try a phone hotspot instead.")

print()
if missing:
    print("RESULT: %d file(s) missing. Run 1_generate_banks.bat first." % missing)
else:
    print("RESULT: environment OK. Next step: 1_generate_banks.bat")
