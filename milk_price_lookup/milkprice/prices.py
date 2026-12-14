"""Smoothing, size ratios, product cells, fallbacks and display labels."""
import datetime as dt

import numpy as np
import pandas as pd

from . import config as C

SIZES = ["gallon", "half_gallon"]
TYPES = ["conventional", "organic"]
FATS = ["whole", "2pct"]
CELLS = [(s, t, f) for t in TYPES for s in SIZES for f in FATS]

MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August",
               "September", "October", "November", "December"]
CITY_PHRASE = {"Washington, DC": "Washington, D.C.", "Portland, OR": "Portland, Oregon",
               "Kansas City, MO": "Kansas City", "St. Louis, MO": "St. Louis"}


# ------------------------------------------------------------------ helpers
def shift(month, k):
    y, m = map(int, month.split("-"))
    i = y * 12 + m - 1 + k
    return f"{i // 12}-{i % 12 + 1:02d}"


def month_phrase(month):
    y, m = map(int, month.split("-"))
    return f"{MONTH_NAMES[m - 1]} {y}"


def window(ref, respect_break):
    w = [shift(ref, -1), ref, shift(ref, 1)]
    if respect_break:
        w = [m for m in w if m >= C.AMS_BREAK_MONTH] if ref >= C.AMS_BREAK_MONTH else [m for m in w if m < C.AMS_BREAK_MONTH]
    return w


def product_phrase(size, typ, fat):
    s = {"gallon": "a gallon", "half_gallon": "a half gallon"}[size]
    t = {"conventional": "regular (non-organic)", "organic": "organic"}[typ]
    f = {"whole": "whole milk", "2pct": "2% reduced-fat milk"}[fat]
    return f"{s} of {t} {f}"


def city_phrase(city):
    return CITY_PHRASE.get(city, city.split(",")[0])


# ------------------------------------------------------------------ AMS smoothing
def smooth_ams(ams):
    """3-month centred average per city x product, windows truncated at the Jan 2026 method break."""
    a = ams[(ams.city != "AMS simple average")]
    idx = a.set_index(["city", "type", "fat", "size", "month"]).price
    rows = []
    for ref in C.REF_MONTHS:
        w = window(ref, respect_break=True)
        for (city, typ, fat, size), g in a.groupby(["city", "type", "fat", "size"]):
            vals = {m: idx.get((city, typ, fat, size, m)) for m in w}
            got = {m: v for m, v in vals.items() if v is not None and not pd.isna(v)}
            rows.append(dict(city=city, type=typ, fat=fat, size=size, ref_month=ref,
                             price=np.mean(list(got.values())) if got else np.nan,
                             months_used=",".join(sorted(got)), months_missing=",".join(m for m in w if m not in got),
                             **{f"raw_{m}": vals[m] for m in w}))
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ size ratios
def size_ratios(weekly):
    """Store-count-weighted national ad price ratio for each reference month.

    Window = weekly reports dated from 3 months before to 3 months after the reference month
    (about 6 months, as in the brief), using only weeks in which both sizes of that type were
    advertised. If the window holds fewer than RATIO_WEEKS/2 such weeks (true for all 2026
    reference months, because the public archive stops in Sep 2025), the RATIO_WEEKS most recent
    paired weeks before the end of the window are used instead. We never reach forward past the
    window, so an isolated later report cannot enter."""
    w = weekly.dropna(subset=["price_this"]).copy()
    w["report_date"] = pd.to_datetime(w.report_date)
    rows, used = [], []
    spec = {"conventional": ("half_gallon", "gallon"), "organic": ("gallon", "half_gallon")}
    for ref in C.REF_MONTHS:
        y, m = map(int, ref.split("-"))
        mid = pd.Timestamp(dt.date(y, m, 15))
        lo = pd.Timestamp(shift(ref, -3) + "-01")
        hi = pd.Timestamp(shift(ref, 4) + "-01")
        for typ, (num, den) in spec.items():
            p = w[w.type == typ].pivot_table(index="report_date", columns="size", values=["price_this", "stores_this"])
            p = p.dropna()
            inwin = p[(p.index >= lo) & (p.index < hi)]
            if len(inwin) >= C.RATIO_WEEKS // 2:
                p, rule = inwin, "weeks within +/-3 months of reference month"
            else:
                p = p[p.index < hi].sort_index().tail(C.RATIO_WEEKS)
                rule = (f"only {len(inwin)} paired weeks within +/-3 months; used the {C.RATIO_WEEKS} most "
                        f"recent paired weeks before {hi.date()}")
            p = p.assign(dist=(p.index - mid).days.map(abs))
            pn, sn = p[("price_this", num)], p[("stores_this", num)]
            pd_, sd = p[("price_this", den)], p[("stores_this", den)]
            wn, wd = (pn * sn).sum() / sn.sum(), (pd_ * sd).sum() / sd.sum()
            weekly_ratio = pn / pd_
            rows.append(dict(ref_month=ref, type=typ, ratio_name=f"{num} / {den}", ratio=wn / wd,
                             wavg_price_num=wn, wavg_price_den=wd, n_weeks=len(p),
                             first_week=p.index.min().date(), last_week=p.index.max().date(),
                             median_days_from_ref=float(p.dist.median()), window_rule=rule,
                             weekly_ratio_mean=weekly_ratio.mean(), weekly_ratio_sd=weekly_ratio.std(),
                             weekly_ratio_min=weekly_ratio.min(), weekly_ratio_max=weekly_ratio.max()))
            for d in p.index:
                used.append(dict(ref_month=ref, type=typ, report_date=d.date()))
    return pd.DataFrame(rows), pd.DataFrame(used)


