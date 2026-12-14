# Milk-price lookup for the pilot information treatment

This folder builds the table that tells the survey platform which milk price to show each treated respondent, and with what text. The respondent's 3-digit ZIP, the reference month and their answers about the milk they buy (size, type, fat, brand) determine the price.

- **Lookup workbook:** `output/milk_price_lookup.xlsx`
- **Methods note:** [`docs/methods_note.md`](docs/methods_note.md) explains every decision, the alternatives considered and the known weaknesses.

## How to run

Requirements: Python 3.10+, internet access.

```bash
pip install -r requirements.txt
```

```bash
python build.py
```

`build.py` downloads every source into `data/cache/` (about 70 MB, mostly the weekly ad PDFs) and rebuilds everything in `output/`. A second run reuses the cache and takes under a minute. To force fresh downloads, for example to pick up revised AMS numbers:

```bash
python build.py --refresh
```

All tunable choices are in `milkprice/config.py`: reference months, the distance threshold, the Pennsylvania in-state rule, flagged states, the size-ratio window, the name-brand premium (per size) and its cut-off, the quart / half-gallon ratio (2/3), the 1% and skim ratios to 2%, the lactose-free premium (× 1.33), and the check thresholds.

## Outputs

| file | what |
|---|---|
| `output/milk_price_lookup.xlsx` | The full workbook. Sheets: README, zip3_to_area, prices, answer_map, size_ratios, raw data, coverage, checks, test_cases. |
| `output/lookup_prices.csv` | key → price, source label, display label (one row per area × month × size × type × fat × brand) |
| `output/zip3_to_area.csv` | ZIP3 → area for conventional milk and for organic milk |
| `output/answer_map.csv` | survey answer → product cell, plus the disclosure note shown when the product is substituted |
| `output/lookup.json` | the same three tables in one JSON file, for embedding in a survey platform |

## At survey time

1. Take `zip3` = the first three digits of the ZIP.
2. Map the size, type, fat and brand answers to a cell with `answer_map`. Keep the `note_shown` texts.
3. Look up the area. Use `area_organic` if type = organic, otherwise `area_conventional`. A ZIP3 that is not in the table gets `NAT:US`.
4. Look up `key = area|ref_month|size|type|fat|brand` in `prices`.
5. Show the notes followed by `display_label`.
6. Store with the respondent: price, area_id, source_label, ref_month and key.

## Adding weekly ad data

The public ESMIS archive of the weekly retail dairy report ends in September 2025. Weeks from October 2025 onward are only available through MyMarketNews / MARS (report 2995), which needs a free API key. To add them, put them in `data/manual/weekly_ads_extra.csv` with the columns `report_date, type, size, stores_this, price_this`:

- `type` is `conventional` or `organic`
- `size` is `gallon` or `half_gallon`
- values are the national "this period" figures for "Milk, All Fat Tests"

Rerun `build.py` after adding them. The ratio for each reference month automatically uses the 26 weeks closest to it.

## Code layout

```
build.py               orchestration, workbook and exports, test cases
milkprice/config.py    every parameter and source URL
milkprice/fetch.py     cached downloads
milkprice/parse.py     AMS JSON, BLS JSON, PA price-sheet PDFs, weekly ad PDFs
milkprice/geo.py       ZIP3 centroids, nearest AMS city, PA marketing areas, coverage
milkprice/prices.py    smoothing, size ratios, product cells, fallbacks, display labels
milkprice/answers.py   survey answers → cell and disclosure note; end-to-end assignment
milkprice/checks.py    completeness, AMS vs BLS, outliers, plausibility
```
