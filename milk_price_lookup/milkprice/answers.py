"""Map survey answers to a product cell and a disclosure note; assign a respondent end to end.

Answer options for size are taken verbatim from the pilot draft (Q5b). The draft's Q5c mixes
type and fat in one single-choice question with no 'regular' option, so we assume it will be
split into a TYPE and a FAT question (see methods note, 'Missing inputs'). A mapping for the
draft's Q5c as it stands is included too (scheme 'draft_Q5c'), in case it is not changed.
"""
import re

import pandas as pd

from . import config as C
from . import prices as P

DEFAULT = ("gallon", "conventional", "whole")
DEFAULT_BRAND = "any"  # published AMS price, no brand adjustment

SIZE = {  # draft Q5b, verbatim
    "One gallon (128 fluid oz)": ("gallon", ""),
    "Half gallon (64 fluid oz)": ("half_gallon", ""),
    "Quart (32 fluid oz)": ("quart", ""),
    "A different size": ("half_gallon", "Public price data are not available for that size, so we show the price of a half gallon."),
    "Do not have a particular size in mind or do not remember": ("gallon", ""),
}
TYPE = {  # proposed split of draft Q5c (type part)
    "Regular (not organic)": ("conventional", ""),
    "Organic": ("organic", ""),
    "Lactose-free": ("lactose_free", ""),
    "Plant-based (e.g., oat, almond, soy)": (None, "Public price data are not available for plant-based milk, so we show the price of regular whole milk."),
    "Other": (None, "Public price data are not available for that type of milk, so we show the price of regular whole milk."),
    "Do not know": (None, ""),
}
FAT = {  # proposed split of draft Q5c (fat part)
    "Whole": ("whole", ""),
    "2% reduced fat": ("2pct", ""),
    "1% low fat": ("1pct", ""),
    "Fat-free (skim)": ("skim", ""),
    "Do not know": ("whole", ""),
}
DRAFT_Q5C = {  # draft Q5c as it stands (single choice)
    "organic": ("organic", "whole", ""),
    "lactose-free": ("lactose_free", "whole", ""),
    "reduced fat": ("conventional", "2pct", ""),
    "Do not have a particular size in mind or do not remember": ("conventional", "whole", ""),
}
BRAND = {  # proposed new question: store brand or name brand
    "Store brand (e.g., Great Value, Kroger, Kirkland)": "store",
    "Name brand (e.g., a dairy's own brand)": "name",
    "Do not know": "any",
}
LF_GALLON_NOTE = "Lactose-free milk is mostly sold in half gallons, so we show the price of a half gallon."
NON_BUYER_NOTE = "Here is the price of a gallon of regular whole milk."


def map_answers(size_ans, type_ans=None, fat_ans=None, draft_q5c=None, buys_milk=True, brand_ans=None):
    """Return (size, type, fat, brand, note, substituted)."""
    brand = BRAND.get(brand_ans, DEFAULT_BRAND)
    if not buys_milk:
        return (*DEFAULT, DEFAULT_BRAND, NON_BUYER_NOTE, True)
    if draft_q5c is not None:
        typ, fat, note_t = DRAFT_Q5C[draft_q5c]
    else:
        typ, note_t = TYPE[type_ans]
        fat, note_f = FAT[fat_ans]
    if typ is None:  # plant-based, other, don't know -> regular whole gallon
        return (*DEFAULT, brand, note_t, bool(note_t))
    size, note_s = SIZE[size_ans]
    if typ == "lactose_free" and size == "gallon":  # lactose-free is priced for half gallons and quarts only
        size = "half_gallon"
        if size_ans == "One gallon (128 fluid oz)":
            note_s = LF_GALLON_NOTE
    notes = [note_s] + ([] if draft_q5c is not None else [note_f])
    note = " ".join(n for n in notes if n)
    return size, typ, fat, brand, note, bool(note)


def answer_map_table():
    rows = []
    for k, (v, n) in SIZE.items():
        rows.append(dict(scheme="proposed", question="Q5b size (draft wording)", answer=k, maps_to=v, note_shown=n))
    for k, (v, n) in TYPE.items():
        rows.append(dict(scheme="proposed", question="type (proposed split of Q5c)", answer=k,
                         maps_to=v or "conventional whole gallon (overrides size & fat)", note_shown=n))
    for k, (v, n) in FAT.items():
        rows.append(dict(scheme="proposed", question="fat (proposed split of Q5c)", answer=k, maps_to=v, note_shown=n))
    for k, (t, f, n) in DRAFT_Q5C.items():
        rows.append(dict(scheme="draft_Q5c (if not changed)", question="Q5c as drafted (single choice)", answer=k,
                         maps_to=f"{t} {f}" if t else "conventional whole gallon (overrides size)", note_shown=n))
    prem = ", ".join(f"{k} +{v:.0%}" for k, v in C.BRAND_PREMIUM.items())
    for k, v in BRAND.items():
        rows.append(dict(scheme="proposed", question="brand (proposed new question)", answer=k,
                         maps_to={"store": "store (AMS / (1 + premium) in cities where AMS looks like a name-brand price; "
                                           f"premium by size: {prem})",
                                  "name": "name (AMS x (1 + premium), except where AMS already looks like a name-brand "
                                          f"price; premium by size: {prem})",
                                  "any": "any (AMS price as published, no adjustment)"}[v]
                         + "; conventional milk only, organic is never adjusted", note_shown=""))
    rows.append(dict(scheme="both", question="size, when type = lactose-free", answer="One gallon (128 fluid oz)",
                     maps_to="half_gallon (lactose-free is priced for half gallons and quarts only)",
                     note_shown=LF_GALLON_NOTE))
    rows.append(dict(scheme="both", question="size, when type = lactose-free",
                     answer="Do not have a particular size in mind or do not remember", maps_to="half_gallon",
                     note_shown=""))
    rows.append(dict(scheme="both", question="does not buy milk (no question in draft)", answer="non-buyer",
                     maps_to="conventional whole gallon", note_shown=NON_BUYER_NOTE))
    return pd.DataFrame(rows)


def respondent(zip_code, ref_month, zip3_table, price_table, **answers):
    """End-to-end assignment exactly as the survey platform should do it."""
    size, typ, fat, brand, note, subst = map_answers(**answers)
    z = re.sub(r"\D", "", str(zip_code))[:3]
    row = zip3_table[zip3_table.zip3 == z]
    if len(z) != 3 or row.empty:
        area, zip_status = "NAT:US", "ZIP3 not found -> national average"
    else:
        area = row.iloc[0]["area_organic" if typ == "organic" else "area_conventional"]
        zip_status = row.iloc[0]["flag"] or "ok"
    key = f"{area}|{ref_month}|{size}|{typ}|{fat}|{brand}"
    pr = price_table.set_index("key").loc[key]
    text = (note + " " if note else "") + pr.display_label
    return dict(zip3=z, zip_status=zip_status, size=size, type=typ, fat=fat, brand=brand, product_substituted=subst,
                area_id=area, source_label=pr.source_label, ref_month=ref_month, price_shown=pr.price,
                display_text=text, lookup_key=key)
