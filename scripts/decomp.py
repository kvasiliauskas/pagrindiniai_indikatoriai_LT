"""Decompositions for the website: GDP growth (spending, industries, incomes), the GDP deflator (additive and
multiplicative), the household-consumption deflator (Bank of Lithuania equation (4) and Haskel-style, as in the
Lithuania_Inflation_Decompositions workbook), sector productivity and unit labour costs.

Every decomposition is computed for several comparison periods:
  q = on the previous quarter, y = on the same quarter a year earlier, a = calendar years (sums of quarters),
  c = cumulative since 2019 Q4 (consumption deflator only, as in the workbook).
Growth rates are arithmetic percentage changes; contributions are percentage points.
"""
import statistics

from fetch import eurostat

GDP_ITEMS = {"B1GQ": "Y", "B1G": "VA", "P31_S14": "C", "P31_S15": "NP", "P3_S13": "G", "P5G": "I", "P6": "X", "P7": "M",
             "D21X31": "TP", "D1": "W", "B2A3G": "GOS", "D2X3": "TX", "D2": "T2", "D3": "S3", "P51G": "GF"}
VOL_ITEMS = ["B1GQ", "B1G", "P31_S14", "P31_S15", "P3_S13", "P5G", "P6", "P7", "D21X31", "P51G"]
PROD_GROUPS = [("industry", ["B-E"]), ("construction", ["F"]), ("trade", ["G-I"]), ("business", ["J", "K", "L", "M_N"]),
               ("public", ["O-Q"]), ("other", ["A", "R-U"])]
STOCKS = {"EMP", "SAL", "K"}          # averaged, not summed, into calendar years
SECTORS = {"T": ["TOTAL"], "O": ["A", "C"]}  # whole economy, open sector; closed sector = T - O
CUM_BASE = "2019-Q4"


def _q(t):
    return int(t[:4]) * 4 + int(t[-1]) - 1


def _t(i):
    return f"{i // 4}-Q{i % 4 + 1}"


def load(sources):
    """Quarterly levels (EUR m, thousand persons, thousand hours), seasonally and calendar adjusted."""
    Q = {}

    def put(name, rows, **match):
        Q[name] = {r["time"]: r["value"] for r in rows if all(r.get(k) == v for k, v in match.items())}

    rows, m = eurostat("namq_10_gdp", geo="LT", unit="CP_MEUR", s_adj="SCA", na_item=list(GDP_ITEMS), sinceTimePeriod="1995-Q1")
    sources.append(("Eurostat namq_10_gdp (CP_MEUR)", m["url"]))
    for code, n in GDP_ITEMS.items():
        put(n, rows, na_item=code)
    rows, m = eurostat("namq_10_gdp", geo="LT", unit="CLV20_MEUR", s_adj="SCA", na_item=VOL_ITEMS, sinceTimePeriod="1995-Q1")
    sources.append(("Eurostat namq_10_gdp (CLV20_MEUR)", m["url"]))
    for code in VOL_ITEMS:
        put("v_" + GDP_ITEMS[code], rows, na_item=code)
    nace = sorted({c for _, cs in PROD_GROUPS for c in cs} | {"TOTAL", "A", "C"})
    rows, m = eurostat("namq_10_a10", geo="LT", unit=["CP_MEUR", "CLV20_MEUR"], s_adj="SCA", na_item=["B1G", "D1"], nace_r2=nace,
                       sinceTimePeriod="1995-Q1")
    sources.append(("Eurostat namq_10_a10", m["url"]))
    for c in nace:
        put(f"VA_{c}", rows, unit="CP_MEUR", na_item="B1G", nace_r2=c)
        put(f"v_VA_{c}", rows, unit="CLV20_MEUR", na_item="B1G", nace_r2=c)
        put(f"W_{c}", rows, unit="CP_MEUR", na_item="D1", nace_r2=c)
    rows, m = eurostat("namq_10_a10_e", geo="LT", unit=["THS_PER", "THS_HW"], s_adj="SCA", na_item=["EMP_DC", "SAL_DC"],
                       nace_r2=["TOTAL", "A", "C"], sinceTimePeriod="1995-Q1")
    sources.append(("Eurostat namq_10_a10_e", m["url"]))
    for c in ["TOTAL", "A", "C"]:
        put(f"EMP_{c}", rows, unit="THS_PER", na_item="EMP_DC", nace_r2=c)
        put(f"SAL_{c}", rows, unit="THS_PER", na_item="SAL_DC", nace_r2=c)
        put(f"EMPH_{c}", rows, unit="THS_HW", na_item="EMP_DC", nace_r2=c)
        put(f"SALH_{c}", rows, unit="THS_HW", na_item="SAL_DC", nace_r2=c)
    Q["EMP"], Q["SAL"], Q["H"] = Q["EMP_TOTAL"], Q["SAL_TOTAL"], Q["EMPH_TOTAL"]
    # sectors: open = agriculture + manufacturing, closed = total - open
    for base in ["VA", "v_VA", "W", "EMP", "SAL", "EMPH", "SALH"]:
        a, c, t = Q[f"{base}_A"], Q[f"{base}_C"], Q[f"{base}_TOTAL"]
        Q[f"{base}_O"] = {k: a[k] + c[k] for k in a if k in c}
        Q[f"{base}_K"] = {k: t[k] - Q[f"{base}_O"][k] for k in t if k in Q[f"{base}_O"]}
        Q[f"{base}_T"] = t
    Q["K"] = capital(Q, sources)
    return Q


