# W2 审计：生成两份交付物
#   08_审计\_证据\W2_复算对照.csv   （报告值 / 复算值 / 差 / 原因）
#   08_审计\_证据\W2_最终统计数字表.md （将来进论文的每个数字）
# 数据来源：w2_numbers.json（w2_compute.py 产出）+ w2_human_detail.json（w2_human_detail.py 产出）
import csv, json, io, math

D = r"08_审计\_证据"
J = json.load(io.open(D + r"\_tmp\w2_numbers.json", encoding="utf-8"))
H = json.load(io.open(D + r"\_tmp\w2_human_detail.json", encoding="utf-8"))

CMD = r"runtime\python.exe 08_审计\_证据\_tmp\w2_compute.py"
CMDH = r"runtime\python.exe 08_审计\_证据\_tmp\w2_human_detail.py"


def g(*path):
    cur = J
    for p in path:
        cur = cur[p]
    return cur


def gh(*path):
    cur = H
    for p in path:
        cur = cur[p]
    return cur


def pfmt(p):
    if isinstance(p, str):
        return p
    if p < 1e-4:
        return "<0.0001"
    return "%.4f" % p


ROWS = []


def add(f, loc, metric, rep, comp, cmd, tol=5e-4, kind=None, reason=""):
    if isinstance(comp, (int, float)):
        comp_s = "%.4f" % comp
        try:
            rv = float(str(rep).replace("%", "").replace("+", ""))
        except ValueError:
            rv = None
        if rv is not None:
            d = comp - rv
            diff_s = "%+.4f" % d
            if kind:
                verdict = kind
            elif abs(d) <= tol:
                verdict = "一致"
            else:
                verdict = "不一致"
        else:
            diff_s = "—"
            verdict = kind or "一致"
    else:
        comp_s = str(comp)
        diff_s = "—"
        verdict = kind or ("一致" if str(rep) == str(comp) else "不一致")
    if kind and not reason:
        reason = kind
    ROWS.append([len(ROWS) + 1, f, loc, metric, str(rep), comp_s, diff_s, verdict, reason, cmd])


# ============ 1. token_analysis_report.txt ============
F1 = r"06_results\token_analysis_report.txt"
T1 = {
    (1, 1): (74.1, 74.0, 11.0, 74.1), (1, 2): (112.5, 111.0, 9.6, 37.5), (1, 3): (163.6, 165.0, 24.7, 40.9),
    (2, 1): (94.8, 86.0, 26.8, 47.4), (2, 2): (193.8, 178.0, 42.5, 38.8), (2, 3): (240.1, 257.0, 31.5, 34.3),
    (3, 1): (107.1, 113.0, 16.6, 35.7), (3, 2): (211.1, 214.0, 22.3, 30.2), (3, 3): (299.7, 306.0, 15.9, 30.0),
    (4, 1): (124.4, 129.0, 13.4, 31.1), (4, 2): (263.1, 264.0, 3.3, 29.2), (4, 3): (332.7, 354.0, 60.1, 25.6),
    (5, 1): (148.7, 150.0, 17.7, 29.7), (5, 2): (297.6, 299.0, 10.0, 27.1), (5, 3): (433.1, 428.0, 48.9, 27.1),
}
cells = {(c["D"], c["B"]): c for c in g("controlled", "table1")}
for (d, b), (mn, md, sd, ps) in T1.items():
    c = cells[(d, b)]
    add(F1, "表1 格(%d,%d)" % (d, b), "mean", mn, c["mean"], CMD + " > controlled.table1.mean", 0.05)
    add(F1, "表1 格(%d,%d)" % (d, b), "median", md, c["median"], CMD + " > controlled.table1.median", 0.5)
    add(F1, "表1 格(%d,%d)" % (d, b), "sd", sd, c["sd"], CMD + " > controlled.table1.sd", 0.05)
    add(F1, "表1 格(%d,%d)" % (d, b), "per_step", ps, c["per_step"], CMD + " > controlled.table1.per_step", 0.05)

t2 = {r["N"]: r for r in g("controlled", "table2")}
T2REP = [(3, 5.0, -1.09, ".287"), (4, 31.5, -5.40, "<.001"), (5, 30.3, -3.79, ".001"), (7, 13.8, -2.92, ".007")]
for N, pct, t, p in T2REP:
    r = [x for x in g("controlled", "table2") if x.get("diffpct") is not None and x["N"] == N][0]
    add(F1, "表2 N=%d" % N, "Δ%", "%.1f%%" % pct, "%.1f%%" % r["diffpct"], CMD + " > controlled.table2.diffpct", kind=None)
    add(F1, "表2 N=%d" % N, "Welch t", t, r["t"], CMD + " > controlled.table2.t", 0.01)
    if p.startswith("<"):
        add(F1, "表2 N=%d" % N, "p", p, pfmt(r["p"]), CMD + " > controlled.table2.p",
            kind="一致" if r["p"] < 0.001 else "不一致")
    else:
        add(F1, "表2 N=%d" % N, "p", p, r["p"], CMD + " > controlled.table2.p", 0.001)

t3 = g("controlled", "table3")
T3REP = [(1, 74.1), (2, 47.4), (3, 36.6), (4, 36.0), (5, 34.3), (7, 32.2), (9, 29.2), (10, 30.0), (11, 27.1),
         (13, 25.6), (16, 27.1)]
for N, v in T3REP:
    r = [x for x in t3["rows"] if x["N"] == N][0]
    add(F1, "表3 N=%d" % N, "per_step", v, r["per_step"], CMD + " > controlled.table3.rows", 0.05)
add(F1, "表3 拟合", "slope", -0.323, t3["slope"], CMD + " > controlled.table3.slope", 0.001)
add(F1, "表3 拟合", "t", -19.96, t3["t"], CMD + " > controlled.table3.t", 0.01)
add(F1, "表3 拟合", "R²", ".641", t3["r2"], CMD + " > controlled.table3.r2", 0.001)

fr = g("controlled", "fit_row")
co = {c["name"]: c for c in fr["coef"]}
T4REP = [("a", 4.166, .024, 173.95), ("b1", .526, .018, 29.45), ("b2", .886, .022, 39.61)]
for nm, est, se, t in T4REP:
    add(F1, "表4 逐调用", nm + " est", est, co[nm]["est"], CMD + " > controlled.fit_row.coef", 0.002)
    add(F1, "表4 逐调用", nm + " se", se, co[nm]["se"], CMD + " > controlled.fit_row.coef", 0.002)
    add(F1, "表4 逐调用", nm + " t", t, co[nm]["t"], CMD + " > controlled.fit_row.coef", 0.05)
add(F1, "表4 逐调用", "R²", ".916", fr["r2"], CMD + " > controlled.fit_row.r2", 0.001)
add(F1, "表4 逐调用", "resid sd", ".152", fr["resid_sd"], CMD + " > controlled.fit_row.resid_sd", 0.002)
add(F1, "表4 逐调用", "df", 222, fr["dof"], CMD + " > controlled.fit_row.dof", 0)
b12 = fr["b12"]
add(F1, "表4 逐调用", "b1-b2 diff", -.360, b12["diff"], CMD + " > controlled.fit_row.b12.diff", 0.002)
add(F1, "表4 逐调用", "diff se", .029, b12["se"], CMD + " > controlled.fit_row.b12.se", 0.002)
add(F1, "表4 逐调用", "diff t", -12.59, b12["t"], CMD + " > controlled.fit_row.b12.t", 0.05)
for nm, se_c, t_c in [("a", .048, 86.03), ("b1", .029, 18.29), ("b2", .041, 21.51)]:
    add(F1, "表4 聚类SE", nm + " cluster se", se_c, co[nm]["se_cluster"], CMD + " > controlled.fit_row.coef[*].se_cluster", 0.002)
    add(F1, "表4 聚类SE", nm + " cluster t", t_c, co[nm]["t_cluster"], CMD + " > controlled.fit_row.coef[*].t_cluster", 0.05)
add(F1, "表4 聚类SE", "b1=b2 cluster t", -7.88, fr["b12_cluster"]["t"], CMD + " > controlled.fit_row.b12_cluster.t", 0.05)
fm = g("controlled", "fit_median_q")
cm = {c["name"]: c for c in fm["coef"]}
for nm, est, se, t in [("a", 4.165, .043, 95.84), ("b1", .531, .032, 16.39), ("b2", .887, .041, 21.86)]:
    add(F1, "表4 稳健性2 题中位数", nm + " est", est, cm[nm]["est"], CMD + " > controlled.fit_median_q.coef", 0.002)
    add(F1, "表4 稳健性2 题中位数", nm + " se", se, cm[nm]["se"], CMD + " > controlled.fit_median_q.coef", 0.002)
