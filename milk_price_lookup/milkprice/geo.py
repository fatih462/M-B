"""ZIP3 geography: population-weighted centroids, nearest AMS city, PA marketing areas, coverage."""
import io

import numpy as np
import pandas as pd

from . import config as C
from . import fetch, parse

R_MILES = 3958.8


def haversine(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * R_MILES * np.arcsin(np.sqrt(a))


def ams_city_coords():
    places = parse.gazetteer(fetch.zipped_text("census/places.zip", C.GAZ_PLACE_URL))
    rows = []
    for city, (st, name) in C.AMS_CITIES.items():
        m = places[(places.USPS == st) & (places.NAME == name)]
        if len(m) != 1:
            raise ValueError(f"Gazetteer place not found uniquely: {city} -> {st} {name}")
        rows.append(dict(city=city, state=st, region=C.CENSUS_REGION[st],
                         lat=m.INTPTLAT.iloc[0], lon=m.INTPTLONG.iloc[0], gazetteer_place=name))
    return pd.DataFrame(rows)


def zcta_table():
    """One row per 2024 ZCTA: internal point, 2010 population, state, county (largest population part)."""
    z = parse.gazetteer(fetch.zipped_text("census/zcta.zip", C.GAZ_ZCTA_URL))
    z = z.rename(columns={"GEOID": "zcta"})[["zcta", "INTPTLAT", "INTPTLONG"]]
    rel10 = pd.read_csv(io.StringIO(fetch.text("census/zcta_county_rel_10.txt", C.REL10_URL)),
                        dtype={"ZCTA5": str, "STATE": str, "COUNTY": str, "GEOID": str})
    top10 = rel10.sort_values("POPPT").groupby("ZCTA5").last()
    z = z.merge(top10[["ZPOP", "GEOID"]].rename(columns={"ZPOP": "pop2010", "GEOID": "county_fips"}),
                left_on="zcta", right_index=True, how="left")
    # ZCTAs created after 2010: take county with largest land area from the 2020 relationship file
    rel20 = pd.read_csv(io.StringIO(fetch.text("census/tab20_zcta520_county20.txt", C.REL20_URL)),
                        sep="|", dtype=str)
    rel20 = rel20[rel20.GEOID_ZCTA5_20.notna()]
    rel20["AREALAND_PART"] = rel20.AREALAND_PART.astype(float)
    top20 = rel20.sort_values("AREALAND_PART").groupby("GEOID_ZCTA5_20").last()["GEOID_COUNTY_20"]
    z["county_fips"] = z.county_fips.fillna(z.zcta.map(top20))
    z["pop2010"] = z.pop2010.fillna(0.0)
    z["state"] = z.county_fips.str[:2].map(C.STATE_FIPS)
    z = z[z.state.notna()].copy()          # drops Puerto Rico and other territories
    z["zip3"] = z.zcta.str[:3]
    counties = parse.gazetteer(fetch.zipped_text("census/counties.zip", C.COUNTY_GAZ_URL))
    z["county_name"] = z.county_fips.map(counties.set_index("GEOID").NAME)
    return z


def pa_area_of_county(name):
    base = name.replace(" County", "").strip()
    for area, (_, counties) in C.PA_AREAS.items():
        if base in counties.split():
            return area
    return None


def zip3_table(z, cities, threshold=C.DIST_THRESHOLD_MILES):
    """ZIP3 centroids (population-weighted), state, nearest AMS city, assignment."""
    def agg(t):
        w = t.pop2010.values
        if w.sum() == 0:
            w = np.ones(len(t))
        st = t.groupby("state").pop2010.sum()
        st = st.idxmax() if st.max() > 0 else t.state.mode().iloc[0]
        pa = t[t.state == "PA"].copy()
        pa_area = None
        if len(pa):
            pa["area"] = pa.county_name.map(pa_area_of_county)
            s = pa.groupby("area").pop2010.sum()
            pa_area = int(s.idxmax()) if len(s) else None
        return pd.Series(dict(lat=np.average(t.INTPTLAT, weights=w), lon=np.average(t.INTPTLONG, weights=w),
                              pop2010=t.pop2010.sum(), n_zcta=len(t), state=st, pa_area=pa_area,
                              states_in_zip3=",".join(sorted(t.state.unique()))))
    g = z.groupby("zip3").apply(agg, include_groups=False).reset_index()
    g["region"] = g.state.map(C.CENSUS_REGION)
    g["pa_area"] = g.pa_area.astype("Int64")
    if g.loc[g.state == "PA", "pa_area"].isna().any():
        raise ValueError("PA ZIP3 without a milk marketing area")
    d = haversine(g.lat.values[:, None], g.lon.values[:, None], cities.lat.values[None, :], cities.lon.values[None, :])
    g["nearest_ams_city"] = cities.city.values[d.argmin(1)]
    g["dist_nearest_miles"] = d.min(1)
    # nearest in-state city for PA
    pa_idx = np.where(cities.state.values == "PA")[0]
    dpa = d[:, pa_idx]
    g["nearest_pa_ams_city"] = cities.city.values[pa_idx][dpa.argmin(1)]
    g["dist_nearest_pa_miles"] = dpa.min(1)
    return assign(g, threshold)


def assign(g, threshold):
    g = g.copy()
    conv, org, src_c, src_o, city, dist, flag = [], [], [], [], [], [], []
    for r in g.itertuples():
        if r.state in C.FLAG_STATES:
            a = "NAT:US"
            conv.append(a); org.append(a); src_c.append("AMS national avg"); src_o.append("AMS national avg")
            city.append(None); dist.append(r.dist_nearest_miles)
            flag.append(f"{r.state}: no AMS city; national average shown. Recommend excluding from treatment.")
            continue
        if r.state == "PA" and C.PA_IN_STATE_ONLY:
            c, dd = r.nearest_pa_ams_city, r.dist_nearest_pa_miles
        else:
            c, dd = r.nearest_ams_city, r.dist_nearest_miles
        if dd <= threshold:
            conv.append(f"AMS:{c}"); org.append(f"AMS:{c}")
            src_c.append("AMS city"); src_o.append("AMS city"); city.append(c); dist.append(dd); flag.append("")
            continue
        reg = f"REG:{r.region}"
        if r.state == "PA":
            conv.append(f"PA:{int(r.pa_area)}"); src_c.append("PA minimum")
        else:
            conv.append(reg); src_c.append("AMS regional avg")
        org.append(reg); src_o.append("AMS regional avg")
        city.append(None); dist.append(dd); flag.append("")
    g["area_conventional"] = conv
    g["area_organic"] = org
    g["source_conventional"] = src_c
    g["source_organic"] = src_o
    g["assigned_ams_city"] = city
    g["dist_used_miles"] = np.round(dist, 1)
    g["flag"] = flag
    g["dist_nearest_miles"] = g.dist_nearest_miles.round(1)
    g["dist_nearest_pa_miles"] = g.dist_nearest_pa_miles.round(1)
    g.loc[g.state != "PA", ["nearest_pa_ams_city", "dist_nearest_pa_miles"]] = None
    return g


def coverage(z, g, cities):
    """Share of population within X miles of an AMS city, at ZCTA level and at ZIP3-centroid level."""
    zz = z.copy()
    d = haversine(zz.INTPTLAT.values[:, None], zz.INTPTLONG.values[:, None],
                  cities.lat.values[None, :], cities.lon.values[None, :]).min(1)
    zz["d"] = d
    P = zz.pop2010.sum()
    rows = []
    for T in C.COVERAGE_THRESHOLDS:
        gg = assign(g, T)
        rows.append({
            "threshold_miles": T,
            "pop_share_zcta_level": zz.loc[zz.d <= T, "pop2010"].sum() / P,
            "pop_share_zip3_centroid": g.loc[g.dist_nearest_miles <= T, "pop2010"].sum() / g.pop2010.sum(),
            "zip3_within": int((g.dist_nearest_miles <= T).sum()),
            "zip3_total": len(g),
            "pop_share_conv_on_AMS_city (rules applied)": gg.loc[gg.source_conventional == "AMS city", "pop2010"].sum() / gg.pop2010.sum(),
            "pop_share_conv_on_PA_min": gg.loc[gg.source_conventional == "PA minimum", "pop2010"].sum() / gg.pop2010.sum(),
            "pop_share_conv_on_regional": gg.loc[gg.source_conventional == "AMS regional avg", "pop2010"].sum() / gg.pop2010.sum(),
            "pop_share_AK_HI_flagged": gg.loc[gg.flag != "", "pop2010"].sum() / gg.pop2010.sum(),
            "chosen": "<== chosen" if T == C.DIST_THRESHOLD_MILES else "",
        })
    return pd.DataFrame(rows)


def largest_uncovered(g, n=20):
    u = g[g.source_conventional != "AMS city"].sort_values("pop2010", ascending=False).head(n)
    return u[["zip3", "state", "pop2010", "nearest_ams_city", "dist_nearest_miles", "area_conventional"]]