def capital(Q, sources):
    """Quarter-end net capital stock (EUR m, 2020 prices), the workbook's convention: observed Eurostat net stock to
    2019, then K(y) = (1 - delta) K(y-1) + I(y) with delta the 2015-2019 average implied attrition, interpolated
    linearly within each year (Q4 = year-end)."""
    rows, m = eurostat("nama_10_nfa_st", geo="LT", unit="CLV20_MEUR", asset10="N11N", nace_r2="TOTAL", sinceTimePeriod="1995")
    sources.append(("Eurostat nama_10_nfa_st", m["url"]))
    obs = {int(r["time"]): r["value"] for r in rows}
    rows, m = eurostat("nama_10_gdp", geo="LT", unit="CLV20_MEUR", na_item="P51G", sinceTimePeriod="1995")
    sources.append(("Eurostat nama_10_gdp (P51G)", m["url"]))
    inv = {int(r["time"]): r["value"] for r in rows}
    gq = Q["v_GF"]
    last_q = max(gq)
    for y in range(max(inv) + 1, int(last_q[:4]) + 1):  # years without annual data: from quarterly SCA, annualised
        qs = [gq[f"{y}-Q{k}"] for k in range(1, 5) if f"{y}-Q{k}" in gq]
        if qs:
            inv[y] = sum(qs) / len(qs) * 4
    dep = [(obs[y - 1] + inv[y] - obs[y]) / obs[y - 1] for y in range(2015, 2020)]
    delta = statistics.mean(dep)
    K = {y: obs[y] for y in obs if y <= 2019}
    for y in range(2020, max(inv) + 1):
        K[y] = (1 - delta) * K[y - 1] + inv[y]
    out = {}
    for y in sorted(K):
        if y - 1 not in K:
            continue
        for k in range(1, 5):
            out[f"{y}-Q{k}"] = K[y - 1] + (K[y] - K[y - 1]) * k / 4
    return out


