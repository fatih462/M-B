"""Smoothing, size ratios, product cells, fallbacks and display labels."""
import datetime as dt

import numpy as np
import pandas as pd

from . import config as C

SIZES = ["gallon", "half_gallon", "quart"]
AMS_TYPES = ["conventional", "organic"]
TYPES = AMS_TYPES + ["lactose_free"]
FATS = ["whole", "2pct", "1pct", "skim"]
AMS_FATS = ["whole", "2pct"]  # published by AMS; 1% and skim are derived from 2%
AMS_CELLS = [(s, t, f) for t in AMS_TYPES for s in SIZES for f in FATS]
CELLS = AMS_CELLS + [(s, "lactose_free", f) for s in C.LF_SIZES for f in FATS]
BRANDS = ["store", "name", "any"]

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


def product_phrase(size, typ, fat, brand_word=None):
    s = {"gallon": "a gallon", "half_gallon": "a half gallon", "quart": "a quart"}[size]
    t = {"conventional": "regular (non-organic)", "organic": "organic", "lactose_free": "lactose-free"}[typ]
    if brand_word:
        t = f"{brand_word} {t}"
    f = {"whole": "whole milk", "2pct": "2% reduced-fat milk", "1pct": "1% low-fat milk",
         "skim": "fat-free (skim) milk"}[fat]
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
def brand_skip_cities(ams_s, bls, cities):
    """AMS cities whose 'most common brand' price is probably already a name-brand price.

    If AMS priced the store brand, and store brands hold share s of sales with name brands
    costing (1 + premium) times more, the BLS all-brand average is about PL x (s + (1-s)(1+premium)).
    So AMS / BLS is expected near 0.92 for a store-brand price and near 1.19 for a name-brand
    price (s = 0.7, premium = 0.30). Cities above the midpoint (BRAND_SKIP_RATIO) get no premium.
    Benchmark: BLS whole milk for the city's region where published (South, West), else US average,
    over the same months; ratio averaged over all reference months."""
    region_of = cities.set_index("city").region
    a = ams_s[(ams_s.type == "conventional") & (ams_s.fat == "whole") & (ams_s["size"] == "gallon")]
    b = bls[bls["product"] == "whole"]
    rows = []
    for r in a.itertuples():
        months = r.months_used.split(",")
        reg = region_of[r.city]
        v = b[(b.area == reg) & b.month.isin(months)].price.dropna()
        bench = reg
        if v.empty:
            v, bench = b[(b.area == "US city average") & b.month.isin(months)].price.dropna(), "US city average"
        rows.append(dict(city=r.city, ref_month=r.ref_month, ams=r.price, bls_benchmark=bench, bls=v.mean()))
    d = pd.DataFrame(rows)
    d["ratio"] = d.ams / d.bls
    out = d.groupby(["city", "bls_benchmark"]).ratio.mean().reset_index()
    out["premium_applied"] = out.ratio < C.BRAND_SKIP_RATIO
    return out


def brand_factor(city_is_name_brand, brand, size):
    """Multiplier on the published AMS price, for conventional milk.
    store: AMS is a store-brand price -> x1; AMS already a name-brand price -> / (1+premium)
    name:  AMS is a store-brand price -> x (1+premium); AMS already a name-brand price -> x1
    any:   published AMS price ('most common brand'), never adjusted."""
    k = 1 + C.BRAND_PREMIUM[size]
    if brand == "any":
        return 1.0
    if brand == "store":
        return 1 / k if city_is_name_brand else 1.0
    return 1.0 if city_is_name_brand else k


def fat_ratio(typ, fat, brand, size):
    """Multiplier on the 2% price for 1% and skim milk (1 for whole and 2%, which AMS publishes)."""
    if fat in AMS_FATS or typ != "conventional":
        return 1.0
    return C.FAT_RATIO.get((fat, brand, size), 1.0)


