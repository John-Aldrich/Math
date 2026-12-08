# -*- coding: utf-8 -*-
"""把 题库_候选60题_v2.csv 合并回 题库_候选60题.csv（P052 已换成 uid 7768）。

用法：先关掉 WPS / Excel 里打开的题库文件，再双击 6_应用题库替换.bat。
本脚本只做一件事：备份旧文件 -> 用 v2 覆盖 -> 删除 v2。
"""
import os, shutil, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TPL = os.path.join(ROOT, "04_templates")
V2 = os.path.join(TPL, "题库_候选60题_v2.csv")
DST = os.path.join(TPL, "题库_候选60题.csv")


def say(t):
    try:
        if sys.stdout.isatty():
            import ctypes
            from ctypes import c_void_p, c_wchar_p, byref, c_int
            h = c_void_p(ctypes.windll.kernel32.GetStdHandle(-11))
            n = c_int(0)
            if ctypes.windll.kernel32.WriteConsoleW(h, c_wchar_p(t), len(t), byref(n), None):
                return
    except Exception:
        pass
    sys.stdout.write(t)


def out(t):
    say(t + "\n")


def main():
    tries = 60
    for a in sys.argv[1:]:
        if a.startswith("--tries="):
            tries = int(a.split("=", 1)[1])
    if not os.path.exists(V2):
        out("Nothing to do: v2 file not found (already merged?).")
        return 0
    bak = None
    for i in range(tries):
        try:
            if bak is None:
                bak = DST + ".bak_" + time.strftime("%Y%m%d_%H%M%S")
                shutil.copyfile(DST, bak)
            shutil.copyfile(V2, DST)
            os.remove(V2)
            out("OK: 题库_候选60题.csv 已换成新题（P052 = uid 7768，Darren 俯卧撑那题）。")
            out("旧文件备份：" + os.path.basename(bak))
            out("v2 临时文件已删除。")
            return 0
        except (IOError, OSError):
            if i == 0:
                out("题库文件正被占用（WPS / Excel 打开着）。")
                out("请先在 WPS 里关闭 题库_候选60题.csv，脚本每 2 秒自动重试……")
            time.sleep(2)
    out("重试 %d 次仍失败。" % tries)
    out("请关闭 04_templates\\题库_候选60题.csv 后重新运行本程序。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