# ----------------------------------------------------------------------------- comparison frames
def frame(Q, period):
    """-> (values {name: {key: v}}, [(t, b)], freq). Calendar years sum flows and average stocks (full years only)."""
    if period in "qyc":
        keys = sorted(set().union(*[set(v) for v in Q.values()]), key=_q)
        if period == "q":
            pairs = [(t, _t(_q(t) - 1)) for t in keys]
        elif period == "y":
            pairs = [(t, _t(_q(t) - 4)) for t in keys]
        else:
            pairs = [(t, CUM_BASE) for t in keys if _q(t) > _q(CUM_BASE)]
        return Q, pairs, "Q"
    A = {}
    for name, s in Q.items():
        years = {}
        for t, v in s.items():
            years.setdefault(t[:4], []).append(v)
        A[name] = {y: (sum(v) / 4 if name in STOCKS or name.startswith(("EMP", "SAL")) and not name.startswith(("EMPH", "SALH")) else sum(v))
                   for y, v in years.items() if len(v) == 4}
    keys = sorted(set().union(*[set(v) for v in A.values()]))
    return A, [(y, str(int(y) - 1)) for y in keys], "A"


class Ctx:
    """Values at t and b with helpers; raises KeyError when anything is missing (the period is then skipped)."""

    def __init__(self, F, t, b):
        self.F, self.t, self.b = F, t, b

    def __call__(self, name, at):
        return self.F[name][self.t if at == 1 else self.b]

    def g(self, f):
        """percentage change of a derived quantity f(at)"""
        return (f(1) / f(0) - 1) * 100


def run(F, pairs, fn):
    out = {}
    for t, b in pairs:
        try:
            res = fn(Ctx(F, t, b))
        except (KeyError, ZeroDivisionError):
            continue
        for k, v in res.items():
            out.setdefault(k, {})[t] = v
    return out


# ----------------------------------------------------------------------------- decompositions
def mult(total_ratio, parts):
    """Multiplicative identity total = prod(parts): percentage change of the total split into exactly additive
    contributions, each in proportion to its log change."""
    import math
    tot = (total_ratio - 1) * 100
    L = math.log(total_ratio)
    if abs(L) < 1e-12:
        return {k: 0.0 for k in parts}
    return {k: math.log(v) / L * tot for k, v in parts.items()}


def gdp_parts(c):
    Y0 = c("Y", 0)
    r = {"nom_total": (c("Y", 1) / Y0 - 1) * 100, "real_total": (c("v_Y", 1) / c("v_Y", 0) - 1) * 100}
    real_sum = 0.0
    for key, codes in PROD_GROUPS:
        r[f"pn_{key}"] = sum(c(f"VA_{x}", 1) - c(f"VA_{x}", 0) for x in codes) / Y0 * 100
        part = sum(c(f"VA_{x}", 0) / Y0 * (c(f"v_VA_{x}", 1) / c(f"v_VA_{x}", 0) - 1) * 100 for x in codes)
        r[f"pr_{key}"] = part
        real_sum += part
    r["pn_taxes"] = (c("TP", 1) - c("TP", 0)) / Y0 * 100
    r["pr_taxes"] = c("TP", 0) / Y0 * (c("v_TP", 1) / c("v_TP", 0) - 1) * 100
    r["pr_resid"] = r["real_total"] - real_sum - r["pr_taxes"]
    defl = (c("Y", 1) / c("v_Y", 1)) / (c("Y", 0) / c("v_Y", 0)) - 1
    for k, item in [("comp", "W"), ("gos", "GOS"), ("taxes", "TX")]:
        x0, x1 = c(item, 0), c(item, 1)
        r[f"in_{k}"] = (x1 - x0) / Y0 * 100
        r[f"ir_{k}"] = x0 / Y0 * ((x1 / x0) / (1 + defl) - 1) * 100
    return r


def _unit(c, at):
    """GDP deflator and its unit components (x100, so the deflator reads like an index with 2020 close to 100)."""
    Y, vY, W, GOS, TX = c("Y", at), c("v_Y", at), c("W", at), c("GOS", at), c("TX", at)
    emp, sal = c("EMP", at), c("SAL", at)
    wbar = W * emp / sal                      # compensation corrected for self-employment
    gost = GOS - W * (emp - sal) / sal        # surplus less the imputed labour income of the self-employed
    return {"P": Y / vY * 100, "ULC": wbar / vY * 100, "UP": gost / vY * 100, "UTS": TX / vY * 100,
            "PVA": c("VA", at) / c("v_VA", at) * 100, "ULCVA": wbar / c("v_VA", at) * 100}


