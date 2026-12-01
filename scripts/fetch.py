"""Fetch helpers for Eurostat (JSON-stat 2.0) and ECB Data Portal (SDMX CSV)."""
import csv
import io
import json
import os
import time
import hashlib
import urllib.parse
import urllib.request

CACHE = os.environ.get("LTE_CACHE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".cache"))
os.makedirs(CACHE, exist_ok=True)

EUROSTAT = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
ECB = "https://data-api.ecb.europa.eu/service/data/"


def _get(url, max_age_h=12):
    key = hashlib.md5(url.encode()).hexdigest()
    path = os.path.join(CACHE, key)
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < max_age_h * 3600:
        with open(path, "rb") as f:
            return f.read()
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "lt-econvitals/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read()
            with open(path, "wb") as f:
                f.write(body)
            return body
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"GET failed {url}: {last}")


def eurostat(dataset, **filters):
    """Return (rows, meta). rows: list of dicts with every dimension + time + value.
    filters: dimension=value or dimension=[v1, v2]."""
    params = [("format", "JSON"), ("lang", "EN")]
    for k, v in filters.items():
        if isinstance(v, (list, tuple)):
            params += [(k, x) for x in v]
        else:
            params.append((k, v))
    url = EUROSTAT + dataset + "?" + urllib.parse.urlencode(params)
    d = json.loads(_get(url))
    if "error" in d:
        raise RuntimeError(f"{dataset}: {d['error']}")
    ids, sizes = d["id"], d["size"]
    cats = []
    for dim in ids:
        idx = d["dimension"][dim]["category"]["index"]
        order = sorted(idx, key=lambda c: idx[c])
        cats.append(order)
    vals = d.get("value", {})
    rows = []
    # strides
    strides = [1] * len(sizes)
    for i in range(len(sizes) - 2, -1, -1):
        strides[i] = strides[i + 1] * sizes[i + 1]
    for k, v in (vals.items() if isinstance(vals, dict) else enumerate(vals)):
        if v is None:
            continue
        k = int(k)
        row = {}
        for i, dim in enumerate(ids):
            row[dim] = cats[i][(k // strides[i]) % sizes[i]]
        row["value"] = v
        rows.append(row)
    meta = {"dataset": dataset, "label": d.get("label"), "updated": d.get("updated"), "url": url}
    return rows, meta


def ecb(flow, key, start=None):
    """Return (list of (period, value)), meta) for one ECB series key."""
    url = f"{ECB}{flow}/{key}?format=csvdata"
    if start:
        url += f"&startPeriod={start}"
    txt = _get(url).decode("utf-8")
    rdr = csv.DictReader(io.StringIO(txt))
    out, title = [], None
    for r in rdr:
        if r.get("OBS_VALUE") in (None, ""):
            continue
        out.append((r["TIME_PERIOD"], float(r["OBS_VALUE"])))
        title = r.get("TITLE") or title
    return out, {"flow": flow, "key": key, "title": title, "url": url}
