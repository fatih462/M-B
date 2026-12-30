"""Rebuild the milk-price lookup from public sources.

    python build.py            # uses cached downloads in data/cache if present
    python build.py --refresh  # re-download everything

Outputs (output/): milk_price_lookup.xlsx, lookup_prices.csv, zip3_to_area.csv, answer_map.csv, lookup.json
"""
import argparse
import datetime as dt
import json
import sys

import pandas as pd
from openpyxl.styles import Font

from milkprice import answers as A
from milkprice import checks as K
from milkprice import config as C
from milkprice import fetch, geo, parse
from milkprice import prices as P


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def load_sources():
    log("AMS 3356 ...")
    ams = parse.ams({s: fetch.ams_section(s) for s in C.AMS_SECTIONS})
    ams = ams[ams.month >= "2024-01"].reset_index(drop=True)
    log("BLS ...")
    bls = parse.bls(fetch.bls())
    log("PA Milk Board ...")
    need = sorted({m for ref in C.REF_MONTHS for m in P.window(ref, respect_break=False)} |
                  set(K.CHECK_MONTHS))
    sheets = {}
    for m in need:
        y, mo = map(int, m.split("-"))
        b = fetch.pa_sheet(y, mo)
        if b and b[:4] == b"%PDF":
            sheets[(y, mo)] = b
    pa = parse.pa(sheets)
    log("weekly retail ad reports (ESMIS archive + current) ...")
    wk_cache = C.CACHE / "weekly" / "parsed.csv"
    if wk_cache.exists() and not fetch.REFRESH:
        weekly = pd.read_csv(wk_cache)
    else:
        rows = []
        for url, b in fetch.weekly_reports():
            rows += parse.weekly(b, url)
        weekly = pd.DataFrame(rows)
        wk_cache.parent.mkdir(parents=True, exist_ok=True)
        weekly.to_csv(wk_cache, index=False)
    extra = C.MANUAL / "weekly_ads_extra.csv"
    if extra.exists():
        weekly = pd.concat([weekly, pd.read_csv(extra)], ignore_index=True)
    weekly["report_date"] = pd.to_datetime(weekly.report_date).dt.date
    weekly = weekly[weekly.report_date >= dt.date.fromisoformat(C.WEEKLY_START)]
    weekly = weekly.drop_duplicates(["report_date", "type", "size"]).sort_values(["report_date", "type", "size"])
    return ams, bls, pa, weekly