def gdp_deflator(c):
    u0, u1 = _unit(c, 0), _unit(c, 1)
    g = lambda k: (u1[k] / u0[k] - 1) * 100
    total = g("P")
    add = {f"add_{k.lower()}": (u1[k] - u0[k]) / u0["P"] * 100 for k in ["ULC", "UP", "UTS"]}
    add["add_resid"] = total - sum(add.values())
    r = lambda k: u1[k] / u0[k]
    m = mult(r("P"), {"mult_ulc": r("ULCVA"), "mult_markup": r("PVA") / r("ULCVA"), "mult_tax": r("P") / r("PVA")})
    return {"total": total, **add, **m}


def consumption_deflator(c):
    """Bank of Lithuania equation (4) with base-period weights, and the Haskel-style decomposition, as in the
    Lithuania_Inflation_Decompositions workbook (BoL_Prices and Haskel sheets)."""
    p = lambda n, at: c(n, at) / c("v_" + n, at)          # deflators
    gp = lambda n: (p(n, 1) / p(n, 0) - 1) * 100
    PY0 = p("Y", 0)
    Y0, C0 = c("Y", 0), c("C", 0)
    unit = lambda n: (c(n, 1) / c("v_Y", 1) - c(n, 0) / c("v_Y", 0)) / PY0 * 100   # GDP-sheet income contributions
    total = gp("C")
    r = {"total": total}
    # Bank of Lithuania, equation (4)
    f = Y0 / C0
    bol = {"lab": unit("W") * f, "sur": unit("GOS") * f, "tax": unit("T2") * f, "sub": -unit("S3") * f,
           "imp": c("M", 0) / C0 * gp("M"), "exp": -c("X", 0) / C0 * gp("X"),
           "gov": -c("G", 0) / C0 * gp("G"), "inv": -c("I", 0) / C0 * gp("I"), "npish": -c("NP", 0) / C0 * gp("NP")}
    bol_other = total - sum(bol.values())
    r.update({"bol_labour": bol["lab"], "bol_surplus": bol["sur"], "bol_taxes": bol["tax"] + bol["sub"],
              "bol_trade": bol["imp"] + bol["exp"], "bol_other": bol["gov"] + bol["inv"] + bol["npish"] + bol_other})
    # Haskel-style
    g = lambda n: (c(n, 1) / c(n, 0) - 1) * 100
    w = lambda at: c("W", at) / c("H", at)
    rr = lambda at: c("GOS", at) / c("K", at)
    lab = c("W", 0) / Y0 * (w(1) / w(0) - 1) * 100
    cap = c("GOS", 0) / Y0 * (rr(1) / rr(0) - 1) * 100
    tfp = g("v_Y") - (c("W", 0) * g("H") + c("GOS", 0) * g("K")) / Y0
    tax, sub = unit("T2"), -unit("S3")
    gy = gp("Y")
    rel = lambda n, sign: sign * c(n, 0) / C0 * (gp(n) - gy)
    imp, exp = rel("M", 1), rel("X", -1)
    gov, inv, npish = rel("G", -1), rel("I", -1), rel("NP", -1)
    fin = gy - (lab + cap - tfp + tax + sub)
    expres = total - gy - (imp + exp) - (gov + inv + npish)
    r.update({"hask_labour": lab, "hask_capital": cap, "hask_productivity": -tfp, "hask_taxes": tax + sub,
              "hask_trade": imp + exp, "hask_other": gov + inv + npish + fin + expres})
    return r


