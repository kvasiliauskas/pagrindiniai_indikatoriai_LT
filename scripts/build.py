"""Lithuania Econvitals: build the dashboard datasets from official sources.

Pulls Eurostat (JSON-stat API) and ECB Data Portal series, computes the derived
figures shown on the page (growth rates, contributions, rolling sums, a simple
Taylor rule) and writes one JSON file per dataset to ../out/.

Run:  python3 build.py
"""
import datetime as dt
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch import eurostat, ecb  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
# Output folder: python3 build.py --out site/data   (default: ../site/data)
_args = sys.argv[1:]
OUT = os.path.abspath(_args[_args.index("--out") + 1]) if "--out" in _args else os.path.join(HERE, "..", "site", "data")
EMBED_CODE = "--embed-code" in _args  # copy the source code into each JSON file (used by the Claude dashboard)
os.makedirs(OUT, exist_ok=True)
START_Q, START_M, START_Y = "2015-Q1", "2015-01", "2015"
PEERS = ["LT", "LV", "EE", "PL", "EA21"]
PEER_NAMES = {"LT": "Lithuania", "LV": "Latvia", "EE": "Estonia", "PL": "Poland", "EA21": "Euro area", "EA": "Euro area",
              "DE": "Germany", "FR": "France", "IT": "Italy", "EL": "Greece"}
YIELD_GEOS = ["LT", "LV", "EE", "DE", "FR", "IT", "EL"]
SOURCES = []  # (label, url, updated)


# ---------------------------------------------------------------- helpers
def es(dataset, **f):
    rows, meta = eurostat(dataset, **f)
    SOURCES.append((f"Eurostat {dataset}", meta["url"], meta["updated"]))
    return rows


def series(rows, **match):
    """Pick rows matching dims -> {time: value}."""
    out = {}
    for r in rows:
        if all(r.get(k) == v for k, v in match.items()):
            out[r["time"]] = r["value"]
    return out


def ecb_s(flow, key, start="2014-01"):
    s, meta = ecb(flow, key, start)
    SOURCES.append((f"ECB {flow}.{key}", meta["url"], None))
    return s


def rnd(x, n=1):
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return None
    return round(float(x), n)


def q_date(q):  # 2026-Q3 -> 2026-07-01
    y, n = q.split("-Q")
    return f"{y}-{(int(n) - 1) * 3 + 1:02d}-01"


def m_date(m):
    return f"{m}-01"


def q_label(q):
    y, n = q.split("-Q")
    return f"Q{n} {y}"


def m_label(m):
    d = dt.date(int(m[:4]), int(m[5:7]), 1)
    return d.strftime("%b %Y")


def prev_q(q, k=1):
    y, n = q.split("-Q")
    i = int(y) * 4 + int(n) - 1 - k
    return f"{i // 4}-Q{i % 4 + 1}"


def prev_m(m, k=1):
    i = int(m[:4]) * 12 + int(m[5:7]) - 1 - k
    return f"{i // 12}-{i % 12 + 1:02d}"


def yoy(s, t, lag):
    a, b = s.get(t), s.get(lag)
    if a is None or b in (None, 0):
        return None
    return (a / b - 1) * 100


def quarters(since=START_Q, until=None):
    out, q = [], since
    until = until or "2030-Q4"
    while q <= until:
        out.append(q)
        y, n = q.split("-Q")
        i = int(y) * 4 + int(n)
        q = f"{i // 4}-Q{i % 4 + 1}"
    return out


def m_to_q(m):
    return f"{m[:4]}-Q{(int(m[5:7]) - 1) // 3 + 1}"


def q_avg(ms):
    acc = {}
    for m, v in ms.items():
        acc.setdefault(m_to_q(m), []).append(v)
    return {q: sum(v) / len(v) for q, v in acc.items() if len(v) == 3}


def hp_filter(y, lam=1600.0):
    n = len(y)
    d = np.zeros((n - 2, n))
    for i in range(n - 2):
        d[i, i:i + 3] = [1, -2, 1]
    trend = np.linalg.solve(np.eye(n) + lam * d.T @ d, np.asarray(y))
    return trend