def build(ams_s, ratios, pa_s, cities, brand_tbl):
    """Return the `prices` table: area x ref_month x size x type x fat x brand."""
    R = ratios.set_index(["ref_month", "type"]).ratio
    region_of = cities.set_index("city").region
    is_nb = {r.city: not r.premium_applied for r in brand_tbl.itertuples()}
    low_outlier = {r.city for r in brand_tbl.itertuples() if r.ratio < C.SMALL_SIZE_OUTLIER_RATIO}
    base = ams_s.dropna(subset=["price"])
    rows = []

    def size_mult(ref, size, typ):
        """Multiplier from the size AMS publishes for this type to the requested size.
        conventional: AMS gallon -> half gallon = R, quart = R x QUART_PER_HALF
        organic: AMS half gallon -> gallon = R, quart = QUART_PER_HALF"""
        ams_size = "gallon" if typ == "conventional" else "half_gallon"
        if size == ams_size:
            return 1.0
        if size == "quart":
            return (R[(ref, typ)] if typ == "conventional" else 1.0) * C.QUART_PER_HALF
        return R[(ref, typ)]

    def emit(area_id, area_kind, area_name, ref, size, typ, fat, brand, raw, source, adjusted, factor_note,
             n_cities=None, members=None, months=None, basis=None):
        mult = size_mult(ref, size, typ)
        fat_derived = fat not in AMS_FATS
        filled = mult != 1.0 or fat_derived
        price = round(raw, 2)
        src = (source + (" + size ratio" if mult != 1.0 else "") + (" + fat from 2%" if fat_derived else "")
               + (" + brand adjustment" if adjusted else ""))
        prod = product_phrase(size, typ, fat, brand_word=f"{brand}-brand" if adjusted else None)
        mon = month_phrase(ref)
        if area_kind == "AMS city":
            where = f"at large supermarket chains in the {area_name} area"
        elif area_kind == "AMS regional avg":
            where = f"at large supermarket chains in the {n_cities} cities USDA surveys in {C.REGION_PHRASE[area_name]}"
        else:
            where = f"at large supermarket chains in the {n_cities} U.S. cities USDA surveys"
        if adjusted:
            label = (f"Based on U.S. Department of Agriculture (USDA) data and typical price differences between "
                     f"store brands and name brands, we estimate that the average price of {prod} {where} around "
                     f"{mon} was about ${price:.2f}.")
        elif filled:
            label = (f"Based on U.S. Department of Agriculture (USDA) data, we estimate that the average price of "
                     f"{prod} {where} around {mon} was about ${price:.2f}.")
        else:
            label = (f"According to U.S. Department of Agriculture (USDA) data, the average price of "
                     f"{prod} {where} around {mon} was ${price:.2f}.")
        if basis:  # small size in a low-outlier city: built from other cities in the region
            label = label.replace("Based on U.S. Department of Agriculture (USDA) data",
                                  f"Based on U.S. Department of Agriculture (USDA) data for {basis}", 1)
            src = src.replace("AMS city", "AMS city (small size from other cities in region)", 1)
        if area_kind in ("AMS regional avg", "AMS national avg"):
            label = "USDA does not survey milk prices in your area. " + label
        rows.append(dict(area_id=area_id, area_kind=area_kind, area_name=area_name, ref_month=ref,
                         size=size, type=typ, fat=fat, brand=brand, price=price, price_unrounded=raw,
                         source_label=src, size_ratio_used=mult if mult != 1.0 else None,
                         fat_ratio_used=fat_ratio(typ, fat, brand, size) if fat_derived else None,
                         brand_adjustment=factor_note, n_cities_averaged=n_cities, cities_averaged=members,
                         months_used=months, small_size_basis=basis, display_label=label))

    def note_for(f):
        return "none" if abs(f - 1) < 1e-9 else (f"x{f:.4f} (+{f - 1:.0%})" if f > 1 else
                                               f"x{f:.4f} (/ {1 / f:.2f})")

    for ref in C.REF_MONTHS:
        b = base[base.ref_month == ref]
        for size, typ, fat in AMS_CELLS:
            ams_size = "gallon" if typ == "conventional" else "half_gallon"
            mult = size_mult(ref, size, typ)
            base_fat = fat if fat in AMS_FATS else "2pct"
            src = b[(b.type == typ) & (b.fat == base_fat) & (b["size"] == ams_size)].copy()
            for brand in BRANDS:
                fr = fat_ratio(typ, fat, brand, size)
                if typ == "conventional":
                    src["f"] = src.city.map(lambda c: brand_factor(is_nb[c], brand, size))
                else:
                    src["f"] = 1.0  # organic: no brand adjustment
                src["p"] = src.price * src.f * fr
                src["v"] = src.p * mult  # value shown for this cell
                src["basis"] = None
                if typ == "conventional" and size in ("half_gallon", "quart"):
                    for i, r in src[src.city.isin(low_outlier)].iterrows():
                        reg = region_of[r.city]
                        peers = src[(src.city.map(region_of) == reg) & ~src.city.isin(low_outlier)]
                        src.loc[i, "v"] = (peers.p * mult).mean()
                        src.loc[i, "basis"] = f"the {len(peers)} other cities USDA surveys in {C.REGION_PHRASE[reg]}"
                for r in src.itertuples():
                    emit(f"AMS:{r.city}", "AMS city", city_phrase(r.city), ref, size, typ, fat, brand,
                         r.v, "AMS city", adjusted=abs(r.f - 1) > 1e-9, factor_note=note_for(r.f),
                         months=r.months_used, basis=r.basis)
                for reg in ["Northeast", "Midwest", "South", "West"]:
                    s_ = src[src.city.map(region_of) == reg]
                    adj = bool((abs(s_.f - 1) > 1e-9).any())
                    emit(f"REG:{reg}", "AMS regional avg", reg, ref, size, typ, fat, brand, s_.v.mean(),
                         "AMS regional avg", adjusted=adj, factor_note="per city" if adj else "none",
                         n_cities=len(s_), members="; ".join(s_.city))
                adj = bool((abs(src.f - 1) > 1e-9).any())
                emit("NAT:US", "AMS national avg", "United States", ref, size, typ, fat, brand, src.v.mean(),
                     "AMS national avg", adjusted=adj, factor_note="per city" if adj else "none",
                     n_cities=len(src), members="; ".join(src.city))
        # PA minimum prices: conventional only. The minimum is treated as the store-brand price
        # (Pittsburgh's AMS price is within 1-4% of it); name brand = minimum x (1 + premium).
        for r in pa_s[pa_s.ref_month == ref].itertuples():
            for brand in BRANDS:
                if brand == "name":
                    raw = r.price * (1 + C.BRAND_PREMIUM[r.size])
                    prod = product_phrase(r.size, "conventional", r.fat, brand_word="name-brand")
                    label = (f"Based on Pennsylvania Milk Board minimum prices and typical price differences between "
                             f"store brands and name brands, we estimate that {prod} cost about ${round(raw, 2):.2f} "
                             f"in {C.PA_AREA_PHRASE[r.pa_area]} around {month_phrase(ref)}.")
                    src_l, note = "PA minimum + brand adjustment", note_for(1 + C.BRAND_PREMIUM[r.size])
                else:
                    raw = r.price
                    prod = product_phrase(r.size, "conventional", r.fat)
                    label = (f"According to the Pennsylvania Milk Board, the minimum price stores in "
                             f"{C.PA_AREA_PHRASE[r.pa_area]} were allowed to charge for {prod} around "
                             f"{month_phrase(ref)} was ${round(raw, 2):.2f}.")
                    src_l, note = "PA minimum", "none"
                rows.append(dict(area_id=f"PA:{r.pa_area}", area_kind="PA minimum",
                                 area_name=f"PA milk marketing area {r.pa_area} ({C.PA_AREAS[r.pa_area][0]})",
                                 ref_month=ref, size=r.size, type="conventional", fat=r.fat, brand=brand,
                                 price=round(raw, 2), price_unrounded=raw, source_label=src_l,
                                 size_ratio_used=None, fat_ratio_used=None, brand_adjustment=note,
                                 n_cities_averaged=None, cities_averaged=None, months_used=r.months_used,
                                 display_label=label))
    out = pd.DataFrame(rows)
    out = pd.concat([out, lactose_free_rows(out)], ignore_index=True)
    out.insert(0, "key", out.area_id + "|" + out.ref_month + "|" + out["size"] + "|" + out.type + "|" + out.fat
               + "|" + out.brand)
    return out


