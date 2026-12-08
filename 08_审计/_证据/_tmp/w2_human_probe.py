# W2 审计：复现《复核60题_一致性报告》的人工 D/B 回归数字（.600/.226/.291 与 .602/.225/.305）
# 假设：当前 已填.csv 与报告快照相差 1 个 B 标注（分布 1:19,2:18 vs 现 1:20,2:17）
import csv, math, itertools, sys, io
sys.stdout.reconfigure(encoding="utf-8-sig")

def rcsv(p):
    return list(csv.DictReader(open(p, encoding="utf-8-sig")))

# ---------- 线性代数（独立实现） ----------
def matinv(A):
    n = len(A)
    M = [row[:] + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(A)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-13:
            raise ZeroDivisionError("singular")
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
    sst = sum((v - ybar) ** 2 for v in y)
    r2 = 1 - sse / sst
    return beta, se, r2, res, inv

def cluster_se(X, res, inv, groups):
    n, k = len(X), len(X[0])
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
    return [math.sqrt(V[a][a]) for a in range(k)], V

# ---------- 数据 ----------
hum = {r["题号"]: (float(r["人工深度D"]), float(r["人工宽度B"]), float(r["人工步数N"])) for r in rcsv(r"07_rdag\D_B复核表_60题_已填.csv")}
rows = rcsv(r"06_results\raw_real60.csv")
qids = sorted(hum)

def eval_DB(DB):
    # 行级 y=ln(ct)
    X, y, g = [], [], []
    for r in rows:
        q = r["题号"]
        ct = float(r["completion_tokens"])
        if ct <= 0:
            continue
        D, B, N = DB[q]
        X.append([1.0, math.log(D), math.log(B)])
        y.append(math.log(ct))
        g.append(q)
    beta, se, r2, res, inv = ols(X, y)
    cse, V = cluster_se(X, res, inv, g)
    # 题级 ln(题均)
    agg = {}
    for r in rows:
        agg.setdefault(r["题号"], []).append(float(r["completion_tokens"]))
    X2, y2 = [], []
    for q in qids:
        D, B, N = DB[q]
        X2.append([1.0, math.log(D), math.log(B)])
        y2.append(math.log(sum(agg[q]) / len(agg[q])))
    b2q, se2q, r22q, res2, inv2 = ols(X2, y2)
    return dict(row=(beta, cse, r2), q=(b2q, se2q, r22q))

def fmt(res):
    b, cse, r2 = res["row"]
    bq, seq, r2q = res["q"]
    return ("row: b1=%.3f(cl %.3f t%.2f) b2=%.3f(cl %.3f t%.2f) R2=%.3f | "
            "qln: b1=%.3f(se %.3f t%.2f) b2=%.3f(se %.3f t%.2f) R2=%.3f") % (
        b[1], cse[1], b[1] / cse[1], b[2], cse[2], b[2] / cse[2], r2,
        bq[1], seq[1], bq[1] / seq[1], bq[2], seq[2], bq[2] / seq[2], r2q)

base = eval_DB(hum)
print("当前已填表:", fmt(base))
tgt_row = (0.600, 0.226, 0.291)
tgt_q = (0.602, 0.225, 0.305)

def close(a, b, tol=0.0006):
    return all(abs(x - y) < tol for x, y in zip(a, b))

print("\n== 单题单标注改动搜索（D 或 B 改到 1..5 任一值） ==")
hits = []
for q in qids:
    D0, B0, N0 = hum[q]
    for Dn in [1, 2, 3, 4, 5]:
        for Bn in [1, 2, 3, 4, 5]:
            if (Dn, Bn) == (D0, B0):
                continue
            DB = dict(hum)
            DB[q] = (Dn, Bn, Dn * Bn + (1 if Bn > 1 else 0))
            try:
                r = eval_DB(DB)
            except ZeroDivisionError:
                continue
            b, cse, r2 = r["row"]
            bq, seq, r2q = r["q"]
            if close((b[1], b[2], r2), tgt_row) and close((bq[1], bq[2], r2q), tgt_q):
                hits.append((q, (D0, B0), (Dn, Bn)))
                print("命中:", q, (D0, B0), "->", (Dn, Bn))
print("命中数:", len(hits))

# 只改 B（保持 D 不变），打印最接近的 10 个
print("\n== 只改 B 的候选（按 |Δb1|+|Δb2|+|ΔR2| 排序，前 10） ==")
cand = []
for q in qids:
    D0, B0, N0 = hum[q]
    for Bn in [1, 2, 3, 4, 5]:
        if Bn == B0:
            continue
        DB = dict(hum)
        DB[q] = (D0, Bn, D0 * Bn + (1 if Bn > 1 else 0))
        b, cse, r2 = eval_DB(DB)["row"]
        bq, seq, r2q = eval_DB(DB)["q"]
        d = abs(b[1] - tgt_row[0]) + abs(b[2] - tgt_row[1]) + abs(r2 - tgt_row[2]) \
            + abs(bq[1] - tgt_q[0]) + abs(bq[2] - tgt_q[1]) + abs(r2q - tgt_q[2])
        cand.append((d, q, (D0, B0), Bn, b[1], b[2], r2, bq[1], bq[2], r2q))
cand.sort()
for d, q, old, Bn, b1, b2, r2, qb1, qb2, qr2 in cand[:10]:
    print("  %s B:%g->%g  dist=%.4f | row %.3f/%.3f/%.3f | qln %.3f/%.3f/%.3f" % (
        q, old[1], Bn, d, b1, b2, r2, qb1, qb2, qr2))
