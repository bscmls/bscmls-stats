"""Listing Outcomes and Pricing & Negotiation statistics, computed inside the nightly job.
Listing Outcomes publishes counts (sold / expired / canceled, relists) and median days on market.
Pricing & Negotiation publishes how sale prices compared with asking and original prices; those sale-based figures
are withheld when fewer than MIN_SALES sales are behind them. Price-cut figures use list prices only."""
import json, shutil, os, math
from summary_stats import MIN_SALES, TYPE_SETS, geographies, type_keys

BANDS = [(0, 300000), (300000, 500000), (500000, 750000), (750000, 1000000), (1000000, 2000000), (2000000, float("inf"))]
CUTB = [(0, 0.05), (0.05, 0.10), (0.10, 0.20), (0.20, 9)]

def median(a):
    a = sorted(v for v in a if v is not None and math.isfinite(v))
    if not a: return None
    m = len(a) // 2
    return a[m] if len(a) % 2 else (a[m - 1] + a[m]) / 2
def rnd(v, nd=7): return None if v is None else round(v, nd)
def mmed(a):
    if len(a) < MIN_SALES: return -1 if a else None
    return rnd(median(a))

def tally(ls):
    s = sum(l[4] == 1 for l in ls); e = sum(l[4] == 2 for l in ls); c = sum(l[4] == 3 for l in ls)
    return [s + e + c, s, e, c]
def relists(ls):
    un = [l for l in ls if l[4] != 1]; kn = [l for l in un if l[7] != -1]; back = [l for l in kn if l[7] == 1]
    return [len(un), len(kn), len(back), sum(l[8] == 1 for l in back), sum(l[8] == 2 for l in back), sum(l[8] == 0 for l in back),
            mmed([l[6] for l in ls if l[4] == 2 and l[6] is not None]), mmed([l[6] for l in ls if l[4] == 3 and l[6] is not None])]

def ratio(a, b): return a / b if (a and b and a > 0 and b > 0 and 0.5 < a / b < 1.5) else None
def pstats(ls):
    """[nSold, bucketCounts|None, atOrAbove|-1, vsOriginal|-1, nEnded, nCut, cutRate, cutSize, cutBuckets, sellThroughCut, sellThroughNoCut, nNoCut]"""
    sold = [l for l in ls if l[4] == 1 and ratio(l[10], l[5]) is not None]
    rs = [l[10] / l[5] for l in sold]
    bk = [sum(r >= 1.005 for r in rs), sum(0.995 <= r < 1.005 for r in rs), sum(0.95 <= r < 0.995 for r in rs),
          sum(0.90 <= r < 0.95 for r in rs), sum(r < 0.90 for r in rs)]
    ro = [x for x in (ratio(l[10], l[9]) for l in sold) if x is not None]
    withp = [l for l in ls if l[9] and l[5] and l[9] > 0 and l[5] > 0 and l[5] / l[9] > 0.3]
    cut = [l for l in withp if l[5] < l[9] * 0.995]; nocut = [l for l in withp if l[5] >= l[9] * 0.995]
    cs = [1 - l[5] / l[9] for l in cut]
    st = lambda g: rnd(sum(l[4] == 1 for l in g) / len(g)) if g else None
    n = len(sold); few = 0 < n < MIN_SALES
    return [n, None if few else bk, -1 if few else (rnd((bk[0] + bk[1]) / n) if n else None),
            -1 if few else (rnd(median(ro) - 1) if ro else None),
            len(withp), len(cut), rnd(len(cut) / len(withp)) if withp else None, rnd(median(cs)),
            [sum(lo <= c < hi for c in cs) for lo, hi in CUTB], st(cut), st(nocut), len(nocut)]

def build(data, outc, outdir):
    periods, types = data["periods"], data["types"]; N = len(periods)
    geos, _ = geographies(data)
    ranges = {(N - 12, N - 1), (N - 24, N - 13)}
    for y in {p[:4] for p in periods}:
        idx = [i for i, p in enumerate(periods) if p[:4] == y]
        ranges.add((idx[0], idx[-1]))
        if idx[0] - 12 >= 0: ranges.add((idx[0] - 12, idx[-1] - 12))
    ranges = sorted(r for r in ranges if r[0] >= 0)
    od = os.path.join(outdir, "outcomes")
    os.makedirs(od, exist_ok=True)
    # Pricing & Negotiation was withdrawn from the public site (Jan 2027): its figures are for members only.
    # Remove any old public pricing files so the nightly commit deletes them from the repo.
    shutil.rmtree(os.path.join(outdir, "pricing"), ignore_errors=True)
    for tk in type_keys(types):
        ti = {types.index(t) for t in TYPE_SETS.get(tk, [tk]) if t in types}
        rows = [l for l in outc if l[3] in ti]
        O, P = {}, {}
        for g, f in geos.items():
            ls = [l for l in rows if f(l[1], l[2])]
            if not ls: continue
            byp = [[] for _ in range(N)]
            for l in ls: byp[l[0]].append(l)
            band = lambda xs, lo, hi: [l for l in xs if l[5] is not None and lo <= l[5] < hi]
            o = {"m": [tally(byp[j])[1:] for j in range(N)], "r": {}}
            p = {"w": {}, "r": {}}
            for a, b in ranges:
                cur = [l for j in range(a, b + 1) for l in byp[j]]
                o["r"][f"{a}-{b}"] = {"t": tally(cur), "rl": relists(cur), "b": [tally(band(cur, lo, hi)) for lo, hi in BANDS]}
                p["r"][f"{a}-{b}"] = {"s": pstats(cur), "b": [pstats(band(cur, lo, hi)) for lo, hi in BANDS]}
            for j in range(2, N):
                p["w"][j] = pstats(byp[j - 2] + byp[j - 1] + byp[j])
            O[g], P[g] = o, p
        with open(os.path.join(od, f"{tk}.json"), "w") as fh:
            json.dump({"g": O}, fh, separators=(",", ":"))
    return len(ranges)