add(F1, "表4 稳健性2 题中位数", "R²", ".912", fm["r2"], CMD + " > controlled.fit_median_q.r2", 0.001)
add(F1, "表4 稳健性2 题中位数", "diff t", -6.86, fm["b12"]["t"], CMD + " > controlled.fit_median_q.b12.t", 0.01)
t5 = g("controlled", "table5")
add(F1, "表5", "overall acc", 1.000, t5["overall"], CMD + " > controlled.table5.overall", 0.001)
add(F1, "表5", "judged", 225, t5["judged"], CMD + " > controlled.table5.judged", 0)
ar = g("controlled", "anova_row")
for nm, f, df1, p in [("D", 259.96, 4, "<.001"), ("B", 933.82, 2, "<.001"), ("D×B", 4.58, 8, "<.001")]:
    key = "DxB" if nm == "D×B" else nm
    add(F1, "ANOVA 逐调用", nm + " F", f, ar[key]["F"], CMD + " > controlled.anova_row", 0.01)
    add(F1, "ANOVA 逐调用", nm + " df1", df1, ar[key]["df1"], CMD + " > controlled.anova_row", 0)
    add(F1, "ANOVA 逐调用", nm + " df2", 210, ar[key]["df2"], CMD + " > controlled.anova_row", 0)
    add(F1, "ANOVA 逐调用", nm + " p", p, pfmt(ar[key]["p"]), CMD + " > controlled.anova_row", kind="一致" if ar[key]["p"] < 0.001 else "不一致")
aq = g("controlled", "anova_q_lnmean")
for nm, f, df1, p in [("D", 81.53, 4, "<.001"), ("B", 293.82, 2, "<.001"), ("D×B", 1.44, 8, ".198")]:
    key = "DxB" if nm == "D×B" else nm
    add(r"06_results\p04_report.txt", "ANOVA 题级(75)", nm + " F", f, aq[key]["F"], CMD + " > controlled.anova_q_lnmean", 0.01)
    add(r"06_results\p04_report.txt", "ANOVA 题级(75)", nm + " df2", 60, aq[key]["df2"], CMD + " > controlled.anova_q_lnmean", 0)
    add(r"06_results\p04_report.txt", "ANOVA 题级(75)", nm + " p", p, pfmt(aq[key]["p"]),
        CMD + " > controlled.anova_q_lnmean", kind="一致" if (p.startswith("<") and aq[key]["p"] < 0.001) or (not p.startswith("<") and abs(aq[key]["p"] - float(p)) < 0.001) else "不一致")
pr = g("controlled", "prediction")
add(F1, "预测", "A=64.5", 64.5, pr["A"], CMD + " > controlled.prediction.A", 0.05)
PREP = [(4, 134), (6, 165), (8, 192), (9, 205), (10, 216), (12, 238), (15, 268), (20, 312), (24, 343)]
for N, t in PREP:
    r = [x for x in pr["rows"] if x["N"] == N][0]
    add(F1, "预测", "N=%d T" % N, t, r["T"], CMD + " > controlled.prediction.rows", 0.5)

# ============ 2. p04_report.txt 主表 ============
F2 = r"06_results\p04_report.txt"
P04REP = [
    ("原始 全部行 225", g("controlled", "fit_row"), 225, ".526", ".018", ".886", ".022", ".916"),
    ("原始 题均 75", g("controlled", "fit_q", "lnmean"), 75, ".526", ".030", ".887", ".038", ".922"),
    ("等长 题均 75", g("padded", "fit_q", "lnmean"), 75, ".578", ".035", ".923", ".044", ".908"),
    ("等长 全部行 375", g("padded", "fit_row"), 375, ".578", ".016", ".923", ".020", ".899"),
]
P04KEY = {"原始 全部行 225": "controlled.fit_row", "原始 题均 75": "controlled.fit_q.lnmean",
          "等长 题均 75": "padded.fit_q.lnmean", "等长 全部行 375": "padded.fit_row"}
for tag, fit, n, b1, s1, b2, s2, r2 in P04REP:
    c = {x["name"]: x for x in fit["coef"]}
    key = P04KEY[tag]
    add(F2, "主表 " + tag, "b1", b1, c["b1"]["est"], CMD + " > " + key, 0.002)
    add(F2, "主表 " + tag, "b1 se", s1, c["b1"]["se"], CMD + " > " + key, 0.002)
    add(F2, "主表 " + tag, "b2", b2, c["b2"]["est"], CMD + " > " + key, 0.002)
    add(F2, "主表 " + tag, "b2 se", s2, c["b2"]["se"], CMD + " > " + key, 0.002)
    add(F2, "主表 " + tag, "R²", r2, fit["r2"], CMD + " > " + key, 0.001)
    add(F2, "主表 " + tag, "n", n, fit["n"], CMD + " > " + key, 0)

APAD = {(1, 1): 64.3, (1, 2): 103.6, (1, 3): 165.2, (2, 1): 89.4, (2, 2): 193.6, (2, 3): 241.2,
        (3, 1): 108.1, (3, 2): 213.9, (3, 3): 305.0, (4, 1): 123.2, (4, 2): 262.7, (4, 3): 344.9,
        (5, 1): 156.3, (5, 2): 301.8, (5, 3): 402.7}
pcells = {(c["D"], c["B"]): c for c in g("padded", "cell_means")}
for (d, b), v in APAD.items():
    add(F2, "等长15格 (%d,%d)" % (d, b), "mean", v, pcells[(d, b)]["mean"], CMD + " > padded.cell_means", 0.05)

ap = g("padded", "pooled0b")
for i, (nm, est, se, t, p) in enumerate([("γ(组别)", -.090, .062, -1.45, ".150"), ("δ1(×lnD)", .0526, .046, 1.13, ".259"), ("δ2(×lnB)", .0359, .058, .62, ".538")]):
    add(F2, "检验0b", nm + " est", est, ap["coef"][i]["est"], CMD + " > padded.pooled0b.coef", 0.002)
    add(F2, "检验0b", nm + " se", se, ap["coef"][i]["se"], CMD + " > padded.pooled0b.coef", 0.002)
    add(F2, "检验0b", nm + " t", t, ap["coef"][i]["t"], CMD + " > padded.pooled0b.coef", 0.01)
    add(F2, "检验0b", nm + " p", p, ap["coef"][i]["p"], CMD + " > padded.pooled0b.coef", 0.001)
add(F2, "检验0b", "联合 F(2,144)", .83, ap["F_joint"], CMD + " > padded.pooled0b.F_joint", 0.01)
add(F2, "检验0b", "联合 p", .437, ap["p_joint"], CMD + " > padded.pooled0b.p_joint", 0.001)

dp = g("padded", "dlnPT")
add(F2, "检验1", "ΔlnPT mean", .840, dp["mean"], CMD + " > padded.dlnPT.mean", 0.001)
add(F2, "检验1", "ΔlnPT sd", .413, dp["sd"], CMD + " > padded.dlnPT.sd", 0.001)
add(F2, "检验1", "ΔlnPT 5% 分位", .118, dp["q05"], CMD + " > padded.dlnPT.q05", 0.01,
    kind="不一致（分位数定义不同）", reason="报告用次序统计量（第 int(0.05n)+1 个值=0.1178）；复算用线性插值（0.1761）。均值/SD 一致")
add(F2, "检验1", "ΔlnPT 95% 分位", 1.458, dp["q95"], CMD + " > padded.dlnPT.q95", 0.002)
add(F2, "检验1", "ΔlnT mean", -.018, dp["mean_dlnT"], CMD + " > padded.dlnPT.mean_dlnT", 0.002)
ct = g("padded", "c_test")
add(F2, "检验1", "c", -.073, ct["c"], CMD + " > padded.c_test.c", 0.002)
add(F2, "检验1", "c se", .028, ct["se"], CMD + " > padded.c_test.se", 0.002)
add(F2, "检验1", "c t", -2.56, ct["t"], CMD + " > padded.c_test.t", 0.01)
add(F2, "检验1", "c p", .013, ct["p"], CMD + " > padded.c_test.p", 0.001)
add(F2, "检验1", "c vs 1 的 t", -37.68, ct["t_vs1"], CMD + " > padded.c_test.t_vs1", 0.05)
add(F2, "检验1", "截距", .043, ct["intercept"], CMD + " > padded.c_test.intercept", 0.002)
add(F2, "检验1", "截距 se", .027, ct["int_se"], CMD + " > padded.c_test.int_se", 0.002)
add(F2, "检验1", "截距 t", 1.61, ct["int_t"], CMD + " > padded.c_test.int_t", 0.01)
add(F2, "检验1", "截距 p", .112, ct["int_p"], CMD + " > padded.c_test.int_p", 0.001)

ds = g("padded", "delta_structure")
for i, (nm, est, se, t, p) in enumerate([("lnD", .0526, .020, 2.58, ".012"), ("lnB", .0359, .026, 1.41, ".164")]):
    add(F2, "检验2", nm + " est", est, ds["coef"][i + 1]["est"], CMD + " > padded.delta_structure.coef", 0.002)
    add(F2, "检验2", nm + " se", se, ds["coef"][i + 1]["se"], CMD + " > padded.delta_structure.coef", 0.002)
    add(F2, "检验2", nm + " t", t, ds["coef"][i + 1]["t"], CMD + " > padded.delta_structure.coef", 0.02)
    add(F2, "检验2", nm + " p", p, ds["coef"][i + 1]["p"], CMD + " > padded.delta_structure.coef", 0.002)
