"""Series catalogue for the website.

Writes site/data/series.json: one entry per series with its metadata and its observations. The page computes
the views (y/y, q/q or m/m, q/q annualised, index 2019 = 100, 3-month average, change on a year earlier)
from the levels, so every chart can switch between them. Also keeps site/data/history.json (the day each
series' latest period first appeared, for "Recently updated") and writes site/data/calendar.json.

Called at the end of build.py with the computed datasets (contributions, sector index, public finances...).
"""
import csv
import datetime as dt
import json
import os
import re

from fetch import _get, eurostat
import osp

HERE = os.path.dirname(os.path.abspath(__file__))
NAMES = {"LT": "Lithuania", "LV": "Latvia", "EE": "Estonia", "EA21": "Euro area", "EA": "Euro area", "PL": "Poland"}
BALTIC = ["LT", "LV", "EE", "EA21"]
SINCE_M, SINCE_Q = "2000-01", "2000-Q1"

LEVEL_VIEWS = {"M": ["yoy", "pop", "ma:3", "index:2019", "level"], "Q": ["yoy", "pop", "pop_ann", "index:2019", "level"],
               "A": ["yoy", "level"]}
RATE_VIEWS = {"M": ["level", "ma:3", "yoy_diff"], "Q": ["level", "yoy_diff"], "A": ["level", "yoy_diff"]}


def _date(t):
    """Eurostat/OSP period -> ISO date of its first day."""
    if re.fullmatch(r"\d{4}-Q\d", t):
        return f"{t[:4]}-{(int(t[-1]) - 1) * 3 + 1:02d}-01"
    if re.fullmatch(r"\d{4}-\d{2}", t):
        return f"{t}-01"
    if re.fullmatch(r"\d{4}", t):
        return f"{t}-01-01"
    m = re.fullmatch(r"(\d{4})K(\d)", t)  # OSP quarters
    if m:
        return f"{m.group(1)}-{(int(m.group(2)) - 1) * 3 + 1:02d}-01"
    m = re.fullmatch(r"(\d{4})M(\d{2})", t)
    if m:
        return f"{m.group(1)}-{m.group(2)}-01"
    raise ValueError(t)


class Catalogue:
    def __init__(self):
        self.series = {}

    def add(self, sid, *, title, freq, kind, unit, data, source, ref, url=None, notes="", geo="LT", concept=None,
            default_view=None, overrides=None, views=None):
        data = sorted((d, round(float(v), 4)) for d, v in data if v is not None)
        if not data:
            print(f"  (no data for {sid})")
            return
        if views is None:
            views = LEVEL_VIEWS[freq] if kind == "level" else RATE_VIEWS[freq] if kind == "rate" else ["level"]
        self.series[sid] = {
            "id": sid, "concept": concept or sid.split(".")[0], "geo": geo, "geo_name": NAMES.get(geo, geo), "title": title,
            "freq": freq, "kind": kind, "unit": unit, "views": views, "default_view": default_view or views[0],
            "source": source, "ref": ref, "url": url, "notes": notes,
            "data": [[d, v] for d, v in data], "overrides": overrides or {},
        }

    def eurostat(self, sid, dataset, title, freq, kind, unit_label, notes="", geos=("LT",), concept=None, default_view=None,
                 since=None, overrides=None, **filters):
        geo_param = ["EA" if g == "EA21" and dataset.startswith("prc_hicp") else g for g in geos]
        rows, meta = eurostat(dataset, geo=list(geo_param), sinceTimePeriod=since or (SINCE_Q if freq == "Q" else SINCE_M if freq == "M" else "2000"), **filters)
        for g in geos:
            code = "EA" if g == "EA21" and dataset.startswith("prc_hicp") else g
            pts = [(_date(r["time"]), r["value"]) for r in rows if r["geo"] == code]
            ov = {}
            for view, (ds2, f2) in (overrides or {}).items():
                r2, _ = eurostat(ds2, geo=code, sinceTimePeriod=since or SINCE_M, **f2)
                ov[view] = sorted([_date(r["time"]), round(r["value"], 4)] for r in r2)
            url = re.sub(r"&geo=[^&]+", "", meta["url"]) + "&geo=" + code
            self.add(f"{sid}.{g}", title=title, freq=freq, kind=kind, unit=unit_label, data=pts, source="Eurostat", ref=dataset,
                     url=url, notes=notes, geo=g,
                     concept=concept or sid, default_view=default_view, overrides=ov)

    def from_rows(self, sid, rows, field, title, freq, kind, unit, source, ref, notes="", geo="LT", concept=None,
                  default_view=None, key=None):
        pts = [(r["date"] if "date" in r else f"{r['year']}-01-01", r.get(field)) for r in rows if key is None or key(r)]
        self.add(sid, title=title, freq=freq, kind=kind, unit=unit, data=pts, source=source, ref=ref, notes=notes, geo=geo,
                 concept=concept, default_view=default_view)


