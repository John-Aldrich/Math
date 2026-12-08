# W2 审计：人工标注两种快照的完整回归结果
# 快照A = 现行 07_rdag\D_B复核表_60题_已填.csv（P012: D=2,B=1,N=2）
# 快照B = 报告《复核60题_一致性报告》所用版本（P012: D=2,B=2,N=3，其余 59 题不变）
import csv, math, sys, json, io
sys.stdout.reconfigure(encoding="utf-8-sig")

def rcsv(p):
    return list(csv.DictReader(open(p, encoding="utf-8-sig")))

def matinv(A):
    n = len(A)
    M = [row[:] + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(A)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-13:
            raise ZeroDivisionError
        M[c], M[p] = M[p], M[c]
        pv = M[c][c]
        M[c] = [v / pv for v in M[c]]
        for r in range(n):
            if r != c and M[r][c] != 0.0:
                f = M[r][c]
                M[r] = [a - f * b for a, b in zip(M[r], M[c])]
    return [row[n:] for row in M]

def ols(X, y):
    n, k = len(X), len(X[0])
    XtX = [[sum(X[i][a] * X[i][b] for i in range(n)) for b in range(k)] for a in range(k)]
    Xty = [sum(X[i][a] * y[i] for i in range(n)) for a in range(k)]
    inv = matinv(XtX)
    beta = [sum(inv[a][b] * Xty[b] for b in range(k)) for a in range(k)]
    res = [y[i] - sum(X[i][a] * beta[a] for a in range(k)) for i in range(n)]
    sse = sum(e * e for e in res)
    mse = sse / (n - k)
    se = [math.sqrt(mse * inv[a][a]) for a in range(k)]
    ybar = sum(y) / n
    r2 = 1 - sse / sum((v - ybar) ** 2 for v in y)
    return beta, se, r2, res, inv, n, k

def cluster_se(X, res, inv, groups, k):
    n = len(X)
    gs = {}
    for i, g in enumerate(groups):
        gs.setdefault(g, []).append(i)
    G = len(gs)
    meat = [[0.0] * k for _ in range(k)]
    for g, idx in gs.items():
        s = [sum(X[i][a] * res[i] for i in idx) for a in range(k)]
        for a in range(k):
            for b in range(k):
                meat[a][b] += s[a] * s[b]
    corr = (G / (G - 1.0)) * ((n - 1.0) / (n - k))
    tmp = [[sum(inv[a][c] * meat[c][b] for c in range(k)) for b in range(k)] for a in range(k)]
    V = [[corr * sum(tmp[a][c] * inv[c][b] for c in range(k)) for b in range(k)] for a in range(k)]
    return [math.sqrt(V[a][a]) for a in range(k)]

# t 分布 p（双侧）与 95% CI
def betacf(a, b, x):
    MAXIT, EPS, FPMIN = 200, 3e-16, 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    dd = 1.0 - qab * x / qap
    if abs(dd) < FPMIN:
        dd = FPMIN
    dd = 1.0 / dd
    h = dd
    for m in range(1, MAXIT + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        dd = 1.0 + aa * dd
        if abs(dd) < FPMIN:
            dd = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        dd = 1.0 / dd
        h *= dd * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        dd = 1.0 + aa * dd
        if abs(dd) < FPMIN:
            dd = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        dd = 1.0 / dd
        de = dd * c
        h *= de
        if abs(de - 1.0) < EPS:
            break
    return h

def betai(a, b, x):
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
                  + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * betacf(a, b, x) / a
    return 1.0 - bt * betacf(b, a, 1.0 - x) / b

def p_t(t, dof):
    return betai(dof / 2.0, 0.5, dof / (dof + t * t))

def t_ppf(p, dof):
    lo, hi = 0.0, 200.0
    for _ in range(200):
        mid = (lo + hi) / 2.0
        if p_t(mid, dof) > p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0

hum = {r["题号"]: [float(r["人工深度D"]), float(r["人工宽度B"]), float(r["人工步数N"])]
       for r in rcsv(r"07_rdag\D_B复核表_60题_已填.csv")}
rows = rcsv(r"06_results\raw_real60.csv")
qids = sorted(hum)
agg = {}
for r in rows:
    agg.setdefault(r["题号"], []).append(float(r["completion_tokens"]))

def run(DB, skip=None):
    qs = [q for q in qids if q != skip]
    # 行级
    X, y, g = [], [], []
    for r in rows:
        q = r["题号"]
        if q == skip:
            continue
        ct = float(r["completion_tokens"])
        D, B, N = DB[q]
        X.append([1.0, math.log(D), math.log(B)])
        y.append(math.log(ct))
        g.append(q)
    eb, ese, er2, eres, einv, en, ek = ols(X, y)
    ecse = cluster_se(X, eres, einv, g, ek)
    # 题级 ln(题均)
    Xq, yq = [], []
    for q in qs:
        D, B, N = DB[q]
        Xq.append([1.0, math.log(D), math.log(B)])
        yq.append(math.log(sum(agg[q]) / len(agg[q])))
    qb, qse, qr2, qres, qinv, qn, qk = ols(Xq, yq)
    # 题级 mean(ln)
    Xm, ym = [], []
    for q in qs:
        D, B, N = DB[q]
        Xm.append([1.0, math.log(D), math.log(B)])
        ym.append(sum(math.log(t) for t in agg[q]) / len(agg[q]))
    mb, mse, mr2, mres, minv, mn, mk = ols(Xm, ym)
    # +lnPT（行级）
    pt = {k: sum(float(r["prompt_tokens"]) for r in rows if r["题号"] == k) / 3.0 for k in qids}
    X3 = [X[i] + [math.log(pt[g[i]])] for i in range(len(X))]
    b3, se3, r23, res3, inv3, n3, k3 = ols(X3, y)
    cse3 = cluster_se(X3, res3, inv3, g, k3)
    # 只用 lnN（行级）
    Xn = [[1.0, math.log(DB[g[i]][2])] for i in range(len(X))]
    bn, sen, r2n, resn, invn, nn, kn = ols(Xn, y)
    return dict(row=(eb, ese, ecse, er2, en), qln=(qb, qse, qr2, qn),
                qml=(mb, mse, mr2), pl=(b3, cse3, r23), lnN=(bn, sen, r2n), pt=pt)

def show(tag, r):
    eb, ese, ecse, er2, en = r["row"]
    qb, qse, qr2, qn = r["qln"]
    mb, mse, mr2 = r["qml"]
    print("--- %s ---" % tag)
    print(" [行级 聚类] n=%d b1=%.3f(clse %.3f,t %.2f) b2=%.3f(clse %.3f,t %.2f) R2=%.3f"
          % (en, eb[1], ecse[1], eb[1] / ecse[1], eb[2], ecse[2], eb[2] / ecse[2], er2))
    print(" [行级 OLS ]    b1=%.3f(se %.3f,t %.2f) b2=%.3f(se %.3f,t %.2f)"
          % (eb[1], ese[1], eb[1] / ese[1], eb[2], ese[2], eb[2] / ese[2]))
    print(" [题级 ln(题均)] n=%d b1=%.3f(se %.3f,t %.2f) b2=%.3f(se %.3f,t %.2f) R2=%.3f"
          % (qn, qb[1], qse[1], qb[1] / qse[1], qb[2], qse[2], qb[2] / qse[2], qr2))
    print(" [题级 mean(ln)] b1=%.3f(se %.3f,t %.2f) b2=%.3f(se %.3f,t %.2f) R2=%.3f"
          % (mb[1], mse[1], mb[1] / mse[1], mb[2], mse[2], mb[2] / mse[2], mr2))
    b3, cse3, r23 = r["pl"]
    print(" [+lnPT 行级聚类] b1=%.3f(t%.2f) b2=%.3f(t%.2f) lnPT=%.3f(t%.2f) R2=%.3f"
          % (b3[1], b3[1] / cse3[1], b3[2], b3[2] / cse3[2], b3[3], b3[3] / cse3[3], r23))
    bn, sen, r2n = r["lnN"]
    print(" [仅 lnN 行级] b=%.3f(se %.3f,t %.2f) R2=%.3f" % (bn[1], sen[1], bn[1] / sen[1], r2n))

A = run(hum)
B = run(dict(hum, **{"P012": [2.0, 2.0, 3.0]}))
A2 = run(hum, skip="P056")
B2 = run(dict(hum, **{"P012": [2.0, 2.0, 3.0]}), skip="P056")
show("快照A 现行已填表（P012=2,1,2）", A)
show("快照B 报告所用（P012=2,2,3）", B)
show("快照A 去P056", A2)
show("快照B 去P056", B2)

# HC1 异方差稳健 SE（用于解释复核报告“题均”行的 t 值）
def hc1_se(X, y, beta, res, inv, n, k):
    meat = [[0.0] * k for _ in range(k)]
    c = n / (n - k)
    for i in range(n):
        for a in range(k):
            for b in range(k):
                meat[a][b] += c * X[i][a] * X[i][b] * res[i] * res[i]
    tmp = [[sum(inv[a][c2] * meat[c2][b] for c2 in range(k)) for b in range(k)] for a in range(k)]
    V = [[sum(tmp[a][c2] * inv[c2][b] for c2 in range(k)) for b in range(k)] for a in range(k)]
    return [math.sqrt(V[a][a]) for a in range(k)]

def qln_of(r):
    bq, seq, r2q, nq = r["qln"]
    return bq, seq, r2q, nq

# 快照B 题级 + HC1
Bq = qln_of(B)
bqB, seqB, r2qB, nqB = Bq
# 重新拿残差
Xq, yq = [], []
for q in qids:
    D, Bv, N = [2.0, 2.0, 3.0] if q == "P012" else hum[q]
    Xq.append([1.0, math.log(D), math.log(Bv)])
    yq.append(math.log(sum(agg[q]) / len(agg[q])))
_, _, _, qresB, qinvB, qnB, qkB = ols(Xq, yq)
hc1_B = hc1_se(Xq, yq, bqB, qresB, qinvB, qnB, qkB)
print("\n快照B 题级 HC1 se:", [round(v, 4) for v in hc1_B],
      "t:", [round(bqB[i] / hc1_B[i], 2) for i in range(3)])

def pack(r):
    eb, ese, ecse, er2, en = r["row"]
    bq, seq, r2q, nq = qln_of(r)
    mb, mse, mr2 = r["qml"]
    b3, cse3, r23 = r["pl"]
    bn, sen, r2n = r["lnN"]
    return {
        "row": {"n": en, "b1": eb[1], "b1_se": ese[1], "b1_clse": ecse[1],
                "b1_clt": eb[1] / ecse[1], "b2": eb[2], "b2_se": ese[2],
                "b2_clse": ecse[2], "b2_clt": eb[2] / ecse[2], "r2": er2},
        "qln": {"n": nq, "b1": bq[1], "b1_se": seq[1], "b1_t": bq[1] / seq[1],
                "b2": bq[2], "b2_se": seq[2], "b2_t": bq[2] / seq[2],
                "r2": r2q, "tp": t_ppf(0.05, nq - 3)},
        "qml": {"b1": mb[1], "b1_se": mse[1], "b1_t": mb[1] / mse[1],
                "b2": mb[2], "b2_se": mse[2], "b2_t": mb[2] / mse[2], "r2": mr2},
        "pl": {"b1": b3[1], "b1_clse": cse3[1], "b1_t": b3[1] / cse3[1],
               "b2": b3[2], "b2_clse": cse3[2], "b2_t": b3[2] / cse3[2],
               "lnPT": b3[3], "lnPT_se": cse3[3], "lnPT_t": b3[3] / cse3[3], "r2": r23},
        "lnN": {"b": bn[1], "se": sen[1], "t": bn[1] / sen[1], "r2": r2n},
    }

outp = {
    "note": "快照A=现行 07_rdag/D_B复核表_60题_已填.csv；快照B=复核60题_一致性报告所用版本（仅 P012 由 D=2,B=1,N=2 改为 D=2,B=2,N=3）",
    "snapshotA_current": pack(A),
    "snapshotB_report": pack(B),
    "snapshotA_noP056": pack(A2),
    "snapshotB_noP056": pack(B2),
    "snapshotB_qln_hc1_se": hc1_B,
    "snapshotB_qln_hc1_t": [bqB[i] / hc1_B[i] for i in range(3)],
}
with io.open(r"08_审计\_证据\_tmp\w2_human_detail.json", "w", encoding="utf-8") as f:
    json.dump(outp, f, ensure_ascii=False, indent=1)
print("\nJSON -> 08_审计\\_证据\\_tmp\\w2_human_detail.json")

# 95% CI（题级，df=n-3）快照A
print("\n题级 95%CI（快照A ln(题均)）:")
pq = outp["snapshotA_current"]["qln"]
tp = pq["tp"]
print("  b1 = %.3f  CI [%.3f, %.3f]" % (pq["b1"], pq["b1"] - tp * pq["b1_se"], pq["b1"] + tp * pq["b1_se"]))
print("  b2 = %.3f  CI [%.3f, %.3f]" % (pq["b2"], pq["b2"] - tp * pq["b2_se"], pq["b2"] + tp * pq["b2_se"]))