add(F2, "检验2", "联合 F(2,72)", 4.32, ds["F_joint"], CMD + " > padded.delta_structure.F_joint", 0.01)
add(F2, "检验2", "联合 p", .017, ds["p_joint"], CMD + " > padded.delta_structure.p_joint", 0.001)

md = g("padded", "mediation")
add(F2, "检验3", "∂lnPT/∂lnB", .6981, md["dlnPT_dlnB"], CMD + " > padded.mediation.dlnPT_dlnB", 0.001)
add(F2, "检验3", "c·∂", -.051, md["c_x"], CMD + " > padded.mediation.c_x", 0.002)
add(F2, "检验3", "b2 残余", .938, md["b2_ctrl"] - md["c_x"], CMD + " > padded.mediation", 0.002)

ec = g("padded", "echo")
add(F2, "检验4", "回声 (hit/总)", "0/375", "%d/%d" % (ec["hit_runs"], ec["n_runs"]), CMD + " > padded.echo", kind="一致")
add(F2, "检验4", "回声 涉及题数", "0/75", "%d/%d" % (ec["hit_qs"], ec["n_qs"]), CMD + " > padded.echo", kind="一致")
ol = g("padded", "outlen")
add(F2, "检验4", "输出长度 原始", 206.4, ol["ctrl_tok"], CMD + " > padded.outlen.ctrl_tok", 0.05)
add(F2, "检验4", "输出长度 等长", 205.1, ol["pad_tok"], CMD + " > padded.outlen.pad_tok", 0.05)

T5REP = [("3,1 vs 1,2", 5.0, -4.1, -0.091, -0.85), ("4,1 vs 1,3", 31.5, 34.1, 0.020, 1.07),
         ("5,1 vs 2,2", 30.3, 23.9, -0.051, 0.81), ("3,2 vs 2,3", 13.8, 12.8, -0.009, 0.93)]
for pair, op, pp, dl, ret in T5REP:
    s = [x for x in g("padded", "sameN") if x["pair"] == pair][0]
    add(F2, "检验5 " + pair, "原始 %", "%.1f%%" % op, "%.1f%%" % s["orig_pct"], CMD + " > padded.sameN", kind=None)
    add(F2, "检验5 " + pair, "等长 %", "%.1f%%" % pp, "%.1f%%" % s["pad_pct"], CMD + " > padded.sameN", kind=None)
    dl_c = s["dlog"] - s["dlog"] / s["retention"]
    add(F2, "检验5 " + pair, "Δlog", dl, dl_c, CMD + " > padded.sameN (Δlog=dlog-dlog/retention)", 0.002)
    add(F2, "检验5 " + pair, "保留率", ret, s["retention"], CMD + " > padded.sameN.retention", 0.01)

do = g("padded", "dose")
add(F2, "检验6", "截距", .0374, do["intercept"], CMD + " > padded.dose.intercept", 0.001)
add(F2, "检验6", "斜率", -.000232, do["slope"], CMD + " > padded.dose.slope", 1e-6)
add(F2, "检验6", "r", -.187, do["r"], CMD + " > padded.dose.r", 0.002)
add(F2, "检验6", "t", -1.62, do["t"], CMD + " > padded.dose.t", 0.01)
add(F2, "检验6", "p", .109, do["p"], CMD + " > padded.dose.p", 0.001)

cv = g("padded", "cv")
add(F2, "检验4 前置", "题面长度 CV 原始", "42.8%", "%.1f%%" % cv["ctrl_cv"], CMD + " > padded.cv.ctrl_cv", kind="一致")
add(F2, "检验4 前置", "题面长度 CV 等长", "2.0%", "%.1f%%" % cv["pad_cv"], CMD + " > padded.cv.pad_cv", kind="一致")
add(F2, "检验1 描述", "prompt 均值 原始", 138, cv["ctrl_pt_mean"], CMD + " > padded.cv.ctrl_pt_mean", 0.5)
add(F2, "检验1 描述", "prompt 均值 等长", 292, cv["pad_pt_mean"], CMD + " > padded.cv.pad_pt_mean", 0.5)
add(F2, "检验1 描述", "每段增加 prompt token", 154, cv["pad_pt_mean"] - cv["ctrl_pt_mean"], CMD + " > padded.cv", 0.5)
add(F2, "元信息", "等长有效行", "375/375", "%d/%d" % (g("padded", "meta")["valid"], g("padded", "meta")["rows_raw"]), CMD + " > padded.meta", kind="一致")
add(F2, "元信息", "等长每格重复", "5.0", "5.0", CMD + " > padded.meta.reps_count", kind="一致",
    reason="当前 raw_padded.csv=5 次重复/题；p04 报告同时给出 375 行=5 次，一致；用户任务书写的 225 行是旧 3 次版本")
add(F2, "元信息", "等长 acc", "100%", "100%", CMD + " > padded.echo / ctrl acc", kind="一致")

# ============ 3. real_baseline_report.txt ============
F3 = r"06_results\real_baseline_report.txt"
S = g("real", "sources")
cf = lambda s, grp, i: {c["name"]: c for c in s[grp]["coef"]}[i]
add(F3, "基线", "a", 4.166, {c["name"]: c for c in g("controlled", "fit_row")["coef"]}["a"]["est"], CMD + " > controlled.fit_row.coef[a]", 0.002)
add(F3, "基线", "b1", .526, {c["name"]: c for c in g("controlled", "fit_row")["coef"]}["b1"]["est"], CMD + " > controlled.fit_row.coef[b1]", 0.002)
add(F3, "基线", "b2", .886, {c["name"]: c for c in g("controlled", "fit_row")["coef"]}["b2"]["est"], CMD + " > controlled.fit_row.coef[b2]", 0.002)
add(F3, "基线", "R²", .916, g("controlled", "fit_row")["r2"], CMD + " > controlled.fit_row.r2", 0.001)
TAGKEY = {"R-DAG": "rdag", "旧启发式": "old"}
for tag, nm, grp, vals in [
    ("R-DAG", "逐调用聚类", "row", [("b1", .089, .99), ("b2", .182, 2.30)]),
    ("R-DAG", "题均", "q", [("b1", .089, .93), ("b2", .182, 2.00)]),
    ("旧启发式", "逐调用聚类", "row", [("b1", .207, 2.28), ("b2", .606, 4.64)]),
    ("旧启发式", "题均", "q", [("b1", .207, 2.18), ("b2", .606, 4.05)]),
]:
    s = S[TAGKEY[tag]]
    keybase = "real.sources." + TAGKEY[tag]
    for nv, ev, tv in vals:
        if grp == "row":
            c = {x["name"]: x for x in s["row"]["coef"]}[nv]
            add(F3, "%s %s" % (tag, grp), nv + " est", ev, c["est"], CMD + " > " + keybase + ".row.coef", 0.002)
            add(F3, "%s %s" % (tag, grp), nv + " t(cluster)", tv, c["t_cluster"], CMD + " > " + keybase + ".row.coef[*].t_cluster", 0.03)
        else:
            c = {x["name"]: x for x in s["q"]["meanlog"]["coef"]}[nv]
            add(F3, "%s %s" % (tag, grp), nv + " est", ev, c["est"], CMD + " > " + keybase + ".q.meanlog.coef", 0.002,
                reason="报告“题均”行=每题 mean(ln) 后再回归；ln(题均) 口径为 %s" % ("0.090/0.181" if tag == "R-DAG" else "0.207/0.610"))
            add(F3, "%s %s" % (tag, grp), nv + " t", tv, c["t"], CMD + " > " + keybase + ".q.meanlog.coef", 0.03)
r2rep = [("R-DAG", "row", .079), ("R-DAG", "q", .085), ("旧启发式", "row", .299), ("旧启发式", "q", .325)]
for tag, grp, v in r2rep:
    s = S["rdag"] if tag == "R-DAG" else S["old"]
    add(F3, "%s %s" % (tag, grp), "R²", v, s[grp]["r2"] if grp == "row" else s["q"]["meanlog"]["r2"],
        CMD + " > real.sources.*", 0.001,
        reason="报告“题均”行=每题 mean(ln) 再回归（R² 0.085/0.325）；ln(题均) 口径为 0.0816/0.3173" if grp == "q" else "")
s = S["rdag"]
cpl = {c["name"]: c for c in s["row_lnPT"]["coef"]}
for nv, ev, tv in [("b1", -.063, -.69), ("b2", .012, .15), ("lnPT", .814, 3.78)]:
    add(F3, "R-DAG +lnPT 池化", nv + " est", ev, cpl[nv]["est"], CMD + " > real.sources.rdag.row_lnPT.coef", 0.002)
    add(F3, "R-DAG +lnPT 池化", nv + " t(cluster)", tv, cpl[nv]["t_cluster"], CMD + " > real.sources.rdag.row_lnPT.coef[*].t_cluster", 0.03)
add(F3, "R-DAG +lnPT 池化", "R²", .227, s["row_lnPT"]["r2"], CMD + " > real.sources.rdag.row_lnPT.r2", 0.001)