def ratio_stability(weekly):
    """Same ratio computed by half-year over the whole archive (stability check)."""
    w = weekly.dropna(subset=["price_this"]).copy()
    w["report_date"] = pd.to_datetime(w.report_date)
    w["period"] = w.report_date.dt.year.astype(str) + "H" + ((w.report_date.dt.month > 6) + 1).astype(str)
    out = []
    for typ, (num, den) in {"conventional": ("half_gallon", "gallon"), "organic": ("gallon", "half_gallon")}.items():
        p = w[w.type == typ].pivot_table(index=["period", "report_date"], columns="size",
                                         values=["price_this", "stores_this"]).dropna()
        for per, g in p.groupby(level=0):
            wn = (g[("price_this", num)] * g[("stores_this", num)]).sum() / g[("stores_this", num)].sum()
            wd = (g[("price_this", den)] * g[("stores_this", den)]).sum() / g[("stores_this", den)].sum()
            r = g[("price_this", num)] / g[("price_this", den)]
            out.append(dict(type=typ, ratio_name=f"{num} / {den}", period=per, n_weeks=len(g), ratio=wn / wd,
                            weekly_ratio_sd=r.std(), wavg_price_num=wn, wavg_price_den=wd))
    return pd.DataFrame(out)


# ------------------------------------------------------------------ PA
def smooth_pa(pa):
    idx = pa.set_index(["pa_area", "size", "fat", "month"]).min_retail_price
    rows = []
    for ref in C.REF_MONTHS:
        w = window(ref, respect_break=False)  # PA has no method break
        for (area, size, fat), _ in pa[pa.fat.isin(FATS) & pa["size"].isin(SIZES)].groupby(["pa_area", "size", "fat"]):
            got = {m: idx.get((area, size, fat, m)) for m in w if (area, size, fat, m) in idx.index}
            rows.append(dict(pa_area=area, size=size, fat=fat, ref_month=ref,
                             price=np.mean(list(got.values())) if got else np.nan,
                             months_used=",".join(sorted(got)), months_missing=",".join(m for m in w if m not in got)))
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ build price table
def build(ams_s, ratios, pa_s, cities):
    """Return the `prices` table: area x ref_month x size x type x fat."""
    R = ratios.set_index(["ref_month", "type"]).ratio
    region_of = cities.set_index("city").region
    base = ams_s.dropna(subset=["price"])
    rows = []

    def emit(area_id, area_kind, area_name, ref, size, typ, fat, raw, source, n_cities=None, members=None, months=None):
        filled = (typ == "conventional" and size == "half_gallon") or (typ == "organic" and size == "gallon")
        price = round(raw, 2)
        src = source + (" + size ratio" if filled else "")
        prod = product_phrase(size, typ, fat)
        mon = month_phrase(ref)
        if area_kind == "AMS city":
            where = f"at large supermarket chains in the {area_name} area"
        elif area_kind == "AMS regional avg":
            where = f"at large supermarket chains in the {n_cities} cities USDA surveys in {C.REGION_PHRASE[area_name]}"
        else:
            where = f"at large supermarket chains in the {n_cities} U.S. cities USDA surveys"
        if filled:
            label = (f"Based on U.S. Department of Agriculture (USDA) data, we estimate that the average price of "
                     f"{prod} {where} around {mon} was about ${price:.2f}.")
        else:
            label = (f"According to U.S. Department of Agriculture (USDA) data, the average price of "
                     f"{prod} {where} around {mon} was ${price:.2f}.")
        if area_kind == "AMS regional avg":
            label = "USDA does not survey milk prices in your area. " + label
        if area_kind == "AMS national avg":
            label = "USDA does not survey milk prices in your area. " + label
        rows.append(dict(area_id=area_id, area_kind=area_kind, area_name=area_name, ref_month=ref,
                         size=size, type=typ, fat=fat, price=price, price_unrounded=raw, source_label=src,
                         size_ratio_used=R[(ref, typ)] if filled else None, n_cities_averaged=n_cities,
                         cities_averaged=members, months_used=months, display_label=label))

    for ref in C.REF_MONTHS:
        b = base[base.ref_month == ref]
        for size, typ, fat in CELLS:
            ams_size = "gallon" if typ == "conventional" else "half_gallon"
            mult = 1.0 if size == ams_size else R[(ref, typ)]
            src = b[(b.type == typ) & (b.fat == fat) & (b["size"] == ams_size)]
            for r in src.itertuples():
                emit(f"AMS:{r.city}", "AMS city", city_phrase(r.city), ref, size, typ, fat, r.price * mult,
                     "AMS city", months=r.months_used)
            for reg in ["Northeast", "Midwest", "South", "West"]:
                s = src[src.city.map(region_of) == reg]
                emit(f"REG:{reg}", "AMS regional avg", reg, ref, size, typ, fat, s.price.mean() * mult,
                     "AMS regional avg", n_cities=len(s), members="; ".join(s.city))
            emit("NAT:US", "AMS national avg", "United States", ref, size, typ, fat, src.price.mean() * mult,
                 "AMS national avg", n_cities=len(src), members="; ".join(src.city))
        # PA minimum prices: conventional only, all four cells directly from the price sheet
        for r in pa_s[pa_s.ref_month == ref].itertuples():
            price = round(r.price, 2)
            prod = product_phrase(r.size, "conventional", r.fat)
            label = (f"According to the Pennsylvania Milk Board, the minimum price stores in "
                     f"{C.PA_AREA_PHRASE[r.pa_area]} were allowed to charge for {prod} around "
                     f"{month_phrase(ref)} was ${price:.2f}.")
            rows.append(dict(area_id=f"PA:{r.pa_area}", area_kind="PA minimum",
                             area_name=f"PA milk marketing area {r.pa_area} ({C.PA_AREAS[r.pa_area][0]})",
                             ref_month=ref, size=r.size, type="conventional", fat=r.fat, price=price,
                             price_unrounded=r.price, source_label="PA minimum", size_ratio_used=None,
                             n_cities_averaged=None, cities_averaged=None, months_used=r.months_used,
                             display_label=label))
    out = pd.DataFrame(rows)
    out.insert(0, "key", out.area_id + "|" + out.ref_month + "|" + out["size"] + "|" + out.type + "|" + out.fat)
    return out
