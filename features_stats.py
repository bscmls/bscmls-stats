"""Home Features statistics, computed inside the nightly job (closed residential sales only).
Published: the typical (median) home near each budget and in each price range, and how often features occurred.
Privacy: a typical home is only shown when at least MIN_TYPICAL homes are behind it (MIN_SALES for the price-range
table); 'sold' ranges use the middle 80% (never the single smallest or largest home) and need RANGE_MIN homes;
'where they sold' only names places with at least MIN_SALES sales."""
import json, os, math
from summary_stats import MIN_SALES, geographies

RES = ["sfh", "condo", "th", "mh"]
BMIN, BMAX, STEP, MIN_MATCH, MIN_TYPICAL, RANGE_MIN = 150000, 3000000, 25000, 15, 5, 10
BANDS = [(0, 300000), (300000, 500000), (500000, 750000), (750000, 1000000), (1000000, 2000000), (2000000, float("inf"))]
BEDS = [0, 2, 3, 4, 5]

def _vals(a): return sorted(v for v in a if v is not None and isinstance(v, (int, float)) and math.isfinite(v))
def median(a):
    a = _vals(a)
    if not a: return None
    m = len(a) // 2
    return a[m] if len(a) % 2 else (a[m - 1] + a[m]) / 2
def pctl(a, p):
    a = _vals(a)
    if not a: return None
    i = (len(a) - 1) * p; lo = int(math.floor(i))
    return a[lo] + (a[min(lo + 1, len(a) - 1)] - a[lo]) * (i - lo)
def r2(v, nd=2):
    if v is None: return None
    k = 10 ** nd; return math.floor(v * k + 0.5) / k      # round half up, like the page
def typical(hs):
    k = [h for h in hs if h[12] != -1]
    return [len(hs), r2(median([h[5] for h in hs])), r2(median([h[6] for h in hs])), r2(median([h[7] for h in hs]), 1),
            r2(median([h[8] if h[8] and h[8] > 0 else None for h in hs])), r2(median([h[9] for h in hs]), 0),
            r2(median([h[10] for h in hs])), round(sum(h[12] == 1 for h in k) / len(k), 3) if k else None]
def spread(hs):
    if len(hs) < RANGE_MIN: return None
    out = []
    for i in (5, 6, 7, 8, 9, 10):
        col = [h[i] for h in hs if not (i == 8 and not (h[i] and h[i] > 0))]
        lo, hi = pctl(col, 0.1), pctl(col, 0.9)
        out.append(None if lo is None else [r2(lo), r2(hi)])
    return out

def build(data, feats, outdir, today_periods):
    periods = data["periods"]; N = len(periods); types = data["types"]
    geos, _ = geographies(data)
    years = sorted({p[:4] for p in periods}, reverse=True)
    times = {"T": (N - 12, N - 1)}
    for y in years:
        idx = [i for i, p in enumerate(periods) if p[:4] == y]; times["Y" + y] = (idx[0], idx[-1])
    budgets = list(range(BMIN, BMAX + 1, STEP))
    os.makedirs(outdir, exist_ok=True)
    for tk in ["ALL_RES"] + RES:
        ti = {types.index(t) for t in (RES if tk == "ALL_RES" else [tk])}
        homes = [h for h in feats if h[3] in ti]
        for tkey, (a, b) in times.items():
            hs0 = [h for h in homes if a <= h[0] <= b]
            out = {}
            for g, f in geos.items():
                hg = [h for h in hs0 if f(h[1], h[2])]
                if not hg: continue
                by_beds = {}
                for beds in BEDS:
                    rows = [h for h in hg if not beds or (h[5] is not None and h[5] >= beds)]
                    if not rows: continue
                    bud = {}
                    for p in budgets:
                        w = 0.1; m = [h for h in rows if abs(h[4] - p) <= p * w]
                        if len(m) < MIN_MATCH: w = 0.2; m = [h for h in rows if abs(h[4] - p) <= p * w]
                        if p >= BMAX: m = [h for h in rows if h[4] >= BMAX * 0.9]
                        if len(m) < MIN_TYPICAL: continue
                        by_area = g != "all"                                        # one county or one area chosen
                        cnt = {}
                        for h in m:
                            k = data["areas"][h[2]] if by_area else data["counties"][h[1]] + " County"
                            cnt[k] = cnt.get(k, 0) + 1
                        top = sorted(cnt.items(), key=lambda x: -x[1])
                        named = [[k, n] for k, n in top[:3] if n >= MIN_SALES]
                        bud[p] = [w, typical(m), spread(m), named, len(cnt)]
                    bands = []
                    for lo, hi in BANDS:
                        bm = [h for h in rows if lo <= h[4] < hi]
                        bands.append([len(bm)] if len(bm) < MIN_SALES else typical(bm))
                    c = lambda fn: sum(1 for h in rows if fn(h))
                    mix = [c(lambda h: h[5] is not None and h[5] <= 1), c(lambda h: h[5] == 2), c(lambda h: h[5] == 3), c(lambda h: h[5] == 4), c(lambda h: h[5] is not None and h[5] >= 5),
                           c(lambda h: h[12] == 1), c(lambda h: h[12] == 0),
                           c(lambda h: h[11] == 1), c(lambda h: h[11] == 2), c(lambda h: h[11] == 3),
                           c(lambda h: h[10] == 0), c(lambda h: h[10] == 1), c(lambda h: h[10] == 2), c(lambda h: h[10] is not None and h[10] >= 3),
                           c(lambda h: h[15] == 1), c(lambda h: h[15] == 2), c(lambda h: h[15] == 3), c(lambda h: h[15] == 4),
                           c(lambda h: h[16] == 1), c(lambda h: h[16] == 2), c(lambda h: h[13] == 1), c(lambda h: h[13] == 0),
                           c(lambda h: h[14] == 1), c(lambda h: h[14] == 0)]
                    by_beds[beds] = {"n": len(rows), "b": bud, "r": bands, "m": mix}
                out[g] = by_beds
            with open(os.path.join(outdir, f"{tk}_{tkey}.json"), "w") as fh:
                json.dump({"g": out}, fh, separators=(",", ":"))
    return list(times)
