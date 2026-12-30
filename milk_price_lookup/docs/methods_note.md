# Milk-price lookup for the pilot information treatment: methods note

*Built December 2026 with `build.py`. All numbers below refer to that build.*

This note records every decision behind `output/milk_price_lookup.xlsx`. For each one it gives what was done, the alternatives considered and the reason for the choice. Sections 11 and 12 contain the proposal for presenting the treatment and the short list of inputs missing from the survey draft. Section 13 lists the known weaknesses.

---

## 1. What the lookup does

For a treated respondent, the platform takes:

- the respondent's **3-digit ZIP** (ZIP3),
- the **reference month** (fielding month − 12),
- their answers on the **size**, **type**, **fat content** and **brand** (store brand or name brand) of the milk they usually buy.

From these it returns:

- a **price**, rounded to cents,
- a **display sentence** that says exactly what the number is: product, place, month and source,
- a **source label** and **area id**, to be stored with the response.

The lookup chain is ZIP3 → area → product cell (size × type × fat × brand) → price + label.

| | |
|---|---|
| Reference months built | Jan, Feb, Mar, Apr 2026 (pilot fielded Jan–Apr 2027) |
| Product cells | gallon, half gallon, quart × regular, organic × whole, 2%, 1%, skim × store brand, name brand, unknown brand (72 cells), plus lactose-free half gallon and quart × 4 fat levels × 3 brand answers (24 cells) |
| Areas | 30 AMS cities, 4 Census-region averages, 1 national average, 6 PA milk marketing areas |
| ZIP3s | 891, covering the 50 states and DC |
| Completeness | 342,528 required keys, 0 missing |
| Population on an AMS city price | 49.5% |
| Population on a Census-region average | 48.6% (conventional), 49.8% (organic) |
| Population on the PA minimum | 1.2% (conventional) |
| Alaska and Hawaii, flagged | 0.7% |

---

## 2. Reference months and the January 2026 AMS method break

**What we found.** AMS report 3356 changed its outlet sample in January 2026. The 2026 report footnote reads: *"Beginning in January 2026, convenience stores are no longer included in the survey. The three largest foodstore chains are surveyed."* Before 2026 the three outlets were the largest chain, the second-largest chain and the largest dairy/convenience store.

The effect is large and lands in one month:

- The US simple average for conventional whole milk fell from $4.37 (Dec 2025) to $3.71 (Jan 2026), a drop of 15%.
- 25 of 30 cities fell, by 8% to 37%.
- Over the same month, BLS whole milk rose from $4.05 to $4.10.
- Backing out the outlet change implies the convenience store charged about $2.20 a gallon more than the chains (median across cities). Removing one of three outlets therefore moves the average by roughly −$0.73, which matches the observed drop.
- AMS ran about 8% above BLS in 2025 and about 9% below in 2026 (`check_ams_vs_bls`).

The organic tables now also say "average of three outlets", not two.

**Decision (agreed with the PI).** Build only reference months on the new method: **January–April 2026**, so the pilot fields in January–April 2027. Smoothing windows never cross December 2025 → January 2026.

**Alternatives.**

- **Build October 2025–April 2026 as originally briefed.** The 2025 months include a convenience store and overstate what supermarket shoppers paid by roughly 15–20%. That pushes the treatment in the direction of the recall-bias hypothesis.
- **Splice 2025 onto the new basis with a per-city factor.** This would make the shown number a constructed estimate rather than a published one, and the per-city factor cannot be separated from real price changes, because only one overlap month exists.

The code supports other months: set `REF_MONTHS` in `config.py`. A 2025 month would automatically get a window that stays in 2025.

---

## 3. Sources and data cleaning