TEST_CASES = [
    # (label, zip, answers)
    ("Atlanta, standard case (store brand)", "30303", dict(size_ans="One gallon (128 fluid oz)", type_ans="Regular (not organic)", fat_ans="Whole", brand_ans="Store brand (e.g., Great Value, Kroger, Kirkland)")),
    ("Atlanta, name brand -> +33%", "30303", dict(size_ans="One gallon (128 fluid oz)", type_ans="Regular (not organic)", fat_ans="Whole", brand_ans="Name brand (e.g., a dairy's own brand)")),
    ("Atlanta, name brand half gallon -> size ratio + premium", "30303", dict(size_ans="Half gallon (64 fluid oz)", type_ans="Regular (not organic)", fat_ans="Whole", brand_ans="Name brand (e.g., a dairy's own brand)")),
    ("Chicago, name brand (AMS already looks like name brand -> as published)", "60614", dict(size_ans="One gallon (128 fluid oz)", type_ans="Regular (not organic)", fat_ans="Whole", brand_ans="Name brand (e.g., a dairy's own brand)")),
    ("Chicago, store brand (AMS looks like name brand -> AMS / 1.33)", "60614", dict(size_ans="One gallon (128 fluid oz)", type_ans="Regular (not organic)", fat_ans="Whole", brand_ans="Store brand (e.g., Great Value, Kroger, Kirkland)")),
    ("Chicago, brand don't know -> AMS as published", "60614", dict(size_ans="One gallon (128 fluid oz)", type_ans="Regular (not organic)", fat_ans="Whole", brand_ans="Do not know")),
    ("Los Angeles, name brand -> West average of city name-brand prices", "90012", dict(size_ans="One gallon (128 fluid oz)", type_ans="Regular (not organic)", fat_ans="Whole", brand_ans="Name brand (e.g., a dairy's own brand)")),
    ("Harrisburg PA, name brand -> PA minimum + premium", "17101", dict(size_ans="One gallon (128 fluid oz)", type_ans="Regular (not organic)", fat_ans="Whole", brand_ans="Name brand (e.g., a dairy's own brand)")),
    ("Boston, organic name brand (no premium for organic)", "02116", dict(size_ans="Half gallon (64 fluid oz)", type_ans="Organic", fat_ans="Whole", brand_ans="Name brand (e.g., a dairy's own brand)")),
    ("Denver, brand don't know -> AMS as published", "80202", dict(size_ans="One gallon (128 fluid oz)", type_ans="Regular (not organic)", fat_ans="2% reduced fat", brand_ans="Do not know")),
    ("Atlanta, half gallon -> size ratio", "30303", dict(size_ans="Half gallon (64 fluid oz)", type_ans="Regular (not organic)", fat_ans="2% reduced fat")),
    ("NYC, quart organic 2% -> organic half gallon x 2/3", "10001", dict(size_ans="Quart (32 fluid oz)", type_ans="Organic", fat_ans="2% reduced fat")),
    ("Atlanta, quart regular whole -> gallon x size ratio x 2/3", "30303", dict(size_ans="Quart (32 fluid oz)", type_ans="Regular (not organic)", fat_ans="Whole", brand_ans="Store brand (e.g., Great Value, Kroger, Kirkland)")),
    ("Atlanta, quart name brand -> quart + 22%", "30303", dict(size_ans="Quart (32 fluid oz)", type_ans="Regular (not organic)", fat_ans="Whole", brand_ans="Name brand (e.g., a dairy's own brand)")),
    ("Harrisburg PA, quart -> PA quart minimum (direct)", "17101", dict(size_ans="Quart (32 fluid oz)", type_ans="Regular (not organic)", fat_ans="2% reduced fat")),
    ("Louisville, quart store brand (low-outlier city) -> other Southern cities", "40202", dict(size_ans="Quart (32 fluid oz)", type_ans="Regular (not organic)", fat_ans="Whole", brand_ans="Store brand (e.g., Great Value, Kroger, Kirkland)")),
    ("Louisville, gallon store brand (low-outlier city) -> city price kept", "40202", dict(size_ans="One gallon (128 fluid oz)", type_ans="Regular (not organic)", fat_ans="Whole", brand_ans="Store brand (e.g., Great Value, Kroger, Kirkland)")),
    ("Detroit, half gallon name brand (low-outlier city) -> other Midwest cities", "48201", dict(size_ans="Half gallon (64 fluid oz)", type_ans="Regular (not organic)", fat_ans="2% reduced fat", brand_ans="Name brand (e.g., a dairy's own brand)")),
    ("Phoenix, lactose-free half gallon (low-outlier city)", "85004", dict(size_ans="Half gallon (64 fluid oz)", type_ans="Lactose-free", fat_ans="2% reduced fat", brand_ans="Do not know")),
    ("Cambridge MA, organic gallon -> size ratio", "02139", dict(size_ans="One gallon (128 fluid oz)", type_ans="Organic", fat_ans="Whole")),
    ("Chicago, skim, brand unknown -> 2% price (ratio 1)", "60614", dict(size_ans="One gallon (128 fluid oz)", type_ans="Regular (not organic)", fat_ans="Fat-free (skim)")),
    ("Atlanta, skim name-brand gallon -> 2% x 1.33 x 0.93", "30303", dict(size_ans="One gallon (128 fluid oz)", type_ans="Regular (not organic)", fat_ans="Fat-free (skim)", brand_ans="Name brand (e.g., a dairy's own brand)")),
    ("Atlanta, 1% store-brand half gallon -> 2% price", "30303", dict(size_ans="Half gallon (64 fluid oz)", type_ans="Regular (not organic)", fat_ans="1% low fat", brand_ans="Store brand (e.g., Great Value, Kroger, Kirkland)")),
    ("Boston, organic skim -> organic 2% price", "02116", dict(size_ans="Half gallon (64 fluid oz)", type_ans="Organic", fat_ans="Fat-free (skim)")),
    ("Detroit, fat don't know -> whole", "48201", dict(size_ans="Half gallon (64 fluid oz)", type_ans="Regular (not organic)", fat_ans="Do not know")),
    ("Miami, lactose-free half gallon, brand not asked -> Lactaid (name-brand) price", "33130", dict(size_ans="Half gallon (64 fluid oz)", type_ans="Lactose-free", fat_ans="2% reduced fat")),
    ("Atlanta, lactose-free store brand half gallon -> store-brand regular x 1.33", "30303", dict(size_ans="Half gallon (64 fluid oz)", type_ans="Lactose-free", fat_ans="2% reduced fat", brand_ans="Store brand (e.g., Great Value, Kroger, Kirkland)")),
    ("Atlanta, lactose-free name brand half gallon -> name-brand regular x 1.33", "30303", dict(size_ans="Half gallon (64 fluid oz)", type_ans="Lactose-free", fat_ans="2% reduced fat", brand_ans="Name brand (e.g., a dairy's own brand)")),
    ("Seattle, lactose-free gallon -> half gallon with note", "98101", dict(size_ans="One gallon (128 fluid oz)", type_ans="Lactose-free", fat_ans="Whole", brand_ans="Name brand (e.g., a dairy's own brand)")),
    ("Harrisburg PA, lactose-free quart -> PA minimum x 1.33", "17101", dict(size_ans="Quart (32 fluid oz)", type_ans="Lactose-free", fat_ans="2% reduced fat", brand_ans="Store brand (e.g., Great Value, Kroger, Kirkland)")),
    ("Los Angeles, lactose-free skim, brand don't know -> West, name-brand price", "90012", dict(size_ans="Half gallon (64 fluid oz)", type_ans="Lactose-free", fat_ans="Fat-free (skim)", brand_ans="Do not know")),
    ("Seattle, plant-based", "98101", dict(size_ans="Half gallon (64 fluid oz)", type_ans="Plant-based (e.g., oat, almond, soy)", fat_ans="Do not know")),
    ("Los Angeles, no AMS city -> West average", "90012", dict(size_ans="One gallon (128 fluid oz)", type_ans="Regular (not organic)", fat_ans="Whole")),
    ("Los Angeles, organic -> West average", "90012", dict(size_ans="Half gallon (64 fluid oz)", type_ans="Organic", fat_ans="2% reduced fat")),
    ("Harrisburg PA (Baltimore 70 mi, out of state) -> PA minimum", "17101", dict(size_ans="One gallon (128 fluid oz)", type_ans="Regular (not organic)", fat_ans="Whole")),
    ("Harrisburg PA, organic -> Northeast average", "17101", dict(size_ans="One gallon (128 fluid oz)", type_ans="Organic", fat_ans="Whole")),
    ("State College PA, half gallon 1% -> PA 1% minimum (direct)", "16801", dict(size_ans="Half gallon (64 fluid oz)", type_ans="Regular (not organic)", fat_ans="1% low fat")),
    ("Hazleton PA, 74 mi from Philadelphia (just inside)", "18201", dict(size_ans="One gallon (128 fluid oz)", type_ans="Regular (not organic)", fat_ans="Whole")),
    ("Pottsville PA, 76 mi from Philadelphia (just outside)", "17901", dict(size_ans="One gallon (128 fluid oz)", type_ans="Regular (not organic)", fat_ans="Whole")),
    ("Kansas City KS -> Kansas City MO (cross-state)", "66101", dict(size_ans="One gallon (128 fluid oz)", type_ans="Regular (not organic)", fat_ans="2% reduced fat")),
    ("San Antonio, size don't know", "78205", dict(size_ans="Do not have a particular size in mind or do not remember", type_ans="Regular (not organic)", fat_ans="Whole")),
    ("Las Vegas, other size + other type", "89101", dict(size_ans="A different size", type_ans="Other", fat_ans="Whole")),
    ("Salt Lake City, does not buy milk", "84101", dict(size_ans=None, buys_milk=False)),
    ("Raleigh, draft Q5c as is: 'reduced fat'", "27601", dict(size_ans="One gallon (128 fluid oz)", draft_q5c="reduced fat")),
    ("Honolulu (flagged state)", "96813", dict(size_ans="One gallon (128 fluid oz)", type_ans="Regular (not organic)", fat_ans="Whole")),
    ("Anchorage organic (flagged state)", "99501", dict(size_ans="Half gallon (64 fluid oz)", type_ans="Organic", fat_ans="Whole")),
    ("Invalid ZIP '00000'", "00000", dict(size_ans="One gallon (128 fluid oz)", type_ans="Regular (not organic)", fat_ans="Whole")),
    ("Military APO ZIP 09012 (ZIP3 not in table)", "09012", dict(size_ans="One gallon (128 fluid oz)", type_ans="Regular (not organic)", fat_ans="Whole")),
]


