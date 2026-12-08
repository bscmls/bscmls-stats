"""Annual Buyer Migration: where buyers lived before they bought, by year and property class.
Input rows stay in memory; only counts per state are written (stats/buyers.json). MLS-wide (all counties),
to match the reports BSCMLS published for 2022-2025. Buyer state comes from Trestle's CustomProperty
AdditionalInfo1 field ("BuyerState:XX", "XX" or "BuyerState:Outside US"), backfilled from 2022 on."""
import json, os, datetime as dt
from collections import Counter

FIRST_YEAR = 2022            # Buyer State became required in mid-2021, so 2021 is incomplete
STATES = set("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split())
CLASS = {"Residential": "RES", "Land": "LAND"}
LEASES = {"ResidentialLease", "CommercialLease"}

def parse_state(v):
    v = str(v or "").strip()
    if v.lower().startswith("buyerstate:"): v = v.split(":", 1)[1].strip()
    if not v: return None
    if v.upper() in STATES: return v.upper()
    if "outside" in v.lower() or v.lower() in ("intl", "international", "foreign"): return "INTL"
    return None

def build(closed, buyer, latest, out_path):
    """closed: dicts with ListingKey, PropertyType, CloseDate. buyer: {ListingKey: raw AdditionalInfo1}.
    latest: (year, month) of the latest published month; later sales are left out until that month publishes."""
    agg, odd = {}, Counter()
    for r in closed:
        pt, cd = r.get("PropertyType"), r.get("CloseDate")
        if not cd or pt in LEASES: continue
        d = dt.date.fromisoformat(str(cd)[:10])
        if d.year < FIRST_YEAR or (d.year, d.month) > latest: continue
        raw = buyer.get(r.get("ListingKey"))
        st = parse_state(raw)
        if raw and not st: odd[str(raw)[:30]] += 1
        for cls in {CLASS.get(pt, "OTHER"), "ALL"}:
            a = agg.setdefault(str(d.year), {}).setdefault(cls, {"states": Counter(), "intl": 0, "nr": 0})
            if st == "INTL": a["intl"] += 1
            elif st: a["states"][st] += 1
            else: a["nr"] += 1
    years = sorted(agg)
    data = {y: {c: {"n": sum(v["states"].values()) + v["intl"], "states": dict(v["states"].most_common()),
                    "intl": v["intl"], "nr": v["nr"]} for c, v in agg[y].items() if c != "OTHER"} for y in years}
    out = {"updated": dt.date.today().isoformat(), "latest": f"{latest[0]}-{latest[1]:02d}", "years": years,
           "partial": {str(latest[0]): latest[1]} if latest[1] < 12 else {}, "data": data}
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w") as f: json.dump(out, f, separators=(",", ":"))
    if odd: print("Buyer state values not recognized (counted as not reported):", dict(odd.most_common(10)))
    return {y: data[y].get("RES", {}).get("n", 0) for y in years}
