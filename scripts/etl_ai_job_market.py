"""
AI JOB MARKET INTELLIGENCE 2026 - ETL & Skill Extraction
=========================================================
Input : ai_job_market_dataset.csv (Kaggle, mariaaqdas/ai-job-market-2026-automation-vs-traditional-role)
Output: star-schema CSV tables ready for Power BI import (folder ./data)

Run:  python etl_ai_job_market.py --input ai_job_market_dataset.csv --out data

Every transformation is numbered (T01..T21, incl. T04b and T13a) and logged in data/etl_log.txt so that the
Power BI documentation can reference it.
"""
import argparse, json, re, itertools
from pathlib import Path
import numpy as np
import pandas as pd

LOG = []
def log(step, msg):
    line = f"[{step}] {msg}"
    LOG.append(line); print(line)

# ----------------------------------------------------------------------------
# Reference tables (documented assumptions)
# ----------------------------------------------------------------------------
COUNTRY = pd.DataFrame([
    # iso2, name, currency, symbol, lat, lon, fx_to_usd_assumption
    ("gb", "United Kingdom", "GBP", "£", 54.0, -2.5, 1.27),
    ("us", "United States",  "USD", "$", 39.5, -98.4, 1.00),
    ("in", "India",          "INR", "₹", 21.0,  78.0, 0.0115),
], columns=["country_code", "country_name", "currency", "currency_symbol", "latitude", "longitude", "fx_to_usd_assumption"])
# NOTE: fx_to_usd_assumption is an EDITABLE reference rate (approx. mid-2026). The dashboard never
# mixes currencies by default: cross-country comparisons use the Country-Relative Salary Index.

# Skill dictionary: (skill, group, regex). Matching is on lower-cased title + description.
# Descriptions in the source are truncated at 500 chars -> penetration rates are LOWER BOUNDS.
SKILLS = [
    ("Python", "Programming", r"\bpython\b"),
    ("SQL", "Programming", r"\bsql\b"),
    ("Java", "Programming", r"\bjava\b"),
    ("C++", "Programming", r"c\+\+"),
    ("R", "Programming", r"\br\b(?= programming| language|/python|, python)"),
    ("Machine Learning", "AI / ML", r"machine learning|\bml\b"),
    ("Deep Learning", "AI / ML", r"deep learning|neural network"),
    ("NLP", "AI / ML", r"\bnlp\b|natural language"),
    ("Computer Vision", "AI / ML", r"computer vision"),
    ("Generative AI / LLM", "AI / ML", r"generative ai|\bgenai\b|\bllms?\b|large language|chatgpt|gpt"),
    ("TensorFlow", "AI / ML", r"tensorflow"),
    ("PyTorch", "AI / ML", r"pytorch"),
    ("MLOps", "AI / ML", r"mlops"),
    ("Statistics", "AI / ML", r"statistic"),
    ("Cloud (generic)", "Cloud & Platform", r"\bcloud\b"),
    ("AWS", "Cloud & Platform", r"\baws\b|amazon web services"),
    ("Azure", "Cloud & Platform", r"\bazure\b"),
    ("GCP", "Cloud & Platform", r"\bgcp\b|google cloud"),
    ("Docker / Kubernetes", "Cloud & Platform", r"\bdocker\b|kubernetes|\bk8s\b"),
    ("Linux", "Cloud & Platform", r"\blinux\b"),
    ("APIs", "Software Engineering", r"\bapis?\b|restful"),
    ("Agile / Scrum", "Software Engineering", r"\bagile\b|scrum"),
    ("Git", "Software Engineering", r"\bgit\b|github|gitlab"),
    ("Data Engineering / ETL", "Data", r"data engineer|\betl\b|data pipeline"),
    ("Excel", "Data", r"\bexcel\b"),
    ("Power BI / Tableau", "Data", r"power bi|powerbi|tableau"),
    ("Robotics", "Industrial Automation", r"robotic"),
    ("PLC", "Industrial Automation", r"\bplc\b"),
    ("SCADA", "Industrial Automation", r"scada"),
    ("Test Automation", "Software Engineering", r"test automation|automation test|automated test|selenium"),
    ("RPA", "Industrial Automation", r"\brpa\b|uipath|blue prism|automation anywhere"),
    ("CRM / Salesforce", "Business Tools", r"\bcrm\b|salesforce"),
    ("Microsoft Office", "Business Tools", r"microsoft office|ms office|\bms word\b|\boutlook\b"),
    ("Data Entry / Typing", "Operational", r"data entry|typing|keyboard"),
    ("Customer Service", "Operational", r"customer service|customer support|customer care|call cent"),
    ("Communication", "Soft Skills", r"communicat"),
    ("Problem Solving", "Soft Skills", r"problem[- ]solving|analytical"),
    ("Teamwork", "Soft Skills", r"\bteam(?:work| player)"),
    ("Healthcare domain", "Domain", r"healthcare|medical|clinical|patient"),
    ("Finance domain", "Domain", r"financial|banking|fintech|insurance"),
    ("Security Clearance", "Domain", r"security clearance|clearance|\bsc cleared\b|\bdv cleared\b"),
]
MIN_SKILL_SUPPORT = 5   # skills mentioned in fewer postings are dropped (too unstable)