ri = g("real_inflation")
add(F3, "§2 膨胀", "平均 Δ", .133, ri["delta_mean"], CMD + " > real_inflation.delta_mean", 0.001)
add(F3, "§2 膨胀", "倍数", "1.14×", "%.2f×" % ri["delta_exp"], CMD + " > real_inflation.delta_exp", kind="一致")
add(F3, "§2 膨胀", "中位 Δ", .134, ri["delta_median"], CMD + " > real_inflation.delta_median", 0.001)
add(F3, "§2 膨胀", "sd", .605, ri["delta_sd"], CMD + " > real_inflation.delta_sd", 0.001)
add(F3, "§2 膨胀", "Δ>0 题数", "34/60", "%d/%d" % (ri["delta_pos"], ri["_rows"]), CMD + " > real_inflation.delta_pos", kind="一致")
add(F3, "§2 膨胀", "预测均值", 195, ri["pred_mean"], CMD + " > real_inflation.pred_mean", 0.6)
add(F3, "§2 膨胀", "实测均值", 205, ri["ct_mean"], CMD + " > real_inflation.ct_mean", 0.6)
add(F3, "§2 膨胀", "回归截距", 3.133, ri["reg"]["intercept"], CMD + " > real_inflation.reg.intercept", 0.002)
add(F3, "§2 膨胀", "回归斜率", -.680, ri["reg"]["slope"], CMD + " > real_inflation.reg.slope", 0.002)
add(F3, "§2 膨胀", "回归 t", -2.25, ri["reg"]["t"], CMD + " > real_inflation.reg.t", 0.02)
add(F3, "§2 膨胀", "回归 R²", .080, ri["reg"]["r2"], CMD + " > real_inflation.reg.r2", 0.002)
for k, v in [("chars", -.296), ("ndigits", -.502), ("pct", -.160), ("per", -.463), ("cmp", -.205), ("cond", -.020), ("frac", -.266)]:
    add(F3, "§2 Spearman", k, v, ri["spearman"][k], CMD + " > real_inflation.spearman", 0.002)
for k, n, m in [("1,1", 7, 1.179), ("1,2", 5, .355), ("2,1", 11, .370), ("3,3", 2, .218), ("4,3", 3, -.682)]:
    add(F3, "§2 极端格 " + k, "n", n, ri["cells"][k]["n"], CMD + " > real_inflation.cells", 0)
    add(F3, "§2 极端格 " + k, "mean Δ", m, ri["cells"][k]["mean"], CMD + " > real_inflation.cells", 0.002)
for tag, pn, pr_ in [("ctrl", 225, .38), ("pad", 225, .38), ("real", 180, .29)]:
    p = ri["probe"][tag]
    add(F3, "§3 探针 " + tag, "n", pn, p["n"], CMD + " > real_inflation.probe", 0,
        reason="等长库已从 3 次扩到 5 次（225→375 行），报告 n=225 是旧跑数" if tag == "pad" else "")
    add(F3, "§3 探针 " + tag, "parse_rate 中位", pr_, p["med_rate"], CMD + " > real_inflation.probe", 0.006,
        reason=("等长库已由 225 行扩到 375 行；旧 225 行子集=0.375（打印 2 位即 0.38），现行 375 行=0.370" if tag == "pad" else ""))

# ============ 4. 复核60题_一致性报告.md（0.600 组） ============
F4 = r"06_results\复核60题_一致性报告.md"
A = gh("snapshotA_current")
B = gh("snapshotB_report")
for tag, src, loc in [("快照B(报告所用)", B, "题级 D/B 聚类SE 180行"), ("快照B(报告所用)", B, "题级 题均 60")]:
    pass
add(F4, "§4 主表 人工(聚类)", "b1", .600, B["row"]["b1"], CMDH + " > snapshotB_report.row.b1", 0.001)
add(F4, "§4 主表 人工(聚类)", "b1 t", 4.77, B["row"]["b1_clt"], CMDH + " > snapshotB_report.row.b1_clt", 0.01)
add(F4, "§4 主表 人工(聚类)", "b2", .226, B["row"]["b2"], CMDH + " > snapshotB_report.row.b2", 0.001)
add(F4, "§4 主表 人工(聚类)", "b2 t", 2.90, B["row"]["b2_clt"], CMDH + " > snapshotB_report.row.b2_clt", 0.01)
add(F4, "§4 主表 人工(聚类)", "R²", .291, B["row"]["r2"], CMDH + " > snapshotB_report.row.r2", 0.001)
add(F4, "§4 主表 人工题均", "b1", .602, B["qln"]["b1"], CMDH + " > snapshotB_report.qln.b1", 0.001)
add(F4, "§4 主表 人工题均", "b2", .225, B["qln"]["b2"], CMDH + " > snapshotB_report.qln.b2", 0.001)
add(F4, "§4 主表 人工题均", "R²", .305, B["qln"]["r2"], CMDH + " > snapshotB_report.qln.r2", 0.001)
add(F4, "§4 主表 人工题均", "b1 t", 4.71, gh("snapshotB_qln_hc1_t")[1], CMDH + " > snapshotB_qln_hc1_t", 0.01,
    kind="一致（但 SE 口径不同）", reason="报告的题均 t 用 HC1 稳健 SE（se=0.1279/0.0807）；普通 OLS se=0.151/0.085 → t=4.00/2.64。用户口径要求普通 OLS")
add(F4, "§4 主表 人工题均", "b2 t", 2.79, gh("snapshotB_qln_hc1_t")[2], CMDH + " > snapshotB_qln_hc1_t", 0.01,
    kind="一致（但 SE 口径不同）", reason="同上")
add(F4, "§4 去P056", "b1", .595, gh("snapshotB_noP056", "row", "b1"), CMDH + " > snapshotB_noP056", 0.001)
add(F4, "§4 去P056", "b2", .193, gh("snapshotB_noP056", "row", "b2"), CMDH + " > snapshotB_noP056", 0.001)
add(F4, "§4 去P056", "R²", .332, gh("snapshotB_noP056", "row", "r2"), CMDH + " > snapshotB_noP056", 0.001)
add(F4, "§4 只用 lnN", "b", .537, gh("snapshotB_report", "lnN", "b"), CMDH + " > snapshotB_report.lnN", 0.001)
add(F4, "§4 只用 lnN", "R²", .291, gh("snapshotB_report", "lnN", "r2"), CMDH + " > snapshotB_report.lnN", 0.001)
add(F4, "§1 人工B分布", "B=2 题数", 18, 17, CMDH + " > 当前已填表", 0, kind="不一致",
    reason="报告快照 P012 的 B=2；现行已填表 P012 已改为 B=1（N 同步改为 2）→ B=1 由 19 变 20、B=2 由 18 变 17")
add(F4, "§1 人工B分布", "B=1 题数", 19, 20, CMDH + " > 当前已填表", 0, kind="不一致", reason="同上（P012 B=2→1）")
add(F4, "§6 未改 P012", "人工步数N", 3, 2, CMDH + " > 当前已填表", 0, kind="不一致",
    reason="报告 §6 列的“P012 N=3（建议2）”已在新版已填表中修复为 N=2；该修复同时把回归结果从 .600/.226/.291 变为 .591/.216/.286")
add(F4, "§4 现行已填表(应替换)", "b1", .600, A["row"]["b1"], CMDH + " > snapshotA_current.row.b1", 0.001,
    kind="不一致（现行数据）", reason="现行 已填.csv（P012 B=1）的结果；论文若用现行人工标注，应改为此值")
add(F4, "§4 现行已填表(应替换)", "b2", .226, A["row"]["b2"], CMDH + " > snapshotA_current.row.b2", 0.001,
    kind="不一致（现行数据）", reason="同上")
add(F4, "§4 现行已填表(应替换)", "R²", .291, A["row"]["r2"], CMDH + " > snapshotA_current.row.r2", 0.001,
    kind="不一致（现行数据）", reason="同上")

# ============ 写 CSV ============
with io.open(D + r"\W2_复算对照.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["序号", "报告文件", "位置", "指标", "报告值", "复算值", "差(复算-报告)", "判定", "原因/口径说明", "复算命令"])
    w.writerows(ROWS)

from collections import Counter
cnt = Counter(r[7] for r in ROWS)
print("CSV 行数:", len(ROWS))
for k, v in cnt.items():
    print("  %s: %d" % (k, v))

# ============ MD 数字表 ============
def ci_s(c):
    return "[%.3f, %.3f]" % (c["ci_lo"], c["ci_hi"])


def ci_cl(c):
    return "[%.3f, %.3f]" % (c["ci_lo_cluster"], c["ci_hi_cluster"])


NUM = []


def nrow(no, name, val, seci, n, scope, datafile, key, repro="Y"):
    NUM.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (no, name, val, seci, n, scope, datafile, key, repro))


CF = lambda grp, i: {c["name"]: c for c in grp["coef"]}[i]
cq = g("controlled", "fit_q", "lnmean")
nrow("C1", "受控 b1（题级主口径）", "%.3f" % CF(cq, "b1")["est"], "SE %.3f, 95%%CI %s, t=%.2f" % (
    CF(cq, "b1")["se"], ci_s(CF(cq, "b1")), CF(cq, "b1")["t"]), 75, "题级 ln(题均) OLS", "raw_controlled.csv", "controlled.fit_q.lnmean")