# ----------------------------------------------------------------------------- raw series
def _es(c, sid, dataset, title, freq, kind, unit_label, notes, geos, default_view, filters, overrides=None, since=None):
    c.eurostat(sid, dataset, title, freq, kind, unit_label, notes, geos=geos, default_view=default_view,
               overrides=overrides, since=since, **filters)


def add_raw(c):
    sa = "Seasonally and calendar adjusted."
    _es(c, "gdp_real", "namq_10_gdp", "Real GDP", "Q", "level", "EUR million, chain-linked volumes (2020)",
        sa + " The latest quarter is often the flash estimate (GDP only, no components).", BALTIC, "yoy",
        {"unit": "CLV20_MEUR", "s_adj": "SCA", "na_item": "B1GQ"})
    _es(c, "gdp_nominal", "namq_10_gdp", "Nominal GDP", "Q", "level", "EUR million, current prices", sa, ["LT"], "yoy",
        {"unit": "CP_MEUR", "s_adj": "SCA", "na_item": "B1GQ"})
    for sid, title, item in [("consumption_real", "Household consumption", "P31_S14_S15"),
                             ("government_real", "Government consumption", "P3_S13"),
                             ("investment_real", "Gross fixed capital formation", "P51G"),
                             ("exports_real", "Exports of goods and services", "P6"),
                             ("imports_real", "Imports of goods and services", "P7")]:
        _es(c, sid, "namq_10_gdp", title + ", real", "Q", "level", "EUR million, chain-linked volumes (2020)", sa, ["LT"],
            "yoy", {"unit": "CLV20_MEUR", "s_adj": "SCA", "na_item": item})
    _es(c, "gdp_deflator", "namq_10_gdp", "GDP deflator", "Q", "level", "Index, 2020 = 100", sa, ["LT", "EA21"], "yoy",
        {"unit": "PD20_EUR", "s_adj": "SCA", "na_item": "B1GQ"})
    # activity and sentiment
    _es(c, "industrial_production", "sts_inpr_m", "Industrial production", "M", "level", "Index, 2021 = 100",
        sa + " Mining, manufacturing and energy (B-D).", ["LT", "EA21"], "yoy",
        {"nace_r2": "B-D", "indic_bt": "PRD", "unit": "I21", "s_adj": "SCA"})
    _es(c, "retail_trade", "sts_trtu_m", "Retail trade volume", "M", "level", "Index, 2021 = 100",
        sa + " Retail trade except motor vehicles (G47).", ["LT", "EA21"], "yoy",
        {"nace_r2": "G47", "indic_bt": "VOL_SLS", "unit": "I21", "s_adj": "SCA"})
    _es(c, "construction", "sts_copr_q", "Construction output", "Q", "level", "Index, 2021 = 100", sa, ["LT"], "yoy",
        {"nace_r2": "F", "indic_bt": "PRD", "unit": "I21", "s_adj": "SCA"}, since="2005-Q1")
    _es(c, "esi", "ei_bssi_m_r2", "Economic sentiment indicator", "M", "rate", "Index, long-term average = 100",
        "European Commission business and consumer surveys, seasonally adjusted.", BALTIC, "level",
        {"indic": "BS-ESI-I", "s_adj": "SA"})
    for sid, title, ind, geos in [("consumer_confidence", "Consumer confidence", "BS-CSMCI-BAL", ["LT", "EA21"]),
                                  ("industry_confidence", "Industry confidence", "BS-ICI-BAL", ["LT"]),
                                  ("services_confidence", "Services confidence", "BS-SCI-BAL", ["LT"]),
                                  ("retail_confidence", "Retail confidence", "BS-RCI-BAL", ["LT"]),
                                  ("construction_confidence", "Construction confidence", "BS-CCI-BAL", ["LT"])]:
        _es(c, sid, "ei_bssi_m_r2", title, "M", "rate", "Balance, %",
            "European Commission business and consumer surveys, seasonally adjusted.", geos, "level", {"indic": ind, "s_adj": "SA"})
    # labour market
    _es(c, "unemp_rate", "une_rt_m", "Unemployment rate", "M", "rate", "% of labour force",
        "Ages 15-74, seasonally adjusted.", BALTIC, "level", {"s_adj": "SA", "unit": "PC_ACT", "sex": "T", "age": "TOTAL"})
    _es(c, "youth_unemp_rate", "une_rt_m", "Youth unemployment rate (under 25)", "M", "rate", "% of labour force",
        "Seasonally adjusted.", ["LT", "EA21"], "level", {"s_adj": "SA", "unit": "PC_ACT", "sex": "T", "age": "Y_LT25"})
    _es(c, "unemp_rate_q", "une_rt_q", "Unemployment rate (quarterly, LFS)", "Q", "rate", "% of labour force",
        "Ages 15-74, seasonally adjusted.", ["LT"], "level", {"s_adj": "SA", "unit": "PC_ACT", "sex": "T", "age": "Y15-74"})
    _es(c, "unemployed_q", "une_rt_q", "Unemployed persons", "Q", "level", "Thousand persons",
        "Ages 15-74, seasonally adjusted.", ["LT"], "level", {"s_adj": "SA", "unit": "THS_PER", "sex": "T", "age": "Y15-74"})
    _es(c, "emp_rate", "lfsi_emp_q", "Employment rate (20-64)", "Q", "rate", "% of population aged 20-64",
        "Labour force survey, seasonally adjusted.", BALTIC, "level",
        {"indic_em": "EMP_LFS", "age": "Y20-64", "sex": "T", "unit": "PC_POP", "s_adj": "SA"})
    _es(c, "act_rate", "lfsi_emp_q", "Activity rate (20-64)", "Q", "rate", "% of population aged 20-64",
        "Labour force survey, seasonally adjusted.", ["LT"], "level",
        {"indic_em": "ACT", "age": "Y20-64", "sex": "T", "unit": "PC_POP", "s_adj": "SA"})
    _es(c, "jvr", "jvs_q_r21", "Job vacancy rate", "Q", "rate", "% of occupied and vacant posts",
        "Industry, construction and services (B-T), not seasonally adjusted.", BALTIC, "level",
        {"nace_r2_1": "B-T", "sizeclas": "TOTAL", "indic_em": "JVR", "s_adj": "NSA"}, since="2008-Q1")
    _es(c, "vacancies", "jvs_q_r21", "Job vacancies", "Q", "level", "Number of vacancies",
        "Industry, construction and services (B-T), not seasonally adjusted.", ["LT"], "level",
        {"nace_r2_1": "B-T", "sizeclas": "TOTAL", "indic_em": "JOBVAC", "s_adj": "NSA"}, since="2008-Q1")
    _es(c, "employment", "namq_10_pe", "Employment (national accounts)", "Q", "level", "Thousand persons",
        "Domestic concept, " + sa.lower(), ["LT", "EA21"], "yoy", {"unit": "THS_PER", "s_adj": "SCA", "na_item": "EMP_DC"})
    _es(c, "lci", "lc_lci_r2_q", "Labour cost index, wages and salaries", "Q", "level", "Index, 2020 = 100",
        "Business economy and services (B-S), " + sa.lower(), ["LT", "EA21"], "yoy",
        {"nace_r2": "B-S", "lcstruct": "D11", "unit": "I20", "s_adj": "SCA"})
    # inflation: index levels, with Eurostat's own annual rates for the y/y view
    for sid, title, code, geos in [("hicp", "HICP", "TOTAL", BALTIC),
                                   ("hicp_core", "Core HICP (excl. energy, food, alcohol, tobacco)", "TOT_X_NRG_FOOD", ["LT", "EA21"]),
                                   ("hicp_services", "HICP services", "SERV", ["LT", "EA21"]),
                                   ("hicp_goods", "HICP non-energy industrial goods", "IGD_NNRG", ["LT"]),
                                   ("hicp_food", "HICP food, alcohol and tobacco", "FOOD", ["LT"]),
                                   ("hicp_energy", "HICP energy", "NRG", ["LT"])]:
        _es(c, sid, "prc_hicp_minr", title, "M", "level", "Index, 2025 = 100",
            "Not seasonally adjusted; the y/y view uses Eurostat's published annual rates.", geos, "yoy",
            {"unit": "I25", "coicop18": code},
            overrides={"yoy": ("prc_hicp_minr", {"unit": "RCH_A", "coicop18": code})}, since="2005-01")


