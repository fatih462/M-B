"""Validation checks (section 6 of the brief)."""
import numpy as np
import pandas as pd

from . import config as C
from . import prices as P

CHECK_MONTHS = [P.shift(C.REF_MONTHS[0], k) for k in range(-3, len(C.REF_MONTHS) + 2)]


def completeness(zip3, prices):
    keys = set(prices.key)
    missing = []
    for r in zip3.itertuples():
        for ref in C.REF_MONTHS:
            for size, typ, fat in P.CELLS:
                for brand in P.BRANDS:
                    area = r.area_organic if typ == "organic" else r.area_conventional
                    k = f"{area}|{ref}|{size}|{typ}|{fat}|{brand}"
                    if k not in keys:
                        missing.append(dict(zip3=r.zip3, key=k))
    for ref in C.REF_MONTHS:  # default row for unknown ZIP3
        for size, typ, fat in P.CELLS:
            for brand in P.BRANDS:
                k = f"NAT:US|{ref}|{size}|{typ}|{fat}|{brand}"
                if k not in keys:
                    missing.append(dict(zip3="(unknown)", key=k))
    nan = prices[prices.price.isna()]
    summary = pd.DataFrame([dict(check="lookup keys required by ZIP3 table (incl. unknown-ZIP default)",
                                 n_required=(len(zip3) + 1) * len(C.REF_MONTHS) * len(P.CELLS) * len(P.BRANDS),
                                 n_missing=len(missing), n_price_nan=len(nan),
                                 result="PASS" if not missing and nan.empty else "FAIL")])
    return summary, pd.DataFrame(missing)


def ams_vs_bls(ams, bls, cities):
    """Monthly AMS (raw, conventional whole gallon) vs BLS whole milk, national and regional."""
    region_of = cities.set_index("city").region
    a = ams[(ams.type == "conventional") & (ams["size"] == "gallon") & ams.month.isin(CHECK_MONTHS)]
    rows = []
    for m in CHECK_MONTHS:
        am = a[a.month == m]
        for fat, bprod in (("whole", "whole"), ("2pct", "lowfat")):
            af = am[am.fat == fat]
            cities_only = af[af.city != "AMS simple average"]
            pub = af[af.city == "AMS simple average"].price
            b_us = bls[(bls.area == "US city average") & (bls["product"] == bprod) & (bls.month == m)].price
            rows.append(dict(month=m, product=f"conventional {fat} gallon", area="US",
                             ams_simple_avg_published=pub.iloc[0] if len(pub) else np.nan,
                             ams_simple_avg_recomputed=cities_only.price.mean(),
                             bls=b_us.iloc[0] if len(b_us) else np.nan,
                             bls_series="APU0000709112" if fat == "whole" else "APU0000FJ1101 (all low-fat incl. 2%,1%,skim)"))
            for reg in ["Northeast", "Midwest", "South", "West"]:
                rc = cities_only[cities_only.city.map(region_of) == reg]
                b = bls[(bls.area == reg) & (bls["product"] == bprod) & (bls.month == m)].price
                rows.append(dict(month=m, product=f"conventional {fat} gallon", area=reg,
                                 ams_simple_avg_published=np.nan, ams_simple_avg_recomputed=rc.price.mean(),
                                 bls=b.iloc[0] if len(b) else np.nan, bls_series=""))
    out = pd.DataFrame(rows)
    out["ams_over_bls"] = out.ams_simple_avg_recomputed / out.bls
    out["ams_method"] = np.where(out.month >= C.AMS_BREAK_MONTH, "chains only (2026+)", "incl. convenience store (pre-2026)")
    return out


