"""All tunable choices in one place. Every value here is discussed in docs/methods_note.md."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "cache"
MANUAL = ROOT / "data" / "manual"
OUTPUT = ROOT / "output"

# ---------------------------------------------------------------- reference months
# Reference month = fielding month - 12. Only months on the post-January-2026 AMS
# method are built (decision agreed with the PI, see methods note section 2).
REF_MONTHS = ["2026-01", "2026-02", "2026-03", "2026-04"]
# AMS 3356 dropped convenience stores from the three-outlet sample in Jan 2026.
# Smoothing windows for AMS series never cross this month.
AMS_BREAK_MONTH = "2026-01"

# ---------------------------------------------------------------- geography
DIST_THRESHOLD_MILES = 75
COVERAGE_THRESHOLDS = [25, 50, 75, 100, 125, 150]
# Pennsylvania regulates minimum retail milk prices by marketing area. A PA ZIP3 is
# matched only to an AMS city inside PA (Philadelphia, Pittsburgh); otherwise it
# gets the PA Milk Board minimum for its area (conventional milk only).
PA_IN_STATE_ONLY = True
# States with no usable public area price (no AMS city, far from the contiguous US).
FLAG_STATES = {"AK", "HI"}

# AMS city name (as in report 3356) -> (USPS state, Census 2024 Gazetteer place name)
AMS_CITIES = {
    "Atlanta, GA": ("GA", "Atlanta city"),
    "Baltimore, MD": ("MD", "Baltimore city"),
    "Boston, MA": ("MA", "Boston city"),
    "Chicago, IL": ("IL", "Chicago city"),
    "Cincinnati, OH": ("OH", "Cincinnati city"),
    "Cleveland, OH": ("OH", "Cleveland city"),
    "Dallas, TX": ("TX", "Dallas city"),
    "Denver, CO": ("CO", "Denver city"),
    "Detroit, MI": ("MI", "Detroit city"),
    "Hartford, CT": ("CT", "Hartford city"),
    "Houston, TX": ("TX", "Houston city"),
    "Indianapolis, IN": ("IN", "Indianapolis city (balance)"),
    "Kansas City, MO": ("MO", "Kansas City city"),
    "Louisville, KY": ("KY", "Louisville/Jefferson County metro government (balance)"),
    "Miami, FL": ("FL", "Miami city"),
    "Milwaukee, WI": ("WI", "Milwaukee city"),
    "Minneapolis, MN": ("MN", "Minneapolis city"),
    "New Orleans, LA": ("LA", "New Orleans city"),
    "New York, NY": ("NY", "New York city"),
    "Oklahoma City, OK": ("OK", "Oklahoma City city"),
    "Philadelphia, PA": ("PA", "Philadelphia city"),
    "Phoenix, AZ": ("AZ", "Phoenix city"),
    "Pittsburgh, PA": ("PA", "Pittsburgh city"),
    "Portland, OR": ("OR", "Portland city"),
    "Sacramento, CA": ("CA", "Sacramento city"),
    "Seattle, WA": ("WA", "Seattle city"),
    "St. Louis, MO": ("MO", "St. Louis city"),
    "Syracuse, NY": ("NY", "Syracuse city"),
    "Washington, DC": ("DC", "Washington city"),
    "Wichita, KS": ("KS", "Wichita city"),
}

# Census regions (USPS codes)
CENSUS_REGION = {}
for _r, _states in {
    "Northeast": "CT ME MA NH RI VT NJ NY PA",
    "Midwest": "IL IN MI OH WI IA KS MN MO NE ND SD",
    "South": "DE DC FL GA MD NC SC VA WV AL KY MS TN AR LA OK TX",
    "West": "AZ CO ID MT NV NM UT WY AK CA HI OR WA",
}.items():
    for _s in _states.split():
        CENSUS_REGION[_s] = _r
REGION_PHRASE = {"Northeast": "the Northeast", "Midwest": "the Midwest",
                 "South": "the South", "West": "the West"}

STATE_FIPS = {
    "01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO", "09": "CT", "10": "DE",
    "11": "DC", "12": "FL", "13": "GA", "15": "HI", "16": "ID", "17": "IL", "18": "IN", "19": "IA",
    "20": "KS", "21": "KY", "22": "LA", "23": "ME", "24": "MD", "25": "MA", "26": "MI", "27": "MN",
    "28": "MS", "29": "MO", "30": "MT", "31": "NE", "32": "NV", "33": "NH", "34": "NJ", "35": "NM",
    "36": "NY", "37": "NC", "38": "ND", "39": "OH", "40": "OK", "41": "OR", "42": "PA", "44": "RI",
    "45": "SC", "46": "SD", "47": "TN", "48": "TX", "49": "UT", "50": "VT", "51": "VA", "53": "WA",
    "54": "WV", "55": "WI", "56": "WY",
}

# Pennsylvania milk marketing areas (https://www.pa.gov/agencies/pmb/minimum-prices/pa-milk-marketing-areas).
# Clarion and Westmoreland are split between areas 5 and 6 at township level; we assign each
# county to the area holding most of its population (Clarion -> 6, Westmoreland -> 5).
PA_AREAS = {
    1: ("Southeastern", "Bucks Chester Delaware Montgomery Philadelphia"),
    2: ("Lehigh Valley", "Berks Lehigh Northampton"),
    3: ("Northeastern", "Bradford Carbon Clinton Columbia Lackawanna Luzerne Lycoming Monroe Montour "
                        "Northumberland Pike Potter Schuylkill Snyder Sullivan Susquehanna Tioga Union Wayne Wyoming"),
    4: ("South Central", "Adams Cumberland Dauphin Franklin Fulton Juniata Lebanon Lancaster Perry York"),
    5: ("Western", "Allegheny Armstrong Beaver Butler Crawford Erie Fayette Greene Lawrence Mercer Venango "
                   "Washington Westmoreland"),
    6: ("Central", "Bedford Blair Cambria Cameron Centre Clarion Clearfield Elk Forest Huntingdon Indiana "
                   "Jefferson McKean Mifflin Somerset Warren"),
}
PA_AREA_PHRASE = {
    1: "southeastern Pennsylvania (Philadelphia region)",
    2: "the Lehigh Valley (Allentown, Bethlehem, Reading)",
    3: "northeastern Pennsylvania (Scranton, Wilkes-Barre, Williamsport)",
    4: "south-central Pennsylvania (Harrisburg, Lancaster, York)",
    5: "western Pennsylvania (Pittsburgh, Erie)",
    6: "central Pennsylvania (State College, Altoona, Johnstown)",
}

# ---------------------------------------------------------------- size ratios
# Weekly ad report: use the N weeks closest in time to the reference month (store-weighted).
RATIO_WEEKS = 26
# Archive pages are read back to this date (enough for the stability check).
WEEKLY_START = "2023-07-01"

# ---------------------------------------------------------------- name-brand premium
# Name-brand conventional milk = store-brand price x (1 + BRAND_PREMIUM[size]). Evidence: the
# research team's 2021 purchase data (about 17,500 survey households, price per package before
# coupons, plain milk only: organic, lactose-free and similar removed), name brand / store brand at
# the same store, same month, median: gallon 1.33, half gallon 1.40, quart 1.22. Older public
# figures: +23% to +41% (methods note, section 6a). Not applied to organic milk.
BRAND_PREMIUM = {"gallon": 0.33, "half_gallon": 0.40, "quart": 0.22}
# AMS prices the 'most common brand (by shelf space)'. Where the AMS city price is already this
# far above the BLS all-brand average, it is probably a name-brand price and no premium is added.
# 1.05 = midpoint between the ratio expected for a store-brand price (~0.92) and a name-brand price (~1.19).
BRAND_SKIP_RATIO = 1.05

# Quart = half gallon x QUART_PER_HALF (research team's rule: a quart costs about two thirds of a
# half gallon, not half). No public quart series exists for AMS cities (AMS 3356 has gallons and
# half gallons only; the weekly ad report has no quart milk rows). Support: the research team's 2021
# purchase data (plain milk), quart / half gallon at the same store, month and brand type, median
# 0.67 for store and name brand; PA Milk Board regulated minimums 0.62 on average (0.58-0.67).
# PA areas use the PA quart minimum directly.
QUART_PER_HALF = 2 / 3

# ---------------------------------------------------------------- checks
FLAG_AMS_VS_BLS = 0.25      # |city / BLS benchmark - 1| above this is flagged
FLAG_MOM_JUMP = 0.15        # raw month-to-month city change above this is flagged

# ---------------------------------------------------------------- sources
AMS_SECTIONS = {
    "Conventional Whole Milk": ("conventional", "whole", "gallon"),
    "Conventional Reduced Fat": ("conventional", "2pct", "gallon"),
    "Organic Whole Milk": ("organic", "whole", "half_gallon"),
    "Organic Reduced Fat": ("organic", "2pct", "half_gallon"),
}
AMS_URL = "https://mpr.datamart.ams.usda.gov/services/v1.1/reports/3356/{section}"
BLS_URL = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
BLS_SERIES = {
    "APU0000709112": ("US city average", "whole"), "APU0000FJ1101": ("US city average", "lowfat"),
    "APU0100709112": ("Northeast", "whole"), "APU0200709112": ("Midwest", "whole"),
    "APU0300709112": ("South", "whole"), "APU0400709112": ("West", "whole"),
    "APU0100FJ1101": ("Northeast", "lowfat"), "APU0200FJ1101": ("Midwest", "lowfat"),
    "APU0300FJ1101": ("South", "lowfat"), "APU0400FJ1101": ("West", "lowfat"),
}
BLS_YEARS = (2024, 2026)
GAZ_ZCTA_URL = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_zcta_national.zip"
GAZ_PLACE_URL = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_place_national.zip"
REL10_URL = "https://www2.census.gov/geo/docs/maps-data/data/rel/zcta_county_rel_10.txt"
REL20_URL = "https://www2.census.gov/geo/docs/maps-data/data/rel2020/zcta520/tab20_zcta520_county20_natl.txt"
COUNTY_GAZ_URL = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_counties_national.zip"
PA_URL = ("https://www.pa.gov/content/dam/copapwp-pagov/en/pmb/documents/price-sheets/resale-price-sheets/"
          "{y}-resale-prices/{y}-{m:02d}-wholesale_retail_pricing.pdf")
WEEKLY_INDEX_URL = "https://esmis.nal.usda.gov/node/1908?page={page}"
WEEKLY_BASE = "https://esmis.nal.usda.gov"
WEEKLY_CURRENT_URL = "https://www.ams.usda.gov/mnreports/dybretail.pdf"
USER_AGENT = "Mozilla/5.0 (research data download)"

# 1% and skim milk = AMS 2% price x FAT_RATIO (AMS publishes whole and 2% only). Evidence: research
# team's 2021 purchase data, plain milk, same store, month, size and brand type, medians relative to
# 2%: 1% 0.98-1.00, skim 0.99 (store brand), skim 0.93 (name-brand gallon) and 0.96 (name-brand half
# gallon). Ratios within 2% of 1 are set to 1. Quart uses the half-gallon value (no quart estimate).
# Conventional milk only (the evidence excludes organic); 'any' brand uses 1.
# PA areas use the PA 1% and skim minimums directly.
FAT_RATIO = {("skim", "name", "gallon"): 0.93, ("skim", "name", "half_gallon"): 0.96,
             ("skim", "name", "quart"): 0.96}

# Lactose-free milk = regular (conventional) milk of the same size, fat and brand type x LF_PREMIUM.
# Evidence: research team's 2021 purchase data, same store and month: Lactaid half gallon / regular
# name-brand half gallon, median 1.33 (158 store-months; 1.32 at the same fat level; Lactaid 96 oz
# per ounce 1.31). Cross-check: Lactaid / regular store-brand half gallon, median 1.88, against
# 1.40 x 1.33 = 1.86 implied. Store-brand lactose-free milk is not visible in those data; it is
# assumed to carry the same premium over regular store-brand milk (untested). Unknown brand gets
# the name-brand (Lactaid) price. Lactose-free gallons are rare (and get almost no bulk discount),
# so lactose-free is priced for half gallons and quarts only; gallon answers are shown a half gallon.
LF_PREMIUM = 1.33
LF_BRAND_FOR_ANY = "name"
LF_SIZES = ["half_gallon", "quart"]

# Small sizes in low-outlier cities. Where a city's AMS conventional gallon is far below the BLS
# all-brand average (AMS / BLS < SMALL_SIZE_OUTLIER_RATIO, averaged over the reference months), the
# low gallon price looks like gallon-specific (loss-leader) pricing, and scaling it down by the size
# ratios gives implausibly cheap small sizes (e.g. quarts under $1). In those cities, conventional
# half gallons and quarts (and lactose-free, which is built on them) use the average of the same
# cell in the other, non-outlier AMS cities of the same Census region. Gallons keep the city price.
SMALL_SIZE_OUTLIER_RATIO = 0.70
