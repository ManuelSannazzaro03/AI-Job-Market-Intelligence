# AI Job Market Intelligence — The Economics of Artificial Intelligence

A Power BI project that analyses how AI-related and traditional job postings compare in the **USA, UK and India**. It looks at demand, salaries, skills and job families.

Source dataset: Kaggle, *AI Job Market 2026: Automation vs Traditional Role*.

## What's inside

| Folder / file | Contents |
|---|---|
| `AI_Job_Market_Intelligence.pbip` | Power BI Project (PBIP). Open this in Power BI Desktop |
| `AI_Job_Market_Intelligence.Report/` | Report definition (PBIR): 6 dashboard pages |
| `AI_Job_Market_Intelligence.SemanticModel/` | Semantic model in TMDL: tables, relationships, DAX measures |
| `AI_Job_Market_Intelligence.pbix` | Single-file version of the report |
| `data/` | Cleaned star-schema CSVs (fact + dimensions), data profile and ETL log |
| `scripts/etl_ai_job_market.py` | Python ETL: cleaning, deduplication, AI labelling, salary normalisation, skill extraction |
| `scripts/build_pbir_v2.py` | Script used for the first layout of the report pages (the report was refined in Power BI Desktop afterwards) |
| `theme/AI_Job_Market_Dark.json` | Custom dark theme |
| `archive.zip` | Original raw dataset |

## Data model

Star schema built around `FactJobPosting`, with these dimensions:
`DimCountry`, `DimCompany`, `DimCategory`, `DimJobFamily`, `DimSearchKeyword`, `DimDate`, `DimSkill`.

`BridgeJobSkill` resolves the many-to-many relationship between postings and skills. Two analysis tables, `SkillCooccurrence` and `SkillFamilyOverlap`, cover skill co-occurrence and how skills overlap across job families.

DAX measures live in `_Measures`. What-if parameters (score weights, minimum group size, Top N) let users try their own scenarios.

## Data preparation

- 1,696 raw Adzuna ads → 1,667 after removing re-posts (same title, company, location, description).
- Ads published once per city are collapsed into one vacancy (same title, company, country): **1,060 unique vacancies** (UK 507 · US 375 · India 178). The original number of ads is kept in `n_ads_grouped` (measure *Advertised Ads*).
- Salaries are compared with a currency-free **Salary Index** (salary ÷ country median of valid salaries).
- Every ETL step is numbered (T01–T21) and logged in `data/etl_log.txt`.

## Key results

- Raw AI salary premium: **+116%** (UK +96%, US +185%), mostly driven by job mix.
- Like-for-like premium (same country × Adzuna category, ≥10 valid salaries on both sides): **+2.6%**, based on a single group (UK · IT), so it is indicative.
- India has no traditional-role salaries in the sample, so no AI vs traditional salary comparison is possible there.

## Filters

Every analysis page has a **Country** selector and a **Posting period** selector (synced across pages). The data is a single snapshot, not a time series (89% of vacancies were posted in Jun–Aug 2026), so there is no date slider: *Posting period* lets you keep only the core Jun–Aug 2026 snapshot or include older re-indexed ads. The *Methodology* page explains this and the data notes.

## How to open it

1. Open `AI_Job_Market_Intelligence.pbix` (data already included), or `AI_Job_Market_Intelligence.pbip` in Power BI Desktop.
2. To refresh the data, set the `DataFolder` parameter (Transform data → Parameters) to the full path of the `data` folder, ending with `\`. The default is `C:\progettobi\data\`.

To regenerate the CSVs from the raw dataset:

```bash
python scripts/etl_ai_job_market.py --input data/ai_job_market_dataset.csv --out data
```
