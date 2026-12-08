# -*- coding: utf-8 -*-
# Regenerate the package manifest (U disk copy checklist).
# Usage: python 05_code/make_manifest.py
# Excludes: aaaa/ (local scratch dir), __pycache__, *.bak_* backups, and the manifest itself.
import os, io, hashlib, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, '包内文件清单.txt')
SKIP_DIRS = {'aaaa', '_archive', '__pycache__', '.git'}

def wanted(rel):
    parts = rel.split(os.sep)
    if any(p in SKIP_DIRS for p in parts):
        return False
    base = parts[-1]
    if '.bak_' in base:
        return False
    if rel == '包内文件清单.txt':
        return False
    return True

def sha16(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()[:16]

files = []
for dp, dns, fns in os.walk(ROOT):
    dns[:] = [d for d in dns if d not in SKIP_DIRS]
    for fn in fns:
        full = os.path.join(dp, fn)
        rel = os.path.relpath(full, ROOT)
        if wanted(rel):
            files.append((rel, os.path.getsize(full), full))
files.sort(key=lambda t: t[0].lower())

total = sum(s for _, s, _ in files)
out = []
out.append('包内文件清单（%d 个文件，约 %.1f MB）' % (len(files), total / 1048576.0))
out.append('')
out.append('用途：把这个文件夹拷到 U 盘 / 另一台电脑后，用本清单核对文件有没有漏拷、有没有拷坏。')
out.append('核对方法（可选）：在文件夹里按住 Shift 右键 → 在此处打开 PowerShell，然后运行')
out.append('  Get-FileHash -Algorithm SHA256 -Path (Get-ChildItem -Recurse -File) | Select Path,Hash')
out.append('对比下面每行的 sha256 前 16 位；拷坏的文件字节数会和这里不一致。')
out.append('重新生成本清单：双击运行 4 步以外，命令行执行 python 05_code/make_manifest.py')
out.append('')
out.append('%-56s%8s  %s' % ('相对路径', '字节数', 'sha256(前16位)'))
for rel, size, full in files:
    if len(rel) > 56:
        out.append('%s  %d  %s' % (rel, size, sha16(full)))
    else:
        out.append('%-56s%8d  %s' % (rel, size, sha16(full)))
out.append('')
out.append('合计：%d 个文件，%d 字节（约 %.1f MB）' % (len(files), total, total / 1048576.0))
txt = '\r\n'.join(out) + '\r\n'
io.open(OUT, 'w', encoding='utf-8-sig', newline='').write(txt)
print('WROTE %s' % OUT)
print('files=%d total=%d (%.1f MB)' % (len(files), total, total / 1048576.0))
for rel, size, full in files[:3]:
    print('  sample', rel, size)