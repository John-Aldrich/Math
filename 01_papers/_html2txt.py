# -*- coding: utf-8 -*-
"""把 ar5iv 的 HTML 转成可读纯文本（只用于阅读与总结，不参与分析）。
用法：python _html2txt.py <in.html> <out.txt>
"""
import html
import re
import sys

BLOCK = ("p|div|section|li|tr|h1|h2|h3|h4|h5|h6|br|table|caption|figcaption|blockquote|dt|dd")


def to_text(raw):
    s = re.sub(r"(?is)<script.*?</script>", " ", raw)
    s = re.sub(r"(?is)<style.*?</style>", " ", s)
    s = re.sub(r"(?is)<head.*?</head>", " ", s)
    s = re.sub(r"(?is)<nav.*?</nav>", " ", s)
    # 保留标题层级
    s = re.sub(r"(?is)<h1[^>]*>", "\n\n===== ", s)
    s = re.sub(r"(?is)<h2[^>]*>", "\n\n--- ", s)
    s = re.sub(r"(?is)<h3[^>]*>", "\n\n· ", s)
    s = re.sub(r"(?is)</h[1-6]>", " =====\n", s)
    s = re.sub(r"(?i)<(?:%s)\b[^>]*>" % BLOCK, "\n", s)
    s = re.sub(r"(?i)</(?:%s)>" % BLOCK, "\n", s)
    s = re.sub(r"(?is)<[^>]+>", "", s)
    s = html.unescape(s)
    s = s.replace("\u00a0", " ")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    lines = []
    for ln in s.split("\n"):
        ln = ln.strip()
        if ln:
            lines.append(ln)
    return "\n".join(lines)


def main():
    src, dst = sys.argv[1], sys.argv[2]
    with open(src, "r", encoding="utf-8", errors="replace") as f:
        raw = f.read()
    txt = to_text(raw)
    with open(dst, "w", encoding="utf-8") as f:
        f.write(txt)
    print("wrote %s  chars=%d  lines=%d" % (dst, len(txt), txt.count("\n") + 1))


if __name__ == "__main__":
    main()