def test_cases(zip3, prices, ref):
    rows = []
    for label, z, ans in TEST_CASES:
        r = A.respondent(z, ref, zip3, prices, **ans)
        q = {"zip_entered": z, **{k: v for k, v in ans.items()}}
        rows.append(dict(case=label, **q, **r))
    return pd.DataFrame(rows)


BRAND_EVIDENCE = pd.DataFrame([
    dict(source="Research team's 2021 household purchase data (about 17,500 survey households; price per package before "
                "coupons; plain milk: organic, lactose-free and similar removed), same store and month, name / store brand, gallon",
         store_brand="", name_brand="", premium="median 1.33 (mean 1.41), +$1.04", url=""),
    dict(source="Same, half gallon", store_brand="", name_brand="", premium="median 1.40 (mean 1.52), +$0.80", url=""),
    dict(source="Same, quart", store_brand="", name_brand="", premium="median 1.22 (mean 1.27), +$0.32", url=""),
    dict(source="Same data, all purchases (not same store), mean / median: gallon $2.91/$2.83 vs $3.91/$3.99; "
                "half gallon $2.00/$1.89 vs $2.97/$2.80; quart $1.60/$1.59 vs $1.89/$1.87",
         store_brand="", name_brand="", premium="gallon +34%/+41%, half gallon +49%/+48%, quart +19%/+18%", url=""),
    dict(source="Racket (Minneapolis), shelf check 25 Oct 2025, same store, whole gallon, same bottling plant",
         store_brand="Cub Foods store brand $3.39", name_brand="Kemps Select at Cub $4.79", premium="+41% (+$1.40)",
         url="https://racketmn.com/its-all-the-same-milk"),
    dict(source="Racket (Minneapolis), same check", store_brand="Hy-Vee store brand $3.99",
         name_brand="Kemps Select at Hy-Vee $4.95", premium="+24% (+$0.96)", url="https://racketmn.com/its-all-the-same-milk"),
    dict(source="CPG Scout, point-of-sale data, 46 supermarkets (4 independent grocers), 52 weeks, undated (2025/26)",
         store_brand="$2.49 per half gallon", name_brand="$3.29 (leading national brand)", premium="+32% (+$0.80/half gal)",
         url="https://www.cpgscout.ai/blog/private-label-grocery-trends"),
    dict(source="UConn, Connecticut fair milk pricing analysis (2003), Stop & Shop", store_brand="$2.99 gallon",
         name_brand="Hood $3.69 gallon", premium="+23% (+$0.70)",
         url="https://are.uconn.edu/wp-content/uploads/sites/2327/2020/03/Further-Thoughts-on-CT-Fair-Milk-Pricing-Law.pdf"),
    dict(source="Indirect check: AMS 2026 national avg / BLS all-brand avg, Jan-Apr 2026", store_brand="",
         name_brand="", premium="observed 0.90-0.91; predicted 0.92 if AMS = store brand, 70% store-brand share, +30%",
         url=""),
    dict(source="Store-brand share of milk sales: 72.9% (NielsenIQ, California 2006-2023); 62% unit share (CPG Scout)",
         store_brand="", name_brand="", premium="",
         url="https://ageconsearch.umn.edu/record/360962"),
    dict(source="CHOSEN: same-store medians from the team's purchase data, by size; conventional milk only, applied in both directions",
         store_brand="", name_brand="", premium=", ".join(f"{k} {v:+.0%}" for k, v in C.BRAND_PREMIUM.items()), url=""),
])