def city_outliers(prices, bls, cities):
    """Each AMS city's smoothed conventional whole gallon vs BLS (region if published, else US), same window."""
    region_of = cities.set_index("city").region
    rows = []
    p = prices[(prices.area_kind == "AMS city") & (prices.type == "conventional") & (prices["size"] == "gallon")
               & (prices.fat == "whole") & (prices.brand == "any")]
    for r in p.itertuples():
        city = r.area_id[4:]
        reg = region_of[city]
        w = r.months_used.split(",")
        b = bls[(bls.area == reg) & (bls["product"] == "whole") & bls.month.isin(w)].price.dropna()
        bench = reg
        if b.empty:
            b = bls[(bls.area == "US city average") & (bls["product"] == "whole") & bls.month.isin(w)].price.dropna()
            bench = "US city average"
        bv = b.mean() if len(b) else np.nan
        rows.append(dict(city=city, ref_month=r.ref_month, ams_smoothed=r.price_unrounded, bls_benchmark=bench,
                         bls_value=bv, ratio=r.price_unrounded / bv,
                         flag="OUTLIER" if abs(r.price_unrounded / bv - 1) > C.FLAG_AMS_VS_BLS else ""))
    return pd.DataFrame(rows)


def mom_jumps(ams):
    a = ams[(ams.city != "AMS simple average") & ams.month.isin(CHECK_MONTHS)].sort_values("month")
    rows = []
    for (city, typ, fat, size), g in a.groupby(["city", "type", "fat", "size"]):
        g = g.dropna(subset=["price"])
        for (m0, p0), (m1, p1) in zip(g[["month", "price"]].values[:-1], g[["month", "price"]].values[1:]):
            ch = p1 / p0 - 1
            if abs(ch) > C.FLAG_MOM_JUMP:
                rows.append(dict(city=city, product=f"{typ} {fat} {size}", from_month=m0, to_month=m1,
                                 from_price=p0, to_price=p1, change=ch,
                                 note="across Jan-2026 method break (windows do not cross it)" if m1 == C.AMS_BREAK_MONTH
                                 else ("pre-2026 months: not used in any window" if m1 < C.AMS_BREAK_MONTH
                                       else "within 2026 method: enters smoothing windows")))
    return pd.DataFrame(rows)


def missing_months(ams):
    a = ams[(ams.city != "AMS simple average") & ams.month.isin(CHECK_MONTHS) & ams.price.isna()]
    return a[["city", "type", "fat", "size", "month"]]


