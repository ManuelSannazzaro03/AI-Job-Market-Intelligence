"""
Generates the PBIR report pages (JSON) for AI JOB MARKET INTELLIGENCE.
Output: <out>/definition/pages/pages.json + one folder per page with page.json and visuals/*/visual.json
Layout: 1280 x 720 (16:9), 16px margins, 12px gutters, dark theme applied via report theme.
"""
import json, hashlib, pathlib, sys

OUT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "pbir")
VC_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.7.0/schema.json"
PG_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json"
PAGES_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.0.0/schema.json"
M = "_Measures"
CYAN, VIOLET, EMERALD, AMBER, ROSE = "#22D3EE", "#8B5CF6", "#34D399", "#F59E0B", "#FB7185"
TXT, MUTED, CARD, BG = "#F8FAFC", "#94A3B8", "#151D30", "#0B1020"

_ids = {}
PREV = {}
_prev_root = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else None
if _prev_root and _prev_root.exists():
    for pdir in (_prev_root / "definition" / "pages").iterdir():
        if pdir.is_dir() and (pdir / "visuals").exists():
            vs = [json.load(open(v / "visual.json", encoding="utf-8")) for v in (pdir / "visuals").iterdir()]
            PREV[pdir.name] = [v["name"] for v in sorted(vs, key=lambda v: v["position"].get("z", 0))]
def hid(*parts):
    """deterministic 20-hex id"""
    return hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()[:20]

def lit(v):
    if isinstance(v, bool): return {"expr": {"Literal": {"Value": "true" if v else "false"}}}
    if isinstance(v, (int, float)): return {"expr": {"Literal": {"Value": f"{v}D" if isinstance(v, float) else f"{v}L"}}}
    return {"expr": {"Literal": {"Value": "'" + str(v).replace("'", "''") + "'"}}}
def color(c): return {"solid": {"color": lit(c)}}
def measure_expr(name): return {"expr": {"Measure": {"Expression": {"SourceRef": {"Entity": M}}, "Property": name}}}

def meas(name): return {"Measure": {"Expression": {"SourceRef": {"Entity": M}}, "Property": name}}
def col(entity, prop): return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}
def proj(field, active=False):
    if "Measure" in field:
        e, p = field["Measure"]["Expression"]["SourceRef"]["Entity"], field["Measure"]["Property"]
    else:
        e, p = field["Column"]["Expression"]["SourceRef"]["Entity"], field["Column"]["Property"]
    d = {"field": field, "queryRef": f"{e}.{p}", "nativeQueryRef": p}
    if active: d["active"] = True
    return d

# ---------- filters (semantic query format) ----------
def f_measure_ge(name, value, kind=2):
    """kind: 0 '=', 1 '>', 2 '>=', 3 '<', 4 '<='"""
    return {"name": hid("f", name, value, kind), "field": meas(name), "type": "Advanced",
            "filter": {"Version": 2, "From": [{"Name": "m", "Entity": M, "Type": 0}],
                       "Where": [{"Condition": {"Comparison": {"ComparisonKind": kind,
                                  "Left": {"Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": name}},
                                  "Right": {"Literal": {"Value": f"{value}L" if isinstance(value, int) else f"{value}D"}}}}}]}}
def f_col_in(entity, prop, values):
    return {"name": hid("f", entity, prop, *values), "field": col(entity, prop), "type": "Categorical",
            "filter": {"Version": 2, "From": [{"Name": "t", "Entity": entity, "Type": 0}],
                       "Where": [{"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": prop}}],
                                  "Values": [[{"Literal": {"Value": "'" + v + "'" if isinstance(v, str) else ("true" if v is True else "false" if v is False else f"{v}L")}}] for v in values]}}}]}}
def f_col_bool(entity, prop, value=True):
    return {"name": hid("f", entity, prop, value), "field": col(entity, prop), "type": "Categorical",
            "filter": {"Version": 2, "From": [{"Name": "t", "Entity": entity, "Type": 0}],
                       "Where": [{"Condition": {"Comparison": {"ComparisonKind": 0,
                                  "Left": {"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": prop}},
                                  "Right": {"Literal": {"Value": "true" if value else "false"}}}}}]}}

