"""Market Summary statistics, computed from listing-level rows inside the nightly job.
Only these summary files are published; no listing-level data, prices or addresses ever leave the job.

Privacy rule: any figure built from sale prices or other per-sale values (median price, median days on
market, median % of list price, median $/sq ft or $/acre) is withheld when fewer than MIN_SALES sales
are behind it. Counts (closed sales, new listings) are always shown."""
import json, os, math
from statistics import median

MIN_SALES = 3
TYPE_SETS = {"ALL_RES": ["sfh", "condo", "th", "mh"], "ALL_LAND": ["land_struct", "vacant"],
             "ALL_COM": ["c_bldg", "c_condo", "c_land", "biz_lease", "biz_bldg"]}
TYPE_SETS["ALL"] = TYPE_SETS["ALL_RES"] + TYPE_SETS["ALL_LAND"] + TYPE_SETS["ALL_COM"]
PER_ACRE = {"land_struct", "vacant", "c_land"}
MIN_AREA_SALES = 3      # an area is offered in the Area menu once it has this many sales in the 36 months

def windows(periods):
    """Every month range the page can ask for: each timeframe option's current, previous and same-period-last-year ranges."""
    N = len(periods); pp = lambda i: (int(periods[i][:4]), int(periods[i][5:]) - 1)
    opts = [("M", i) for i in range(N)]
    opts += [("Q", i) for i in range(2, N) if pp(i)[1] % 3 == 2]
    if pp(N - 1)[1] < 11: opts.append(("D", N - 1))
    opts += [("Y", i) for i in range(11, N) if pp(i)[1] == 11]
    if N >= 24: opts.append(("T", N - 1))
    out = set()
    for kind, end in opts:
        span = 1 if kind == "M" else 3 if kind == "Q" else pp(end)[1] + 1 if kind == "D" else 12
        for e in (end, end - span, end - 12):
            if e - span + 1 >= 0: out.add((e - span + 1, e))
    return sorted(out, key=lambda w: (w[1] - w[0], w[0]))

def _med(vals, nd=0):
    if len(vals) < MIN_SALES: return -1 if vals else None      # -1 = withheld (1-2 sales), None = none
    v = median(vals); k = 10 ** nd
    v = math.floor(v * k + 0.5) / k          # round half up, like the page does
    return v if nd else int(v)

def geographies(data):
    """All counties, one county, one area (all counties), one area within one county.
    Returns ({key: test(county, area)}, area options for the Area menu)."""
    counties, areas = data["counties"], data["areas"]
    cnt_all, cnt_c = {}, {}
    for r in data["closed"]:
        cnt_all[r[2]] = cnt_all.get(r[2], 0) + 1
        cnt_c[(r[1], r[2])] = cnt_c.get((r[1], r[2]), 0) + 1
    ok = lambda a: areas[a] and areas[a] != "Unassigned"
    area_all = sorted([a for a, n in cnt_all.items() if n >= MIN_AREA_SALES and ok(a)], key=lambda a: areas[a])
    area_c = {c: sorted([a for (cc, a), n in cnt_c.items() if cc == c and n >= MIN_AREA_SALES and ok(a)], key=lambda a: areas[a])
              for c in range(len(counties))}
    geos = {"all": lambda c, a: True}
    for c in range(len(counties)):
        geos[f"c{c}"] = (lambda c: lambda cc, a: cc == c)(c)
        for a in area_c[c]: geos[f"c{c}a{a}"] = (lambda c, a: lambda cc, aa: cc == c and aa == a)(c, a)
    for a in area_all: geos[f"a{a}"] = (lambda a: lambda cc, aa: aa == a)(a)
    return geos, {"all": area_all, **{str(c): v for c, v in area_c.items()}}

def type_keys(types):
    return list(TYPE_SETS) + types

def build(data, outdir):
    periods, types, counties, areas = data["periods"], data["types"], data["counties"], data["areas"]
    N, W = len(periods), windows(periods)
    geos, area_opts = geographies(data)
    os.makedirs(outdir, exist_ok=True)
    tkeys = type_keys(types)
    for tk in tkeys:
        tset = set(TYPE_SETS.get(tk, [tk])); acre = all(t in PER_ACRE for t in tset)
        ti = {types.index(t) for t in tset if t in types}
        rows = [r for r in data["closed"] if r[3] in ti]
        lst = [r for r in data["listed"] if r[3] in ti]
        out = {}
        for g, f in geos.items():
            byp = [[] for _ in range(N)]; nl = [0] * N
            for r in rows:
                if f(r[1], r[2]): byp[r[0]].append(r)
            for r in lst:
                if f(r[1], r[2]): nl[r[0]] += r[4]
            if not any(byp) and not any(nl): continue
            cells = []
            for s, e in W:
                rs = [r for i in range(s, e + 1) for r in byp[i]]; newl = sum(nl[s:e + 1])
                if not rs and not newl: cells.append(0); continue
                prices = [r[4] for r in rs if r[4]]
                doms = [r[6] for r in rs if r[6] is not None and r[6] >= 0]
                ratios = [r[4] / r[5] * 100 for r in rs if r[4] and r[5]]
                pers = []
                for r in rs:
                    if (types[r[3]] in PER_ACRE) == acre:
                        a = r[8] if acre else r[7]
                        if r[4] and a and a > 0: pers.append(r[4] / a)
                cells.append([len(rs), newl, _med(prices), _med(doms), _med(ratios, 1), _med(pers)])
            out[g] = cells
        with open(os.path.join(outdir, f"{tk}.json"), "w") as fh:
            json.dump({"g": out}, fh, separators=(",", ":"))
    with open(os.path.join(outdir, "index.json"), "w") as fh:
        json.dump({"updated": data["updated"], "periods": periods, "counties": counties, "areas": areas,
                   "windows": [f"{s}-{e}" for s, e in W], "minSales": MIN_SALES,
                   "areaOptions": area_opts}, fh, separators=(",", ":"))
    return len(W), len(geos)

if __name__ == "__main__":
    import sys
    print(build(json.load(open(sys.argv[1])), sys.argv[2]))