def add_osp(c):
    def table(flow):
        d, url = osp.fetch_table(flow)
        dims = d["structure"]["dimensions"]["observation"]
        ids = [x["id"] for x in dims]
        vals = [[v["id"] for v in x["values"]] for x in dims]
        for key, arr in d["dataSets"][0]["observations"].items():
            v = arr[0] if isinstance(arr, list) else arr
            if v is None:
                continue
            idx = [int(k) for k in key.split(":")]
            idx = idx[len(idx) - len(ids):]
            yield {ids[j]: vals[j][idx[j]] for j in range(len(ids))}, float(v), url

    pts, url = [], None
    for k, v, url in table("S3R0050_M3060322"):
        if k["darboM3060321"] == "bruto" and k["savivaldybesRegdb"] == "00" and k["Ekon_sektoriusM3061118"] == "0in" and k["Lytis"] == "0":
            pts.append((_date(k["LAIKOTARPIS"]), v))
    c.add("wages.LT", title="Average gross monthly earnings", freq="Q", kind="level", unit="EUR", data=pts,
          source="Statistics Lithuania", ref="S3R0050_M3060322", url=url, default_view="yoy",
          notes="Whole economy including sole proprietorships; not seasonally adjusted.", concept="wages")
    m = {"0ex": [], "1": [], "2ex": []}
    for k, v, url in table("S10R026_M3060315_3"):
        if k["darboM3060321"] == "bruto" and k["Ekon_sektorM2040906"] in m:
            m[k["Ekon_sektorM2040906"]].append((_date(k["LAIKOTARPIS"]), v))
    for code, sid, title in [("0ex", "wages_m.LT", "Gross monthly earnings (experimental)"),
                             ("1", "wages_m_public.LT", "Gross monthly earnings, public sector (experimental)"),
                             ("2ex", "wages_m_private.LT", "Gross monthly earnings, private sector (experimental)")]:
        c.add(sid, title=title, freq="M", kind="level", unit="EUR", data=m[code], source="Statistics Lithuania",
              ref="S10R026_M3060315_3", url=url, default_view="yoy", concept=sid.split(".")[0],
              notes="Experimental statistics; excludes sole proprietorships; not seasonally adjusted.",
              views=["yoy", "ma:3", "level"])
    pts = []
    for k, v, url in table("S10R022_M3060216_2"):
        if k["EVRK2.1M4010240_1"] == "TOTAL" and k["darbuotojuSKM2020201"] == "total":
            pts.append((_date(k["LAIKOTARPIS"]), v))
    c.add("vacancies_m.LT", title="Job vacancies, monthly (experimental)", freq="M", kind="level", unit="Number of vacancies",
          data=pts, source="Statistics Lithuania", ref="S10R022_M3060216_2", url=url, default_view="level",
          notes="Experimental statistics; all activities and enterprise sizes; not seasonally adjusted.",
          views=["level", "ma:3", "yoy"], concept="vacancies_m")