def write(name, rows, title, notes, code_meta=None):
    code_meta = EMBED_CODE if code_meta is None else code_meta
    meta = [{"label": "Built", "value": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")},
            {"label": "What it holds", "value": title},
            {"label": "Method", "value": notes}]
    srcs = [s for s in SOURCES if s[0] in USED.get(name, [])] or []
    if srcs:
        meta.append({"label": "Source calls", "value": "\n".join(f"{a} (updated {c or 'n/a'}): {b}" for a, b, c in srcs)})
    if code_meta:
        with open(os.path.abspath(__file__), encoding="utf-8") as f:
            meta.append({"label": "build.py", "value": f.read(), "type": "code", "lang": "python"})
        with open(os.path.join(HERE, "fetch.py"), encoding="utf-8") as f:
            meta.append({"label": "fetch.py", "value": f.read(), "type": "code", "lang": "python"})
    with open(os.path.join(OUT, f"{name}.json"), "w", encoding="utf-8") as f:
        json.dump({"rows": rows, "meta": meta}, f, ensure_ascii=False, allow_nan=False)
    print(f"wrote {name}: {len(rows)} rows")


USED = {}


def track(name):
    """Record which source calls feed which dataset (calls made since last mark)."""
    USED.setdefault(name, [])
    USED[name] += [s[0] for s in SOURCES[track.mark:]]
    track.mark = len(SOURCES)


track.mark = 0


# ---------------------------------------------------------------- GDP
def build_gdp():
    items = ["B1GQ", "P31_S14_S15", "P3_S13", "P51G", "P52_P53", "P6", "P7"]
    con = es("namq_10_gdp", geo="LT", unit="CON_PPCH_SM", s_adj="SCA", na_item=items, sinceTimePeriod=START_Q)
    qq = series(es("namq_10_gdp", geo="LT", unit="CLV_PCH_PRE", s_adj="SCA", na_item="B1GQ", sinceTimePeriod=START_Q))
    yy = series(es("namq_10_gdp", geo="LT", unit="CLV_PCH_SM", s_adj="SCA", na_item="B1GQ", sinceTimePeriod=START_Q))
    lvl = series(es("namq_10_gdp", geo="LT", unit="CLV20_MEUR", s_adj="SCA", na_item="B1GQ", sinceTimePeriod="2000-Q1"))
    lp = series(es("namq_10_lp_ulc", geo="LT", unit="PCH_SM", s_adj="SCA", na_item="RLPR_PER", sinceTimePeriod=START_Q))
    emp = series(es("namq_10_pe", geo="LT", unit="PCH_SM_PER", s_adj="SCA", na_item="EMP_DC", sinceTimePeriod=START_Q))
    track("gdp_q")
    c = {i: series(con, na_item=i) for i in items}
    base19 = sum(lvl[f"2019-Q{k}"] for k in range(1, 5)) / 4
    rows = []
    for q in quarters():
        if q not in yy and q not in qq:
            continue
        ch = {k: c[k].get(q) for k in items}
        parts = [ch["P31_S14_S15"], ch["P3_S13"], ch["P51G"], ch["P52_P53"], ch["P6"], ch["P7"]]
        nx = None if ch["P6"] is None or ch["P7"] is None else ch["P6"] + ch["P7"]
        disc = None
        if None not in parts and ch["B1GQ"] is not None:
            disc = ch["B1GQ"] - sum(parts)
        inv = None if ch["P52_P53"] is None else ch["P52_P53"] + (disc or 0)
        rows.append({
            "period": q, "label": q_label(q), "date": q_date(q),
            "gdp_qq": rnd(qq.get(q)), "gdp_yy": rnd(yy.get(q)),
            "gdp_index_2019": rnd(lvl[q] / base19 * 100) if q in lvl else None,
            "c_households": rnd(ch["P31_S14_S15"]), "c_government": rnd(ch["P3_S13"]),
            "c_investment": rnd(ch["P51G"]), "c_inventories": rnd(inv), "c_net_exports": rnd(nx),
            "c_exports": rnd(ch["P6"]), "c_imports": rnd(ch["P7"]),
            "productivity_yy": rnd(lp.get(q)), "employment_yy": rnd(emp.get(q)),
        })
    write("gdp_q", rows, "Lithuania real GDP, quarterly, seasonally and calendar adjusted",
          "q/q and y/y growth of chain-linked volumes (CLV_PCH_PRE, CLV_PCH_SM). Contributions to y/y growth are Eurostat's "
          "CON_PPCH_SM. Net exports = exports + imports contributions (imports enter with a negative sign). 'Inventories' also "
          "absorbs the gap between GDP growth and the sum of published contributions (chain-linking residual). Productivity = "
          "real GDP per person employed; employment = domestic concept. Index: average 2019 = 100.")
    return rows, lvl



# ---------------------------------------------------------------- GDP: production and income approach
PROD_GROUPS = [  # key, label, NACE codes in namq_10_a10
    ("industry", "Industry (B-E)", ["B-E"]),
    ("construction", "Construction (F)", ["F"]),
    ("trade", "Trade, transport, hospitality (G-I)", ["G-I"]),
    ("business", "ICT, finance, real estate, business services (J-N)", ["J", "K", "L", "M_N"]),
    ("public", "Public administration, education, health (O-Q)", ["O-Q"]),
    ("other", "Agriculture and other services (A, R-U)", ["A", "R-U"]),
]
INCOME_ITEMS = [("comp", "Compensation of employees", "D1"),
                ("gos", "Gross operating surplus and mixed income", "B2A3G"),
                ("taxes", "Net taxes on production and imports", "D2X3")]


def build_gdp_parts():
    nace = sorted({c for _, _, cs in PROD_GROUPS for c in cs})
    a10 = es("namq_10_a10", geo="LT", unit=["CP_MEUR", "CLV20_MEUR"], s_adj="SCA", na_item="B1G", nace_r2=nace,
             sinceTimePeriod="2013-Q1")
    g = es("namq_10_gdp", geo="LT", unit=["CP_MEUR", "CLV20_MEUR"], s_adj="SCA",
           na_item=["B1GQ", "D21X31", "D1", "B2A3G", "D2X3"], sinceTimePeriod="2013-Q1")
    track("gdp_parts_q")
    cp = lambda item, **k: series(g, unit="CP_MEUR", na_item=item)
    clv = lambda item: series(g, unit="CLV20_MEUR", na_item=item)
    gdp_cp, gdp_clv = cp("B1GQ"), clv("B1GQ")
    # production side: groups of industries + net taxes on products
    parts_cp, parts_clv = {}, {}
    for key, _, codes in PROD_GROUPS:
        sc = [series(a10, unit="CP_MEUR", nace_r2=c) for c in codes]
        sv = [series(a10, unit="CLV20_MEUR", nace_r2=c) for c in codes]
        qs = set.intersection(*[set(x) for x in sc])
        parts_cp[key] = {q: sum(x[q] for x in sc) for q in qs}
        # volumes of a group: chain-linked volumes are not additive, so the group's volume growth is the
        # nominal-weighted (previous year) average of its industries' volume growth (see below)
        parts_clv[key] = sv
    taxes_cp, taxes_clv = cp("D21X31"), clv("D21X31")
    inc_cp = {k: cp(item) for k, _, item in INCOME_ITEMS}
    rows = []
    for q in quarters():
        q4 = prev_q(q, 4)
        if q not in gdp_cp or q4 not in gdp_cp:
            continue
        rec = {"period": q, "label": q_label(q), "date": q_date(q)}
        G0, G1 = gdp_cp[q4], gdp_cp[q]
        rec["gdp_nom_yy"] = rnd((G1 / G0 - 1) * 100)
        rec["gdp_real_yy"] = rnd((gdp_clv[q] / gdp_clv[q4] - 1) * 100) if q in gdp_clv and q4 in gdp_clv else None
        defl = None
        if q in gdp_clv and q4 in gdp_clv:
            defl = (G1 / gdp_clv[q]) / (G0 / gdp_clv[q4]) - 1
            rec["deflator_yy"] = rnd(defl * 100)
        # production approach
        ok_p = all(q in parts_cp[k] and q4 in parts_cp[k] for k, _, _ in PROD_GROUPS) and q in taxes_cp and q4 in taxes_cp
        if ok_p:
            real_sum = 0.0
            for key, _, codes in PROD_GROUPS:
                rec[f"pn_{key}"] = rnd((parts_cp[key][q] - parts_cp[key][q4]) / G0 * 100, 2)
                contrib = 0.0
                for c, sv in zip(codes, parts_clv[key]):
                    w = series(a10, unit="CP_MEUR", nace_r2=c)[q4] / G0
                    contrib += w * (sv[q] / sv[q4] - 1) * 100
                rec[f"pr_{key}"] = rnd(contrib, 2)
                real_sum += contrib
            rec["pn_taxes"] = rnd((taxes_cp[q] - taxes_cp[q4]) / G0 * 100, 2)
            tr = taxes_cp[q4] / G0 * (taxes_clv[q] / taxes_clv[q4] - 1) * 100
            rec["pr_taxes"] = rnd(tr, 2)
            real_sum += tr
            if rec["gdp_real_yy"] is not None:
                rec["pr_resid"] = rnd((gdp_clv[q] / gdp_clv[q4] - 1) * 100 - real_sum, 2)
        # income approach (nominal is exact; real = each component deflated by the GDP deflator)
        if all(q in inc_cp[k] and q4 in inc_cp[k] for k, _, _ in INCOME_ITEMS):
            for k, _, _ in INCOME_ITEMS:
                x0, x1 = inc_cp[k][q4], inc_cp[k][q]
                rec[f"in_{k}"] = rnd((x1 - x0) / G0 * 100, 2)
                if defl is not None:
                    rec[f"ir_{k}"] = rnd(x0 / G0 * ((x1 / x0) / (1 + defl) - 1) * 100, 2)
        rows.append(rec)
    write("gdp_parts_q", rows,
          "Contributions to annual GDP growth by the production and income approaches, real and nominal, quarterly",
          "Eurostat namq_10_a10 (gross value added by industry) and namq_10_gdp (GDP, taxes less subsidies on products, "
          "compensation of employees, gross operating surplus and mixed income, taxes less subsidies on production and "
          "imports), seasonally and calendar adjusted. Nominal contributions (pn_, in_) = change of the component over four "
          "quarters / GDP four quarters earlier; they add up to nominal GDP growth. Real production-side contributions (pr_) "
          "= the component's nominal share of GDP four quarters earlier x its own volume growth; because chain-linked "
          "volumes are not additive, pr_resid is what is left to real GDP growth. Real income-side contributions (ir_) = "
          "each income component deflated by the GDP deflator, so they add up exactly to real GDP growth; there is no "
          "separate volume measure of income components.")
    return rows

# ---------------------------------------------------------------- labour & wages
def build_labour_m():
    rows_lt = es("une_rt_m", geo="LT", s_adj="SA", unit="PC_ACT", sex="T", age=["TOTAL", "Y_LT25"], sinceTimePeriod=START_M)
    rows_ea = es("une_rt_m", geo="EA21", s_adj="SA", unit="PC_ACT", sex="T", age="TOTAL", sinceTimePeriod=START_M)
    track("labour_m")
    u, y, ea = series(rows_lt, age="TOTAL"), series(rows_lt, age="Y_LT25"), series(rows_ea, age="TOTAL")
    rows = [{"period": m, "label": m_label(m), "date": m_date(m), "unemployment": rnd(u[m]),
             "youth_unemployment": rnd(y.get(m)), "ea_unemployment": rnd(ea.get(m))} for m in sorted(u)]
    write("labour_m", rows, "Unemployment rate, monthly, seasonally adjusted (% of labour force, 15-74)",
          "Eurostat une_rt_m, SA, total and under-25; euro area (EA21) for comparison.")
    return rows


def build_labour_q(hicp_idx_q):
    jv = es("jvs_q_r21", geo="LT", nace_r2_1="B-T", sizeclas="TOTAL", indic_em="JVR", sinceTimePeriod=START_Q)
    jvr = series(jv, s_adj="NSA")
    jv_old = series(es("jvs_q_nace2", geo="LT", nace_r2="B-S", sizeclas="TOTAL", indic_em="JOBRATE", s_adj="NSA", sinceTimePeriod=START_Q))
    lci = series(es("lc_lci_r2_q", geo="LT", nace_r2="B-S", lcstruct="D11", unit="PCH_SM", s_adj="SCA", sinceTimePeriod=START_Q))
    comp = series(es("namq_10_a10", geo="LT", unit="CP_MEUR", s_adj="SCA", na_item="D1", nace_r2="TOTAL", sinceTimePeriod="2014-Q1"))
    sal = series(es("namq_10_a10_e", geo="LT", unit="THS_PER", s_adj="SCA", na_item="SAL_DC", nace_r2="TOTAL", sinceTimePeriod="2014-Q1"))
    track("labour_q")
    cpe = {q: comp[q] / sal[q] for q in comp if q in sal and sal[q]}
    rows = []
    for q in quarters():
        if q not in lci and q not in cpe and q not in jvr:
            continue
        cpe_yy = yoy(cpe, q, prev_q(q, 4))
        infl = yoy(hicp_idx_q, q, prev_q(q, 4))
        real = None if cpe_yy is None or infl is None else ((1 + cpe_yy / 100) / (1 + infl / 100) - 1) * 100
        lci_real = None if lci.get(q) is None or infl is None else ((1 + lci[q] / 100) / (1 + infl / 100) - 1) * 100
        rows.append({"period": q, "label": q_label(q), "date": q_date(q),
                     "vacancy_rate": rnd(jvr.get(q, jv_old.get(q))),
                     "wages_lci_yy": rnd(lci.get(q)), "wages_lci_real_yy": rnd(lci_real),
                     "comp_per_employee_yy": rnd(cpe_yy), "comp_per_employee_real_yy": rnd(real),
                     "hicp_yy_q": rnd(infl)})
    write("labour_q", rows, "Vacancies and wages, quarterly",
          "Job vacancy rate: Eurostat jvs_q_r21 (NACE Rev. 2.1, B-T, all sizes, not seasonally adjusted), earlier "
          "quarters filled from jvs_q_nace2 (B-S). Wages: labour cost index, wages and salaries (D11), business economy and "
          "services B-S, SCA, y/y. Compensation per employee = national-accounts compensation of employees (D1, current prices, "
          "SCA) / employees (domestic concept, SCA), y/y. Real = deflated by the quarterly average HICP, y/y.")
    return rows


# ---------------------------------------------------------------- inflation
HICP_ITEMS = ["TOTAL", "TOT_X_NRG_FOOD", "SERV", "IGD_NNRG", "NRG", "FOOD"]


def build_hicp():
    r = es("prc_hicp_minr", geo=["LT", "EA"], unit=["RCH_A", "I25"], coicop18=HICP_ITEMS, sinceTimePeriod="2014-01")
    w = es("prc_hicp_iw", geo="LT", coicop18=["FOOD", "NRG", "IGD_NNRG", "SERV"], sinceTimePeriod="2014")
    track("hicp_m")
    lt = {i: series(r, geo="LT", unit="RCH_A", coicop18=i) for i in HICP_ITEMS}
    ea = {i: series(r, geo="EA", unit="RCH_A", coicop18=i) for i in ["TOTAL", "TOT_X_NRG_FOOD"]}
    idx = series(r, geo="LT", unit="I25", coicop18="TOTAL")
    wt = {i: series(w, coicop18=i) for i in ["FOOD", "NRG", "IGD_NNRG", "SERV"]}
    rows = []
    for m in sorted(lt["TOTAL"]):
        if m < START_M:
            continue
        y = m[:4]
        ctr = {}
        for i, key in [("FOOD", "c_food"), ("NRG", "c_energy"), ("IGD_NNRG", "c_goods"), ("SERV", "c_services")]:
            wv, rv = wt[i].get(y), lt[i].get(m)
            ctr[key] = None if wv is None or rv is None else wv / 1000 * rv
        rows.append({"period": m, "label": m_label(m), "date": m_date(m),
                     "headline": rnd(lt["TOTAL"].get(m)), "core": rnd(lt["TOT_X_NRG_FOOD"].get(m)),
                     "services": rnd(lt["SERV"].get(m)), "goods_ne": rnd(lt["IGD_NNRG"].get(m)),
                     "energy": rnd(lt["NRG"].get(m)), "food": rnd(lt["FOOD"].get(m)),
                     "ea_headline": rnd(ea["TOTAL"].get(m)), "ea_core": rnd(ea["TOT_X_NRG_FOOD"].get(m)),
                     **{k: rnd(v, 2) for k, v in ctr.items()}})
    write("hicp_m", rows, "HICP inflation, Lithuania and euro area, annual rate of change, monthly",
          "Eurostat prc_hicp_minr (ECOICOP ver.2). Core = overall index excluding energy, food, alcohol and tobacco. Food "
          "includes alcohol and tobacco. Contributions (pp) are approximate: the component's annual HICP item weight (per "
          "mille, prc_hicp_iw) times its annual rate; they need not sum exactly to headline.")
    return rows, idx


# ---------------------------------------------------------------- financial
def month_end(daily):
    out = {}
    for d, v in daily:
        out[d[:7]] = v
    return out


def build_rates():
    dfr = month_end(ecb_s("FM", "D.U2.EUR.4F.KR.DFR.LEV", "2014-01-01"))
    e3 = dict(ecb_s("FM", "M.U2.EUR.RT.MM.EURIBOR3MD_.HSTA"))
    e6 = dict(ecb_s("FM", "M.U2.EUR.RT.MM.EURIBOR6MD_.HSTA"))
    mort = dict(ecb_s("MIR", "M.LT.B.A2C.A.R.A.2250.EUR.N"))
    nfc = dict(ecb_s("MIR", "M.LT.B.A2A.A.R.A.2240.EUR.N"))
    dep = dict(ecb_s("MIR", "M.LT.B.L22.F.R.A.2250.EUR.N"))
    hl = dict(ecb_s("BSI", "M.LT.N.A.A22.A.I.U2.2250.Z01.A"))
    nl = dict(ecb_s("BSI", "M.LT.N.A.A20.A.I.U2.2240.Z01.A"))
    hd = dict(ecb_s("BSI", "M.LT.N.A.L20.A.I.U2.2250.Z01.A"))
    y = es("irt_lt_mcby_m", geo="DE", sinceTimePeriod=START_M)
    track("rates_m")
    yde = series(y, geo="DE")
    # fill DFR for months with no change event
    months, m = [], START_M
    last = max(list(e3) + list(yde))
    while m <= last:
        months.append(m)
        m = prev_m(m, -1)
    rows, cur = [], None
    first_dfr = sorted(dfr)
    for m in months:
        if m in dfr:
            cur = dfr[m]
        elif cur is None:
            prior = [k for k in first_dfr if k <= m]
            cur = dfr[prior[-1]] if prior else None
        rows.append({"period": m, "label": m_label(m), "date": m_date(m),
                     "dfr": rnd(cur, 2), "euribor3m": rnd(e3.get(m), 2), "euribor6m": rnd(e6.get(m), 2),
                     "de10y": rnd(yde.get(m), 2),
                     "mortgage_rate": rnd(mort.get(m), 2), "nfc_rate": rnd(nfc.get(m), 2),
                     "deposit_rate": rnd(dep.get(m), 2),
                     "housing_loans_yy": rnd(hl.get(m)), "nfc_loans_yy": rnd(nl.get(m)),
                     "household_deposits_yy": rnd(hd.get(m))})
    write("rates_m", rows, "Rates, yields and bank credit, monthly",
          "ECB deposit facility rate (end of month), Euribor monthly averages, German 10-year benchmark yield (Eurostat "
          "irt_lt_mcby_m). The cross-country 10-year yields are in the yields_m dataset. Bank rates: ECB MIR new "
          "business, Lithuania (housing loans, loans to non-financial corporations, household deposits up to 1 year). "
          "Credit growth: ECB BSI annual growth rates, adjusted for reclassifications.")
    return rows


def build_housing():
    h = es("prc_hpi_q", geo="LT", purchase=["TOTAL", "DW_NEW", "DW_EXST"], unit="RCH_A", sinceTimePeriod=START_Q)
    track("housing_q")
    t, n, e = series(h, purchase="TOTAL"), series(h, purchase="DW_NEW"), series(h, purchase="DW_EXST")
    rows = [{"period": q, "label": q_label(q), "date": q_date(q), "hpi_yy": rnd(t[q]),
             "hpi_new_yy": rnd(n.get(q)), "hpi_existing_yy": rnd(e.get(q))} for q in sorted(t)]
    write("housing_q", rows, "House prices, Lithuania, annual rate of change, quarterly",
          "Eurostat prc_hpi_q, all dwellings, new and existing.")
    return rows



# ---------------------------------------------------------------- long-term yields
def build_yields():
    y = es("irt_lt_mcby_m", geo=YIELD_GEOS, sinceTimePeriod=START_M)
    track("yields_m")
    s = {g: series(y, geo=g) for g in YIELD_GEOS}
    months = sorted(set().union(*[set(v) for v in s.values()]))
    rows = []
    for m in months:
        rec = {"period": m, "label": m_label(m), "date": m_date(m)}
        de = s["DE"].get(m)
        for g in YIELD_GEOS:
            v = s[g].get(m)
            rec[g] = rnd(v, 2)
            if g != "DE":
                rec[f"sp_{g}"] = None if v is None or de is None else rnd((v - de) * 100, 0)
        rows.append(rec)
    write("yields_m", rows, "10-year government bond yields for EMU convergence purposes, monthly averages, %",
          "Eurostat irt_lt_mcby_m (EMU convergence criterion series), monthly. Spreads over Germany in basis points. "
          "Lithuania's series has been 2.88% in every month since November 2022 (same in the ECB's IRS dataset): it is "
          "shown as published but does not reflect market moves since then.")
    latest = []
    for g in YIELD_GEOS:
        ms = sorted(s[g])
        if not ms:
            continue
        m = ms[-1]
        v = s[g][m]
        a = s[g].get(prev_m(m, 12))
        same = 0
        for k in reversed(ms[:-1]):
            if s[g][k] != v:
                break
            same += 1
        de = s["DE"].get(m)
        latest.append({"geo": g, "country": PEER_NAMES[g], "period": m_label(m), "yield": rnd(v, 2),
                       "spread_bp": None if g == "DE" or de is None else rnd((v - de) * 100, 0),
                       "change_12m_bp": None if a is None else rnd((v - a) * 100, 0),
                       "months_unchanged": same})
    write("yields_latest", latest, "Latest 10-year convergence yields, spreads over Germany and 12-month change",
          "Latest month of irt_lt_mcby_m. months_unchanged = consecutive earlier months with exactly the same value "
          "(a sign the series is not being repriced).")
    return rows, latest

# ---------------------------------------------------------------- Taylor rule
R_STAR, PI_STAR = 0.5, 2.0


def build_taylor(lvl_lt, dfr_rows):
    ea_lvl = series(es("namq_10_gdp", geo="EA21", unit="CLV20_MEUR", s_adj="SCA", na_item="B1GQ", sinceTimePeriod="2000-Q1"))
    h = es("prc_hicp_minr", geo=["LT", "EA"], unit="RCH_A", coicop18="TOTAL", sinceTimePeriod="2014-01")
    track("taylor_q")
    gaps = {}
    for name, lv in [("LT", lvl_lt), ("EA", ea_lvl)]:
        qs = sorted(lv)
        y = np.log([lv[q] for q in qs]) * 100
        tr = hp_filter(y)
        gaps[name] = {q: y[i] - tr[i] for i, q in enumerate(qs)}
    pi = {g: q_avg(series(h, geo=g)) for g in ["LT", "EA"]}
    dfr_q = q_avg({r["period"]: r["dfr"] for r in dfr_rows if r["dfr"] is not None})
    rows = []
    for q in quarters():
        if q not in dfr_q:
            continue
        rec = {"period": q, "label": q_label(q), "date": q_date(q), "dfr": rnd(dfr_q[q], 2)}
        for g in ["LT", "EA"]:
            p, gap = pi[g].get(q), gaps[g].get(q)
            rec[f"gap_{g.lower()}"] = rnd(gap)
            rec[f"infl_{g.lower()}"] = rnd(p)
            rec[f"rule_{g.lower()}"] = None if p is None or gap is None else rnd(R_STAR + p + 0.5 * (p - PI_STAR) + 0.5 * gap, 2)
        rows.append(rec)
    write("taylor_q", rows, "Illustrative Taylor rule: the policy rate Lithuania's own data would call for vs the euro-area rule",
          f"i = r* + pi + 0.5 (pi - {PI_STAR}) + 0.5 gap, r* = {R_STAR}%. pi = HICP headline, y/y, quarterly average. gap = "
          "deviation of log real GDP (CLV, SCA) from an HP trend (lambda 1600, sample from 2000Q1); HP gaps are revised a lot "
          "at the end of the sample. DFR = quarterly average of the end-month deposit facility rate. Illustrative only.")
    return rows


# ---------------------------------------------------------------- fiscal
def build_fiscal():
    a = es("gov_10dd_edpt1", geo=PEERS, unit="PC_GDP", sector="S13", na_item=["B9", "GD"], sinceTimePeriod=START_Y)
    try:
        dfn = es("gov_10a_exp", geo=PEERS, unit="PC_GDP", sector="S13", na_item="TE", cofog99="GF02", sinceTimePeriod=START_Y)
    except Exception:  # noqa: BLE001
        dfn = []
    track("fiscal_a")
    rows = []
    years = sorted({r["time"] for r in a})
    for g in PEERS:
        b, d, df = series(a, geo=g, na_item="B9"), series(a, geo=g, na_item="GD"), series(dfn, geo=g)
        for y in years:
            if y in b or y in d:
                rows.append({"key": f"{g}-{y}", "geo": g, "country": PEER_NAMES[g], "year": y,
                             "balance": rnd(b.get(y)), "debt": rnd(d.get(y)), "defence": rnd(df.get(y))})
    write("fiscal_a", rows, "General government balance, debt and defence spending, % of GDP, annual",
          "Eurostat gov_10dd_edpt1 (EDP notification: B9 net lending/borrowing, GD Maastricht debt) and gov_10a_exp "
          "(COFOG GF02 defence, total expenditure).")

    bq = series(es("gov_10q_ggnfa", geo="LT", unit="MIO_EUR", s_adj="NSA", sector="S13", na_item="B9", sinceTimePeriod="2014-Q1"))
    gdp = series(es("namq_10_gdp", geo="LT", unit="CP_MEUR", s_adj="NSA", na_item="B1GQ", sinceTimePeriod="2014-Q1"))
    dq = series(es("gov_10q_ggdebt", geo="LT", unit="PC_GDP", sector="S13", na_item="GD", sinceTimePeriod=START_Q))
    track("fiscal_q")
    rows_q = []
    for q in quarters():
        lag = [prev_q(q, k) for k in range(4)]
        roll = None
        if all(x in bq for x in lag) and all(x in gdp for x in lag):
            roll = sum(bq[x] for x in lag) / sum(gdp[x] for x in lag) * 100
        if roll is None and q not in dq:
            continue
        rows_q.append({"period": q, "label": q_label(q), "date": q_date(q), "balance_4q": rnd(roll), "debt": rnd(dq.get(q))})
    write("fiscal_q", rows_q, "Lithuania general government balance (rolling four quarters) and debt, % of GDP, quarterly",
          "Balance = sum of the last four quarters of B9 (gov_10q_ggnfa, EUR m, NSA) over the sum of nominal GDP (namq_10_gdp, "
          "CP_MEUR, NSA). Debt: gov_10q_ggdebt, Maastricht debt, % of GDP.")
    return rows, rows_q


# ---------------------------------------------------------------- international
def build_intl():
    g = es("namq_10_gdp", geo=PEERS, unit="CLV20_MEUR", s_adj="SCA", na_item="B1GQ", sinceTimePeriod="2019-Q1")
    gy = es("namq_10_gdp", geo=PEERS, unit="CLV_PCH_SM", s_adj="SCA", na_item="B1GQ", sinceTimePeriod="2024-Q1")
    hgeo = ["LT", "LV", "EE", "PL", "EA"]
    h = es("prc_hicp_minr", geo=hgeo, unit="RCH_A", coicop18="TOTAL", sinceTimePeriod="2024-01")
    u = []
    for x in PEERS:
        try:
            u += es("une_rt_m", geo=x, s_adj="SA", unit="PC_ACT", sex="T", age="TOTAL", sinceTimePeriod="2024-01")
        except Exception:  # noqa: BLE001
            pass
    track("intl_gdp_q")
    rows = []
    for x in PEERS:
        lv = series(g, geo=x)
        if not lv:
            continue
        base = sum(lv.get(f"2019-Q{k}", 0) for k in range(1, 5)) / 4
        for q in sorted(lv):
            rows.append({"key": f"{x}-{q}", "geo": x, "country": PEER_NAMES[x], "period": q, "label": q_label(q),
                         "date": q_date(q), "gdp_index_2019": rnd(lv[q] / base * 100)})
    write("intl_gdp_q", rows, "Real GDP, Lithuania and neighbours, index (average 2019 = 100), quarterly",
          "Eurostat namq_10_gdp, chain-linked volumes, SCA. Euro area = EA21.")
    latest = []
    for x in PEERS:
        gyy, hh = series(gy, geo=x), series(h, geo="EA" if x == "EA21" else x)
        uu = series(u, geo=x)
        rec = {"geo": x, "country": PEER_NAMES[x]}
        if gyy:
            q = max(gyy)
            rec.update(gdp_yy=rnd(gyy[q]), gdp_period=q_label(q))
        if hh:
            m = max(hh)
            rec.update(hicp_yy=rnd(hh[m]), hicp_period=m_label(m))
        if uu:
            m = max(uu)
            rec.update(unemployment=rnd(uu[m]), unemployment_period=m_label(m))
        latest.append(rec)
    return latest, rows


# ---------------------------------------------------------------- activity
def build_activity():
    rt = es("sts_trtu_m", geo="LT", nace_r2="G47", indic_bt="VOL_SLS", unit="PCH_SM", s_adj="CA", sinceTimePeriod=START_M)
    ip = es("sts_inpr_m", geo="LT", nace_r2=["C", "B-D"], indic_bt="PRD", unit="PCH_SM", s_adj="CA", sinceTimePeriod=START_M)
    bs = es("ei_bssi_m_r2", geo="LT", s_adj="SA", indic=["BS-ESI-I", "BS-CSMCI-BAL", "BS-ICI-BAL", "BS-SCI-BAL"], sinceTimePeriod=START_M)
    track("activity_m")
    r, mfg = series(rt), series(ip, nace_r2="C")
    esi, cci = series(bs, indic="BS-ESI-I"), series(bs, indic="BS-CSMCI-BAL")
    ici, sci = series(bs, indic="BS-ICI-BAL"), series(bs, indic="BS-SCI-BAL")
    ms = sorted(set(r) | set(mfg) | set(esi))
    rows = [{"period": m, "label": m_label(m), "date": m_date(m), "retail_yy": rnd(r.get(m)), "manufacturing_yy": rnd(mfg.get(m)),
             "esi": rnd(esi.get(m)), "consumer_confidence": rnd(cci.get(m)), "industry_confidence": rnd(ici.get(m)),
             "services_confidence": rnd(sci.get(m))} for m in ms if m >= START_M]
    write("activity_m", rows, "Monthly activity and sentiment, Lithuania",
          "Retail trade volume (G47, calendar adjusted, y/y), manufacturing production (C, calendar adjusted, y/y): Eurostat "
          "short-term statistics. Sentiment: European Commission business and consumer surveys via Eurostat ei_bssi_m_r2 "
          "(ESI, long-term average = 100; confidence indicators are balances).")
    return rows



# ---------------------------------------------------------------- monthly sector activity (Statistics Lithuania)
SECTOR_LINES = {  # key: (label, [(area, group or None)]) -- areas and groups as in osp_branches.csv
    "trade": ("Trade (retail and wholesale)", [("Prekyba", "Mažmeninė prekyba"), ("Prekyba", "Didmeninė prekyba")]),
    "manufacturing": ("Manufacturing (excl. refined petroleum)", [("Pramonė", None)]),
    "construction": ("Construction (in Lithuania and abroad)", [("Statyba", None)]),
    "services": ("Market services", [("Paslaugos", None)]),
}
SECTOR_BASE = "2019"


def build_sectors():
    import osp
    series, calls = osp.download()
    for c in calls:
        SOURCES.append((f"OSP {c.rstrip('/').split('/')[-1]}", c, None))
    track("sectors_m")
    lev = osp.sector_levels(series, osp.load_branches(), {k: v[1] for k, v in SECTOR_LINES.items()})
    idx = {}
    for k, s in lev.items():
        base = [s[m] for m in s if m.startswith(SECTOR_BASE)]
        idx[k] = {m: v / (sum(base) / len(base)) * 100 for m, v in s.items()} if len(base) == 12 else {}
    months = sorted(set().union(*[set(v) for v in idx.values()]))
    rows = []
    for m in months:
        if m < START_M:
            continue
        rec = {"period": m, "label": m_label(m), "date": m_date(m)}
        for k in SECTOR_LINES:
            rec[k] = rnd(idx[k].get(m))
            rec[f"{k}_yy"] = rnd(yoy(lev[k], m, prev_m(m, 12)))
        rows.append(rec)
    with open(os.path.join(HERE, "osp.py"), encoding="utf-8") as f:
        osp_code = f.read()
    with open(os.path.join(HERE, "osp_branches.csv"), encoding="utf-8") as f:
        branches_csv = f.read()
    write("sectors_m", rows, "Monthly real activity by sector, seasonally adjusted, index (average 2019 = 100), Lithuania",
          "Statistics Lithuania monthly tables (industrial production, services turnover, retail and wholesale turnover, "
          "construction in Lithuania and abroad): volume indices (2021 = 100) adjusted for seasonal and working-day effects, "
          "and values at current prices. Each branch's real volume = its 2021 monthly average at current prices x its "
          "adjusted index / 100; a sector is the sum of the branches in its groups (osp_branches.csv, from the "
          "Reali_ekonomika workbook), chain-linked month to month over branches present in both months. Trade = the "
          "retail and wholesale groups (excludes motor-vehicle trade); manufacturing excludes refined petroleum (C19). "
          "*_yy = change on the same month a year earlier, %.")
    if EMBED_CODE:
        with open(os.path.join(OUT, "sectors_m.json"), encoding="utf-8") as f:
            d = json.load(f)
        d["meta"] += [{"label": "osp.py", "value": osp_code, "type": "code", "lang": "python"},
                      {"label": "osp_branches.csv", "value": branches_csv}]
        with open(os.path.join(OUT, "sectors_m.json"), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, allow_nan=False)
    return rows

def build_external():
    ca = series(es("bop_c6_q", geo="LT", bop_item="CA", stk_flow="BAL", partner="WRL_REST", currency="MIO_EUR",
                   sector10="S1", sectpart="S1", sinceTimePeriod="2014-Q1"))
    gs = series(es("bop_c6_q", geo="LT", bop_item="GS", stk_flow="BAL", partner="WRL_REST", currency="MIO_EUR",
                   sector10="S1", sectpart="S1", sinceTimePeriod="2014-Q1"))
    gdp = series(es("namq_10_gdp", geo="LT", unit="CP_MEUR", s_adj="NSA", na_item="B1GQ", sinceTimePeriod="2014-Q1"))
    cq = es("sts_copr_q", geo="LT", nace_r2="F", indic_bt="PRD", unit="PCH_SM", s_adj="CA", sinceTimePeriod=START_Q)
    track("external_q")
    con = series(cq)
    rows = []
    for q in quarters():
        lag = [prev_q(q, k) for k in range(4)]
        def roll(s):
            if all(x in s for x in lag) and all(x in gdp for x in lag):
                return sum(s[x] for x in lag) / sum(gdp[x] for x in lag) * 100
            return None
        a, b = roll(ca), roll(gs)
        if a is None and q not in con:
            continue
        rows.append({"period": q, "label": q_label(q), "date": q_date(q), "current_account_4q": rnd(a),
                     "goods_services_4q": rnd(b), "construction_yy": rnd(con.get(q))})
    write("external_q", rows, "Current account and construction, quarterly",
          "Current account and goods & services balance: Eurostat bop_c6_q (BPM6, EUR m), rolling four-quarter sum over "
          "nominal GDP. Construction output: sts_copr_q, calendar adjusted, y/y.")
    return rows


# ---------------------------------------------------------------- at a glance
def build_glance(gdp, lab_m, lab_q, hicp, rates, housing, fiscal_q, fiscal_a, activity, external, intl, taylor, intl_rows, yields, sectors):
    def last(rows, f):
        for r in reversed(rows):
            if r.get(f) is not None:
                return r
        return None

    def ago(rows, row, f, k):
        i = rows.index(row)
        return rows[i - k][f] if i - k >= 0 else None

    items = []

    def add(key, label, rows, f, unit, kprev, prev_label, good_if, dec=1, section="", note="", tile=True):
        r = last(rows, f)
        if not r:
            return
        p = ago(rows, r, f, kprev) if kprev else None
        chg = None if p is None else round(r[f] - p, dec if unit != "bp" else 0)
        good = None
        if chg is not None and good_if:
            good = (chg > 0) if good_if == "up" else (chg < 0)
            if chg == 0:
                good = None
        items.append({"key": key, "label": label, "value": round(r[f], dec), "unit": unit, "period": r["label"],
                      "change": chg, "change_vs": prev_label, "good": good, "section": section, "note": note,
                      "tile": tile})

    add("gdp_yy", "Real GDP, y/y", gdp, "gdp_yy", "%", 1, "prior quarter", "up", section="gdp")
    add("gdp_qq", "Real GDP, q/q", gdp, "gdp_qq", "%", 1, "prior quarter", "up", section="gdp")
    add("unemployment", "Unemployment", lab_m, "unemployment", "%", 12, "a year earlier", "down", section="labour")
    add("wages", "Wages, y/y", lab_q, "wages_lci_yy", "%", 4, "a year earlier", None, section="wages")
    add("real_wages", "Real wages, y/y", lab_q, "wages_lci_real_yy", "%", 4, "a year earlier", "up", section="wages")
    add("hicp", "HICP inflation", hicp, "headline", "%", 1, "prior month", "down", section="inflation")
    add("core", "Core inflation", hicp, "core", "%", 1, "prior month", "down", section="inflation")
    add("dfr", "ECB deposit rate", rates, "dfr", "%", 12, "a year earlier", None, 2, section="financial")
    add("euribor6m", "6-month Euribor", rates, "euribor6m", "%", 12, "a year earlier", None, 2, section="financial")
    add("mortgage", "New mortgage rate", rates, "mortgage_rate", "%", 12, "a year earlier", "down", 2, section="financial")
    add("hpi", "House prices, y/y", housing, "hpi_yy", "%", 4, "a year earlier", None, section="financial")
    add("balance", "Gov. balance, 4 quarters", fiscal_q, "balance_4q", "% GDP", 4, "a year earlier", "up", section="fiscal")
    add("debt", "Gov. debt", fiscal_q, "debt", "% GDP", 4, "a year earlier", "down", section="fiscal")
    add("esi", "Economic sentiment", activity, "esi", "", 12, "a year earlier", "up", section="other")
    add("ca", "Current account, 4 quarters", external, "current_account_4q", "% GDP", 4, "a year earlier", None, section="other")
    # supporting figures quoted in the section summaries (not tiles)
    add("ea_hicp", "Euro area HICP", hicp, "ea_headline", "%", 0, "", None, section="inflation", tile=False)
    add("ea_core", "Euro area core", hicp, "ea_core", "%", 0, "", None, section="inflation", tile=False)
    add("c_energy", "Energy contribution", hicp, "c_energy", "pp", 0, "", None, 2, section="inflation", tile=False)
    add("c_services", "Services contribution", hicp, "c_services", "pp", 0, "", None, 2, section="inflation", tile=False)
    add("services", "Services inflation", hicp, "services", "%", 0, "", None, section="inflation", tile=False)
    add("ea_unemployment", "Euro area unemployment", lab_m, "ea_unemployment", "%", 0, "", None, section="labour", tile=False)
    add("youth_unemployment", "Youth unemployment", lab_m, "youth_unemployment", "%", 0, "", None, section="labour", tile=False)
    add("vacancy_rate", "Job vacancy rate", lab_q, "vacancy_rate", "%", 4, "a year earlier", None, section="labour", tile=False)
    add("cpe", "Compensation per employee, y/y", lab_q, "comp_per_employee_yy", "%", 0, "", None, section="wages", tile=False)
    add("productivity", "Productivity, y/y", gdp, "productivity_yy", "%", 0, "", None, section="gdp", tile=False)
    add("housing_loans", "Housing loans, y/y", rates, "housing_loans_yy", "%", 0, "", None, section="financial", tile=False)
    add("nfc_loans", "Business loans, y/y", rates, "nfc_loans_yy", "%", 0, "", None, section="financial", tile=False)
    add("rule_lt", "Taylor rule, Lithuania", taylor, "rule_lt", "%", 0, "", None, 1, section="financial", tile=False)
    add("rule_ea", "Taylor rule, euro area", taylor, "rule_ea", "%", 0, "", None, 1, section="financial", tile=False)
    add("dfr_q", "Deposit rate, quarterly average", taylor, "dfr", "%", 0, "", None, 2, section="financial", tile=False)
    for g in PEERS:
        lv = [r for r in intl_rows if r["geo"] == g]
        if lv:
            add(f"index_{g}", f"Real GDP index, {PEER_NAMES[g]}", lv, "gdp_index_2019", "", 0, "", None, section="international", tile=False)
    for g in YIELD_GEOS:
        add(f"y10_{g}", f"10-year yield, {PEER_NAMES[g]}", yields, g, "%", 12, "a year earlier", None, 2, section="financial", tile=False)
        if g != "DE":
            add(f"sp_{g}", f"Spread over Germany, {PEER_NAMES[g]}", yields, f"sp_{g}", "bp", 12, "a year earlier", None, 0,
                section="financial", tile=False)
    for k, (lab, _) in SECTOR_LINES.items():
        add(f"sec_{k}", f"{lab}, y/y", sectors, f"{k}_yy", "%", 0, "", None, section="other", tile=False)
    add("retail", "Retail volumes, y/y", activity, "retail_yy", "%", 0, "", None, section="other", tile=False)
    add("manufacturing", "Manufacturing output, y/y", activity, "manufacturing_yy", "%", 0, "", None, section="other", tile=False)
    add("consumer_conf", "Consumer confidence", activity, "consumer_confidence", "", 12, "a year earlier", None, section="other", tile=False)
    write("glance", items, "Headline figures shown at the top of the page",
          "Latest observation of each series in the section datasets, and its change over the stated window. 'good' colours "
          "the change: up is good for GDP, real wages, sentiment and the budget balance; down is good for unemployment, "
          "inflation, mortgage rates and debt; blank where neither direction is clearly good. Rows with tile = false are "
          "supporting figures quoted in the section summaries.")
    write("intl_latest", intl, "Latest growth, inflation and unemployment for Lithuania, its neighbours and the euro area",
          "Real GDP y/y (namq_10_gdp CLV_PCH_SM, SCA), HICP annual rate (prc_hicp_minr), unemployment (une_rt_m, SA). "
          "Each figure carries its own reference period.")


def main():
    gdp, lvl = build_gdp()
    gdp_parts = build_gdp_parts()
    lab_m = build_labour_m()
    hicp, idx = build_hicp()
    hicp_q = q_avg(idx)
    lab_q = build_labour_q(hicp_q)
    rates = build_rates()
    yields, _ = build_yields()
    housing = build_housing()
    taylor = build_taylor(lvl, rates)
    fa, fq = build_fiscal()
    intl, intl_rows = build_intl()
    act = build_activity()
    sectors = build_sectors()
    ext = build_external()
    track("glance")
    USED["glance"] = sorted({s for k, v in USED.items() for s in v})
    USED["intl_latest"] = USED.get("intl_gdp_q", [])
    build_glance(gdp, lab_m, lab_q, hicp, rates, housing, fq, fa, act, ext, intl, taylor, intl_rows, yields, sectors)
    if "--no-series" not in _args:
        import series
        series.build(OUT, {"gdp_parts_q": gdp_parts, "gdp_q": gdp, "hicp_m": hicp, "labour_q": lab_q, "sectors_m": sectors,
                           "fiscal_q": fq, "fiscal_a": fa, "external_q": ext})
    with open(os.path.join(OUT, "meta.json"), "w", encoding="utf-8") as f:
        json.dump({"built_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                   "sources": [{"label": a, "url": b, "updated": c} for a, b, c in SOURCES]}, f, ensure_ascii=False)


if __name__ == "__main__":
    main()