# ---------- visual builders ----------
class Page:
    def __init__(self, name, display, hidden=False, page_filters=None):
        self.name, self.display, self.hidden = name, display, hidden
        self.visuals, self.z, self.page_filters = [], 0, page_filters or []
    def add(self, vtype, x, y, w, h, roles=None, title=None, title_measure=None, objects=None, filters=None, sort=None, extra=None, show_title=True, container_objects=None):
        prev = PREV.get(self.name, [])
        vid = prev[len(self.visuals)] if len(self.visuals) < len(prev) else hid(self.name, "v2", len(self.visuals))
        v = {"visualType": vtype, "drillFilterOtherVisuals": True}
        if roles:
            qs = {}
            for role, fields in roles.items():
                qs[role] = {"projections": [proj(fl, active=(i == 0 and "Column" in fl)) for i, fl in enumerate(fields)]}
            v["query"] = {"queryState": qs}
            if sort:
                v["query"]["sortDefinition"] = {"sort": [{"field": s[0], "direction": s[1]} for s in sort], "isDefaultSort": True}
        if objects: v["objects"] = objects
        vco = {}
        if title or title_measure:
            t = {"show": lit(True)}
            t["text"] = title_measure if title_measure else lit(title)
            vco["title"] = [{"properties": t}]
        elif not show_title:
            vco["title"] = [{"properties": {"show": lit(False)}}]
        if container_objects: vco.update(container_objects)
        if vco: v["visualContainerObjects"] = vco
        if extra: v.update(extra)
        d = {"$schema": VC_SCHEMA, "name": vid, "position": {"x": x, "y": y, "z": self.z, "height": h, "width": w, "tabOrder": self.z}, "visual": v}
        if filters: d["filterConfig"] = {"filters": filters}
        self.z += 1
        self.visuals.append(d)
        return vid

    # convenience wrappers --------------------------------------------------
    def card(self, x, y, w, h, measure, label=None, size=22, accent=CYAN):
        objs = {"labels": [{"properties": {"fontSize": lit(size), "color": color(TXT)}}],
                "categoryLabels": [{"properties": {"show": lit(True), "color": color(MUTED), "fontSize": lit(9)}}]}
        return self.add("card", x, y, w, h, {"Values": [meas(measure)]}, objects=objs, show_title=False,
                        container_objects={"border": [{"properties": {"show": lit(True), "color": color(accent), "radius": lit(10)}}],
                                           "padding": [{"properties": {"top": lit(4), "bottom": lit(4), "left": lit(6), "right": lit(6)}}]})
    def textcard(self, x, y, w, h, measure, size=12):
        objs = {"labels": [{"properties": {"fontSize": lit(size), "color": color(TXT)}}],
                "categoryLabels": [{"properties": {"show": lit(False)}}], "wordWrap": [{"properties": {"show": lit(True)}}]}
        return self.add("card", x, y, w, h, {"Values": [meas(measure)]}, objects=objs, show_title=False,
                        container_objects={"padding": [{"properties": {"top": lit(4), "bottom": lit(4), "left": lit(10), "right": lit(10)}}]})
    def text(self, x, y, w, h, runs, align="left"):
        """runs: list of (text, size_pt, color, bold) ; each tuple becomes a paragraph"""
        paras = []
        for r in runs:
            t, size, c, bold = r
            paras.append({"textRuns": [{"value": t, "textStyle": {"fontSize": f"{size}pt", "color": c, "fontWeight": "bold" if bold else "normal", "fontFamily": "Segoe UI"}}], "horizontalTextAlignment": align})
        return self.add("textbox", x, y, w, h, objects={"general": [{"properties": {"paragraphs": paras}}]}, show_title=False)
    def slicer(self, x, y, w, h, entity, prop, header, mode="Dropdown", single=False, default=None):
        objs = {"data": [{"properties": {"mode": lit(mode)}}],
                "header": [{"properties": {"show": lit(True), "text": lit(header), "fontColor": color(MUTED), "textSize": lit(9)}}]}
        if single: objs["selection"] = [{"properties": {"singleSelect": lit(True)}}]
        flt = [f_col_in(entity, prop, [default])] if default is not None else None
        return self.add("slicer", x, y, w, h, {"Values": [col(entity, prop)]}, objects=objs, show_title=False, filters=flt,
                        container_objects={"padding": [{"properties": {"top": lit(4), "bottom": lit(4), "left": lit(8), "right": lit(8)}}]})
    def whatif(self, x, y, w, h, entity, prop, header, default):
        return self.slicer(x, y, w, h, entity, prop, header, mode="Single", single=True, default=default)
    def bar(self, x, y, w, h, cat, measures, title, series=None, vtype="clusteredBarChart", labels=True, filters=None, sort_by=None, legend=True, title_measure=None):
        roles = {"Category": [cat], "Y": [meas(m) for m in measures]}
        if series: roles["Series"] = [series]
        objs = {"labels": [{"properties": {"show": lit(labels), "color": color("#E2E8F0")}}],
                "categoryAxis": [{"properties": {"showAxisTitle": lit(False), "labelColor": color("#CBD5E1")}}],
                "valueAxis": [{"properties": {"showAxisTitle": lit(False), "labelColor": color("#CBD5E1"), "gridlineColor": color("#1F2A44")}}],
                "legend": [{"properties": {"show": lit(bool(series) and legend), "position": lit("Top"), "showTitle": lit(False), "labelColor": color("#CBD5E1")}}]}
        sort = [(meas(sort_by or measures[0]), "Descending")]
        return self.add(vtype, x, y, w, h, roles, title=title, title_measure=title_measure, objects=objs, filters=filters, sort=sort)
    def scatter(self, x, y, w, h, cat, xm, ym, title, series=None, size=None, filters=None):
        roles = {"Category": [cat], "X": [meas(xm)], "Y": [meas(ym)]}
        if series: roles["Series"] = [series]
        if size: roles["Size"] = [meas(size)]
        objs = {"categoryAxis": [{"properties": {"showAxisTitle": lit(True), "labelColor": color("#CBD5E1"), "titleColor": color(MUTED)}}],
                "valueAxis": [{"properties": {"showAxisTitle": lit(True), "labelColor": color("#CBD5E1"), "titleColor": color(MUTED), "gridlineColor": color("#1F2A44")}}],
                "legend": [{"properties": {"show": lit(bool(series)), "position": lit("Top"), "showTitle": lit(False), "labelColor": color("#CBD5E1")}}],
                "fillPoint": [{"properties": {"show": lit(True)}}]}
        return self.add("scatterChart", x, y, w, h, roles, title=title, objects=objs, filters=filters)
    def matrix(self, x, y, w, h, rows, cols, values, title, filters=None):
        roles = {"Rows": rows, "Values": [meas(m) for m in values]}
        if cols: roles["Columns"] = cols
        objs = {"grid": [{"properties": {"gridHorizontalColor": color("#1F2A44"), "gridVerticalColor": color("#1F2A44")}}],
                "columnHeaders": [{"properties": {"fontColor": color(MUTED), "backColor": color("#0F172A")}}],
                "rowHeaders": [{"properties": {"fontColor": color("#E2E8F0"), "backColor": color(CARD)}}],
                "values": [{"properties": {"fontColorPrimary": color("#E2E8F0"), "backColorPrimary": color(CARD), "fontColorSecondary": color("#E2E8F0"), "backColorSecondary": color("#121A2C")}}],
                "subTotals": [{"properties": {"rowSubtotals": lit(False), "columnSubtotals": lit(False)}}],
                "rowHeaders": [{"properties": {"fontColor": color("#E2E8F0"), "backColor": color(CARD), "stepped": lit(False)}}]}
        return self.add("pivotTable", x, y, w, h, roles, title=title, objects=objs, filters=filters)
    def table(self, x, y, w, h, fields, title, filters=None, sort=None):
        rows = [f for f in fields if "Column" in f]; vals = [f["Measure"]["Property"] for f in fields if "Measure" in f]
        vid = self.matrix(x, y, w, h, rows, [], vals, title, filters=filters)
        if sort: self.visuals[-1]["visual"]["query"]["sortDefinition"] = {"sort": [{"field": s_[0], "direction": s_[1]} for s_ in sort], "isDefaultSort": True}
        return vid
    def _table_unused(self, x, y, w, h, fields, title, filters=None, sort=None):
        objs = {"grid": [{"properties": {"gridHorizontalColor": color("#1F2A44")}}],
                "columnHeaders": [{"properties": {"fontColor": color(MUTED), "backColor": color("#0F172A")}}],
                "values": [{"properties": {"fontColorPrimary": color("#E2E8F0"), "backColorPrimary": color(CARD), "fontColorSecondary": color("#E2E8F0"), "backColorSecondary": color("#121A2C")}}],
                "total": [{"properties": {"totals": lit(False)}}]}
        return self.add("tableEx", x, y, w, h, {"Values": fields}, title=title, objects=objs, filters=filters, sort=sort)
    def nav(self, x=16, y=676, w=1248, h=40):
        return self.add("pageNavigator", x, y, w, h, show_title=False,
                        container_objects={"padding": [{"properties": {"top": lit(0), "bottom": lit(0), "left": lit(0), "right": lit(0)}}],
                                           "background": [{"properties": {"show": lit(False)}}], "border": [{"properties": {"show": lit(False)}}]})
    def header(self, title_measure, subtitle, caption):
        self.text(16, 10, 760, 46, [(caption, 8, CYAN, True)])
        self.add("card", 16, 26, 900, 44, {"Values": [meas(title_measure)]}, show_title=False,
                 objects={"labels": [{"properties": {"fontSize": lit(16), "color": color(TXT)}}], "categoryLabels": [{"properties": {"show": lit(False)}}]},
                 container_objects={"background": [{"properties": {"show": lit(False)}}], "border": [{"properties": {"show": lit(False)}}]})
        self.text(16, 68, 900, 22, [(subtitle, 9, MUTED, False)])

    def write(self, root):
        d = root / "definition" / "pages" / self.name; (d / "visuals").mkdir(parents=True, exist_ok=True)
        pj = {"$schema": PG_SCHEMA, "name": self.name, "displayName": self.display, "displayOption": "FitToPage", "height": 720, "width": 1280}
        if self.hidden: pj["visibility"] = "HiddenInViewMode"
        if self.page_filters: pj["filterConfig"] = {"filters": self.page_filters}
        (d / "page.json").write_text(json.dumps(pj, indent=2), encoding="utf-8")
        for v in self.visuals:
            vd = d / "visuals" / v["name"]; vd.mkdir(exist_ok=True)
            (vd / "visual.json").write_text(json.dumps(v, indent=2), encoding="utf-8")