def add_derived(c):
    s = c.series
    # real wages: nominal earnings deflated by the quarterly average HICP
    if "wages.LT" in s and "hicp.LT" in s:
        h = {}
        for d, v in s["hicp.LT"]["data"]:
            q = f"{d[:4]}-{(int(d[5:7]) - 1) // 3 * 3 + 1:02d}-01"
            h.setdefault(q, []).append(v)
        h = {q: sum(v) / 3 for q, v in h.items() if len(v) == 3}
        pts = [(d, v / h[d] * 100) for d, v in s["wages.LT"]["data"] if d in h]
        c.add("real_wages.LT", title="Real average gross earnings", freq="Q", kind="level", unit="EUR at 2025 prices",
              data=pts, source="Statistics Lithuania; Eurostat", ref="S3R0050_M3060322 / prc_hicp_minr",
              notes="Average gross monthly earnings deflated by the quarterly average HICP.", default_view="yoy",
              concept="real_wages")
    if "vacancies.LT" in s and "unemployed_q.LT" in s:
        u = dict(s["unemployed_q.LT"]["data"])
        pts = [(d, v / (u[d] * 1000)) for d, v in s["vacancies.LT"]["data"] if d in u and u[d]]
        c.add("vu_ratio.LT", title="Vacancies per unemployed person", freq="Q", kind="rate", unit="Ratio", data=pts,
              source="Eurostat", ref="jvs_q_r21 / une_rt_q", notes="Job vacancies (B-T, NSA) / unemployed persons (SA).",
              concept="vu_ratio", views=["level", "yoy_diff"])


def add_contrib_qq(c):
    items = {"B1GQ": "total", "P31_S14_S15": "hh", "P3_S13": "gov", "P51G": "inv", "P52_P53": "stocks", "P6": "x", "P7": "m"}
    for unit, tag in [("CON_PPCH_PRE", "qq"), ("CON_PPCH_SM", "yy")]:
        rows, meta = eurostat("namq_10_gdp", geo="LT", unit=unit, s_adj="SCA", na_item=list(items), sinceTimePeriod="2005-Q1")
        by = {}
        for r in rows:
            by.setdefault(items[r["na_item"]], {})[_date(r["time"])] = r["value"]
        tot = by.get("total", {})
        parts = ["hh", "gov", "inv", "stocks", "x", "m"]
        nx = {d: by["x"][d] + by["m"][d] for d in by.get("x", {}) if d in by.get("m", {})}
        resid = {d: tot[d] - sum(by[p][d] for p in parts) for d in tot if all(d in by.get(p, {}) for p in parts)}
        stocks = {d: by["stocks"][d] + resid.get(d, 0) for d in by.get("stocks", {})}
        label = "q/q" if tag == "qq" else "y/y"
        for key, data, title in [("total", tot, "GDP growth"), ("hh", by.get("hh", {}), "Households"),
                                 ("gov", by.get("gov", {}), "Government"), ("inv", by.get("inv", {}), "Fixed investment"),
                                 ("nx", nx, "Net exports"), ("stocks", stocks, "Inventories and residual")]:
            c.add(f"gdp_contrib_{tag}_{key}.LT", title=f"{title} ({label})", freq="Q", kind="growth",
                  unit="%" if key == "total" else "pp", data=list(data.items()), source="Eurostat", ref="namq_10_gdp",
                  url=meta["url"], concept=f"gdp_contrib_{tag}_{key}",
                  notes=f"Contributions to real GDP growth, {label}, Eurostat ({unit}). Inventories include the "
                        "difference between GDP growth and the sum of published contributions.")