def lactose_free_rows(out):
    """Lactose-free cells = regular (conventional) cell of the same area, size, fat and brand type x LF_PREMIUM.
    Unknown brand uses the name-brand (Lactaid) price."""
    conv = out[(out.type == "conventional") & out["size"].isin(C.LF_SIZES)]
    idx = conv.set_index(["area_id", "ref_month", "size", "fat", "brand"])
    rows = []
    for r in conv.itertuples():
        src_brand = C.LF_BRAND_FOR_ANY if r.brand == "any" else r.brand
        base = idx.loc[(r.area_id, r.ref_month, r.size, r.fat, src_brand)]
        raw = base.price_unrounded * C.LF_PREMIUM
        price = round(raw, 2)
        brand_word = f"{r.brand}-brand" if r.brand in ("store", "name") else None
        prod = product_phrase(r.size, "lactose_free", r.fat, brand_word=brand_word)
        basis = "typical price differences between lactose-free and regular milk"
        if base.brand_adjustment != "none":
            basis += " and between store brands and name brands"
        mon = month_phrase(r.ref_month)
        if r.area_kind == "PA minimum":
            pa_area = int(r.area_id.split(":")[1])
            label = (f"Based on Pennsylvania Milk Board minimum prices and {basis}, we estimate that {prod} cost "
                     f"about ${price:.2f} in {C.PA_AREA_PHRASE[pa_area]} around {mon}.")
        else:
            if r.area_kind == "AMS city":
                where = f"at large supermarket chains in the {r.area_name} area"
            elif r.area_kind == "AMS regional avg":
                where = (f"at large supermarket chains in the {int(r.n_cities_averaged)} cities USDA surveys in "
                         f"{C.REGION_PHRASE[r.area_name]}")
            else:
                where = f"at large supermarket chains in the {int(r.n_cities_averaged)} U.S. cities USDA surveys"
            data = "U.S. Department of Agriculture (USDA) data"
            if isinstance(base.get("small_size_basis"), str):
                data += f" for {base.small_size_basis}"
            label = (f"Based on {data} and {basis}, we estimate that the average "
                     f"price of {prod} {where} around {mon} was about ${price:.2f}.")
            if r.area_kind in ("AMS regional avg", "AMS national avg"):
                label = "USDA does not survey milk prices in your area. " + label
        rows.append(dict(area_id=r.area_id, area_kind=r.area_kind, area_name=r.area_name, ref_month=r.ref_month,
                         size=r.size, type="lactose_free", fat=r.fat, brand=r.brand, price=price, price_unrounded=raw,
                         source_label=f"{base.source_label} + lactose-free premium", lf_premium_used=C.LF_PREMIUM,
                         size_ratio_used=base.size_ratio_used, fat_ratio_used=base.fat_ratio_used,
                         brand_adjustment=base.brand_adjustment if src_brand == r.brand else
                         f"{base.brand_adjustment} (name-brand price used for unknown brand)",
                         n_cities_averaged=r.n_cities_averaged, cities_averaged=r.cities_averaged,
                         months_used=r.months_used, display_label=label))
    return pd.DataFrame(rows)