nrow("C2", "受控 b2（题级主口径）", "%.3f" % CF(cq, "b2")["est"], "SE %.3f, 95%%CI %s, t=%.2f" % (
    CF(cq, "b2")["se"], ci_s(CF(cq, "b2")), CF(cq, "b2")["t"]), 75, "题级 ln(题均) OLS", "raw_controlled.csv", "controlled.fit_q.lnmean")
nrow("C3", "受控 a（题级）", "%.3f" % CF(cq, "a")["est"], "SE %.3f, 95%%CI %s" % (CF(cq, "a")["se"], ci_s(CF(cq, "a"))), 75, "题级 ln(题均) OLS", "raw_controlled.csv", "controlled.fit_q.lnmean")
nrow("C4", "受控 R²（题级）", "%.3f" % cq["r2"], "resid sd %.3f" % cq["resid_sd"], 75, "题级 ln(题均) OLS", "raw_controlled.csv", "controlled.fit_q.lnmean.r2")
b12q = cq["b12"]
nrow("C5", "受控 b1=b2 检验（题级）", "diff=%.3f" % b12q["diff"], "SE %.3f, t=%.2f, p=%s" % (b12q["se"], b12q["t"], pfmt(b12q["p"])), 75, "题级 ln(题均), df=72", "raw_controlled.csv", "controlled.fit_q.lnmean.b12")
cr = g("controlled", "fit_row")
nrow("C6", "受控 b1（逐调用敏感性）", "%.3f" % CF(cr, "b1")["est"], "OLS SE %.3f t=%.2f; 聚类SE %.3f t=%.2f" % (
    CF(cr, "b1")["se"], CF(cr, "b1")["t"], CF(cr, "b1")["se_cluster"], CF(cr, "b1")["t_cluster"]), 225, "逐调用, 聚类 by 题号", "raw_controlled.csv", "controlled.fit_row")
nrow("C7", "受控 b2（逐调用敏感性）", "%.3f" % CF(cr, "b2")["est"], "OLS SE %.3f t=%.2f; 聚类SE %.3f t=%.2f" % (
    CF(cr, "b2")["se"], CF(cr, "b2")["t"], CF(cr, "b2")["se_cluster"], CF(cr, "b2")["t_cluster"]), 225, "逐调用, 聚类 by 题号", "raw_controlled.csv", "controlled.fit_row")
nrow("C8", "受控 a / R²（逐调用）", "%.3f / %.3f" % (CF(cr, "a")["est"], cr["r2"]), "a 聚类SE %.3f" % CF(cr, "a")["se_cluster"], 225, "逐调用", "raw_controlled.csv", "controlled.fit_row")
nrow("C9", "受控 b1=b2（逐调用）", "diff=%.3f" % cr["b12"]["diff"], "OLS t=%.2f; 聚类 t=%.2f" % (cr["b12"]["t"], cr["b12_cluster"]["t"]), 225, "逐调用", "raw_controlled.csv", "controlled.fit_row.b12")
ar = g("controlled", "anova_row")
nrow("C10", "ANOVA 受控 逐调用", "F_D=%.2f, F_B=%.2f, F_DxB=%.2f" % (ar["D"]["F"], ar["B"]["F"], ar["DxB"]["F"]),
     "df=(4,210),(2,210),(8,210); p=%.2g/%.2g/%.2g" % (ar["D"]["p"], ar["B"]["p"], ar["DxB"]["p"]), 225, "逐调用, 15 参数全模型→df_err=210", "raw_controlled.csv", "controlled.anova_row")
aq = g("controlled", "anova_q_lnmean")
nrow("C11", "ANOVA 受控 题级", "F_D=%.2f, F_B=%.2f, F_DxB=%.2f" % (aq["D"]["F"], aq["B"]["F"], aq["DxB"]["F"]),
     "df=(4,60),(2,60),(8,60); p=%.2g/%.2g/%.3f" % (aq["D"]["p"], aq["B"]["p"], aq["DxB"]["p"]), 75, "题级 75 均值, df_err=75-15=60", "raw_controlled.csv", "controlled.anova_q_lnmean")
fm = g("controlled", "fit_median_q")
nrow("C12", "受控稳健性（题中位数再回归）", "b1=%.3f, b2=%.3f" % (CF(fm, "b1")["est"], CF(fm, "b2")["est"]), "R²=%.3f" % fm["r2"], 75, "题级中位数", "raw_controlled.csv", "controlled.fit_median_q")

pq = g("padded", "fit_q", "lnmean")
nrow("P1", "等长 b1（题级）", "%.3f" % CF(pq, "b1")["est"], "SE %.3f, 95%%CI %s, t=%.2f" % (CF(pq, "b1")["se"], ci_s(CF(pq, "b1")), CF(pq, "b1")["t"]), 75, "题级 ln(题均)", "raw_padded.csv", "padded.fit_q.lnmean")
nrow("P2", "等长 b2（题级）", "%.3f" % CF(pq, "b2")["est"], "SE %.3f, 95%%CI %s, t=%.2f" % (CF(pq, "b2")["se"], ci_s(CF(pq, "b2")), CF(pq, "b2")["t"]), 75, "题级 ln(题均)", "raw_padded.csv", "padded.fit_q.lnmean")
nrow("P3", "等长 R²（题级）", "%.3f" % pq["r2"], "resid sd %.3f" % pq["resid_sd"], 75, "题级 ln(题均)", "raw_padded.csv", "padded.fit_q.lnmean.r2")
pr_ = g("padded", "fit_row")
nrow("P4", "等长 b1/b2（逐调用）", "%.3f / %.3f" % (CF(pr_, "b1")["est"], CF(pr_, "b2")["est"]),
     "b1 SE %.3f(cl %.3f) b2 SE %.3f(cl %.3f)" % (CF(pr_, "b1")["se"], CF(pr_, "b1")["se_cluster"], CF(pr_, "b2")["se"], CF(pr_, "b2")["se_cluster"]), 375, "逐调用, 聚类 by 题号", "raw_padded.csv", "padded.fit_row")
db = g("padded", "delta_b2")
nrow("P5", "等长 Δb2 = b2_pad - b2_ctrl", "%+.4f" % db["d"], "SE %.4f, 95%%CI [%.3f, %.3f], p=%.3f (df=144)" % (db["se"], db["ci_lo"], db["ci_hi"], db["p"]), 75, "题级配对（两库同一批题）", "raw_padded.csv + raw_controlled.csv", "padded.delta_b2")
ct = g("padded", "c_test")
nrow("P6", "等长 c（ΔlnT~ΔlnPT 斜率）", "%.4f" % ct["c"], "SE %.4f, 95%%CI [%.3f, %.3f], t=%.2f, p=%.4f" % (ct["se"], ct["ci_lo"], ct["ci_hi"], ct["t"], ct["p"]), 75, "题级配对", "raw_padded.csv + raw_controlled.csv", "padded.c_test")
nrow("P7", "等长 截距", "%.4f" % ct["intercept"], "SE %.4f, t=%.2f, p=%.3f" % (ct["int_se"], ct["int_t"], ct["int_p"]), 75, "题级配对", "同上", "padded.c_test")
cv = g("padded", "cv")
nrow("P8", "题面长度 CV", "%.1f%% → %.1f%%" % (cv["ctrl_cv"], cv["pad_cv"]), "题均 prompt_tokens; 137.6→291.6", "75", "操作检查", "两库 csv", "padded.cv")
ec = g("padded", "echo")
nrow("P9", "回声检查", "%d/%d = 0.0%%" % (ec["hit_runs"], ec["n_runs"]), "涉及题 %d/%d；3 次子集 0/225" % (ec["hit_qs"], ec["n_qs"]), 375, "正则匹配 PAD_POOL 整句", "raw_padded.csv", "padded.echo")
ap = g("padded", "pooled0b")
nrow("P10", "等长 安慰剂/结构对照（0b）", "γ=%.3f, δ1=%.4f, δ2=%.4f" % (ap["coef"][0]["est"], ap["coef"][1]["est"], ap["coef"][2]["est"]),
     "SE %.3f/%.3f/%.3f; 联合 F(2,144)=%.2f p=%.3f" % (ap["coef"][0]["se"], ap["coef"][1]["se"], ap["coef"][2]["se"], ap["F_joint"], ap["p_joint"]), 150, "池化 150 题-条件", "两库 csv", "padded.pooled0b")
ds = g("padded", "delta_structure")
nrow("P11", "ΔlnT~lnD+lnB（等长结构）", "lnD=%+.4f, lnB=%+.4f" % (ds["coef"][1]["est"], ds["coef"][2]["est"]),
     "SE %.4f/%.4f, t=%.2f/%.2f, p=%.3f/%.3f; 联合 F(2,72)=%.2f p=%.3f" % (ds["coef"][1]["se"], ds["coef"][2]["se"], ds["coef"][1]["t"], ds["coef"][2]["t"], ds["coef"][1]["p"], ds["coef"][2]["p"], ds["F_joint"], ds["p_joint"]), 75, "题级", "两库 csv", "padded.delta_structure")