# ============================================================================ PAGES (v2 — lean layout)
# Grid 1280x720: margins 16, gutter 12. Header 0-72 · KPI row 80-152 · content 164-664 · nav 676-712
import os
FIRST = os.environ.get("FIRST_PAGE_NAME")
pages = []
C = lambda e, p: col(e, p)
COUNTRY = C("DimCountry", "country_name"); FAMILY = C("DimJobFamily", "job_family"); AIG = C("FactJobPosting", "ai_group")
SKILL = C("DimSkill", "skill"); SKGROUP = C("DimSkill", "skill_group"); CATSHORT = C("DimCategory", "category_short")
MIN5 = f_measure_ge("Skill Postings", 5)
L, W2a, W2b, W3, X2, X3b, X3c = 16, 618, 618, 408, 646, 436, 856
R1, R2, H1, HF = 164, 420, 244, 500

def header(p, caption, title_measure):
    p.text(16, 6, 860, 20, [(caption, 8, CYAN, True)])
    p.add("card", 16, 26, 860, 44, {"Values": [meas(title_measure)]}, show_title=False,
          objects={"labels": [{"properties": {"fontSize": lit(16), "color": color(TXT)}}], "categoryLabels": [{"properties": {"show": lit(False)}}]},
          container_objects={"background": [{"properties": {"show": lit(False)}}], "border": [{"properties": {"show": lit(False)}}],
                             "padding": [{"properties": {"top": lit(0), "bottom": lit(0), "left": lit(0), "right": lit(0)}}]})