def plausibility(prices, ratios, stability, pa):
    """Organic premium, whole vs 2%, size ratios vs PA regulated ratio and vs history."""
    stability = stability[stability.n_weeks >= 8]  # ignore half-years with only a few reports
    rows = []
    c = prices[(prices.area_kind == "AMS city") & (prices.brand == "any")].set_index(["area_id", "ref_month", "size", "type", "fat"]).price_unrounded
    for (area, ref) in sorted({(a, r) for a, r, *_ in c.index}):
        for fat in P.AMS_FATS:
            conv = c[(area, ref, "gallon", "conventional", fat)]
            org_half = c[(area, ref, "half_gallon", "organic", fat)]
            prem = 2 * org_half / conv
            rows.append(dict(check="organic premium: (2 x organic half gallon) / conventional gallon",
                             area=area, ref_month=ref, fat=fat, value=prem,
                             flag="CHECK" if prem < 1.2 or prem > 3.5 else ""))
        w, t = c[(area, ref, "gallon", "conventional", "whole")], c[(area, ref, "gallon", "conventional", "2pct")]
        rows.append(dict(check="conventional 2% / whole (gallon)", area=area, ref_month=ref, fat="", value=t / w,
                         flag="CHECK" if t / w > 1.05 or t / w < 0.85 else ""))
    out = pd.DataFrame(rows)
    pa_r = pa[pa.fat.isin(["whole", "2pct"])].pivot_table(index=["month", "pa_area", "fat"], columns="size",
                                                          values="min_retail_price")
    pa_ratio = (pa_r.half_gallon / pa_r.gallon)
    pa_fp = pa.pivot_table(index=["month", "pa_area", "size"], columns="fat", values="min_retail_price")
    pa_f = {f: pa_fp[f] / pa_fp["2pct"] for f in ("whole", "1pct", "skim")}
    ams_fat = out[out.check.str.startswith("conventional 2%")].value.rdiv(1)
    summ = pd.DataFrame([
        dict(item="conventional half gallon / gallon, ad-based ratio used (mean over ref months)",
             value=ratios[ratios.type == "conventional"].ratio.mean()),
        dict(item="  same ratio by half-year (>= 8 weeks): min",
             value=stability[stability.type == "conventional"].ratio.min()),
        dict(item="  same ratio by half-year (>= 8 weeks): max",
             value=stability[stability.type == "conventional"].ratio.max()),
        dict(item="  PA Milk Board regulated minimum, half gallon / gallon (all areas, months): mean",
             value=pa_ratio.mean()),
        dict(item="quart / half gallon used (both types; research team's rule)", value=C.QUART_PER_HALF),
        dict(item="  PA Milk Board regulated minimum, quart / half gallon (all areas, months): mean",
             value=(pa_r.quart / pa_r.half_gallon).mean()),
        dict(item="  same: min", value=(pa_r.quart / pa_r.half_gallon).min()),
        dict(item="  same: max", value=(pa_r.quart / pa_r.half_gallon).max()),
        dict(item="  team 2021 purchase data, same store/month/brand type, median: store brand 0.67, name brand 0.66",
             value=0.665),
        dict(item="AMS conventional whole / 2% (gallon), smoothed city prices, all reference months: median", value=ams_fat.median()),
        dict(item="  same: mean", value=ams_fat.mean()),
        dict(item="  team 2021 purchase data, same store/month/size/brand type, whole / 2% median: 1.00-1.03", value=1.005),
        dict(item="1% / 2% used: 1 (team data medians 0.98-1.00)", value=1.0),
        dict(item="skim / 2% used: store brand and unknown brand 1 (team data 0.99); name brand: gallon",
             value=C.FAT_RATIO[("skim", "name", "gallon")]),
        dict(item="  name brand: half gallon and quart", value=C.FAT_RATIO[("skim", "name", "half_gallon")]),
        dict(item="  PA Milk Board regulated minimum, 1% / 2% (all areas, sizes, months): mean", value=pa_f["1pct"].mean()),
        dict(item="  PA Milk Board regulated minimum, skim / 2%: mean", value=pa_f["skim"].mean()),
        dict(item="  PA Milk Board regulated minimum, whole / 2%: mean", value=pa_f["whole"].mean()),
        dict(item="lactose-free / regular, same brand type (team data: Lactaid / regular name-brand half gallon, median)",
             value=C.LF_PREMIUM),
        dict(item="  implied Lactaid / regular store-brand half gallon = half-gallon brand premium x LF premium "
                  "(team data, measured: 1.88)", value=(1 + C.BRAND_PREMIUM["half_gallon"]) * C.LF_PREMIUM),
        dict(item="organic gallon / half gallon, ad-based ratio used (mean over ref months)",
             value=ratios[ratios.type == "organic"].ratio.mean()),
        dict(item="  same ratio by half-year (>= 8 weeks): min", value=stability[stability.type == "organic"].ratio.min()),
        dict(item="  same ratio by half-year (>= 8 weeks): max", value=stability[stability.type == "organic"].ratio.max()),
        dict(item="organic premium (2 x half gallon / conv gallon), AMS cities: median",
             value=out[out.check.str.startswith("organic")].value.median()),
        dict(item="organic premium: min", value=out[out.check.str.startswith("organic")].value.min()),
        dict(item="organic premium: max", value=out[out.check.str.startswith("organic")].value.max()),
        dict(item="cells flagged (premium <1.2 or >3.5; 2%/whole outside 0.85-1.05)", value=(out.flag != "").sum()),
    ])
    return summ, out


def pa_vs_ams(pa, ams):
    rows = []
    for city, area in (("Philadelphia, PA", 1), ("Pittsburgh, PA", 5)):
        for m in CHECK_MONTHS:
            for fat in ("whole", "2pct"):
                a = ams[(ams.city == city) & (ams.month == m) & (ams.type == "conventional") & (ams.fat == fat)].price
                p = pa[(pa.pa_area == area) & (pa.month == m) & (pa["size"] == "gallon") & (pa.fat == fat)].min_retail_price
                if len(a) and len(p) and not pd.isna(a.iloc[0]):
                    rows.append(dict(month=m, ams_city=city, pa_area=area, fat=fat, ams_avg=a.iloc[0],
                                     pa_minimum=p.iloc[0], ams_over_pa_min=a.iloc[0] / p.iloc[0]))
    return pd.DataFrame(rows)