PERIODS = {"q": "q/q", "y": "y/y", "a": "calendar year", "c": "since 2019 Q4"}
SECTOR_NAMES = {"T": "Whole economy", "O": "Open sector (agriculture and manufacturing)", "K": "Closed sector (rest of the economy)"}


def add_decomp(c):
    """GDP growth by industry and income, GDP deflator, consumption deflator, sector productivity and unit labour costs."""
    import decomp
    sources = []
    res, lv, _ = decomp.compute(sources)
    ref_gdp = "namq_10_gdp / namq_10_a10"

    def put(prefix, key, period, title, unit, ref, notes):
        d, freq = res[key]
        for k, v in d.items():
            c.add(f"{prefix}_{k}_{period}.LT", title=f"{title(k)} ({PERIODS[period]})", freq=freq, kind="growth",
                  unit="%" if k.endswith("total") else unit, data=[(_date(t), x) for t, x in v.items()], source="Eurostat",
                  ref=ref, notes=notes, concept=f"{prefix}_{k}_{period}")

    prod = {"industry": "Industry (B-E)", "construction": "Construction (F)", "trade": "Trade, transport, hospitality (G-I)",
            "business": "ICT, finance, real estate, business services (J-N)", "public": "Public administration, education, health (O-Q)",
            "other": "Agriculture and other services (A, R-U)", "taxes": "Net taxes on products", "resid": "Chain-linking residual",
            "comp": "Compensation of employees", "gos": "Operating surplus and mixed income", "taxes_inc": "Net taxes on production and imports"}
    for p in "qya":
        d, freq = res[("gdp_parts", p)]
        for k, v in d.items():
            pre, _, item = k.partition("_")
            if pre in ("nom", "real"):
                sid, title, unit = f"gdp_{pre}_growth_{p}.LT", f"{'Nominal' if pre == 'nom' else 'Real'} GDP growth", "%"
            else:
                kind = "prod" if pre in ("pn", "pr") else "inc"
                name = prod["taxes_inc" if kind == "inc" and item == "taxes" else item]
                sid = f"gdp_{kind}_{pre}_{item}_{p}.LT"
                title, unit = f"{name} ({'real' if pre in ('pr', 'ir') else 'nominal'})", "pp"
            c.add(sid, title=f"{title}, {PERIODS[p]}", freq=freq, kind="growth", unit=unit, data=[(_date(t), x) for t, x in v.items()],
                  source="Eurostat", ref=ref_gdp, concept=sid.split(".")[0],
                  notes="Contributions to GDP growth. Industries: real = nominal share of GDP in the base period x volume growth of "
                        "value added; the chain-linking residual is what is left to real GDP growth. Incomes: real = each income "
                        "deflated by the GDP deflator. Calendar years use annual sums of seasonally adjusted quarters.")

    for p in "qya":
        put("defl", ("deflator", p), p, lambda k: {
            "total": "GDP deflator", "add_ulc": "Unit labour costs", "add_up": "Unit profits", "add_uts": "Unit taxes",
            "add_resid": "Statistical discrepancy", "mult_ulc": "Unit labour costs", "mult_markup": "Markup",
            "mult_tax": "Net indirect taxes"}[k], "pp", "namq_10_gdp / namq_10_pe",
            "Additive: GDP deflator = ULC + unit profits + unit taxes, each per unit of real GDP; contributions are changes in "
            "each unit item divided by the deflator in the base period. Unit labour costs = compensation of employees x "
            "employment / employees (self-employed paid as employees); unit profits = operating surplus and mixed income less "
            "that imputed self-employed labour income. Multiplicative: GDP deflator = ULC (per unit of real value added) x markup "
            "(value-added deflator / ULC) x net indirect taxes (GDP deflator / value-added deflator); log contributions scaled "
            "to the deflator change.")
    for p in "qyac":
        put("cdef", ("cdef", p), p, lambda k: {
            "total": "Household consumption deflator", "bol_labour": "Unit labour", "bol_surplus": "Unit surplus",
            "bol_taxes": "Unit net taxes", "bol_trade": "Import and export prices", "bol_other": "Other prices and weights",
            "hask_labour": "Labour price (compensation per hour)", "hask_capital": "Capital price (surplus per unit of capital)",
            "hask_productivity": "Productivity (TFP proxy, minus)", "hask_taxes": "Unit net taxes",
            "hask_trade": "Terms of trade (relative prices)", "hask_other": "Other relative prices and residuals"}[k], "pp",
            "namq_10_gdp / namq_10_a10_e / nama_10_nfa_st",
            "As in Lithuania_Inflation_Decompositions: Bank of Lithuania equation (4) with base-period weights (income-side unit "
            "costs scaled by GDP / consumption, plus import, export, government, investment and NPISH prices); Haskel-style: "
            "labour price (compensation per hour), capital price (surplus per unit of net capital stock), productivity (TFP "
            "proxy), unit taxes, relative prices against the GDP deflator. Capital stock: Eurostat net stock to 2019, then "
            "perpetual inventory with the 2015-2019 average depreciation rate.")
    for s in ["T", "O", "K"]:
        for p in "qya":
            put(f"ulcd_{s}", (f"ulc_{s}", p), p, lambda k: {
                "pers_total": "Unit labour costs (per person)", "pers_wages": "Compensation per employee",
                "pers_prod": "Productivity per person (minus)", "hours_total": "Unit labour costs (per hour)",
                "hours_wages": "Compensation per hour", "hours_prod": "Productivity per hour (minus)",
                "share_total": "Unit labour costs", "share_ls": "Labour share", "share_price": "Value-added prices"}[k], "pp",
                "namq_10_a10 / namq_10_a10_e",
                "ULC = compensation per employee / real value added per person employed (or per hour). Open sector = agriculture "
                "(A) and manufacturing (C); closed sector = the rest of the economy (total less A and C). Labour share = "
                "compensation x employment / employees / nominal value added. Log contributions scaled to the ULC change.")
    lv_meta = {
        "unit_p": ("GDP deflator", "EUR per EUR 100 of real GDP (2020 prices)"),
        "unit_ulc": ("Unit labour costs", "EUR per EUR 100 of real GDP (2020 prices)"),
        "unit_up": ("Unit profits", "EUR per EUR 100 of real GDP (2020 prices)"),
        "unit_uts": ("Unit taxes", "EUR per EUR 100 of real GDP (2020 prices)"),
        "unit_markup": ("Markup (value-added deflator / ULC)", "ratio x 100"),
    }
    for s, n in SECTOR_NAMES.items():
        lv_meta.update({
            f"prod_pers_{s}": (f"Real value added per person employed, {n}", "EUR thousand a year, 2020 prices"),
            f"prod_hours_{s}": (f"Real value added per hour worked, {n}", "EUR per hour, 2020 prices"),
            f"comp_pers_{s}": (f"Compensation per employee, {n}", "EUR a month"),
            f"comp_hours_{s}": (f"Compensation per hour, {n}", "EUR per hour"),
            f"ulc_pers_{s}": (f"Unit labour costs per person, {n}", "ratio x 100"),
            f"ulc_hours_{s}": (f"Unit labour costs per hour, {n}", "ratio x 100"),
            f"ls_{s}": (f"Adjusted labour share, {n}", "% of value added"),
        })
    views = ["level", "index:2019", "ma:4", "yoy", "yoy4"]
    for k, (title, unit) in lv_meta.items():
        c.add(f"{k}.LT", title=title, freq="Q", kind="level", unit=unit, data=[(_date(t), x) for t, x in lv[k].items()],
              source="Eurostat", ref="namq_10_gdp / namq_10_a10 / namq_10_a10_e", concept=k, views=views,
              notes="Seasonally and calendar adjusted national accounts. Open sector = agriculture (A) and manufacturing (C); "
                    "closed sector = total less A and C.")
    # household consumption deflator, for comparison with the HICP
    rows, m = eurostat("namq_10_gdp", geo="LT", unit=["CP_MEUR", "CLV20_MEUR"], s_adj="SCA", na_item="P31_S14", sinceTimePeriod="1995-Q1")
    cp = {r["time"]: r["value"] for r in rows if r["unit"] == "CP_MEUR"}
    cv = {r["time"]: r["value"] for r in rows if r["unit"] == "CLV20_MEUR"}
    c.add("cons_deflator.LT", title="Household consumption deflator", freq="Q", kind="level", unit="Index, 2020 = 100",
          data=[(_date(t), cp[t] / cv[t] * 100) for t in cp if t in cv], source="Eurostat", ref="namq_10_gdp", url=m["url"],
          concept="cons_deflator", views=["yoy", "pop", "level"])


