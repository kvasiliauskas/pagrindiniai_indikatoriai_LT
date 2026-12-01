"""Monthly sector activity from Statistics Lithuania (osp.stat.gov.lt), following the method of the
Reali_ekonomika.xlsm workbook:

- each branch's real, seasonally adjusted volume = its 2021 monthly average turnover/output at current prices
  x its seasonally adjusted volume index (2021 = 100) / 100;
- a sector (or a set of groups) is the sum of its branches, chain-linked month to month over the branches
  that have data in both months, anchored on the latest month with the most branches;
- branches and groups are listed in osp_branches.csv (copied from the workbook's Klasifikatorius sheet).
"""
import csv
import json
import os

from fetch import _get

HERE = os.path.dirname(os.path.abspath(__file__))
OSP_URLS = ["https://osp-rs.stat.gov.lt/rest_json/data/", "https://osp-rs.stat.gov.lt/ords/ipospp/ospp/rest_json/data/"]
BASE_YEAR = 2021
TABLES = [  # source, dataflow, I = volume indices / V = current prices
    ("PR", "S8R918_M4050113_5", "I"), ("PR", "S8R630_M4050113_6", "V"),
    ("PS", "S8R931_M4080108_1", "I"), ("PS", "S8R755_M4080106_4", "V"),
    ("MP", "S8R920_M4070103_10", "I"), ("MP", "S8R757_M4070103_1", "V"),
    ("DP", "S8R922_M4070103_18", "I"), ("DP", "S8R758_M4070103_7", "V"),
    ("ST", "S8R925_M4060119_3", "I"), ("ST", "S8R468_M4060107_1", "V"),
    ("SU", "S8R926_M4060120_3", "I"), ("SU", "S8R300_M4060116", "V"),
]
CODE_ROLES = {"LYGINIMAS", "Islyginimas_indeksai", "VERT", "MATVNT", "LAIKOTARPIS"}


def fetch_table(flow):
    last = None
    for base in OSP_URLS:
        try:
            d = json.loads(_get(base + flow + "/"))
            if "data" in d:
                d = d["data"]
            if d.get("dataSets"):
                return d, base + flow + "/"
        except Exception as e:  # noqa: BLE001
            last = e
    raise RuntimeError(f"OSP {flow}: {last}")


def parse(d, src, kind):
    """-> {(src, code, typ): {month 'YYYY-MM': value}}; typ R = seasonally adjusted index vs 2021,
    N = unadjusted index vs 2021, V = current prices (thousand EUR)."""
    dims = d["structure"]["dimensions"]["observation"]
    ids = [x["id"] for x in dims]
    vals = [[v["id"] for v in x["values"]] for x in dims]
    out = {}
    obs = d["dataSets"][0]["observations"]
    for key, arr in obs.items():
        v = arr[0] if isinstance(arr, list) else arr
        if v is None:
            continue
        idx = [int(k) for k in key.split(":")]
        idx = idx[len(idx) - len(ids):]  # some tables carry extra leading key parts: align from the end, as the workbook does
        code, typ, ok, period = "UZS", ("V" if kind == "V" else None), True, None
        for j, dim in enumerate(ids):
            val = vals[j][idx[j]]
            if dim == "LAIKOTARPIS":
                period = val
            elif dim == "LYGINIMAS":
                ok &= val == f"palyg_{BASE_YEAR}"
            elif dim == "Islyginimas_indeksai":
                typ = {"sezon": "R", "bendras": "N"}.get(val)
                ok &= typ is not None
            elif dim == "VERT":
                ok &= val == "to_meto_kainomis"
            elif dim == "MATVNT":
                pass
            else:
                code = val
        if not ok or typ is None or not period or len(period) != 7 or period[4] != "M":
            continue
        out.setdefault((src, code, typ), {})[f"{period[:4]}-{period[5:]}"] = float(v)
    return out


def load_branches():
    with open(os.path.join(HERE, "osp_branches.csv"), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def download():
    series, calls = {}, []
    for src, flow, kind in TABLES:
        d, url = fetch_table(flow)
        series.update(parse(d, src, kind))
        calls.append(url)
    return series, calls


def branch_real(series, src, code):
    """Real, seasonally adjusted volume of one branch, thousand EUR at 2021 prices: {month: value}."""
    v = series.get((src, code, "V"), {})
    r = series.get((src, code, "R"), {})
    base = [v[m] for m in v if m.startswith(str(BASE_YEAR))]
    if len(base) != 12 or not r:
        return {}
    b = sum(base) / 12
    return {m: b * x / 100 for m, x in r.items()}


def chain_level(parts):
    """Chain-linked sum of several {month: value} series (as ChainLevel in the workbook)."""
    months = sorted(set().union(*[set(p) for p in parts])) if parts else []
    if not months:
        return {}
    cnt = {m: sum(1 for p in parts if m in p) for m in months}
    best = max(cnt.values())
    anchor = max(m for m in months if cnt[m] == best)
    lev = {anchor: sum(p[anchor] for p in parts if anchor in p)}
    i0 = months.index(anchor)
    for i in range(i0 + 1, len(months)):
        t, t1 = months[i], months[i - 1]
        a = sum(p[t] for p in parts if t in p and t1 in p)
        b = sum(p[t1] for p in parts if t in p and t1 in p)
        if b == 0:
            break
        lev[t] = lev[t1] * a / b
    for i in range(i0 - 1, -1, -1):
        t, t1 = months[i], months[i + 1]
        a = sum(p[t] for p in parts if t in p and t1 in p)
        b = sum(p[t1] for p in parts if t in p and t1 in p)
        if b == 0:
            break
        lev[t] = lev[t1] * a / b
    return lev


def sector_levels(series, branches, lines):
    """lines: {key: list of (area, group-or-None)} -> {key: {month: level, thousand EUR at 2021 prices}}."""
    out = {}
    for key, sel in lines.items():
        parts, group_last = [], {}
        for b in branches:
            if not b["group"]:
                continue  # as in the workbook: a branch without a group is not part of any sum
            for area, group in sel:
                if b["area"] == area and (group is None or b["group"] == group):
                    p = branch_real(series, b["source"], b["code"])
                    if p:
                        parts.append(p)
                        g = (b["area"], b["group"])
                        group_last[g] = max(group_last.get(g, ""), max(p))
                    break
        lev = chain_level(parts)
        # unlike the workbook, stop where any group runs out (e.g. retail is published a month before wholesale),
        # so the newest month is never carried by part of the sector alone
        end = min(group_last.values()) if group_last else ""
        out[key] = {m: v for m, v in lev.items() if m <= end}
    return out
