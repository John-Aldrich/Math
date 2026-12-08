# -*- coding: utf-8 -*-
"""
生成两份复核/改写材料（0 元，不调模型）：
  1) 07_rdag/D_B复核表_60题.csv     —— 人工标注 D/B 的空白表（含 R-DAG/旧列/改进版三套参照）
  2) 04_templates/改写清单_30题_v1.md —— 三臂小干预改写清单（形式化 / 句序打乱 / 注入干扰数）
用法：
  runtime\\python.exe 05_code\\make_review_and_rewrite.py
"""
import csv, json, math, re, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding='utf-8')

BANK = os.path.join(ROOT, '04_templates', '题库_候选60题.csv')
DET = os.path.join(ROOT, '07_rdag', 'rdag_60题详情.json')
IMP = os.path.join(ROOT, '07_rdag', 'D_B_改进版_60题.csv')
OUT_SHEET = os.path.join(ROOT, '07_rdag', 'D_B复核表_60题.csv')
OUT_LIST = os.path.join(ROOT, '04_templates', '改写清单_30题_v1.md')

NUM = re.compile(r'-?\d+(?:\.\d+)?')


def read_csv(p):
    with open(p, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def as_int(x, default=0):
    try:
        return int(float(str(x).strip()))
    except Exception:
        return default


# ---------------------------------------------------------------- 复核表
def build_sheet():
    bank = {r['题号']: r for r in read_csv(BANK)}
    det = json.load(open(DET, encoding='utf-8'))
    imp = {r['题号']: r for r in read_csv(IMP)}
    cols = ['题号', 'uid', '题目文本', '参考答案', '参考步数n_steps',
            'R-DAG步数', 'R-DAG深度D', 'R-DAG宽度B', 'R-DAG保守D', 'R-DAG保守B',
            '旧D', '旧B', '改进版D', '改进版B', '改进版来源', '改进版可信度',
            '人工步数N', '人工深度D', '人工宽度B', '是否有干扰信息', '备注']
    rows = []
    for q in sorted(bank):
        b = bank[q]
        d = det.get(q, {})
        i = imp.get(q, {})
        rows.append({
            '题号': q,
            'uid': b.get('uid', ''),
            '题目文本': b.get('题目文本', ''),
            '参考答案': b.get('answer_only', ''),
            '参考步数n_steps': b.get('n_steps', ''),
            'R-DAG步数': d.get('n_steps', ''),
            'R-DAG深度D': d.get('depth', ''),
            'R-DAG宽度B': d.get('width', ''),
            'R-DAG保守D': d.get('depth_保守', ''),
            'R-DAG保守B': d.get('width_保守', ''),
            '旧D': i.get('旧D', ''),
            '旧B': i.get('旧B', ''),
            '改进版D': i.get('新D', ''),
            '改进版B': i.get('新B', ''),
            '改进版来源': i.get('来源', ''),
            '改进版可信度': i.get('可信度', ''),
            '人工步数N': '', '人工深度D': '', '人工宽度B': '',
            '是否有干扰信息': '', '备注': '',
        })
    with open(OUT_SHEET, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print('复核表 ->', OUT_SHEET, len(rows), '行')


# ---------------------------------------------------------------- 改写清单
def steps_of(det_entry):
    return det_entry.get('steps', []) or []


def numbers_in(text):
    return [n for n in NUM.findall(text or '')]


def norm_expr(expr):
    """100*.3 -> 100×0.3；数字统一成常规写法。"""
    s = str(expr or '').replace('*', '×').replace('/', '÷')
    s = re.sub(r'(?<![\d.])\.(\d+)', r'0.\1', s)   # .3 -> 0.3
    s = re.sub(r'(\d+)\.(?![0-9])', r'\1', s)      # 30. -> 30
    return s.strip()


def formal_text(entry):
    """形式化版草案：保留运算顺序，删除命名/叙事/指代。
    ⚠ 自动生成，公式可能依赖语文语境，必须人工确认可执行。"""
    steps = steps_of(entry)
    nums = []
    for n in numbers_in(entry.get('question_zh', '')):
        if n not in nums:
            nums.append(n)
    head = ('已知数值：' + '、'.join(nums) + '。') if nums else '已知：见下。'
    if not steps:
        return head + '\n请按题意计算，只输出最终结果。\n最终结果：'
    lines = []
    for s in steps:
        expr = norm_expr(s.get('expr'))
        lines.append('步骤%d：%s' % (s.get('i', 0), expr))
    body = '\n'.join(lines)
    return (head + '\n按下列顺序计算，最后只输出最终结果（不要解释）：\n'
            + body + '\n最终结果：')


def shuffle_text(text):
    """句序打乱版：句子不拆，只把说明句倒序，问句留最后。"""
    parts = [p.strip() for p in re.split(r'(?<=[。？！])', text or '') if p.strip()]
    if len(parts) <= 2:
        return text
    q = parts[-1]
    body = parts[:-1]
    return ''.join(list(reversed(body))) + q


def distractor_number(text, answer):
    used = set(numbers_in(text))
    m = int(answer * 0.6) + 17 if answer else 17
    for _ in range(50):
        if str(m) not in used and m > 0:
            return m
        m += 13
    return 42


def distractor_text(text, answer):
    m = distractor_number(text, answer)
    parts = [p.strip() for p in re.split(r'(?<=[。？！])', text or '') if p.strip()]
    if len(parts) <= 1:
        return text
    ins = '另外，他去年在另一家店花过%d美元。' % m
    return parts[0] + ins + ''.join(parts[1:])


def build_list(n_pick=30):
    bank = {r['题号']: r for r in read_csv(BANK)}
    det = json.load(open(DET, encoding='utf-8'))
    qs = sorted(bank, key=lambda q: (as_int(bank[q]['n_steps'], 99), q))
    pick = qs[::2][:n_pick]
    out = []
    out.append('# 三臂小干预改写清单（30 题，v1 待审）\n')
    out.append('> 目的：在同一道题上只动一个"语言旋钮"，测"表述"对输出 token 的贡献。\n'
               '> 生成方式：`05_code/make_review_and_rewrite.py` 自动生成，**必须人工过一遍**再跑。\n')
    out.append('## 设计\n')
    out.append('| 臂 | 只改什么 | 预期方向 | 识别什么 |\n|---|---|---|---|\n'
               '| A 形式化 | 删命名/叙事/指代，只留数值与运算顺序 | token 下降 | 表述总成本 γ + 结构保留下的 c |\n'
               '| B 句序打乱 | 句子不拆，只倒序（问句留最后） | token 不变或略升 | 位置效应 S |\n'
               '| C 注入干扰数 | 加一个看似相关的数字，不参与运算 | token 上升 | 无关数字 N_irr |\n')
    out.append('**跑法**：每臂 30 题 × 3 次 = 90 次；A/B/C 共 270 次。\n'
               '若先省预算：只跑 A 臂（90 次）。\n')
    out.append('## 拟合方程（配对差分，题目固定效应被差掉）\n')
    out.append('```\nΔlnT_i = lnT_i(NL) − lnT_i(臂) = γ + δ·中介_i + u_i\n```\n'
               '- 每臂单独算平均 Δ 与 95%CI（配对 t 检验），这就是该中介的弹性；\n'
               '- 三臂一起进回归时，δ_A 仅对"结构保留"的部分可解释。\n')
    out.append('## 人工重写的样子（对照样板，A 臂应该长这样）\n')
    out.append('**P001 原题**：约翰领养了一只狗。他带狗去美容，这花了100美元。'
               '由于他是新客户，美容师给了他30%的折扣。美容费用是多少？\n')
    out.append('**P001 A 臂（正确写法）**：\n```\n'
               '已知：原价 100，折扣率 30%。\n'
               '按以下顺序算，只输出最终数字：\n'
               '① 折扣额 = 100 × 30%\n'
               '② 实付 = 100 − ①\n```\n'
               '—— 保留了"两步、先乘后减"的结构，删掉了领养、新客户、美容师这些叙事，'
               '也没有泄露中间结果 30。\n')
    out.append('**P023 A 臂（正确写法）**：\n```\n'
               '已知：三人合计 45 分；甲比乙多 20；甲比丙多 10。\n'
               '设甲 = x，求乙的值。只输出数字。\n```\n'
               '—— 自动草案会写出 "25-20" 这种依赖语境的式子，那是错的；'
               '人工重写要把数量关系显式写成方程。\n')
    out.append('> **下面每题的 A 臂都是自动草案**，只保证"数值和运算顺序来自参考答案"，'
               '不保证脱离语文可解。请按上面两个样板逐题改写；若某题自动草案已正确，标个 ✓ 即可。\n')
    for k, q in enumerate(pick, 1):
        b = bank[q]
        d = det.get(q, {})
        text = b.get('题目文本', '')
        ans = b.get('answer_only', '')
        try:
            ans_f = float(ans)
        except Exception:
            ans_f = 0.0
        out.append('---\n')
        out.append('## %d. %s（n_steps=%s，参考答 %s，R-DAG D=%s B=%s）\n'
                   % (k, q, b.get('n_steps'), ans, d.get('depth'), d.get('width')))
        out.append('**原题**\n')
        out.append('```\n%s\n```\n' % text)
        out.append('**A 形式化**\n')
        out.append('```\n%s\n```\n' % formal_text(d))
        out.append('**B 句序打乱**\n')
        out.append('```\n%s\n```\n' % shuffle_text(text))
        out.append('**C 注入干扰数**\n')
        out.append('```\n%s\n```\n' % distractor_text(text, ans_f))
    # 尾部说明
    out.append('---\n')
    out.append('## 人工检查清单\n')
    out.append('1. A 臂是否**只**删了命名/叙事，运算顺序与数值一个没改？\n'
               '2. A 臂是否意外泄露答案（步骤里出现了最终结果）？有则改成"步骤N：<表达式>"不带等号结果。\n'
               '3. B 臂倒序后是否仍然**可解**（信息没丢）？不可解的句子就移回原位。\n'
               '4. C 臂注入的数字是否**真的用不上**？若模型会拿它算，就换一个。\n'
               '5. 30 题是否覆盖 n_steps 2–8 与 token 高/低两端？\n')
    md = '\n'.join(out)
    with open(OUT_LIST, 'w', encoding='utf-8') as f:
        f.write(md)
    print('改写清单 ->', OUT_LIST, len(pick), '题')


if __name__ == '__main__':
    build_sheet()
    build_list()