def add_contrib_annual(c):
    items = {"B1GQ": "total", "P31_S14_S15": "hh", "P3_S13": "gov", "P51G": "inv", "P52_P53": "stocks", "P6": "x", "P7": "m"}
    rows, meta = eurostat("nama_10_gdp", geo="LT", unit="CON_PPCH_PRE", na_item=list(items), sinceTimePeriod="1996")
    by = {}
    for r in rows:
        by.setdefault(items[r["na_item"]], {})[_date(r["time"])] = r["value"]
    parts = ["hh", "gov", "inv", "stocks", "x", "m"]
    tot = by.get("total", {})
    nx = {d: by["x"][d] + by["m"][d] for d in by.get("x", {}) if d in by.get("m", {})}
    resid = {d: tot[d] - sum(by[p][d] for p in parts) for d in tot if all(d in by.get(p, {}) for p in parts)}
    stocks = {d: by["stocks"][d] + resid.get(d, 0) for d in by.get("stocks", {})}
    for key, data, title in [("total", tot, "GDP growth"), ("hh", by.get("hh", {}), "Households"),
                             ("gov", by.get("gov", {}), "Government"), ("inv", by.get("inv", {}), "Fixed investment"),
                             ("nx", nx, "Net exports"), ("stocks", stocks, "Inventories and residual")]:
        c.add(f"gdp_contrib_a_{key}.LT", title=f"{title} (calendar year)", freq="A", kind="growth",
              unit="%" if key == "total" else "pp", data=list(data.items()), source="Eurostat", ref="nama_10_gdp",
              url=meta["url"], concept=f"gdp_contrib_a_{key}",
              notes="Contributions to real GDP growth, calendar years, Eurostat annual accounts (CON_PPCH_PRE).")