| Source | Use | Access | Cleaning / issues |
|---|---|---|---|
| **AMS 3356** Retail Milk Prices (monthly, 30 cities) | Price levels (backbone) | `mpr.datamart.ams.usda.gov/services/v1.1/reports/3356/<section>`, four sections, JSON | No missing city-months in Jan–May 2026 (the only missing value in 2025 is Oklahoma City, Jan 2025, not used). City names unchanged. `Simple Average` row reproduced to within 1 cent by our own average across cities. The current year is republished monthly (all 2026 values carry the 19 Nov 2026 publication date), so **values can be revised**: re-run `build.py --refresh` shortly before fielding and compare. |
| **Weekly retail dairy report** (dybretail, "Weekly Grocery Store Dairy Feature Activity", MyMarketNews slug 2995) | Size ratios only | ESMIS archive (`esmis.nal.usda.gov/node/1908`), 107 weekly PDFs, Sep 2023–Sep 2025, plus the current issue from ams.usda.gov | **The public archive stops on 26 Sep 2025.** Later weeks exist only on MyMarketNews / MARS, which needs a free API key; the MyMarketNews website also did not respond to automated requests from our build machine. Three archive links were dead (HTML instead of PDF) and are skipped. We parse the national "Milk, All Fat Tests" rows (this-period price and store count) for half gallon and gallon, conventional and organic. |
| **BLS average prices** | Cross-checks only | api.bls.gov v2 (no key) | **October 2025 was never published** (federal shutdown). **Northeast and Midwest regional milk series have no data in 2024–26**; only South and West exist. FJ1101 ("low-fat") mixes 2%, 1% and skim, so it is not comparable with AMS 2%. |
| **PA Milk Board** minimum resale prices | PA fallback | Monthly PDF price sheets on pa.gov | Page 1 table "Wholesale/retail prices of prominent products and sizes": retail (out-of-store) minimums by area × gallon, half gallon, quart × homo, reduced fat, low-fat, nonfat. The area label sits on the middle line of each block, so rows are assigned by order and the parser checks there are exactly 6 × 3 rows. The `area N 2026.xls` spreadsheets on the same page are blank calculation templates, not price histories, so they are not used. |
| **Research team's 2021 household purchase data** (about 17,500 survey households) | Calibration constants only: name-brand premium (section 6a), quart / half-gallon ratio (section 5), 1% and skim relative to 2% (section 6b), lactose-free premium (section 6c). No price shown to respondents comes from it. | Summary tables supplied by the team | The brief excluded household-panel purchase data; the PI decided to use these summary figures for the constants. Plain milk only (organic, lactose-free and similar removed). 2021 data, so only relative gaps (percentages, ratios) are used, not dollar levels. |
| **Census 2024 Gazetteer** (ZCTA, places, counties); ZCTA–county relationship files 2010 and 2020 | Geography | www2.census.gov | The Census API now requires a key, so ZCTA population comes from the **2010** relationship file (`ZPOP`). ZCTAs created after 2010 get population 0, which only affects centroid weights. State and county come from the largest-population county part (2010), or the largest land-area part (2020) for new ZCTAs. Puerto Rico and other territories are dropped. |

---

## 4. Smoothing

- **AMS:** the price for reference month *m* is the mean of the monthly prices in the window *m*−1, *m*, *m*+1, after removing months on the other side of the January 2026 break.
  - January 2026 = mean of Jan and Feb 2026 (2 months).
  - February–April 2026 use full 3-month windows.
  - A missing month would simply drop out of the window, and `months_used` records what was used. No month is missing in the current build.
- **PA:** full centred 3-month window (no break). January 2026 uses Dec 2025–Feb 2026.
- **Display:** because of the averaging, the text says "around January 2026", not "in January 2026".

*Alternatives:* no smoothing (noisier, given 3 outlets surveyed on one day), or a trailing window (shifts the effective month back by one).

---

## 5. Product cells: filling missing sizes

AMS publishes conventional milk in **gallons** and organic milk in **half gallons**. The missing gallon / half-gallon cells are filled with national size ratios from the weekly ad report (quarts: see the end of this section):

- conventional half gallon = AMS conventional gallon × R_conv, where R_conv = (half-gallon ad price) / (gallon ad price)
- organic gallon = AMS organic half gallon × R_org, where R_org = (gallon ad price) / (half-gallon ad price)

The same ratio is applied to whole and 2% milk. The weekly report does not split milk ads by fat content.

**Computation.** Each ratio is a ratio of store-count-weighted average ad prices, computed over weeks in which both sizes of that type were advertised (paired weeks).

- **Intended window:** reports within ±3 months of the reference month (about 6 months, as in the brief).
- **Fallback:** if fewer than 13 paired weeks fall in that window, use the 26 most recent paired weeks before the window ends. The rule never reaches forward past the window.
- **Current build:** the window holds no archived reports for any 2026 reference month, so all four months use the same weeks: conventional 14 Mar–26 Sep 2025, organic 21 Feb–26 Sep 2025.
- **Updating:** once MARS data for October 2025–July 2026 are added to `data/manual/weekly_ads_extra.csv`, the intended window applies automatically.

**Result:**

| | Ratio used | Same ratio by half-year, 2023H2–2025H2 | Weekly SD |
|---|---|---|---|
| Conventional half gallon / gallon | **0.607** | 0.587–0.608 | 0.11 |
| Organic gallon / half gallon | **1.673** | 1.543–1.686 (2025H2 = 1.686) | 0.24 |

**Stability.** The conventional ratio is very stable across half-years. The organic ratio drifted up in the second half of 2025, from about 1.57 to 1.69. Using 1.57 instead of 1.67 would lower every organic-gallon price by about 6%. Single weeks are noisy, so the long window matters more than its exact placement.

**Plausibility.**

- **Conventional (0.607):** a half gallon costs about 61% of a gallon, i.e. 21% more per ounce. This is in line with typical shelf pricing. The PA regulated minimum ratio is lower (0.53), as expected for a cost-based floor.
- **Organic gallon:** about $8.94 across AMS cities, which is plausible for name-brand organic gallons.
- **Organic premium:** 2 × organic half gallon / conventional gallon has a median of 2.86 across cities (range 2.19–3.96). It exceeds 3.5 in the cheapest conventional cities (`check_plausibility`): organic prices are similar everywhere, while conventional prices are very low there.