def kpis(p, items):
    n = len(items); w = (1248 - 12 * (n - 1)) // n
    for i, (m, acc) in enumerate(items):
        if m.endswith("Label") or m.startswith("Top Opportunity"):
            p.card(16 + i * (w + 12), 80, w, 72, m, accent=acc, size=16)
        else:
            p.card(16 + i * (w + 12), 80, w, 72, m, accent=acc, size=22)
def slicers(p, defs):
    x = 1264
    for (ent, prop, hdr, kw) in reversed(defs):
        x -= 150; p.slicer(x, 14, 150, 56, ent, prop, hdr, **kw); x -= 8
def newpage(i, display):
    name = FIRST if (i == 1 and FIRST) else hid("v2page", i)
    return Page(name, display)

# 1 EXECUTIVE OVERVIEW -------------------------------------------------------
p = newpage(1, "1 · Executive Overview")
header(p, "AI JOB MARKET INTELLIGENCE — THE ECONOMICS OF ARTIFICIAL INTELLIGENCE", "Title Executive")
slicers(p, [("DimCountry", "country_name", "Country", {})])
kpis(p, [("Total Job Postings", CYAN), ("AI Job Share %", VIOLET), ("Raw AI Salary Premium %", AMBER), ("Comparable-Role AI Salary Premium %", EMERALD)])
p.bar(L, R1, W3, H1, COUNTRY, ["Total Job Postings"], "Postings by country", series=AIG, vtype="clusteredColumnChart")
p.bar(X3b, R1, W3, H1, COUNTRY, ["Raw AI Salary Premium %", "Comparable-Role AI Salary Premium %"], "AI premium — raw vs like-for-like", vtype="clusteredColumnChart", sort_by="Raw AI Salary Premium %")
p.bar(X3c, R1, W3, H1, FAMILY, ["Salary Index Median"], "Salary Index by job family (1.00 = country median)")
p.bar(L, R2, W3, H1, SKILL, ["Skill Penetration %"], "Top skills (share of postings)", filters=[f_measure_ge("Skill Rank by Penetration", 8, 4)])
p.text(X3b, R2, 828, H1, [
    ("KEY FINDINGS", 9, CYAN, True),
    ("•  AI postings pay far more on paper (+112% UK, +207% US), but most of the gap is job mix: AI ads are engineering roles, traditional ads are customer-service and data-entry roles.", 10, "#E2E8F0", False),
    ("•  Comparing like with like (UK · IT Jobs, the only group with enough salaries on both sides) the premium falls to +4.5%.", 10, "#E2E8F0", False),
    ("•  Machine Learning is the most requested AI skill (38% of AI postings); Generative AI / LLM appears only in AI postings.", 10, "#E2E8F0", False),
    ("Snapshot Aug 2026 · 1,667 Adzuna postings · not representative of whole labour markets", 8, MUTED, False)])