README = [
    ("Milk-price lookup for the pilot information treatment", ""),
    ("Built", None),
    ("What it does", "ZIP3 -> area -> product cell (size x type x fat) -> price + display text, for each candidate reference month."),
    ("Reference month", "Reference month = fielding month - 12. Built for " + ", ".join(C.REF_MONTHS) +
     ". Each price is a 3-month centred average (m-1, m, m+1) of monthly prices, except that AMS windows never cross the "
     "Jan-2026 AMS method break, so January 2026 = average of Jan and Feb 2026. PA minimum prices use the full centred window."),
    ("Units", "US dollars per container (gallon = 128 fl oz; half gallon = 64 fl oz; quart = 32 fl oz), rounded to cents for display. "
              "Column price_unrounded keeps full precision."),
    ("How to use at survey time", "1) zip3 = first 3 digits of ZIP. 2) Map answers to size/type/fat/brand with sheet answer_map. "
     "3) area = zip3_to_area.area_organic if type = organic else area_conventional (ZIP3 not in table -> NAT:US). "
     "4) key = area|ref_month|size|type|fat|brand -> sheet prices. 5) Text shown = answer note (answer_map.note_shown, may be empty) "
     "+ prices.display_label. 6) Store price, area_id, source_label, ref_month, lookup_key with the respondent."),
    ("Sheets", ""),
    ("  README", "this sheet"),
    ("  zip3_to_area", "ZIP3, state, population-weighted centroid, nearest AMS city and distance, assigned area for conventional "
                       "and organic milk, source type, flags."),
    ("  areas", "list of area ids with their kind and members"),
    ("  prices", "area x reference month x size x type x fat x brand -> price, source label, display label (the treatment "
                 "sentence). brand: any = AMS 'most common brand' price as published; store / name = adjusted by the name-brand premium where needed "
                 "(conventional only; see brand_premium sheet)."),
    ("  answer_map", "survey answer -> product cell, and the disclosure note shown when we substitute."),
    ("  brand_premium", "evidence for the name-brand premium (gallon +33%, half gallon +40%, quart +22%), and which AMS cities look like name-brand prices "
                        "(above the BLS all-brand average): there store brand = AMS / (1 + premium) and name brand = AMS; "
                        "elsewhere store brand = AMS and name brand = AMS x (1 + premium). 'Don't know' always gets AMS as published."),
    ("  size_ratios", "ratios used to fill conventional half gallon and organic gallon, with the weekly data behind them "
                      "(quart = half gallon x 2/3 for both types, except PA areas, which use the PA quart minimum); "
                      "ratio_stability: same ratio by half-year; ratio_weeks_used: which weekly reports entered each ratio."),
    ("  raw_ams", "AMS 3356 monthly city prices 2024-2026 (as downloaded). Conventional: $/gallon; organic: $/half gallon."),
    ("  ams_smoothed", "AMS city prices after smoothing, with the months used."),
    ("  raw_bls", "BLS average prices (whole milk APU..709112, low-fat APU..FJ1101), US and regions. '-' months are blank."),
    ("  raw_pa", "PA Milk Board minimum retail (out-of-store) prices by area, size, fat; pa_smoothed: after smoothing."),
    ("  raw_weekly_ads", "National advertised prices for milk (all fat tests), half gallon and gallon, conventional and organic, "
                         "from the weekly retail dairy report. Used only for size ratios."),
    ("  coverage", "share of population / ZIP3s covered by an AMS city at 25-150 miles; largest uncovered ZIP3s below."),
    ("  check_*", "checks: completeness, AMS vs BLS, city outliers, month-to-month jumps, missing months, plausibility, PA vs AMS."),
    ("  test_cases", "example respondents run through the full assignment, with the exact display text."),
    ("Sources", "USDA AMS Retail Milk Prices report 3356 (mpr.datamart.ams.usda.gov); USDA Dairy Market News weekly retail "
                "dairy report (esmis.nal.usda.gov archive + ams.usda.gov/mnreports/dybretail.pdf); BLS average price data "
                "(api.bls.gov); PA Milk Board minimum resale price sheets (pa.gov); Census 2024 Gazetteer (ZCTA, places, "
                "counties); Census ZCTA-county relationship files 2010 (population) and 2020."),
    ("Methods", "See docs/methods_note.md for every decision, alternatives and known weaknesses."),
]


