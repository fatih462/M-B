"""Turn raw downloads into tidy tables."""
import datetime as dt
import io
import re

import pandas as pd
import pdfplumber

from . import config as C

MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


# ------------------------------------------------------------------ AMS 3356
def ams(sections):
    """sections: {section_name: json}. Returns long table: city, type, fat, size, month, price."""
    rows = []
    for name, js in sections.items():
        typ, fat, size = C.AMS_SECTIONS[name]
        for r in js["results"]:
            city = r["CityState"].strip().rstrip(",").strip()
            for i, m in enumerate(MONTHS):
                v = r.get(m)
                rows.append(dict(city=city, type=typ, fat=fat, size=size,
                                 month=f"{r['report_year']}-{i + 1:02d}",
                                 price=float(v) if v not in (None, "") else None,
                                 published=r.get("published_date")))
    df = pd.DataFrame(rows)
    df["city"] = df.city.replace({"Simple Average": "AMS simple average"})
    return df


# ------------------------------------------------------------------ BLS
def bls(js):
    rows = []
    for s in js["Results"]["series"]:
        area, prod = C.BLS_SERIES[s["seriesID"]]
        for x in s["data"]:
            if not x["period"].startswith("M") or x["period"] == "M13":
                continue
            v = x["value"]
            rows.append(dict(series=s["seriesID"], area=area, product=prod,
                             month=f"{x['year']}-{x['period'][1:]}",
                             price=float(v) if v not in ("-", "") else None,
                             footnote="; ".join(f.get("text", "") for f in x.get("footnotes", []) if f)))
    return pd.DataFrame(rows).sort_values(["series", "month"]).reset_index(drop=True)


# ------------------------------------------------------------------ PA Milk Board
_PA_ROW = re.compile(r"^\s*(?:\d-0\s+)?(Gallon|Half Gallon|Quart)\s+((?:\$\d+\.\d+\s+){4})((?:\$\d+\.\d+\s*){4})")


def pa(sheets):
    """sheets: {(year, month): pdf bytes}. Minimum retail (out-of-store) prices from the table
    'Wholesale / retail prices of prominent products and sizes' on page 1. In the PDF the area
    label (e.g. '1-0') sits on the middle line of each block, so rows are assigned to areas by
    order: blocks of Gallon, Half Gallon, Quart for areas 1..6. Columns: Homo, Reduced fat,
    Low-fat, Nonfat (wholesale first, then retail)."""
    rows = []
    for (y, m), b in sorted(sheets.items()):
        with pdfplumber.open(io.BytesIO(b)) as pdf:
            txt = pdf.pages[0].extract_text(layout=True)
        lines = txt.split("\n")
        start = next(i for i, l in enumerate(lines) if "RETAIL (OUT-OF-STORE)" in l)
        block = []
        for l in lines[start:]:
            mm = _PA_ROW.match(l)
            if mm:
                block.append(mm)
        if len(block) != 18:
            raise ValueError(f"PA sheet {y}-{m:02d}: expected 18 size rows (6 areas x 3 sizes), got {len(block)}")
        for i, mm in enumerate(block):
            retail = [float(v) for v in re.findall(r"\d+\.\d+", mm.group(3))]
            for fat, v in zip(["whole", "2pct", "1pct", "skim"], retail):
                rows.append(dict(month=f"{y}-{m:02d}", pa_area=1 + i // 3,
                                 size={"Gallon": "gallon", "Half Gallon": "half_gallon", "Quart": "quart"}[mm.group(1)],
                                 fat=fat, min_retail_price=v))
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ weekly retail ad report
def _lines(page):
    words = page.extract_words()
    lines = {}
    for w in words:
        key = round(w["top"])
        # merge words whose tops differ by 1-2 pt
        k = next((k for k in lines if abs(k - key) <= 2), key)
        lines.setdefault(k, []).append(w)
    return [sorted(lines[k], key=lambda w: w["x0"]) for k in sorted(lines)]


def weekly(pdf_bytes, source_url):
    """National milk rows (all fat tests, half gallon & gallon) from one weekly report."""
    rows = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        head = pdf.pages[0].extract_text() or ""
        m = re.search(r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday), (\w+ \d{1,2}, \d{4})", head)
        if not m:
            return rows
        date = dt.datetime.strptime(m.group(1), "%B %d, %Y").date()
        section, cols = None, None
        for page in pdf.pages:
            for ws in _lines(page):
                t = " ".join(w["text"] for w in ws)
                if "NATIONAL -- CONVENTIONAL" in t:
                    section, cols = "conventional", None
                elif "NATIONAL -- ORGANIC" in t:
                    section, cols = "organic", None
                elif "REGIONAL --" in t:
                    section, cols = None, None
                elif section and t.startswith("Commodity") and "Stores" in t:
                    # column centres: Stores, Wtd Avg (x3: this period, last week, last year)
                    cols = []
                    i = 0
                    while i < len(ws):
                        if ws[i]["text"] == "Stores":
                            cols.append((ws[i]["x0"] + ws[i]["x1"]) / 2); i += 1
                        elif ws[i]["text"] == "Wtd" and i + 1 < len(ws) and ws[i + 1]["text"] == "Avg":
                            cols.append((ws[i]["x0"] + ws[i + 1]["x1"]) / 2); i += 2
                        else:
                            i += 1
                elif section and cols and len(cols) == 6 and re.match(r"Milk All Fat Tests (Half Gallon|Gallon)\b", t):
                    size = "half_gallon" if " Half Gallon" in t else "gallon"
                    names = ["stores_this", "price_this", "stores_lastwk", "price_lastwk", "stores_lastyr", "price_lastyr"]
                    rec = dict(report_date=date, type=section, size=size, source=source_url)
                    for w in ws:
                        if re.fullmatch(r"[\d,]+(\.\d+)?", w["text"]):
                            x = (w["x0"] + w["x1"]) / 2
                            k = min(range(6), key=lambda j: abs(cols[j] - x))
                            rec[names[k]] = float(w["text"].replace(",", ""))
                    rows.append(rec)
    return rows


# ------------------------------------------------------------------ Census
def gazetteer(txt):
    df = pd.read_csv(io.StringIO(txt), sep="\t", dtype=str)
    df.columns = [c.strip() for c in df.columns]
    for c in ("INTPTLAT", "INTPTLONG"):
        df[c] = df[c].astype(float)
    return df