p.nav(); pages.append(p)

# 2 SALARY INTELLIGENCE ------------------------------------------------------
p = newpage(2, "2 · Salary Intelligence")
header(p, "ANALYSIS A — DOES AI EXPERTISE COMMAND A SALARY PREMIUM?", "Title Salary")
slicers(p, [("DimCountry", "country_name", "Country", {"single": True, "default": "United Kingdom"}), ("FactJobPosting", "salary_source", "Salary source", {})])
kpis(p, [("Salary Median Label", CYAN), ("Salary Index AI", VIOLET), ("Salary Index Traditional", AMBER), ("Employer-Stated Salary %", EMERALD)])
p.bar(L, R1, W2a, H1, FAMILY, ["Salary Index Median"], "Salary Index by job family — AI vs Traditional", series=AIG)
p.bar(X2, R1, W2b, H1, C("FactJobPosting", "seniority"), ["Salary Index Median"], "Salary Index by seniority", series=AIG)
p.matrix(L, R2, W2a, H1, [CATSHORT], [], ["AI Job Postings", "Traditional Job Postings", "Salary Median AI (local)", "Salary Median Traditional (local)", "Raw AI Salary Premium %"],
         "Like-for-like check — Adzuna category (≥10 valid salaries)", filters=[f_measure_ge("Postings with Valid Salary", 10)])
p.bar(X2, R2, W2b, H1, AIG, ["Total Job Postings"], "Salary bands within country — AI vs Traditional", series=C("FactJobPosting", "salary_band_country"), vtype="hundredPercentStackedBarChart", labels=False,
      filters=[f_col_bool("FactJobPosting", "salary_valid", True)])
p.nav(); pages.append(p)