def write_workbook(path, sheets):
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        for name, df in sheets.items():
            df.to_excel(xw, sheet_name=name, index=False)
            ws = xw.sheets[name]
            ws.freeze_panes = "A2"
            for col in ws.columns:
                width = max(len(str(c.value)) if c.value is not None else 0 for c in col[:200])
                ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 90)
            for c in ws[1]:
                c.font = Font(bold=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="re-download all sources")
    args = ap.parse_args()
    fetch.REFRESH = args.refresh
    C.OUTPUT.mkdir(exist_ok=True)

    ams, bls, pa, weekly = load_sources()
    log("geography ...")
    cities = geo.ams_city_coords()
    z = geo.zcta_table()
    zip3 = geo.zip3_table(z, cities)
    cov = geo.coverage(z, zip3, cities)

    log("prices ...")
    ams_s = P.smooth_ams(ams)
    ratios, ratio_weeks = P.size_ratios(weekly)
    stab = P.ratio_stability(weekly)
    pa_s = P.smooth_pa(pa)
    brand_tbl = P.brand_skip_cities(ams_s, bls, cities)
    prices = P.build(ams_s, ratios, pa_s, cities, brand_tbl)

    log("checks ...")
    comp, comp_missing = K.completeness(zip3, prices)
    vs_bls = K.ams_vs_bls(ams, bls, cities)
    outl = K.city_outliers(prices, bls, cities)
    jumps = K.mom_jumps(ams)
    miss = K.missing_months(ams)
    plaus_sum, plaus = K.plausibility(prices, ratios, stab, pa)
    pavs = K.pa_vs_ams(pa, ams)
    tests = pd.concat([test_cases(zip3, prices, ref).assign(ref_month_case=ref) for ref in C.REF_MONTHS[:1]])

    areas = (prices[["area_id", "area_kind", "area_name", "n_cities_averaged", "cities_averaged"]]
             .drop_duplicates("area_id").sort_values("area_id"))
    pop_by_area = zip3.groupby("area_conventional").pop2010.sum()
    areas["pop2010_assigned_conventional"] = areas.area_id.map(pop_by_area).fillna(0).astype(int)
    readme = pd.DataFrame(README, columns=["item", "description"])
    readme.loc[readme.item == "Built", "description"] = f"{dt.date.today()} by build.py"
    cov_tbl = pd.concat([cov, pd.DataFrame([{}]),
                         geo.largest_uncovered(zip3).rename(columns={"zip3": "threshold_miles"}).assign(
                             chosen="largest ZIP3s not on an AMS city (conventional)")], ignore_index=True)
    zip3_cols = ["zip3", "state", "states_in_zip3", "region", "pa_area", "pop2010", "n_zcta", "lat", "lon",
                 "nearest_ams_city", "dist_nearest_miles", "nearest_pa_ams_city", "dist_nearest_pa_miles",
                 "assigned_ams_city", "dist_used_miles", "area_conventional", "source_conventional",
                 "area_organic", "source_organic", "flag"]

    sheets = {
        "README": readme,
        "zip3_to_area": zip3[zip3_cols],
        "areas": areas,
        "prices": prices.sort_values(["area_kind", "area_id", "ref_month", "type", "size", "fat"]),
        "answer_map": A.answer_map_table(),
        "brand_premium": pd.concat([BRAND_EVIDENCE, pd.DataFrame([{}]),
                                    brand_tbl.rename(columns={"ratio": "ams_over_bls_mean"})], ignore_index=True),
        "size_ratios": ratios,
        "ratio_stability": stab,
        "ratio_weeks_used": ratio_weeks,
        "raw_ams": ams,
        "ams_smoothed": ams_s,
        "raw_bls": bls,
        "raw_pa": pa,
        "pa_smoothed": pa_s,
        "raw_weekly_ads": weekly,
        "coverage": cov_tbl,
        "check_completeness": pd.concat([comp, comp_missing]),
        "check_ams_vs_bls": vs_bls,
        "check_city_outliers": outl,
        "check_mom_jumps": jumps,
        "check_missing_months": miss if len(miss) else pd.DataFrame([{"result": "no missing AMS city-months in check window"}]),
        "check_plausibility": pd.concat([plaus_sum, pd.DataFrame([{}]), plaus]),
        "check_pa_vs_ams": pavs,
        "test_cases": tests,
    }
    write_workbook(C.OUTPUT / "milk_price_lookup.xlsx", sheets)

    # flat files for the survey platform
    keep = ["key", "area_id", "ref_month", "size", "type", "fat", "brand", "price", "source_label", "display_label"]
    prices[keep].to_csv(C.OUTPUT / "lookup_prices.csv", index=False)
    zip3[["zip3", "state", "area_conventional", "area_organic", "source_conventional", "source_organic", "flag"]].to_csv(
        C.OUTPUT / "zip3_to_area.csv", index=False)
    A.answer_map_table().to_csv(C.OUTPUT / "answer_map.csv", index=False)
    js = {
        "meta": {"built": str(dt.date.today()), "ref_months": C.REF_MONTHS, "default_area": "NAT:US",
                 "threshold_miles": C.DIST_THRESHOLD_MILES,
                 "usage": "area = zip3[z][1] if type == 'organic' else zip3[z][0]; key = area|ref_month|size|type|fat|brand; "
                          "text = answer note + prices[key].label"},
        "zip3": {r.zip3: [r.area_conventional, r.area_organic] for r in zip3.itertuples()},
        "prices": {r.key: {"price": r.price, "source": r.source_label, "label": r.display_label}
                   for r in prices.itertuples()},
        "answers": A.answer_map_table().to_dict(orient="records"),
    }
    (C.OUTPUT / "lookup.json").write_text(json.dumps(js, indent=1))

    log("\n== summary ==")
    log(comp.to_string(index=False))
    log(cov.round(3).to_string(index=False))
    log(ratios[["ref_month", "type", "ratio", "n_weeks", "first_week", "last_week"]].to_string(index=False))
    log("city outliers flagged:", (outl.flag != "").sum(), "| plausibility flags:", (plaus.flag != "").sum(),
        "| missing AMS city-months in window:", len(miss))


if __name__ == "__main__":
    main()