def add_computed(c, ds):
    """Datasets computed in build.py, carried over as series (already transformed: shown as computed)."""
    q = ds["gdp_q"]
    c.from_rows("productivity_yy.LT", q, "productivity_yy", "Labour productivity (real GDP per person employed)", "Q",
                "growth", "% change, y/y", "Eurostat", "namq_10_lp_ulc")
    h = ds["hicp_m"]
    for k, n in [("c_food", "Food, alcohol, tobacco"), ("c_energy", "Energy"), ("c_goods", "Non-energy goods"), ("c_services", "Services")]:
        c.from_rows(f"hicp_contrib_{k[2:]}.LT", h, k, n, "M", "growth", "pp", "Eurostat", "prc_hicp_minr / prc_hicp_iw",
                    notes="Approximate: annual item weight x annual rate of the component.")
    c.from_rows("hicp_yy.LT", h, "headline", "HICP inflation, y/y", "M", "growth", "%", "Eurostat", "prc_hicp_minr")
    lq = ds["labour_q"]
    c.from_rows("cpe_yy.LT", lq, "comp_per_employee_yy", "Compensation per employee, nominal", "Q", "growth", "% change, y/y",
                "Eurostat", "namq_10_a10 / namq_10_a10_e", concept="cpe_yy")
    c.from_rows("cpe_real_yy.LT", lq, "comp_per_employee_real_yy", "Compensation per employee, real", "Q", "growth",
                "% change, y/y", "Eurostat", "namq_10_a10 / prc_hicp_minr", concept="cpe_real_yy",
                notes="Deflated by the quarterly average HICP.")
    sec = ds["sectors_m"]
    for k, n in [("trade", "Trade (retail and wholesale)"), ("manufacturing", "Manufacturing (excl. refined petroleum)"),
                 ("construction", "Construction (in Lithuania and abroad)"), ("services", "Market services")]:
        c.from_rows(f"sector_{k}.LT", sec, k, n, "M", "level", "Index, 2019 = 100", "Statistics Lithuania",
                    "osp.stat.gov.lt monthly tables", concept=f"sector_{k}", default_view="level",
                    notes="Seasonally and working-day adjusted volumes; branch 2021 values x adjusted volume index, summed by "
                          "sector and chain-linked (method of the Reali_ekonomika workbook).")
        c.series.get(f"sector_{k}.LT", {}).update(views=["level", "yoy", "pop", "ma:3"])
    fq = ds["fiscal_q"]
    c.from_rows("gov_balance_4q.LT", fq, "balance_4q", "General government balance, last four quarters", "Q", "rate",
                "% of GDP", "Eurostat", "gov_10q_ggnfa / namq_10_gdp")
    c.from_rows("gov_debt_q.LT", fq, "debt", "General government debt", "Q", "rate", "% of GDP", "Eurostat", "gov_10q_ggdebt")
    fa = ds["fiscal_a"]
    for g in ["LT", "LV", "EE", "PL", "EA21"]:
        for f, n, concept in [("balance", "General government balance", "gov_balance_a"), ("debt", "General government debt", "gov_debt_a"),
                              ("defence", "Defence expenditure", "defence")]:
            c.from_rows(f"{concept}.{g}", fa, f, n, "A", "rate", "% of GDP", "Eurostat",
                        "gov_10a_exp" if f == "defence" else "gov_10dd_edpt1", geo=g, concept=concept,
                        key=lambda r, g=g: r["geo"] == g)
    ex = ds["external_q"]
    c.from_rows("current_account_4q.LT", ex, "current_account_4q", "Current account, last four quarters", "Q", "rate",
                "% of GDP", "Eurostat", "bop_c6_q / namq_10_gdp")
    c.from_rows("goods_services_4q.LT", ex, "goods_services_4q", "Goods and services balance, last four quarters", "Q",
                "rate", "% of GDP", "Eurostat", "bop_c6_q / namq_10_gdp")