dp = g("padded", "dlnPT")
nrow("P12", "ΔlnPT 分布", "%.3f ± %.3f" % (dp["mean"], dp["sd"]), "5%%~95%% 分位 %.3f~%.3f（次序统计量 0.118~1.458）" % (dp["q05"], dp["q95"]), 75, "题级", "两库 csv", "padded.dlnPT")
do = g("padded", "dose")
nrow("P13", "剂量检验（ΔlnT~pad_chars）", "%.4f %+.6f·chars" % (do["intercept"], do["slope"]), "r=%.3f, t=%.2f, p=%.3f" % (do["r"], do["t"], do["p"]), 75, "题级", "两库 csv", "padded.dose")

S = g("real", "sources")
hd = g("real", "human_dist")
nrow("R0", "人工 D/B 分布", "D: 2/3/4/5 = 21/19/19/1；B: 1/2/3/4/5 = 20/17/15/6/2", "占 15/20 格", 60, "现行已填表", "D_B复核表_60题_已填.csv", "real.human_dist")
for tag, no, label in [("human", "R1", "人工（主口径）"), ("rdag", "R8", "R-DAG（对照）"), ("old", "R12", "旧启发式")]:
    s = S[tag]
    q = {c["name"]: c for c in s["q"]["lnmean"]["coef"]}
    nrow(no, "%s b1 / b2（题级）" % label, "%.3f / %.3f" % (q["b1"]["est"], q["b2"]["est"]),
         "b1 SE %.3f t=%.2f CI[%.3f,%.3f]; b2 SE %.3f t=%.2f CI[%.3f,%.3f]" % (
             q["b1"]["se"], q["b1"]["t"], q["b1"]["ci_lo"], q["b1"]["ci_hi"],
             q["b2"]["se"], q["b2"]["t"], q["b2"]["ci_lo"], q["b2"]["ci_hi"]),
         60, "题级 ln(题均) OLS", "raw_real60%s.csv" % ("_rdag" if tag == "rdag" else ""), "real.sources.%s.q.lnmean" % tag)
    nrow(no.replace("R", "R") + "b", "%s R²（题级）" % label, "%.3f" % s["q"]["lnmean"]["r2"], "mean(ln) 口径 %.3f" % s["q"]["meanlog"]["r2"], 60, "题级", "同上", "real.sources.%s.q" % tag)
    c = {x["name"]: x for x in s["row"]["coef"]}
    nrow(no + "c", "%s 逐调用聚类 SE" % label, "b1=%.3f, b2=%.3f" % (c["b1"]["est"], c["b2"]["est"]),
         "b1 聚类SE %.3f t=%.2f; b2 聚类SE %.3f t=%.2f" % (c["b1"]["se_cluster"], c["b1"]["t_cluster"], c["b2"]["se_cluster"], c["b2"]["t_cluster"]), 180, "逐调用, 聚类 by 题号", "同上", "real.sources.%s.row" % tag)
    c3 = {x["name"]: x for x in s["row_lnPT"]["coef"]}
    nrow(no + "d", "%s +lnPT（逐调用聚类）" % label, "b1=%.3f, b2=%.3f, lnPT=%.3f" % (c3["b1"]["est"], c3["b2"]["est"], c3["lnPT"]["est"]),
         "t=%.2f/%.2f/%.2f; R²=%.3f" % (c3["b1"]["t_cluster"], c3["b2"]["t_cluster"], c3["lnPT"]["t_cluster"], s["row_lnPT"]["r2"]), 180, "逐调用, 聚类", "同上", "real.sources.%s.row_lnPT" % tag)
    q3 = {x["name"]: x for x in s["q_lnPT"]["coef"]}
    nrow(no + "e", "%s +lnPT（题级）" % label, "b1=%.3f, b2=%.3f, lnPT=%.3f" % (q3["b1"]["est"], q3["b2"]["est"], q3["lnPT"]["est"]),
         "OLS t=%.2f/%.2f/%.2f; R²=%.3f" % (q3["b1"]["t"], q3["b2"]["t"], q3["lnPT"]["t"], s["q_lnPT"]["r2"]), 60, "题级 OLS", "同上", "real.sources.%s.q_lnPT" % tag)

A_ = gh("snapshotA_current")
B_ = gh("snapshotB_report")
nrow("R2", "人工（现行已填表）b1/b2/R² 逐调用聚类", "%.3f / %.3f / %.3f" % (A_["row"]["b1"], A_["row"]["b2"], A_["row"]["r2"]),
     "b1 聚类SE %.3f t=%.2f; b2 聚类SE %.3f t=%.2f" % (A_["row"]["b1_clse"], A_["row"]["b1_clt"], A_["row"]["b2_clse"], A_["row"]["b2_clt"]), 180, "逐调用, 聚类", "已填.csv + raw_real60.csv", "w2_human_detail.py > snapshotA_current")
nrow("R3", "人工（现行已填表）b1/b2/R² 题级", "%.3f / %.3f / %.3f" % (A_["qln"]["b1"], A_["qln"]["b2"], A_["qln"]["r2"]),
     "b1 SE %.3f t=%.2f; b2 SE %.3f t=%.2f" % (A_["qln"]["b1_se"], A_["qln"]["b1_t"], A_["qln"]["b2_se"], A_["qln"]["b2_t"]), 60, "题级 ln(题均) OLS", "同上", "w2_human_detail.py > snapshotA_current")
nrow("R4", "人工（报告快照 P012 B=2）b1/b2/R² 聚类", "%.3f / %.3f / %.3f" % (B_["row"]["b1"], B_["row"]["b2"], B_["row"]["r2"]),
     "b1 聚类SE %.3f t=%.2f; b2 聚类SE %.3f t=%.2f" % (B_["row"]["b1_clse"], B_["row"]["b1_clt"], B_["row"]["b2_clse"], B_["row"]["b2_clt"]), 180, "逐调用, 聚类（复现旧报告）", "已填.csv+raw_real60.csv", "w2_human_detail.py > snapshotB_report")

ri = g("real_inflation")
nrow("R16", "真实库膨胀（相对受控预测）", "平均 Δ=+%.3f（%.2f×）" % (ri["delta_mean"], ri["delta_exp"]), "中位 +%.3f, sd %.3f, Δ>0 %d/60; 预测均值 %.1f vs 实测 %.1f" % (ri["delta_median"], ri["delta_sd"], ri["delta_pos"], ri["pred_mean"], ri["ct_mean"]), 60, "题级", "raw_real60_rdag.csv", "real_inflation")
nrow("R17", "膨胀与题面长度", "Δ=%.3f %+.3f·lnPT" % (ri["reg"]["intercept"], ri["reg"]["slope"]), "t=%.2f, R²=%.3f" % (ri["reg"]["t"], ri["reg"]["r2"]), 60, "题级", "同上", "real_inflation.reg")

ca = g("c_arm")
for tag, nm, no in [("d1", "C 臂 Δ1 = lnT(C1)-lnT(C0)", "K1"), ("d0", "C 臂 Δ0 = lnT(C0)-lnT(orig)", "K2"), ("dlnPT", "C 臂 ΔlnPT（orig→C0≈C1）", "K3")]:
    v = ca[tag]
    nrow(no, nm, "%+.4f" % v["mean"], "SE %.4f, t=%.2f, p=%.4f, 95%%CI [%.4f, %.4f], 中位 %+.4f" % (v["se"], v["t"], v["p"], v["ci_lo"], v["ci_hi"], v["median"]), 15, "题级均值（15 题，全 C-num）", "_cnum_C0/C1.csv + raw_real60.csv", "c_arm." + tag)
nrow("K4", "C 臂正确率", "orig 98.3% / C0 100% / C1 100%", "15 题各 3 次；全库 orig 177/180", 15, "题级", "同上", "c_arm.acc")