**Weakness: ad prices are sale prices.** We use them only for ratios, as instructed, but the size mix of promotions may differ from shelf prices.

**Small sizes in low-outlier cities.** The ratio is multiplicative, so a very cheap city gallon becomes a very cheap half gallon and quart. In the first builds Louisville and Indianapolis showed a store-brand quart at $0.93 and a half gallon at $1.40, well below the $1.59 median store-brand quart in the team's 2021 data and the PA legal minimum for a quart (about $1.50). The likely reason is that chains price gallons as a loss leader but not the small sizes.

- **Rule:** a city is a low outlier if its AMS regular gallon is below 0.70 × the BLS all-brand average (BLS region where published, else US; averaged over the reference months). That gives 7 cities: Louisville (0.58), Phoenix (0.59), Indianapolis (0.61), Detroit (0.61), Cincinnati (0.63), Wichita (0.65) and Dallas (0.66). The next cities, Cleveland (0.74) and Atlanta (0.75), are not.
- **In those 7 cities**, regular half gallons and quarts (and lactose-free, which is built on them) are the average of the same cell (size, fat, brand) in the other, non-outlier AMS cities of the same Census region. Gallons keep the city's own USDA price; organic is unchanged.
- **Wording:** "Based on U.S. Department of Agriculture (USDA) data for the 7 other cities USDA surveys in the South, we estimate that the average price of a quart of regular (non-organic) whole milk at large supermarket chains in the Louisville area around January 2026 was about $1.45."
- **Result (store brand, whole, January 2026):** Louisville gallon $2.30 / half gallon $2.14 / quart $1.45 (was $1.40 / $0.93); Detroit $2.42 / $2.10 / $1.54 (was $1.47 / $0.98). No regular store-brand quart is now below $1.20 (28 before).
- **Knock-on effect:** regional and national averages are averages of the city cells, so their half gallons and quarts now use the corrected values too (store brand, whole, January 2026): Midwest half gallon $1.86 → $2.10 and quart $1.32 → $1.54; South $1.99 → $2.14 and $1.35 → $1.45; West $2.18 → $2.34 and $1.46 → $1.56; national $2.02 → $2.17 and $1.40 → $1.52. The Northeast has no outlier city and is unchanged.
- **Side effects:** in those cities a half gallon now costs nearly as much as a gallon (Louisville $2.14 vs $2.30), which matches loss-leader gallon pricing but is a judgment. There is a jump at the cut-off: Cleveland and Atlanta, just above it, keep the ratio-based half gallon ($1.83, $1.88), below the corrected outlier cities. The cut-off is `SMALL_SIZE_OUTLIER_RATIO` in `config.py`.

**Quarts.** Quart buyers see a quart price (no substitution note).

- **Rule:** quart = half gallon × **2/3**, for conventional and organic milk. So conventional quart = AMS gallon × 0.607 × 2/3; organic quart = AMS organic half gallon × 2/3.
- **Why not half a half gallon:** smaller packages cost more per ounce. In the research team's 2021 purchase data (plain milk), a quart costs a median 0.67 of a half gallon at the same store, in the same month, for the same brand type, for store and name brands alike. Few cases are at or below 0.5.
- **Why not a public ratio:** neither AMS 3356 (gallons and half gallons only) nor the weekly ad report (no quart milk rows; only 8 oz) has quart prices.
- **Cross-checks:** PA regulated minimums give quart / half gallon = 0.62 on average (0.58–0.67, all areas and months), slightly below, as for half gallon / gallon. The same data give half gallon / gallon = 0.62 (store brand) and 0.63 (name brand), close to the ad-based 0.607 used here; chained, quart / gallon ≈ 0.62 × 0.67 = 0.42, against 0.607 × 2/3 = 0.40 here.
- **PA areas** use the PA quart minimum directly (no ratio).
- **Example, Atlanta, January 2026:** regular whole, store brand: gallon $3.09, half gallon $1.88, quart $1.25. Organic whole: half gallon $4.67, quart $3.11.

---

## 6a. Name-brand premium