# ----------------------------------------------------------------------------- history, status, calendar
def stamp(c, out_dir, today):
    path = os.path.join(out_dir, "history.json")
    try:
        hist = json.load(open(path, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        hist = {}
    for sid, s in c.series.items():
        last = s["data"][-1][0]
        h = hist.get(sid)
        if not h or h.get("last") != last:
            hist[sid] = {"last": last, "since": today if h else None}
        s["new_data_since"] = hist[sid]["since"]
        s["last_date"] = last
        # delayed: the latest observation is older than usual
        age = (dt.date.fromisoformat(today) - dt.date.fromisoformat(last)).days
        s["stale"] = age > {"M": 150, "Q": 300, "A": 1200}[s["freq"]]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(hist, f, ensure_ascii=False, indent=0, sort_keys=True)


CAL_MATCH = [  # Eurostat release title (start) -> section, our title
    ("Flash estimate inflation", "inflation", "HICP flash estimate (euro area countries)"),
    ("Inflation", "inflation", "HICP inflation (EU countries)"),
    ("Flash estimate euro area GDP", "growth", "GDP flash estimate (euro area)"),
    ("GDP and employment", "growth", "GDP and employment (EU countries)"),
    ("GDP main aggregates", "growth", "GDP and components (EU countries)"),
    ("Unemployment", "labour", "Unemployment (EU countries)"),
    ("Industrial production", "activity", "Industrial production (EU countries)"),
    ("Retail trade", "activity", "Retail trade volume (EU countries)"),
    ("Production in construction", "activity", "Construction output (EU countries)"),
    ("Services production", "activity", "Services production (EU countries)"),
    ("Job vacancy", "labour", "Job vacancies (EU countries)"),
    ("Labour cost index", "wages", "Labour cost index (EU countries)"),
    ("Hourly labour costs", "wages", "Labour cost index (EU countries)"),
    ("EU labour market", "labour", "Labour force survey (EU countries)"),
    ("Government deficit", "fiscal", "Government deficit and debt (EU countries)"),
    ("Quarterly government debt", "fiscal", "Quarterly government debt (EU countries)"),
    ("Quarterly government finance", "fiscal", "Quarterly government finance (EU countries)"),
    ("Current account", "external", "Current account (EU countries)"),
    ("Labour productivity", "growth", "Labour productivity (EU countries)"),
]


def calendar(today):
    events, errors = [], []
    try:
        raw = _get("https://ec.europa.eu/eurostat/o/calendars/eventsIcal?theme=0&category=0", max_age_h=12).decode("utf-8", "ignore")
        raw = raw.replace("\r\n ", "").replace("\n ", "")
        horizon = (dt.date.fromisoformat(today) + dt.timedelta(days=45)).isoformat()
        seen = set()
        for blk in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", raw, re.S):
            f = {}
            for line in blk.strip().splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    f[k.split(";")[0]] = v.strip()
            d = f.get("DTSTART", "")[:8]
            if len(d) != 8:
                continue
            date = f"{d[:4]}-{d[4:6]}-{d[6:]}"
            if not (today <= date <= horizon):
                continue
            summ = f.get("SUMMARY", "").replace("\\,", ",")
            for start, section, title in CAL_MATCH:
                if summ.lower().startswith(start.lower()):
                    if (date, title) not in seen:
                        seen.add((date, title))
                        events.append({"date": date, "title": title, "section": section, "source": "Eurostat",
                                       "url": "https://ec.europa.eu/eurostat/news/release-calendar"})
                    break
    except Exception as e:  # noqa: BLE001
        errors.append(f"Eurostat release calendar: {e}")
    path = os.path.join(HERE, "calendar_lt.csv")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r.get("date", "") >= today and r.get("title"):
                    events.append({"date": r["date"], "time": r.get("time") or None, "title": r["title"],
                                   "section": r.get("section") or "", "period": r.get("period") or None,
                                   "source": "Statistics Lithuania", "url": "https://osp.stat.gov.lt/informacijos-skelbimo-kalendoriai"})
    events.sort(key=lambda e: (e["date"], e.get("time") or "", e["title"]))
    return {"events": events, "errors": errors}


VIEW_FIX = {
    "wages.LT": ["yoy", "level"], "real_wages.LT": ["yoy", "level"], "vacancies.LT": ["level", "yoy"],
    **{f"{h}.{g}": ["yoy", "pop", "level"] for h in ["hicp", "hicp_core", "hicp_services", "hicp_goods", "hicp_food", "hicp_energy"]
       for g in ["LT", "LV", "EE", "EA21"]},
}


def build(out_dir, datasets):
    today = dt.date.today().isoformat()
    c = Catalogue()
    add_raw(c)
    add_osp(c)
    add_derived(c)
    add_contrib_qq(c)
    add_contrib_annual(c)
    add_computed(c, datasets)
    add_decomp(c)
    # views that make sense for series that are not seasonally adjusted
    for sid, views in VIEW_FIX.items():
        if sid in c.series:
            c.series[sid]["views"] = views
            if c.series[sid]["default_view"] not in views:
                c.series[sid]["default_view"] = views[0]
    stamp(c, out_dir, today)
    payload = {"generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "today": today,
               "series": list(c.series.values())}
    with open(os.path.join(out_dir, "series.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    cal = calendar(today)
    with open(os.path.join(out_dir, "calendar.json"), "w", encoding="utf-8") as f:
        json.dump(cal, f, ensure_ascii=False, indent=1)
    print(f"wrote series.json: {len(c.series)} series; calendar.json: {len(cal['events'])} events")
