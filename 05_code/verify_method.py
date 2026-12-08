# -*- coding: utf-8 -*-
"""方法验证（关卡 0）：先人为设定真值，看 OLS 能不能把它估回来。

用途：在花钱跑实验之前，证明"你的题量和设计足以分辨 b1 和 b2"。
注意：这里估出来的数不是实验结论，只是方法自检。

依赖：只用 Python 标准库（不需要 numpy / pandas）
用法：python 05_code/verify_method.py
"""
import math
import random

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


import sys


def solve(A, b):
    n = len(A)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(M[r][col]))
        if abs(M[piv][col]) < 1e-12:
            return None
        M[col], M[piv] = M[piv], M[col]
        pv = M[col][col]
        for j in range(col, n + 1):
            M[col][j] /= pv
        for r in range(n):
            if r == col:
                continue
            f = M[r][col]
            if f:
                for j in range(col, n + 1):
                    M[r][j] -= f * M[col][j]
    return [M[i][n] for i in range(n)]


def invert(A):
    n = len(A)
    cols = []
    for j in range(n):
        e = [1.0 if i == j else 0.0 for i in range(n)]
        c = solve(A, e)
        if c is None:
            return None
        cols.append(c)
    return [[cols[j][i] for j in range(n)] for i in range(n)]


def mv(M, v):
    return [sum(M[i][j] * v[j] for j in range(len(v))) for i in range(len(M))]


def main():
    TRUE_A, TRUE_B1, TRUE_B2, SIGMA = math.log(200), 1.20, 0.60, 0.18
    REPS = 5
    rng = random.Random(7)

    D, B = [], []
    for d in range(1, 6):
        for b in range(1, 4):
            for _ in range(REPS):
                D.append(float(d))
                B.append(float(b))
    n = len(D)
    y = [TRUE_A + TRUE_B1 * math.log(D[i]) + TRUE_B2 * math.log(B[i]) + rng.gauss(0, SIGMA)
         for i in range(n)]
    X = [[1.0, math.log(D[i]), math.log(B[i])] for i in range(n)]
    k = 3

    # (X'X)^-1 与 X'y
    XtX = [[sum(X[r][i] * X[r][j] for r in range(n)) for j in range(k)] for i in range(k)]
    Xty = [sum(X[r][i] * y[r] for r in range(n)) for i in range(k)]
    inv = invert(XtX)
    beta = mv(inv, Xty)

    resid = [y[r] - sum(X[r][i] * beta[i] for i in range(k)) for r in range(n)]
    ssr = sum(r * r for r in resid)
    ybar = sum(y) / n
    sst = sum((v - ybar) ** 2 for v in y)
    s2 = ssr / (n - k)
    se = [math.sqrt(max(inv[i][i] * s2, 0)) for i in range(k)]
    r2 = 1 - ssr / sst

    print("设定真值: b1=%.2f  b2=%.2f  噪声sigma=%.2f  n=%d" % (TRUE_B1, TRUE_B2, SIGMA, n))
    print("OLS 估回: b1=%.3f±%.3f  b2=%.3f±%.3f  R2=%.3f" % (beta[1], se[1], beta[2], se[2], r2))

    # 核心检验 H0: b1 = b2，c = (0, 1, -1)
    c = [0.0, 1.0, -1.0]
    diff = sum(c[i] * beta[i] for i in range(k))
    cic = 0.0                       # c' (X'X)^-1 c
    tmp = mv(inv, c)
    cic = sum(c[i] * tmp[i] for i in range(k))
    se_diff = math.sqrt(max(cic * s2, 0))
    t = diff / se_diff if se_diff else 0.0
    print("H0: b1=b2 -> 差=%.3f±%.3f  t=%.2f  %s" %
          (diff, se_diff, t, "显著不同" if abs(t) > 1.99 else "分不出来"))

    print("翻译: 深度翻倍 -> token x%.2f ; 广度翻倍 -> token x%.2f" % (2 ** beta[1], 2 ** beta[2]))

    base = 6 ** beta[1]
    alt = 3 ** beta[1] * 2 ** beta[2]
    print("同样6步: D=6,B=1 -> 相对%.2f ; D=3,B=2 -> 相对%.2f ; 省 %.0f%%" %
          (base, alt, 100 * (1 - alt / base)))


if __name__ == "__main__":
    main()