**Why.** AMS prices "the most common brand, based on shelf space" at the three largest chains. At large chains that is usually the store brand: store brands hold 73% of milk sales in NielsenIQ data for California (2006–23) and a 62% unit share in a 2025/26 point-of-sale sample. Name-brand buyers therefore pay noticeably more than the AMS number. We ask for brand (store brand / name brand / don't know) and add a premium for name-brand buyers of conventional milk.

**Evidence** (also in the `brand_premium` sheet):

| Source | Store brand | Name brand | Premium |
|---|---|---|---|
| Racket, Minneapolis shelf check, 25 Oct 2025, same store, whole gallon, same bottling plant | Cub Foods $3.39 | Kemps Select $4.79 | +41% |
| same check | Hy-Vee $3.99 | Kemps Select $4.95 | +24% |
| CPG Scout, point-of-sale data, 46 supermarkets, 52 weeks (2025/26) | $2.49 / half gallon | $3.29 | +32% |
| UConn, Connecticut, Stop & Shop (2003) | $2.99 / gallon | Hood $3.69 | +23% |
| **Research team's 2021 household purchase data**, plain milk, **same store and month**, name ÷ store brand: gallon | | | **median 1.33** (mean 1.41), +$1.04 |
| same, half gallon | | | **median 1.40** (mean 1.52), +$0.80 |
| same, quart | | | **median 1.22** (mean 1.27), +$0.32 |
| same data, all purchases (not same store): gallon / half gallon / quart | mean $2.91 / $2.00 / $1.60 | mean $3.91 / $2.97 / $1.89 | +34% / +49% / +19% (medians +41% / +48% / +18%) |

Removing premium milk (Lactaid, Horizon and similar; 27% of name-brand half gallons) cut the half-gallon gap from +60% to +48% at the median. The older literature points the same way (Bonanno & Lopez 2004, scanner data from four Northeastern/Midwestern cities: name brand +$0.38 a gallon for whole and +$0.76 for reduced-fat milk, 1996–2000; Zare & Saghaian 2018 report a larger gap for half gallons than for gallons and quarts, as here).

**Chosen premium, by size: gallon +33%, half gallon +40%, quart +22%** (same-store medians, plain milk). Same-store is what the adjustment does: it turns a chain's store-brand price into its name-brand price, so the comparison should hold store and month fixed. The median is used because a few extreme store-months pull the means up. The gallon figure is inside the +23% to +41% public range. At the median AMS price ($3.60) the gallon premium is about +$1.19. *(Earlier builds: +30% from public sources alone, then +35% from the first, unfiltered purchase-data table.)*

*Why not the "+$2" first suggested:* no source supports a gap that large, except comparisons against deep-discount labels (ALDI's $2.16 vs Kemps' $4.95).

*Why a percentage rather than dollars:* the evidence covers several sizes and a range of price levels, and a percentage fits all of them better.

**Indirect check.** The BLS average price covers all brands. If AMS prices the store brand, store brands hold about 70% of sales and name brands cost 30% more, then AMS / BLS should be about 1 / (0.7 + 0.3 × 1.3) ≈ 0.92. The observed national ratio in Jan–Apr 2026 is 0.90–0.91. With the purchase-data figures (90% store-brand share for gallons, +33%) the prediction is 0.97, a little further from the observed ratio; BLS also covers more outlet types than the three largest chains, which pushes the ratio down.

**Guard against double counting.** In some cities the most common brand by shelf space is probably a name brand. We treat a city's AMS price as already a name-brand price if its ratio to the BLS all-brand average (BLS region where published, else US; averaged over the reference months) exceeds **1.05**. That is the midpoint between the ratio expected for a store-brand price (about 0.92) and for a name-brand price (about 1.19). The cut-off was set with the public figures (70% share, +30%) and is unchanged. Recomputed with the purchase-data figures (90% share, +33%) the midpoint would be about 1.13, which would move New Orleans (1.10) and Minneapolis (1.09) into the premium group; the Minneapolis shelf check below argues against that, so we kept 1.05.

- **No premium is added in 8 cities:** Chicago, Philadelphia, Kansas City, Pittsburgh, Hartford, Milwaukee, New Orleans and Minneapolis.
- **Minneapolis confirms the rule:** AMS shows $4.45–4.92, which matches Kemps (name brand) shelf prices in the Racket check ($4.79–4.95), while Twin Cities store brands cost $2.16–3.99.
- **The adjustment works in both directions (decision agreed with the PI).**
  - In these 8 cities, name-brand buyers see the AMS price as published, and store-brand buyers see AMS ÷ (1 + premium), worded as an estimate. Chicago in January 2026, whole gallon: store brand about $3.85, name brand $5.12.
  - In the other 22 cities, store-brand buyers see the AMS price as published, and name-brand buyers see AMS × (1 + premium). Atlanta in January 2026, whole gallon: store brand $3.09, name brand about $4.11.
- **"Don't know" always gets the AMS price as published** (brand key `any`), i.e. the price of the most common brand, with no adjustment.

**Regional and national averages** for store or name brand are averages of the adjusted city prices. For `any` they are averages of the published prices.

**PA:** the minimum is treated as the store-brand price, since Pittsburgh's AMS price is within 1–4% of it. Store-brand and "don't know" buyers see the minimum; name-brand buyers see minimum × (1 + premium), worded as an estimate.

**Organic: no adjustment in either direction.** None of the evidence covers organic milk, and the most common organic brand by shelf space is often a national brand.

**Wording.** "Based on U.S. Department of Agriculture (USDA) data and typical price differences between store brands and name brands, we estimate that the average price of a gallon of name-brand regular (non-organic) whole milk at large supermarket chains in the Atlanta area around January 2026 was about $4.11." The word "estimate" and the stated basis keep it truthful.

**Brand answers:**

| Answer | Mapped to |
|---|---|
| Store brand | store (AMS; AMS ÷ (1 + premium) in the 8 cities) |
| Name brand | name (AMS × (1 + premium); AMS as published in the 8 cities) |
| Don't know, or brand not asked | any (AMS as published, never adjusted) |

**Weaknesses.**

- The main evidence is from 2021 household purchases; the public figures are a handful of comparisons. Name-brand same-store comparisons rest on fewer observations than store-brand ones.
- The true gap varies by city, chain and brand (regional dairy vs premium brands).
- The 1.05 cut-off is a judgment call: a high-cost city with a genuinely expensive store brand (e.g. New York, ratio 1.045) sits right at the line.

---

## 6b. Fat content

AMS publishes whole and 2% milk. 1% and skim buyers now see a price for their own fat level (no substitution note), derived from the 2% price. *(Earlier builds followed the brief: 1% and skim → 2%, with a disclosure note.)*

**Evidence: within a store, price barely depends on fat content.** Research team's 2021 purchase data, plain milk, other fat level ÷ 2% at the same store, month, size and brand type (medians; means in brackets):

| | Whole ÷ 2% | 1% ÷ 2% | Skim ÷ 2% |
|---|---|---|---|
| Gallon, store brand | 1.005 (1.02) | 0.996 (0.98) | 0.987 (1.01) |
| Gallon, name brand | 1.03 (1.08) | 1.00 (1.01) | **0.93** (0.93) |
| Half gallon, store brand | 1.00 (1.15) | 0.995 (1.00) | 0.99 (1.38) |
| Half gallon, name brand | 1.006 (1.06) | 0.98 (0.98) | **0.96** (0.98) |

Store-brand ratios rest on 1,300–3,800 store-months each, name-brand ratios on 92–150. The fat gradient seen across all purchases (store-brand gallons: whole $3.08, 2% $2.93, 1% $2.82, skim $2.72) mostly disappears within a store, so it reflects where people buy each kind, not how stores price fat levels.

**Rule.** 1% or skim price = AMS 2% price × ratio, where the ratio is the median above, set to 1 when it is within 2% of 1:

- 1%: × 1 for all brands and sizes.
- Skim: × 1 for store brand and unknown brand; name brand × 0.93 (gallon) and × 0.96 (half gallon; quarts use the half-gallon value, as there is no quart estimate).
- Organic 1% and skim: × 1 (the evidence covers plain milk only).
- Whole and 2%: AMS publishes both, so nothing is derived. AMS agrees with the purchase data: whole ÷ 2% across AMS cities has a median of 1.00 (mean 1.01).
- PA areas use the PA 1% and skim minimums directly. The regulated minimums do have a small gradient (relative to 2%: 1% 0.97, skim 0.95, whole 1.04), as expected for a cost-based floor.

The sentence says "we estimate" (e.g. "we estimate that the average price of a gallon of regular (non-organic) fat-free (skim) milk at large supermarket chains in the Chicago area around January 2026 was about $5.19").

"Don't know" → whole, with no note (the sentence says "whole milk").

*Small inconsistency:* in the 8 cities where the AMS price looks like a name-brand price (section 6a), unknown-brand skim buyers get × 1, whereas name-brand skim buyers get × 0.93. The two prices can therefore differ by up to 7% there (Chicago skim gallon: $5.19 vs $4.83).

---

## 6c. Lactose-free milk

Lactose-free buyers now see a lactose-free price for their own size and fat level. *(Earlier builds followed the brief: lactose-free → regular whole gallon, with a disclosure note.)*

**Rule.** Lactose-free price = regular (conventional) price of the same area, size, fat and brand type × **1.33**.

| Brand answer | Base price | Atlanta, half gallon 2%, Jan 2026 |
|---|---|---|
| Name brand | name-brand regular × 1.33 | $2.63 × 1.33 ≈ $3.49 |
| Store brand | store-brand regular × 1.33 (assumption, see below) | $1.88 × 1.33 ≈ $2.50 |
| Don't know | name-brand regular × 1.33, i.e. the Lactaid price | $3.49 |

**Evidence** (research team's 2021 purchase data, same store and month, medians):

| Ratio | Store-months | Median |
|---|---|---|
| Lactaid half gallon ÷ regular name-brand half gallon | 158 | **1.33** (1.32 at the same fat level) |
| Lactaid 96 oz ÷ regular name-brand half gallon, per ounce | 128 | 1.31 |
| Lactaid half gallon ÷ regular store-brand half gallon | 771 | 1.88 (1.78 at the same fat level) |

- **Consistency check:** the half-gallon name-brand premium times the lactose-free premium gives 1.40 × 1.33 = 1.86, against the 1.88 measured directly.
- **Store brand is an assumption:** store-brand lactose-free milk does not show up in the team's data, as only Lactaid and Fairlife can be identified. We assume it carries the same 33% premium over regular store-brand milk. This is untested.
- **"Don't know" gets the Lactaid price,** because Lactaid is the lactose-free brand the data show.
- **Only half gallons and quarts are priced.** Lactose-free gallons are rare (66 Lactaid gallon packages). Larger lactose-free jugs get almost no bulk discount: 96 oz costs 0.95 of the half-gallon price per ounce, whereas regular milk is 25–35% cheaper per ounce in the bigger size. So "name-brand gallon × 1.33" would be far too low ($5.20 against $6.98 measured for Lactaid gallons). Respondents who answer "gallon" see the half-gallon price with the note "Lactose-free milk is mostly sold in half gallons, so we show the price of a half gallon." "Size: don't know" also gets a half gallon, without a note.
- **Fat level, size and PA rules** come from the regular-milk cell, so a lactose-free quart in PA = PA quart minimum × 1.33.
- **Plausibility:** the national average for lactose-free 2%, unknown brand, is $3.72 a half gallon and $2.24 a quart. Lactaid in 2021 had a median of $3.99 a half gallon and $2.64 a quart, and regular milk prices in 2021 and 2026 are similar, so these estimates are plausible and probably slightly low. Across the 30 AMS cities the half-gallon estimate ranges from $2.61 to $5.01.

**Wording.** "Based on U.S. Department of Agriculture (USDA) data and typical price differences between lactose-free and regular milk and between store brands and name brands, we estimate that the average price of a half gallon of lactose-free 2% reduced-fat milk at large supermarket chains in the Miami area around January 2026 was about $4.10."

**Weaknesses.** Fairlife (ultra-filtered, also lactose-free, about as common as Lactaid in the team's data) costs about 17% more per ounce than Lactaid and comes in 52 oz bottles, so Fairlife buyers see too low a number. The store-brand premium is assumed, not measured.

---

## 7. Geography

**ZIP3 centroids.** Each ZIP3's centroid is the population-weighted mean (2010 population) of the internal points of its 2024 ZCTAs. Each ZIP3 is assigned the state that holds most of its population.

**AMS city coordinates.** Census 2024 Gazetteer place internal points, e.g. "Louisville/Jefferson County metro government (balance)" for Louisville.

**Nearest city and threshold.** Great-circle distance to the nearest AMS city; matched if within **75 miles**. Coverage at each threshold (also in the `coverage` sheet):

| Threshold (miles) | 25 | 50 | **75** | 100 | 125 | 150 |
|---|---|---|---|---|---|---|
| Population share, ZCTA level | 27.9% | 41.1% | **49.8%** | 57.2% | 63.5% | 68.6% |
| Population share, ZIP3 centroid | 29.8% | 41.5% | **50.0%** | 57.6% | 63.2% | 68.4% |
| ZIP3s matched (of 891) | 136 | 221 | **314** | 416 | 492 | 561 |

The ZIP3-centroid approximation loses almost nothing compared with ZCTA-level matching. Even at 150 miles, a third of the population is unmatched.

**The largest unmatched areas:**

- all of Southern California (Los Angeles, Orange County, the Inland Empire, San Diego: about 330–360 miles to Sacramento),
- San Antonio and the Rio Grande Valley,
- Las Vegas and Salt Lake City,
- Raleigh–Durham, Tampa–Orlando and Charlotte.

*Why 75 miles:* prices differ a lot even between nearby AMS cities (Chicago $5.15 vs Indianapolis $2.31 in January 2026, 165 miles apart). Stretching the radius quickly assigns prices from markets with a different retail structure.

**Pennsylvania in-state rule (a refinement of the brief).** PA ZIP3s are matched only to the two PA AMS cities, Philadelphia and Pittsburgh. Otherwise they get the PA Milk Board minimum for their marketing area.

- *Why:* Pennsylvania sets minimum retail prices for conventional milk, so the state border is a price border. Without the rule, the Harrisburg, Chambersburg and York-area ZIP3s (170–174, 43–72 miles from Baltimore) would get Baltimore's unregulated price.
- *Effect:* 3.8 million people (2010 population) are on the PA minimum.
- *Switch:* `PA_IN_STATE_ONLY` in `config.py`.

**Fallbacks** (decision agreed with the PI):

- Conventional milk outside the threshold and outside PA → the simple average of the AMS cities in the respondent's **Census region** (Northeast 6 cities, Midwest 10, South 9, West 5).
- Organic milk outside the threshold → the same regional average, including in PA.
- *Why not BLS regional prices:*
  - The Northeast and Midwest series do not exist for 2024–26.
  - October 2025 is missing.
  - BLS also mixes organic and conventional and sits on a different price level (about 10% above AMS in 2026).
  - A regional AMS average keeps one source and one basis for everyone.
- *Caveat:* the AMS regional averages are 15–19% below BLS South and West in Jan–Apr 2026 (e.g. West $3.62 vs BLS $4.41 in January). Fallback respondents, notably Southern California, therefore see numbers that are probably low for their area. See section 13.

**Alaska and Hawaii.** No AMS city exists, and the West average would almost certainly be far too low (Hawaii milk is known to cost much more than on the mainland). They get the national average, with a flag in `zip3_to_area.flag`. **Recommendation: exclude AK and HI from the treatment arm**, or screen them out (0.7% of the population).

**ZIP3 not in the table** (invalid ZIPs, military APO/FPO 090–098, PO-box-only ZIP3s) → national average (`NAT:US`).

---

## 8. Pennsylvania minimum prices

These are legal **minimums**, not averages, and the text says so. It reads "the minimum price stores in … were allowed to charge", with the source named as the Pennsylvania Milk Board.

How close the minimum is to actual prices, comparing the same months (`check_pa_vs_ams`):

| | AMS price / PA minimum, 2026 |
|---|---|
| Pittsburgh vs Area 5 | 1.01–1.04 |
| Philadelphia vs Area 1 | 1.02–1.09 |

So large chains price at or just above the minimum, and the minimum is a reasonable, slightly low, stand-in for what PA shoppers pay.

*Alternatives:*

- Mark the minimum up by the average AMS/minimum gap (about 4%). Rejected: the shown number would become a constructed estimate.
- Use the Northeast average. Rejected: it ignores a binding state regulation.

---

## 9. Non-standard answers

Size answers are taken verbatim from draft Q5b. For type and fat, the draft's Q5c is a single choice mixing "organic", "lactose-free", "reduced fat" and "don't know", with no "regular" option. We therefore assume Q5c will be split into a TYPE and a FAT question (section 12). The `answer_map` sheet also covers Q5c exactly as drafted, in case it stays.

| Answer | Mapped to | Note shown before the sentence |
|---|---|---|
| One gallon / Half gallon | same | – |
| Quart | quart (half gallon × 2/3; PA: quart minimum) | – |
| A different size | half gallon | "…not available for that size…" |
| Size: don't know | gallon | – (the sentence says "a gallon") |
| Organic | organic | – |
| Lactose-free | lactose-free, own fat level, half gallon or quart (section 6c) | Gallon answers: "Lactose-free milk is mostly sold in half gallons, so we show the price of a half gallon." |
| Plant-based / Other type | conventional whole **gallon** (overrides size and fat), per the brief | "Public price data are not available for plant-based [that type of] milk, so we show the price of regular whole milk." |
| Type: don't know | conventional whole gallon | – |
| 1% / Fat-free | own fat level (2% price × fat ratio, section 6b; PA: own minimum) | – |
| Fat: don't know | whole | – |
| Does not buy milk | conventional whole gallon | "Here is the price of a gallon of regular whole milk." |
| Draft Q5c "reduced fat" | conventional 2% | – |
| Draft Q5c "organic" | organic whole | – (fat unknown) |
| Draft Q5c "lactose-free" | lactose-free whole | – (fat unknown) |

---

## 10. Rounding

Prices are rounded to cents after all calculations; `price_unrounded` keeps full precision. Ratio-filled cells say "about $X.XX" and "we estimate", because they are derived numbers.

---

## 11. Proposal for presenting the price treatment

**Sentence templates.** One sentence per source type. The number is always described as an area average or, in PA, a legal minimum, and never as the price at the respondent's store:

- **AMS city:** "According to U.S. Department of Agriculture (USDA) data, the average price of a gallon of regular (non-organic) whole milk at large supermarket chains in the Atlanta area around January 2026 was $3.09."
- **Size-ratio fill:** "Based on U.S. Department of Agriculture (USDA) data, we estimate that the average price of a half gallon of … in the Atlanta area around January 2026 was about $1.88."
- **Regional:** "USDA does not survey milk prices in your area. According to … at large supermarket chains in the 5 cities USDA surveys in the West around January 2026 was $3.60." (The city list is in `cities_averaged` if you want to add it.)
- **PA:** "According to the Pennsylvania Milk Board, the minimum price stores in south-central Pennsylvania (Harrisburg, Lancaster, York) were allowed to charge for a gallon of regular (non-organic) whole milk around January 2026 was $4.39."

**Substitutions.** When the product differs from what the respondent reported, one short note comes first ("Public price data are not available for plant-based milk, so we show the price of regular whole milk."). The sentence itself always names the exact product, place and month.

**What changes in the draft's treatment line.** The draft reads "for the product you have indicated, the price 12 months ago was around $X.XX". It should be replaced, because:

- it implies the respondent's own product, and implicitly their own store;
- "12 months ago" should be the explicit month, matching the month used in Q6b.

The lead-in "We would like you to know the following:" can stay.

**Placement.** The draft puts the information after Q6b (recall of the price 12 months ago) and before Q7 (perceived price change). That suits a correction design.

- Show it on its own page.
- Prevent going back to Q6a/Q6b, so answers cannot be revised after seeing the number.

**Rounding:** cents.

**A design point for you to consider (not implemented).** Q7 asks for the percentage change. A treated respondent will naturally compare the **area average** from 12 months ago with their **own** current price from Q6a. Those two prices are on different bases: area average versus own store and brand. In 2026, AMS city levels differ from BLS by up to about 40%, and individual shelf prices vary more still. The implied change can therefore be far from actual milk inflation, in either direction. For example, a Detroit respondent paying $3.50 today who is shown $2.42 would imply +45%.

Showing **both** the reference-month and the current-month area price (same source, same basis) would let respondents infer the change on a consistent basis. The lookup can produce current-month prices easily. This is a design decision for you, not a pricing one.

---

## 12. Inputs missing from the survey draft (pricing needs only)

1. **Location.** The draft has no location question. We need at least the **first three digits of the ZIP code**. If the panel provides ZIP or state, that can replace the question. State alone would be much coarser.
2. **Type and fat.**
   - Q5c is single choice, mixes type and fat, and has **no "regular / none of these" option**, so a conventional-milk buyer cannot answer it.
   - Fat level (whole / 2% / 1% / skim) is not asked, and organic plus reduced fat cannot both be chosen.
   - Its "don't know" option says "size" instead of "type".
   - We need separate **type** (regular, organic, lactose-free, plant-based, other, don't know) and **fat** (whole, 2%, 1%, skim, don't know) answers.
3. **Brand.** A question asking whether the milk is a **store brand** or a **name brand** (with "don't know") is needed for the name-brand premium (section 6a).
4. **Non-buyers.** Nothing identifies respondents who do not buy milk. An "I do not buy milk" option in Q5 would trigger the default product.
5. **Month in Q6b.** Q6b hard-codes "around Dec 2025". It must match the reference month shown in the treatment (fielding month − 12, so January–April 2026).
6. **Arms.** The price-correction draft is annotated "[6 group treatment on Recall Bias]", whereas the pilot has two arms (Control, Treatment). This is presumably a leftover from the recall-bias questionnaire.

The store question (Q5a) is not used for pricing: no public data give past store-level prices.

---

## 13. Known weaknesses

1. **Thin source.** Each AMS city price comes from three chains, one day a month, most common brand. Cross-city differences partly reflect brand mix (store brand vs name brand) and chain pricing strategy. In January–April 2026, nine cities are more than 25% below the BLS benchmark (Louisville, Indianapolis, Phoenix, Detroit, Cincinnati, Wichita, Dallas, Cleveland and Atlanta: 25–43% below, at $2.31–3.11 a gallon). Chicago and Philadelphia are 26–29% above ($5.10–5.36). All are flagged in `check_city_outliers` and kept, because they are the published numbers. They are also the respondents for whom the shown number is most likely to differ from what they pay.
2. **Level differs from BLS.** Since 2026, AMS (chains only) runs about 9% below BLS nationally and 15–19% below BLS in the South and West. The treatment numbers are therefore on the low side of what an average shopper pays. This is most pronounced for regional-fallback respondents; Southern California is the largest group.
3. **Half the population is on a regional average.** At 75 miles, 49% of the population sees a regional, not local, price.
4. **Size ratios.** Quarts rest on a fixed 2/3 of the half-gallon price, not on local data. In 7 low-outlier cities, half gallons and quarts come from other cities in the region (section 5). The gallon / half-gallon ratios use national ad prices, cover a window that ends 4–7 months before the reference months, and are multiplicative. The organic ratio moved in 2025H2. Adding MARS data for October 2025–July 2026 would fix the window.
5. **Population weights from 2010** (no Census API key). This affects only centroids and coverage shares, and only slightly.
6. **Revisions.** AMS republishes the current year's table monthly. Re-run before fielding and compare.
7. **PA respondents see a different kind of number** (a legal minimum, not an average). It is close to AMS prices in Philadelphia and Pittsburgh, and the text is explicit about it.
8. **Alaska and Hawaii** have no usable price. We recommend exclusion.
9. **Brand adjustment** (section 6a). It is one percentage per size (+33% / +40% / +22%), from 2021 purchase data, applied to every city. Which cities count as "already a name-brand price" rests on comparing AMS with BLS, which is itself noisy. Everyone who reports a brand opposite to what AMS priced sees a constructed estimate rather than a published number; the text says so.
10. **Lactose-free** (section 6c). One premium (× 1.33) from Lactaid; store-brand lactose-free is assumed, not measured; Fairlife buyers see too low a number.
11. **ZIP3 boundaries** can straddle states and price markets. Each ZIP3 is assigned its majority-population state and a single centroid.

---

## 14. Reproducing

See `README.md`. Every parameter above lives in `milkprice/config.py`. Run `python build.py --refresh` to download everything and rebuild the workbook, CSV files and JSON from scratch.
