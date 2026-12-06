"""Market Pulse statistics (supply and demand), computed inside the nightly job. Only monthly counts are
published: active listings, pending sales, new contracts and closed sales, plus counts by price range.
Price-range sale counts and median days on market are withheld when fewer than MIN_SALES sales are behind them."""
import json, os, datetime as dt
from statistics import median
from summary_stats import MIN_SALES, TYPE_SETS, geographies, type_keys, _med

BANDS = [0, 300000, 500000, 750000, 1000000, 2000000]          # lower edge of each price range; last is open-ended
def band(p):
    b = -1
    for i, lo in enumerate(BANDS):
        if p >= lo: b = i
    return b

def build(data, pulse, outdir):
    periods, types = data["periods"], data["types"]; N = len(periods)
    start = dt.date.fromisoformat(pulse["start"])
    END = []
    for s in periods:
        y, m = int(s[:4]), int(s[5:])
        END.append(((dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)) - start).days)
    START = [-1] + END[:-1]
    # add up each (type, county, area) cell once, then combine cells for every menu choice
    cells = {}
    def cell(k):
        if k not in cells:
            cells[k] = {"s": [0]*N, "i": [0]*N, "p": [0]*N, "c": [0]*N,
                        "ba": [[0]*6 for _ in range(N)], "nl": [0]*N, "dt": [[] for _ in range(N)], "pr": [[] for _ in range(N)], "bs": [[0]*6 for _ in range(N)], "bd": [[[] for _ in range(6)] for _ in range(N)]}
        return cells[k]
    for l in pulse["listings"]:
        on, off, c, a, t, lp, con, cl, pnow = l
        x = cell((t, c, a))
        for i, d in enumerate(END):
            if on <= d and (off == -1 or off > d):
                x["i"][i] += 1
                if lp:
                    b = band(lp)
                    if b >= 0: x["ba"][i][b] += 1
            if con != -1 and con <= d and ((cl > d) if cl != -1 else pnow == 1): x["p"][i] += 1
            if START[i] < con <= d:
                x["c"][i] += 1
                if con >= on: x["dt"][i].append(con - on)      # days from listing to accepted offer
    for r in data["closed"]:
        x = cell((r[3], r[1], r[2])); x["s"][r[0]] += 1
        if r[4]:
            x["pr"][r[0]].append(r[4])
            b = band(r[4])
            if b >= 0:
                x["bs"][r[0]][b] += 1
                if r[6] is not None and r[6] >= 0: x["bd"][r[0]][b].append(r[6])
    for r in data["listed"]:
        cell((r[3], r[1], r[2]))["nl"][r[0]] += r[4]
    geos, _ = geographies(data)
    os.makedirs(outdir, exist_ok=True); sdir = os.path.join(os.path.dirname(outdir), "seasons"); os.makedirs(sdir, exist_ok=True)
    for tk in type_keys(types):
        ti = {types.index(t) for t in TYPE_SETS.get(tk, [tk]) if t in types}
        out, sea = {}, {}
        for g, f in geos.items():
            ks = [k for k in cells if k[0] in ti and f(k[1], k[2])]
            if not ks: continue
            tot = {k2: [sum(cells[k][k2][i] for k in ks) for i in range(N)] for k2 in ("s", "i", "p", "c")}
            if not any(tot["s"]) and not any(tot["i"]): continue
            ba = [[sum(cells[k]["ba"][i][b] for k in ks) for b in range(6)] for i in range(N)]
            # sales by price range over the 12 months ending each month (counts and median days on market)
            bs, bd = [], []
            for i in range(N):
                rng = range(max(0, i - 11), i + 1)
                cnt = [sum(cells[k]["bs"][j][b] for k in ks for j in rng) for b in range(6)]
                doms = [[v for k in ks for j in rng for v in cells[k]["bd"][j][b]] for b in range(6)]
                bs.append([n if n == 0 or n >= MIN_SALES else -1 for n in cnt])
                bd.append([_med(dl) for dl in doms])
            out[g] = {**tot, "ba": ba, "bs": bs, "bd": bd}
            # Market Seasons: monthly new listings, new contracts, inventory, and medians (withheld under MIN_SALES)
            med = lambda key: [None if (v := _med([x for k in ks for x in cells[k][key][i]])) == -1 else v for i in range(N)]
            sea[g] = {"l": [sum(cells[k]["nl"][i] for k in ks) for i in range(N)], "b": tot["c"], "i": tot["i"],
                      "d": med("dt"), "p": med("pr")}
        with open(os.path.join(outdir, f"{tk}.json"), "w") as fh:
            json.dump({"g": out}, fh, separators=(",", ":"))
        with open(os.path.join(sdir, f"{tk}.json"), "w") as fh:
            json.dump({"g": sea}, fh, separators=(",", ":"))
    return len(cells)