# Job family taxonomy applied to TITLE (ordered: first match wins)
FAMILIES = [
    ("AI / ML Engineering",        r"machine learning|\bml\b|\bai\b|artificial intelligence|deep learning|nlp|computer vision|llm|generative"),
    ("Data Science & Research",    r"data scientist|research|scientist|data science"),
    ("Industrial & Process Automation", r"plc|scada|controls?\b|robot|instrument|mechatron|downstream|upstream|process automation|automation technician|automation engineer|maintenance"),
    ("Software & Test Automation", r"test|qa\b|sdet|automation developer|rpa|devops|software|developer|programmer"),
    ("Customer Service",           r"customer|call cent|contact cent|client service|support advisor|service advisor|help ?desk"),
    ("Data Entry & Administration", r"data entry|clerk|administrator|admin|typist|receptionist|office|assistant|secretary|filing|billing|records"),
    ("Sales & Account Management", r"sales|account manager|business development"),
    ("Management & Leadership",    r"head of|director|manager|lead\b|chief|vp\b|principal"),
    ("Engineering (other)",        r"engineer|technician|technologist"),
    ("Analyst & Consulting",       r"analyst|consultant|specialist|architect"),
]
SENIORITY = [
    ("Intern / Graduate", r"intern|graduate|trainee|apprentice|entry[- ]level|no experience"),
    ("Junior",            r"junior|\bjr\b|associate"),
    ("Lead / Principal",  r"\blead\b|principal|staff\b|architect|chief"),
    ("Manager / Director",r"manager|director|head of|\bvp\b"),
    ("Senior",            r"senior|\bsr\b|\bsnr\b|\biii\b|\biv\b"),
]

def classify(text, rules, default):
    t = text.lower()
    for label, rx in rules:
        if re.search(rx, t):
            return label
    return default

