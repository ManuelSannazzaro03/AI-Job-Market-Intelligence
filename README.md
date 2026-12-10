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
| `scripts/build_pbir_v2.py` | Script that generates the report pages |
| `theme/AI_Job_Market_Dark.json` | Custom dark theme |
| `archive.zip` | Original raw dataset |

## Data model

Star schema built around `FactJobPosting`, with these dimensions:
`DimCountry`, `DimCompany`, `DimCategory`, `DimJobFamily`, `DimSearchKeyword`, `DimDate`, `DimSkill`.

`BridgeJobSkill` resolves the many-to-many relationship between postings and skills. Two analysis tables, `SkillCooccurrence` and `SkillFamilyOverlap`, cover skill co-occurrence and how skills overlap across job families.

DAX measures live in `_Measures`. What-if parameters (score weights, minimum group size, Top N) let users try their own scenarios.

## How to open it

1. Clone the repository into `C:\progettobi`, the path the Power Query sources point to. You can also update the paths in the M queries.
2. Open `AI_Job_Market_Intelligence.pbip` in Power BI Desktop.
3. Refresh the data.

To regenerate the CSVs from the raw dataset:

```bash
python scripts/etl_ai_job_market.py
```