def ulc_sector(s):
    def fn(c):
        va, vva, w = (lambda at: c(f"VA_{s}", at)), (lambda at: c(f"v_VA_{s}", at)), (lambda at: c(f"W_{s}", at))
        emp, sal, emph, salh = (lambda at: c(f"EMP_{s}", at)), (lambda at: c(f"SAL_{s}", at)), (lambda at: c(f"EMPH_{s}", at)), (lambda at: c(f"SALH_{s}", at))
        g = lambda f: (f(1) / f(0) - 1) * 100
        wp = lambda at: w(at) / sal(at)                 # compensation per employee
        wh = lambda at: w(at) / salh(at)                # compensation per hour worked by employees
        pp = lambda at: vva(at) / emp(at)               # real value added per person employed
        ph = lambda at: vva(at) / emph(at)              # real value added per hour worked
        ulc_p = lambda at: wp(at) / pp(at)
        ulc_h = lambda at: wh(at) / ph(at)
        ls = lambda at: w(at) * emp(at) / sal(at) / va(at)   # adjusted labour share of value added
        pva = lambda at: va(at) / vva(at)
        r = lambda f: f(1) / f(0)
        out = {"pers_total": g(ulc_p), "hours_total": g(ulc_h), "share_total": g(ulc_p)}
        out.update(mult(r(ulc_p), {"pers_wages": r(wp), "pers_prod": 1 / r(pp)}))
        out.update(mult(r(ulc_h), {"hours_wages": r(wh), "hours_prod": 1 / r(ph)}))
        out.update(mult(r(ulc_p), {"share_ls": r(ls), "share_price": r(pva)}))
        return out
    return fn


# ----------------------------------------------------------------------------- levels for line charts (quarterly)
def level_lines(Q):
    out = {}
    keys = sorted(Q["Y"], key=_q)
    for t in keys:
        try:
            c = Ctx(Q, t, t)
            u = _unit(c, 1)
        except (KeyError, ZeroDivisionError):
            continue
        for k in ["P", "ULC", "UP", "UTS"]:
            out.setdefault(f"unit_{k.lower()}", {})[t] = u[k]
        out.setdefault("unit_markup", {})[t] = u["PVA"] / u["ULCVA"] * 100
    for s in ["T", "O", "K"]:
        for t in sorted(Q[f"v_VA_{s}"], key=_q):
            try:
                vva, va, w = Q[f"v_VA_{s}"][t], Q[f"VA_{s}"][t], Q[f"W_{s}"][t]
                emp, sal, emph, salh = Q[f"EMP_{s}"][t], Q[f"SAL_{s}"][t], Q[f"EMPH_{s}"][t], Q[f"SALH_{s}"][t]
            except KeyError:
                continue
            vals = {
                f"prod_pers_{s}": vva / emp * 4,         # EUR thousand per person employed, annualised, 2020 prices
                f"prod_hours_{s}": vva / emph * 1000,    # EUR per hour worked, 2020 prices
                f"comp_pers_{s}": w / sal * 1000 / 3,    # EUR per employee per month
                f"comp_hours_{s}": w / salh * 1000,      # EUR per hour worked by employees
                f"ulc_pers_{s}": (w / sal) / (vva / emp) * 100,
                f"ulc_hours_{s}": (w / salh) / (vva / emph) * 100,
                f"ls_{s}": w * emp / sal / va * 100,
            }
            for k, v in vals.items():
                out.setdefault(k, {})[t] = v
    return out


def compute(sources):
    Q = load(sources)
    res = {}
    for p in "qya":
        F, pairs, freq = frame(Q, p)
        res[("gdp_parts", p)] = (run(F, pairs, gdp_parts), freq)
        res[("deflator", p)] = (run(F, pairs, gdp_deflator), freq)
        for s in ["T", "O", "K"]:
            res[(f"ulc_{s}", p)] = (run(F, pairs, ulc_sector(s)), freq)
    for p in "qyac":
        F, pairs, freq = frame(Q, p)
        res[("cdef", p)] = (run(F, pairs, consumption_deflator), freq)
    return res, level_lines(Q), Q