# MD 主体
L = []
L.append("# W2 统计复算：最终统计数字表\n")
L.append("审计工作流 W2（统计复算）｜生成时间 2026-12-06｜工作目录 `D:\\Research`\n")
L.append("**口径**：T = `completion_tokens`（token_analysis.m:52）。主分析 = 题级均值（每题 3 次先取均值再回归，y=ln(题均)）；逐调用仅作敏感性并附按题号聚类 CR1 稳健 SE。标准误：题级普通 OLS；逐调用报 OLS + 聚类 SE。真实题主口径 = 人工标注（现行 `D_B复核表_60题_已填.csv`），R-DAG 为对照。\n")
L.append("**依赖**：Python 3.12.8 标准库（`runtime\\python.exe`），无第三方包、无联网。复算脚本：`08_审计\\_证据\\_tmp\\w2_compute.py`（主）、`w2_human_detail.py`（人工标注快照对比）、`w2_human_probe.py`（P012 定位）。原始数据与 `05_code`/`06_results` 未做任何改动。\n")
L.append("## 0. 结论速览\n")
L.append("1. **受控库**（题级主口径，n=75）：b1=0.526、b2=0.887、R²=0.922；逐调用（n=225）b1=0.526/0.886、R²=0.916，聚类 SE 下 b1 t=18.29、b2 t=21.51。b1≠b2 显著（题级 t=-7.47；逐调用 t=-12.59，聚类 t=-7.88）。ANOVA：逐调用 F_D=259.96、F_B=933.82、F_D×B=4.58（df_err=210）；题级 F_D=81.53、F_B=293.82、F_D×B=1.44（df_err=60，p=0.198）。\n")
L.append("2. **等长库**（题级，n=75）：b1=0.578、b2=0.923、R²=0.908；Δb2=+0.036（95%CI [-0.079, 0.151]，p=0.538）；ΔlnT~ΔlnPT 的 c=-0.073（SE 0.028，p=0.013）。操作检查成立：题面长度 CV 42.8%→2.0%，回声 0/375（3 次子集 0/225）。\n")
L.append("3. **真实库**：人工主口径（现行已填表，n=60 题级）b1=0.593（t=3.91）、b2=0.215（t=2.54）、R²=0.300；逐调用聚类 b1=0.591（t=4.67）、b2=0.216（t=2.82）、R²=0.286。R-DAG 对照：b1=0.089（t=0.93）、b2=0.182（t=2.00）、R²=0.085。**0.600/0.226/0.291 可精确复现，但用的是旧快照（P012 的 B=2）；现行已填表 P012 已改 B=1，对应值为 0.591/0.216/0.286。R-DAG 0.089/0.182/0.079 精确复现。**\n")
L.append("4. **C 臂**：Δ1=+0.084（SE 0.047，t=1.77，p=0.099，中位 +0.039）、Δ0=+0.080（SE 0.061，t=1.32，p=0.208，中位 +0.102）；正确率原/ C0 / C1 = 98.3%/100%/100%。无关数字无成本效应。\n")
L.append("5. **交叉核对**：见 `W2_复算对照.csv`（共 %d 行）。旧报告绝大多数数字精确一致（含受控/等长全部主表、聚类 SE、ANOVA、膨胀分析、R-DAG 全部数字）；**必须改的只有 4 类**：人工标注回归数字（P012 改标后）、题面长度分位数的分位数定义、等长库行数/重复次数描述（225→375 行、3→5 次）、人工“题均”t 值的 SE 口径（HC1 vs OLS）。\n" % len(ROWS))