def main(inp, out):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(inp)
    log("T01", f"Loaded {len(df)} rows x {df.shape[1]} cols from {inp}")

    # ---- T02 schema checks -------------------------------------------------
    expected = ["search_keyword","search_country","id","title","company","location","category",
                "contract_type","contract_time","salary_min","salary_max","salary_is_predicted",
                "created","description","is_ai_related","salary_avg","created_date","currency","country_name"]
    missing = [c for c in expected if c not in df.columns]
    assert not missing, f"Missing columns: {missing}"
    log("T02", "Schema validated (19 expected columns present)")

    # ---- T03 trimming / standardisation ------------------------------------
    for c in ["title","company","location","category","search_keyword","search_country","contract_type","contract_time"]:
        df[c] = df[c].astype("string").str.strip()
    df["title_clean"] = (df["title"].str.replace(r"\s+", " ", regex=True)
                                    .str.replace(r"\s*[-–|/]\s*$", "", regex=True))
    df["company"] = df["company"].fillna("Unknown company")
    def nice_case(name):
        # Keep the employer's own casing (EE, HSBC, BNY Mellon, techUK...). Only fix names written
        # entirely in lower case, and long ALL-CAPS words (VANRATH -> Vanrath; acronyms <=4 letters stay).
        if not isinstance(name, str) or not name:
            return name
        if name == name.lower():
            return name.title()
        if name == name.upper():
            return " ".join(w.capitalize() if len(w) > 4 and w.isalpha() else w for w in name.split(" "))
        return name
    df["company_clean"] = (df["company"].str.replace(r"\b(ltd|limited|llc|inc\.?|plc|corp\.?|co\.)\b\.?", "", regex=True, flags=re.I)
                                        .str.replace(r"\s+", " ", regex=True).str.strip().str.strip(",").str.strip()
                                        .map(nice_case))
    log("T03", "Trimmed text columns; title_clean & company_clean standardised (legal suffixes removed, original casing kept - acronyms like EE/HSBC preserved; 1 null company -> 'Unknown company')")

    # ---- T04 duplicate rule ------------------------------------------------
    key = ["title","company","location","description"]
    before = len(df)
    df["created_ts"] = pd.to_datetime(df["created"], utc=True, errors="coerce")
    df = df.sort_values(["created_ts","id"], ascending=[False, False])
    dup_mask = df.duplicated(subset=key, keep="first")
    removed = df[dup_mask][["id","title","company","location"]]
    df = df[~dup_mask].copy()
    log("T04", f"Duplicates removed: {before-len(df)} (rule: same title+company+location+description, keep most recent 'created'). Adzuna ids were all unique; these are re-posts.")
    removed["reason"] = "Re-post (same title, company, location, description)"

    # ---- T04b multi-location postings --------------------------------------
    # The same vacancy is often advertised once per city (e.g. one 'Machine Learning Engineer' ad
    # published in 112 US cities). Counting each city as a separate posting inflates skills, company
    # concentration and salaries of a few employers. Rule: one row per title + company + country;
    # the kept row is the one whose salary is closest to the group median (most recent if no salary);
    # the number of cities is preserved in n_locations so total advertised volume is not lost.
    before_ml = len(df)
    df["_tkey"] = df["title_clean"].str.lower().str.strip()
    grp = df.groupby(["_tkey", "company", "search_country"], sort=False)
    df["n_locations"] = grp["location"].transform("nunique").astype(int)
    df["n_ads_grouped"] = grp["id"].transform("count").astype(int)
    gmed = grp["salary_avg"].transform("median")
    df["_dist"] = (df["salary_avg"] - gmed).abs().fillna(np.inf)
    df = df.sort_values(["_dist", "created_ts", "id"], ascending=[True, False, False])
    keep_mask = ~df.duplicated(subset=["_tkey", "company", "search_country"], keep="first")
    rem2 = df[~keep_mask][["id","title","company","location"]].copy()
    rem2["reason"] = "Multi-location copy (same title, company, country)"
    removed = pd.concat([removed, rem2], ignore_index=True)
    df = df[keep_mask].drop(columns=["_tkey","_dist"]).copy()
    big = df.sort_values("n_ads_grouped", ascending=False).head(3)
    log("T04b", f"Multi-location copies collapsed: {before_ml-len(df)} rows removed ({len(df)} unique vacancies). "
                f"Largest groups: " + "; ".join(f"{r.company} '{r.title_clean}' x{r.n_ads_grouped}" for r in big.itertuples()) +
                ". n_locations / n_ads_grouped kept on the fact table.")

    # ---- T05 country dimension join ---------------------------------------
    df = df.merge(COUNTRY[["country_code","currency"]].rename(columns={"currency":"currency_ref"}),
                  left_on="search_country", right_on="country_code", how="left")
    mism = (df["currency"] != df["currency_ref"]).sum()
    assert mism == 0, "Currency/country mismatch"
    log("T05", "Currency validated against country (0 mismatches): GBP=UK, USD=US, INR=India")

    # ---- T06 salary quality & outliers ------------------------------------
    df["has_salary"] = df["salary_avg"].notna()
    df["salary_source"] = np.where(~df["has_salary"], "Missing",
                           np.where(df["salary_is_predicted"] == 1, "Adzuna predicted", "Employer stated"))
    df["salary_is_range"] = (df["salary_min"] != df["salary_max"]) & df["has_salary"]
    # outliers: within country, flag outside [Q1-3*IQR, Q3+3*IQR] (robust, conservative) -> flagged, NOT removed
    def iqr_flag(s):
        q1, q3 = s.quantile(.25), s.quantile(.75); iqr = q3 - q1
        return (s < q1 - 3*iqr) | (s > q3 + 3*iqr)
    df["salary_outlier_flag"] = df.groupby("search_country")["salary_avg"].transform(iqr_flag).fillna(False).astype(bool)
    # implausible annual salaries (e.g. hourly/monthly figures): < 5% of country median
    med = df.groupby("search_country")["salary_avg"].transform("median")
    df["salary_implausible_flag"] = (df["salary_avg"] < 0.05 * med) & df["has_salary"]
    df["salary_valid"] = df["has_salary"] & ~df["salary_outlier_flag"] & ~df["salary_implausible_flag"]
    log("T06", f"Salary quality: {df.has_salary.sum()} with salary, {df.salary_outlier_flag.sum()} outliers (3xIQR by country, flagged not removed), {df.salary_implausible_flag.sum()} implausible (<5% country median). salary_valid used by all salary measures.")

    # ---- T07 country-relative salary index (currency-free comparison) -------
    med_valid = df[df.salary_valid].groupby("search_country")["salary_avg"].median()
    df["country_median_salary"] = df["search_country"].map(med_valid)
    df["salary_index"] = np.where(df.salary_valid, df["salary_avg"] / df["country_median_salary"], np.nan)
    df = df.merge(COUNTRY[["country_code","fx_to_usd_assumption"]], on="country_code", how="left")
    df["salary_usd_ref"] = np.where(df.salary_valid, df["salary_avg"] * df["fx_to_usd_assumption"], np.nan)
    log("T07", f"Salary Index = salary / country median of valid salaries (medians: {med_valid.round(0).to_dict()}). salary_usd_ref uses editable reference FX (secondary, flagged as assumption).")

    # ---- T08 salary bands (within-country percentiles) ---------------------
    def band(s):
        q = s.rank(pct=True)
        return pd.cut(q, [0,.25,.5,.75,.9,1.0001], labels=["Bottom 25%","25-50%","50-75%","75-90%","Top 10%"])
    df["salary_band_country"] = df[df.salary_valid].groupby("search_country")["salary_avg"].transform(band)
    df["salary_band_country"] = df["salary_band_country"].astype("string").fillna("No valid salary")
    log("T08", "salary_band_country: within-country percentile bands (Bottom 25% ... Top 10%)")

    # ---- T09 job family & seniority ---------------------------------------
    df["job_family"] = df["title_clean"].apply(lambda t: classify(t, FAMILIES, "Other"))
    df["seniority"]  = df["title_clean"].apply(lambda t: classify(t, SENIORITY, "Mid / Unspecified"))
    log("T09", "job_family (10 families + Other) and seniority derived from title via ordered regex taxonomy")

    # ---- T10 AI classification validation ---------------------------------
    ai_rx = r"artificial intelligence|\bai\b|machine learning|\bml\b|deep learning|automation|robotic|\bllm|generative|chatgpt|nlp|computer vision"
    df["ai_in_title"] = df["title_clean"].str.lower().str.contains(ai_rx, regex=True)
    df["ai_in_desc"]  = df["description"].str.lower().str.contains(ai_rx, regex=True)
    df["ai_label_source"] = np.select(
        [df.is_ai_related & df.ai_in_title, df.is_ai_related & df.ai_in_desc, df.is_ai_related],
        ["AI in title", "AI in description only", "AI label without detectable keyword"], default="Non-AI")
    df["ai_group"] = np.where(df.is_ai_related, "AI-related", "Traditional")
    df["ai_label_confidence"] = np.select(
        [df.ai_label_source=="AI in title", df.ai_label_source=="AI in description only",
         df.ai_label_source=="AI label without detectable keyword"], ["High","Medium","Low"], default="n/a")
    log("T10", "AI label validated: " + json.dumps(df.ai_label_source.value_counts().to_dict()))

    # ---- T11 location parsing ---------------------------------------------
    df["location_city"] = df["location"].str.split(",").str[0].str.strip()
    df.loc[df["location_city"].isin(["UK","US","India"]), "location_city"] = "Unspecified (" + df["country_name"] + ")"
    df["map_location"] = np.where(df["location_city"].str.startswith("Unspecified"), df["country_name"],
                                  df["location_city"] + ", " + df["country_name"])
    log("T11", "location_city / map_location derived (country-level fallback for 'UK','US','India')")

    # ---- T12 dates ---------------------------------------------------------
    df["created_date"] = pd.to_datetime(df["created_date"]).dt.date
    df["posting_recency"] = np.where(pd.to_datetime(df["created_date"]) >= pd.Timestamp("2026-06-01"), "Jun-Aug 2026 (core snapshot)", "Older / re-indexed postings")
    core_share = (df["posting_recency"] == "Jun-Aug 2026 (core snapshot)").mean()
    log("T12", f"created_date typed; posting_recency flag ({core_share:.0%} of postings are Jun-Aug 2026; older dates are stale re-indexed ads, NOT a time series)")

    # ---- T13 skill extraction ---------------------------------------------
    text = (df["title_clean"].fillna("") + " . " + df["description"].fillna("")).str.lower()
    # Employee-benefit phrases ("private medical", "health insurance", "life cover") are not job content:
    # strip them so that Healthcare / Finance domain skills are not triggered by the perks section.
    BENEFITS_RX = (r"(?:private|free|subsidi[sz]ed|company)\s+(?:medical|health(?:care)?)(?:\s+(?:insurance|cover|plan))?"
                   r"|(?:medical|health(?:care)?|dental|vision|life|disability)(?:\s*(?:,|/|&|and)\s*(?:medical|dental|vision|life))*"
                   r"\s+(?:insurance|benefits?|cover(?:age)?|plans?|cash plan)")
    n_benefit = int(text.str.contains(BENEFITS_RX, regex=True).sum())
    text = text.str.replace(BENEFITS_RX, " ", regex=True)
    log("T13a", f"Benefit phrases removed before skill matching in {n_benefit} postings (e.g. 'private medical', 'health insurance')")
    hits = {}
    for skill, group, rx in SKILLS:
        hits[skill] = text.str.contains(rx, regex=True)
    H = pd.DataFrame(hits)
    support = H.sum()
    kept = support[support >= MIN_SKILL_SUPPORT].index.tolist()
    dropped = support[support < MIN_SKILL_SUPPORT].index.tolist()
    H = H[kept]
    df["skill_count"] = H.sum(axis=1).values
    df["description_truncated"] = df["description"].str.len() >= 500
    log("T13", f"Skill extraction (keyword/regex on title+description, 500-char truncated text): kept {len(kept)} skills with support>={MIN_SKILL_SUPPORT}, dropped {dropped}")

    # ---- T14 build dimensions ---------------------------------------------
    dim_country = COUNTRY.copy(); dim_country.insert(0, "country_key", range(1, len(dim_country)+1))
    dim_company = (df[["company","company_clean"]].drop_duplicates("company").reset_index(drop=True))
    dim_company.insert(0, "company_key", range(1, len(dim_company)+1))
    dim_category = pd.DataFrame({"category": sorted(df["category"].unique())}); dim_category.insert(0, "category_key", range(1, len(dim_category)+1))
    dim_category["category_short"] = dim_category["category"].str.replace(" Jobs", "", regex=False)
    fam_order = [f for f,_ in FAMILIES] + ["Other"]
    dim_family = pd.DataFrame({"job_family": fam_order}); dim_family.insert(0, "job_family_key", range(1, len(dim_family)+1))
    dim_family["family_type"] = np.where(dim_family.job_family.isin(["AI / ML Engineering","Data Science & Research","Industrial & Process Automation","Software & Test Automation"]), "Tech / Automation", "Business / Operations")
    dim_family["sort_order"] = dim_family["job_family_key"]
    dim_keyword = pd.DataFrame({"search_keyword": sorted(df.search_keyword.unique())}); dim_keyword.insert(0, "search_keyword_key", range(1, len(dim_keyword)+1))
    dim_keyword["keyword_intent"] = np.where(dim_keyword.search_keyword.isin(["customer service","data entry"]), "Traditional-role query", "AI-related query")
    dmin, dmax = pd.Timestamp("2019-01-01"), pd.Timestamp("2026-12-31")
    dim_date = pd.DataFrame({"date": pd.date_range(dmin, dmax, freq="D")})
    dim_date["year"] = dim_date.date.dt.year; dim_date["month"] = dim_date.date.dt.month
    dim_date["month_name"] = dim_date.date.dt.strftime("%b"); dim_date["year_month"] = dim_date.date.dt.strftime("%Y-%m")
    dim_date["quarter"] = "Q" + dim_date.date.dt.quarter.astype(str); dim_date["week_of_year"] = dim_date.date.dt.isocalendar().week.astype(int)
    dim_date["date"] = dim_date["date"].dt.date
    sk_meta = pd.DataFrame([(s,g) for s,g,_ in SKILLS if s in kept], columns=["skill","skill_group"])
    sk_meta.insert(0, "skill_key", range(1, len(sk_meta)+1))
    sk_meta["is_technical"] = ~sk_meta.skill_group.isin(["Soft Skills","Domain","Operational","Business Tools"])
    sk_meta["regex_pattern"] = [dict((s,rx) for s,_,rx in SKILLS)[s] for s in sk_meta.skill]
    # Skills that coincide with a search keyword are partly tautological (their penetration is driven by sampling)
    sk_meta["is_search_keyword"] = sk_meta.skill.isin(["Machine Learning", "Customer Service", "Data Entry / Typing"])
    log("T14", f"Dimensions built: country {len(dim_country)}, company {len(dim_company)}, category {len(dim_category)}, job_family {len(dim_family)}, keyword {len(dim_keyword)}, date {len(dim_date)}, skill {len(sk_meta)}")

    # ---- T15 fact table ---------------------------------------------------
    f = df.merge(dim_country[["country_code","country_key"]], on="country_code") \
          .merge(dim_company[["company","company_key"]], on="company") \
          .merge(dim_category[["category","category_key"]], on="category") \
          .merge(dim_family[["job_family","job_family_key"]], on="job_family") \
          .merge(dim_keyword[["search_keyword","search_keyword_key"]], on="search_keyword")
    f["contract_type"] = f["contract_type"].fillna("Not specified").str.replace("_"," ").str.title()
    f["contract_time"] = f["contract_time"].fillna("Not specified").str.replace("_"," ").str.title()
    fact_cols = ["id","country_key","company_key","category_key","job_family_key","search_keyword_key","created_date",
                 "title_clean","seniority","contract_type","contract_time","location","location_city","map_location",
                 "is_ai_related","ai_group","ai_label_source","ai_label_confidence",
                 "salary_min","salary_max","salary_avg","salary_source","salary_is_range","has_salary","salary_valid",
                 "salary_outlier_flag","salary_implausible_flag","salary_index","salary_usd_ref","salary_band_country",
                 "skill_count","description_truncated","posting_recency","n_locations","n_ads_grouped","description"]
    fact = f[fact_cols].rename(columns={"id":"job_id","title_clean":"job_title"}).sort_values("job_id").reset_index(drop=True)
    fact["description_snippet"] = fact["description"].str.slice(0, 180) + "…"
    fact = fact.drop(columns=["description"])
    log("T15", f"FactJobPosting: {len(fact)} rows, {fact.shape[1]} cols (description replaced by 180-char snippet to keep the model light)")

    # ---- T16 bridge job-skill ---------------------------------------------
    H.index = df["id"].values
    bridge = H.stack().reset_index(); bridge.columns = ["job_id","skill","mentioned"]
    bridge = bridge[bridge.mentioned].drop(columns="mentioned").merge(sk_meta[["skill","skill_key"]], on="skill")[["job_id","skill_key"]]
    bridge = bridge.sort_values(["job_id","skill_key"]).reset_index(drop=True)
    log("T16", f"BridgeJobSkill: {len(bridge)} job-skill pairs across {bridge.job_id.nunique()} postings ({bridge.job_id.nunique()/len(fact):.0%} of postings have >=1 detected skill)")

    # ---- T17 skill co-occurrence (precomputed for network / heatmap) -------
    pairs = []
    for jid, grp in bridge.groupby("job_id"):
        ks = sorted(grp.skill_key.tolist())
        for a, b in itertools.combinations(ks, 2):
            pairs.append((a, b))
    co = pd.DataFrame(pairs, columns=["skill_key_a","skill_key_b"]).value_counts().reset_index(name="co_occurrence")
    co = co.merge(sk_meta[["skill_key","skill"]].rename(columns={"skill_key":"skill_key_a","skill":"skill_a"}), on="skill_key_a") \
           .merge(sk_meta[["skill_key","skill"]].rename(columns={"skill_key":"skill_key_b","skill":"skill_b"}), on="skill_key_b")
    sup = bridge.skill_key.value_counts()
    co["support_a"] = co.skill_key_a.map(sup); co["support_b"] = co.skill_key_b.map(sup)
    co["jaccard"] = co.co_occurrence / (co.support_a + co.support_b - co.co_occurrence)
    co["lift"] = (co.co_occurrence / len(fact)) / ((co.support_a/len(fact)) * (co.support_b/len(fact)))
    # symmetric copy so a matrix visual shows both triangles
    co_sym = pd.concat([co, co.rename(columns={"skill_key_a":"skill_key_b","skill_key_b":"skill_key_a","skill_a":"skill_b","skill_b":"skill_a","support_a":"support_b","support_b":"support_a"})])
    log("T17", f"SkillCooccurrence: {len(co)} pairs (co_occurrence, jaccard, lift); symmetric table has {len(co_sym)} rows")

    # ---- T18 skill x family overlap matrix (workforce transformation) ------
    jf = fact[["job_id","job_family_key","ai_group","country_key"]]
    bj = bridge.merge(jf, on="job_id")
    overlap = bj.groupby(["skill_key","job_family_key","ai_group"]).job_id.nunique().reset_index(name="postings")
    log("T18", f"SkillFamilyOverlap: {len(overlap)} rows (skill x family x AI group)")

    # ---- T19 comparable-group check for AI premium -------------------------
    comp = fact[fact.salary_valid].groupby(["country_key","category_key","ai_group"]).job_id.count().unstack(fill_value=0)
    comp_ok = comp[(comp.get("AI-related",0) >= 10) & (comp.get("Traditional",0) >= 10)]
    comp_5 = comp[(comp.get("AI-related",0) >= 5) & (comp.get("Traditional",0) >= 5)]
    log("T19", f"Comparable groups (country x category with >=10 valid salaries in BOTH AI and Traditional): {len(comp_ok)} groups -> {comp_ok.reset_index()[['country_key','category_key']].values.tolist()}; with >=5: {len(comp_5)} groups -> {comp_5.reset_index()[['country_key','category_key']].values.tolist()}")

    # ---- T20 write ---------------------------------------------------------
    files = {
        "FactJobPosting": fact, "DimCountry": dim_country, "DimCompany": dim_company, "DimCategory": dim_category,
        "DimJobFamily": dim_family, "DimSearchKeyword": dim_keyword, "DimDate": dim_date, "DimSkill": sk_meta,
        "BridgeJobSkill": bridge, "SkillCooccurrence": co_sym.reset_index(drop=True), "SkillFamilyOverlap": overlap,
        "RemovedDuplicates": removed,
    }
    for name, t in files.items():
        t.to_csv(out / f"{name}.csv", index=False, encoding="utf-8-sig")
    log("T20", "Written: " + ", ".join(f"{k} ({len(v)})" for k, v in files.items()))

    # ---- T21 data profile json --------------------------------------------
    profile = {
        "rows_raw": int(before), "rows_clean": int(len(fact)), "duplicates_removed": int(before-len(fact)),
        "ai_share": float(fact.is_ai_related.mean()), "salary_coverage": float(fact.has_salary.mean()),
        "salary_valid_share": float(fact.salary_valid.mean()),
        "by_country": fact.groupby("country_key").agg(postings=("job_id","count"), ai_share=("is_ai_related","mean"), salary_cov=("has_salary","mean")).round(3).to_dict("index"),
        "median_salary_local_by_country_group": fact[fact.salary_valid].groupby(["country_key","ai_group"]).salary_avg.median().round(0).unstack().to_dict(),
        "skill_support": sup.rename(index=sk_meta.set_index("skill_key").skill).to_dict(),
    }
    (out / "data_profile.json").write_text(json.dumps(profile, indent=2, default=str))
    (out / "etl_log.txt").write_text("\n".join(LOG))
    log("T21", "data_profile.json + etl_log.txt written")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--input", default="ai_job_market_dataset.csv"); ap.add_argument("--out", default="data")
    a = ap.parse_args(); main(a.input, a.out)