# 3 SKILLS LANDSCAPE ---------------------------------------------------------
p = newpage(3, "3 · Skills Landscape")
header(p, "ANALYSIS B — WHICH SKILLS ARE ASSOCIATED WITH THE GREATEST OPPORTUNITY?", "Title Skills")
slicers(p, [("DimCountry", "country_name", "Country", {}), ("FactJobPosting", "ai_group", "AI group", {})])
kpis(p, [("Postings with ≥1 Skill %", CYAN), ("Skills per Posting", VIOLET), ("Top Opportunity Skill", EMERALD)])
p.bar(L, R1, W2a, H1, SKILL, ["Skill Penetration AI %", "Skill Penetration Traditional %"], "Skill penetration — AI vs Traditional postings",
      filters=[f_measure_ge("Skill Rank by Penetration", 10, 4)], sort_by="Skill Penetration AI %")
p.scatter(X2, R1, W2b, H1, SKILL, "Skill Penetration %", "Skill Salary Differential %", "Demand × salary differential (bubble = valid salaries)", size="Skill Valid Salary Postings", filters=[MIN5])
p.matrix(L, R2, W2a, H1, [SKILL], [], ["Skill Postings", "Skill AI Affinity (pp)", "Skill Salary Differential %"], "Skill scorecard (≥5 postings)", filters=[MIN5])
p.matrix(X2, R2, W2b, H1, [SKILL], [COUNTRY], ["Skill Penetration %"], "Skill penetration by country", filters=[f_measure_ge("Skill Rank by Penetration", 10, 4)])
p.nav(); pages.append(p)

# 4 GLOBAL MARKET EXPLORER ---------------------------------------------------
p = newpage(4, "4 · Global Market Explorer")
header(p, "ANALYSIS C — UK · US · INDIA", "Title Market")
slicers(p, [("DimCountry", "country_name", "Country", {})])
kpis(p, [("Total Job Postings", CYAN), ("AI Job Share %", VIOLET), ("Distinct Hiring Companies", EMERALD), ("Top-5 Company Concentration %", AMBER)])
p.bar(L, R1, W2a, H1, COUNTRY, ["Total Job Postings"], "Job-family mix by country", series=FAMILY, vtype="hundredPercentStackedBarChart", labels=False)
p.bar(X2, R1, W2b, H1, COUNTRY, ["Salary Index Median"], "Salary Index by country — AI vs Traditional", series=AIG, vtype="clusteredColumnChart")
p.bar(L, R2, W2a, H1, C("DimCompany", "company_clean"), ["Total Job Postings"], "Most active hiring companies", series=AIG, filters=[f_measure_ge("Total Job Postings", 20)])
p.bar(X2, R2, W2b, H1, CATSHORT, ["Total Job Postings"], "Adzuna categories — AI vs Traditional", series=AIG, filters=[f_measure_ge("Total Job Postings", 20)])
p.nav(); pages.append(p)

# 5 AI WORKFORCE INTELLIGENCE ------------------------------------------------
p = newpage(5, "5 · AI Workforce Intelligence")
header(p, "ANALYSIS D — WORKFORCE TRANSFORMATION (structure of demand, not a time trend)", "Title Workforce")
slicers(p, [("DimCountry", "country_name", "Country", {})])
kpis(p, [("AI Job Postings", CYAN), ("Traditional Job Postings", AMBER), ("AI Demand Concentration (HHI)", VIOLET)])
p.bar(L, R1, W2a, H1, FAMILY, ["Total Job Postings"], "Job families — AI vs Traditional", series=AIG)
p.add("decompositionTreeVisual", X2, R1, W2b, HF, {"Analyze": [meas("AI Job Postings")], "ExplainBy": [COUNTRY, FAMILY, C("FactJobPosting", "seniority")]},
      title="Explore AI postings (click + to drill)", objects={"tree": [{"properties": {"effectiveBarsPerLevel": lit(5)}}]})
p.matrix(L, R2, W2a, H1, [SKILL], [AIG], ["Skill Postings"], "Skill overlap — postings mentioning each skill", filters=[MIN5])
p.nav(); pages.append(p)