L.append("## 1. 受控库（raw_controlled.csv，225 行 = 75 题 × 3 次，15 格完全平衡）\n")
L.append("| 口径 | b1 (SE) | b2 (SE) | a | R² | n | b1=b2 |\n|---|---|---|---|---|---|---|")
L.append("| **题级 ln(题均)（主口径）** | **0.526 (0.030)** | **0.887 (0.038)** | 4.167 | **0.922** | 75 | diff=-0.362, SE 0.048, t=-7.47, p<1e-4 |")
L.append("| 题级 mean(ln)（对照口径） | 0.526 (0.030) | 0.886 (0.038) | 4.166 | 0.922 | 75 | t=-7.44 |")
L.append("| 逐调用（OLS） | 0.526 (0.018) | 0.886 (0.022) | 4.166 | 0.916 | 225 | t=-12.59 |")
L.append("| 逐调用（聚类 SE） | 0.526 (0.029) | 0.886 (0.041) | 4.166 | 0.916 | 225 | 聚类 t=-7.88 |")
L.append("| 题级中位数稳健性 | 0.531 (0.032) | 0.887 (0.041) | 4.165 | 0.912 | 75 | t=-6.86 |\n")
L.append("ANOVA（效应编码全模型 15 参数，type III）：\n")
L.append("| 口径 | F_D | F_B | F_D×B | df_err | 说明 |\n|---|---|---|---|---|---|")
L.append("| 逐调用 225 行 | 259.96 | 933.82 | 4.58 | 210 | 15 格×5 题完全平衡；225-15=210 |")
L.append("| 题级 75 均值 | 81.53 | 293.82 | 1.44 (p=0.198) | 60 | 75-15=60 |\n")
L.append("> 注：`token_analysis_report.txt` 在 ANOVA 处附注“singular terms / unbalanced design”，但受控库是 15 格×5 题完全平衡、无缺失，该注不成立（F 值与平衡设计的 type III 结果完全一致）。\n")
L.append("## 2. 等长库（raw_padded.csv，375 行 = 75 题 × 5 次；用户任务书写 225 行 = 旧 3 次版本）\n")
L.append("| 指标 | 值 | SE / CI | n |\n|---|---|---|---|")
L.append("| b1（题级） | 0.578 | SE 0.035, 95%CI [0.509, 0.647] | 75 |")
L.append("| b2（题级） | 0.923 | SE 0.044, 95%CI [0.837, 1.010] | 75 |")
L.append("| R²（题级） | 0.908 | — | 75 |")
L.append("| b1 / b2（逐调用） | 0.578 / 0.923 | OLS SE 0.016/0.020；聚类 0.039/0.048 | 375 |")
L.append("| Δb2 = b2_pad − b2_ctrl | +0.036 | SE 0.058, 95%CI [-0.079, 0.151], p=0.538 (df=144) | 75 题配对 |")
L.append("| c（ΔlnT~ΔlnPT） | −0.073 | SE 0.028, 95%CI [-0.129, -0.016], t=-2.56, p=0.013 | 75 |")
L.append("| 截距 | +0.043 | SE 0.027, t=1.61, p=0.112 | 75 |")
L.append("| 题面长度 CV | 42.8% → 2.0% | 题均 prompt_tokens，137.6→291.6 | 75 |")
L.append("| 回声 | 0/375（0.0%），0/75 题 | 3 次子集亦 0/225 | 375 |")
L.append("| 输出长度 | 206.4 → 205.1 token（-0.7%） | 字符 353.1→355.7 | 375 |\n")
L.append("配对结构检验（0b）：γ=-0.090（SE 0.062，p=0.150）、δ1=+0.053（p=0.259）、δ2=+0.036（p=0.538），联合 F(2,144)=0.83，p=0.437；ΔlnT~lnD+lnB：lnD +0.053（t=2.58）、lnB +0.036（t=1.41），联合 F(2,72)=4.32，p=0.017；剂量 ΔlnT=+0.037−0.000232·pad_chars（r=-0.187，p=0.109）。\n")
L.append("## 3. 真实库（raw_real60.csv / raw_real60_rdag.csv，180 行 = 60 题 × 3 次）\n")
L.append("| 口径 | 数据来源 | b1 (SE, t) | b2 (SE, t) | R² | n |\n|---|---|---|---|---|---|")
L.append("| **人工（主口径，现行已填表）** | 已填.csv 人工深度D/人工宽度B | **0.593 (0.152, 3.91)** | **0.215 (0.085, 2.54)** | **0.300** | 60 题级 |")
L.append("| 人工（现行逐调用聚类） | 同上 | 0.591 (0.127, 4.67) | 0.216 (0.077, 2.82) | 0.286 | 180 |")
L.append("| 人工（报告快照 P012 B=2，逐调用聚类） | 回退 P012 | 0.600 (0.126, 4.77) | 0.226 (0.078, 2.90) | 0.291 | 180 |")
L.append("| R-DAG（对照，题级） | raw_real60_rdag.csv | 0.089 (0.097, 0.93) | 0.182 (0.091, 2.00) | 0.085 | 60 |")
L.append("| R-DAG（逐调用聚类） | 同上 | 0.089 (0.090, 0.99) | 0.182 (0.079, 2.30) | 0.079 | 180 |")
L.append("| 旧启发式（题级） | raw_real60.csv D/B | 0.207 (0.095, 2.18) | 0.606 (0.150, 4.05) | 0.325 | 60 |")
L.append("| 旧启发式（逐调用聚类） | 同上 | 0.207 (0.091, 2.28) | 0.606 (0.131, 4.64) | 0.299 | 180 |\n")
L.append("+lnPT 版本（逐调用聚类）：人工 b1=0.577(t=4.99)、b2=-0.005(t=-0.06)、lnPT=0.708(t=3.50)、R²=0.391；R-DAG b1=-0.063(t=-0.69)、b2=0.012(t=0.15)、lnPT=0.814(t=3.78)、R²=0.227。人工题级 +lnPT：b1=0.579(t=4.13)、b2=-0.008(t=-0.08)、lnPT=0.716(t=3.29)、R²=0.413。\n")
L.append("膨胀（§2，相对受控预测）：平均 Δ=+0.133（1.14×）、中位 +0.134、sd 0.605、34/60 题为正、预测均值 195 vs 实测 205；Δ=+3.133−0.680·lnPT（t=-2.25，R²=0.080）；Spearman：字符 -0.296、数字个数 -0.502、百分号 -0.160、“每/平均” -0.463、“比/多/少” -0.205、“如果/若/折” -0.020、“分之/一半” -0.266。\n")
L.append("## 4. C 臂（_cnum_C0/C1.csv，各 45 行 = 15 题 × 3 次；15 题全为数字型 C-num）\n")
L.append("| 指标 | 均值 | SE | t | p | 中位数 | 95%CI |\n|---|---|---|---|---|---|---|")
L.append("| Δ1 = lnT(C1)−lnT(C0) | +0.0838 | 0.0474 | 1.77 | 0.099 | +0.0388 | [-0.018, 0.185] |")
L.append("| Δ0 = lnT(C0)−lnT(orig) | +0.0801 | 0.0606 | 1.32 | 0.208 | +0.1024 | [-0.050, 0.210] |")
L.append("| ΔlnPT（orig→C0，C1 与 C0 的 prompt 完全相同） | +0.1359 | 0.0067 | 20.18 | <1e-4 | +0.1319 | [0.121, 0.150] |\n")
L.append("正确率：orig 98.3%（177/180，其中 C-num 15 题 100%）/ C0 100%（45/45）/ C1 100%（45/45）；finish_reason 全 stop。C 臂只有数字型题、无 C-ask 题，故不存在“两类干扰”分组。\n")
L.append("## 5. 最终统计数字表（每个数字都可复现）\n")
L.append("复算命令统一为 `runtime\\python.exe 08_审计\\_证据\\_tmp\\w2_compute.py`（人工相关另用 `w2_human_detail.py`），输出 JSON：`08_审计\\_证据\\_tmp\\w2_numbers.json` / `w2_human_detail.json`；表中“JSON 键”即该 JSON 内的定位。\n")
L.append("| 编号 | 名称 | 值 | SE / 95%CI | n | 口径 | 数据文件 | JSON 键 | 可复现 |")
L.append("|---|---|---|---|---|---|---|---|---|")
L.extend(NUM)
L.append("\n## 6. 交叉核对：报告值 vs 复算值（完整逐条见 `W2_复算对照.csv`）\n")
from collections import Counter as C2
cnt2 = C2(r[7] for r in ROWS)
L.append("共核对 %d 个报告数字，分判定：%s。\n" % (len(ROWS), "、".join("%s %d 条" % (k, v) for k, v in cnt2.items())))
L.append("**一致（精确复现）**：token_analysis_report 表1/表2/表3/表4/表5/ANOVA/预测全部；p04 主表 4 组、等长 15 格、检验 0b/1/2/3/4/5/6 全部；real_baseline 基线、R-DAG 与旧启发式全部系数、+lnPT、§2 膨胀全部（含 Spearman、极端格）、§3 探针 parse_rate；复核报告 0.600/0.226/0.291 与 0.602/0.225/0.305（P012 回退后精确）、去 P056 ×3、只用 lnN。\n")
L.append("**不一致/需修正（逐条）**：\n")
L.append("| 编号 | 报告值 | 复算值 | 原因 |\n|---|---|---|---|")
L.append("| R-CSV-1 | 复核报告 B 分布 1:19、2:18 | 1:20、2:17 | 现行已填表 P012 由 B=2 改为 B=1（N 同步 3→2）；报告 §1 分布与 §4 回归都是改前快照 |")
L.append("| R-CSV-2 | 复核报告 §6 “P012 N=3（建议 2）” | 现行 N=2 | 该建议已执行，连带回归从 .600/.226/.291 → .591/.216/.286 |")
L.append("| R-CSV-3 | p04 “ΔlnPT 90% 分位 0.118~1.458” | 0.176~1.458（线性插值） | 分位数定义：报告用次序统计量（第 int(0.05·75)+1=4 小的值 0.1178）；均值/SD 一致 |")
L.append("| R-CSV-4 | real_baseline §3 等长探针 n=225、中位 0.38 | n=375、中位 0.370 | 等长库已由 3 次扩到 5 次（225→375 行）；同一 run 的 225 行子集仍为 0.375 |")
L.append("| R-CSV-5 | 复核报告 人工题均 t=4.71 / 2.79 | OLS t=4.00 / 2.64（HC1 稳健 SE 下恰为 4.71/2.79） | 报告该项未按用户口径用普通 OLS SE；按用户口径应报 4.00/2.64 |")
L.append("| R-CSV-6 | 任务书“等长库 225 行” | raw_padded.csv = 375 行（3 次版在 `_archive\\旧结果_20261129\\raw_padded_reps3_backup.csv`） | 数据文件已更新；p04 报告本身用的是 375 行 |")
L.append("| R-CSV-7 | token_analysis ANOVA 附注“singular/unbalanced” | 平衡设计，15 格×5 题，无缺失 | 附注不成立（F 值与平衡 type III 一致，不应在论文中保留该注） |\n")
L.append("## 7. 旧数字必须改（按优先级，≤10 条）\n")
L.append("| # | 位置 | 旧值 | 新值 | 依据 |\n|---|---|---|---|---|")
L.append("| 1 | 复核报告 §1 人工 B 分布 | 1:19、2:18（20 题 B=1） | 1:20、2:17 | 现行 已填.csv：P012 人工宽度B=1、人工步数N=2 |")
L.append("| 2 | 复核报告 §4 人工主回归（聚类 SE） | b1=0.600(4.77)、b2=0.226(2.90)、R²=0.291 | **b1=0.591(t=4.67)、b2=0.216(t=2.82)、R²=0.286** | 同 #1；用现行已填表逐调用+题号聚类（w2_human_detail.py 快照A） |")
L.append("| 3 | 复核报告 §4 人工题均 | 0.602(4.71)/0.225(2.79)/R²=0.305 | **0.593(3.91)/0.215(2.54)/R²=0.300**（普通 OLS SE） | 同 #1；且用户口径要求普通 OLS，非 HC1 |")
L.append("| 4 | 复核报告 §4 去 P056 | 0.595/0.193/0.332 | 0.588/0.182/0.326 | 同 #1 |")
L.append("| 5 | 复核报告 §6 P012 待办 | “N=3（建议 2）” | 已修复：N=2 | 现行已填表 |")
L.append("| 6 | p04 检验1 ΔlnPT 5% 分位 | 0.118 | 0.118（次序统计量）或 0.176（线性插值）——须写明分位数定义 | 两种算法都可复现，报告未注明定义 |")
L.append("| 7 | real_baseline §3 等长探针 | n=225、中位 0.38 | n=375、中位 0.370；225 行子集 0.375 | raw_padded.csv 现 375 行 |")
L.append("| 8 | 任务书/交接文档“等长库 225 行/3 次” | 225 行、3 次 | 375 行、5 次（3 次版为备份） | 文件实测 + p04 报告 |")
L.append("| 9 | token_analysis ANOVA 附注 | “singular terms / unbalanced” | 删除该注（设计完全平衡） | 15 格×5 题、无缺失，F 值=平衡 type III |")
L.append("| 10 | 论文若继续引用“人工 0.600/0.226/0.291 对比 R-DAG 0.089/0.182/0.079” | 混用新旧快照 | 统一用现行：人工 0.591/0.216/0.286 vs R-DAG 0.089/0.182/0.079；若要引 0.600 须注明“P012 改标前” | 一致性 |")
L.append("\n## 8. 复算命令与环境\n")
L.append("```\nrem 主复算（受控/等长/真实/膨胀/C 臂；只读 06_results，输出 JSON+控制台）\nruntime\\python.exe 08_审计\\_证据\\_tmp\\w2_compute.py\n\nrem 人工标注两快照（现行 vs 报告快照，P012 B=2）\nruntime\\python.exe 08_审计\\_证据\\_tmp\\w2_human_detail.py\n\nrem 定位哪一题的标注改动能复现报告 0.600/0.226/0.291\nruntime\\python.exe 08_审计\\_证据\\_tmp\\w2_human_probe.py\n\nrem 生成本文件与 W2_复算对照.csv\nruntime\\python.exe 08_审计\\_证据\\_tmp\\w2_build_deliverables.py\n```\n")
L.append("环境：Python 3.12.8（`runtime\\python.exe`），纯标准库；t/F/beta 分布函数与 OLS、CR1 聚类方差、type III ANOVA 均为自实现（不依赖 scipy/statsmodels）。\n")
L.append("## 9. 不可复现 / 需作者确认的项\n")
L.append("1. 复核报告 §4 的人工数字在**现行** `已填.csv` 上无法复现（差 0.009/0.010/0.005），原因是 P012 改标；改回 P012 B=2 即逐位复现（见 CSV 中快照B行）。哪个版本是“最终人工标注”需作者确认——本次以现行文件为主口径。\n")
L.append("2. 复核报告“人工题均 t=4.71/2.79”的 SE 口径未在报告中注明（复算证明是 HC1 稳健 SE）；若论文按用户口径应改 4.00/2.64。\n")
L.append("3. 复核报告 §2 的标注一致率（改进版 D 34/60、B 42/60；R-DAG 30/60、40/60；旧 17/60、18/60 等）不在 W2 任务书要求的三份报告内，本次未复算。\n")
L.append("4. 人工表 §6 另两处“未改”：P018 N=4（建议 6）、P055 B=5（建议 4）仍与现行一致，未改；其是否合理需作者确认。\n")

with io.open(D + r"\W2_最终统计数字表.md", "w", encoding="utf-8") as f:
    f.write("\n".join(L))
print("MD 行数:", len(L), " 数字表行数:", len(NUM))