# 6 STRATEGIC DECISION LAB ---------------------------------------------------
p = newpage(6, "6 · Strategic Decision Lab")
header(p, "ANALYSIS E — SKILL OPPORTUNITY INDEX (composite measure designed for this study)", "Title Decision Lab")
slicers(p, [("DimCountry", "country_name", "Country", {})])
for i, (t, p_, hdr, d) in enumerate([("WhatIf Weight Frequency", "Weight Frequency", "Weight · Frequency", 35), ("WhatIf Weight Salary", "Weight Salary", "Weight · Salary differential", 30),
                                     ("WhatIf Weight Diversification", "Weight Diversification", "Weight · Diversification", 20), ("WhatIf Weight Reliability", "Weight Reliability", "Weight · Reliability", 15)]):
    p.whatif(16 + i * 315, 80, 303, 72, t, p_, hdr, d)
p.bar(L, R1, W2a, HF, SKILL, ["Skill Opportunity Index"], "Skill Opportunity Index — ranking (0-100)", filters=[MIN5])
p.scatter(X2, R1, W2b, H1, SKILL, "Skill Opportunity Index", "Skill Salary Differential %", "Index vs salary differential", size="Skill Postings", filters=[MIN5])
p.matrix(X2, R2, W2b, H1, [SKILL], [], ["SOI Frequency Score", "SOI Salary Score", "SOI Diversification Score", "SOI Reliability Score", "Skill Opportunity Index"], "Index components (0-1)", filters=[MIN5])
p.nav(); pages.append(p)

# 7 METHODOLOGY --------------------------------------------------------------
p = newpage(7, "7 · Methodology")
p.text(16, 10, 1248, 36, [("METHODOLOGY & LIMITS", 14, TXT, True)])
p.text(16, 56, 610, 610, [
    ("DATA", 10, CYAN, True),
    ("Kaggle 'AI Job Market 2026' (Adzuna API, Aug 2026). 1,696 raw rows → 1,667 after removing re-posts (same title, company, location, description). UK 737 · US 742 · India 188.", 9, "#E2E8F0", False),
    ("Postings were collected with 5 keywords (artificial intelligence, automation, machine learning vs customer service, data entry): the AI/Traditional split follows the sampling design.", 9, "#E2E8F0", False),
    ("ETL", 10, CYAN, True),
    ("Python script (scripts/etl_ai_job_market.py, steps T01–T21): cleaning, duplicate rule, salary quality flags (missing, Adzuna-predicted, 3×IQR outliers), job family & seniority from titles, skill extraction by keyword on title + description, star schema with Job–Skill bridge.", 9, "#E2E8F0", False),
    ("LIMITS", 10, CYAN, True),
    ("Snapshot, not a time series · descriptions cut at 500 characters (skill shares are lower bounds) · 94% of US and 61% of UK salaries are Adzuna estimates · India has 16 valid salaries · associations, not causal effects.", 9, "#E2E8F0", False)])
p.text(654, 56, 610, 610, [
    ("KPI DEFINITIONS", 10, CYAN, True),
    ("Salary Index = salary ÷ median valid salary of the same country (1.00 = typical). Lets UK, US and India be compared without converting GBP, USD and INR.", 9, "#E2E8F0", False),
    ("Raw AI Salary Premium = median index of AI postings ÷ median of traditional postings − 1.", 9, "#E2E8F0", False),
    ("Comparable-Role Premium = same ratio inside country × Adzuna category groups with ≥10 valid salaries on both sides, weighted by the smaller side.", 9, "#E2E8F0", False),
    ("Skill Penetration = postings mentioning the skill ÷ postings in the selection. Skill Salary Differential = median index with the skill ÷ without − 1.", 9, "#E2E8F0", False),
    ("Skill Opportunity Index (0–100) = weighted average of Frequency, Salary differential, Diversification (country × family reach) and Reliability (valid salaries, capped at 50), each scaled 0–1. Default weights 35/30/20/15, editable on page 6.", 9, "#E2E8F0", False)])
p.nav(); pages.append(p)

for pg in pages: pg.write(OUT)
(OUT / "definition" / "pages" / "pages.json").write_text(json.dumps({"$schema": PAGES_SCHEMA, "pageOrder": [pg.name for pg in pages], "activePageName": pages[0].name}, indent=2), encoding="utf-8")
print("pages:", [(pg.display, pg.name, len(pg.visuals)) for pg in pages], "total visuals", sum(len(pg.visuals) for pg in pages))
