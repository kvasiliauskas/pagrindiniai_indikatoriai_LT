# Econvitals Lithuania

A running read on the health of the Lithuanian economy: one page of charts on growth, jobs,
wages, inflation and the public finances, rebuilt every morning from
Eurostat and ECB data. Modelled on Jason Furman's [Econvitals](https://econvitals.org/).

## What is in here

| Path | What it does |
|---|---|
| `scripts/build.py` | Pulls every series from the Eurostat and ECB APIs, computes growth rates, contributions, rolling sums and the Taylor rule, and writes one JSON file per chart group to `site/data/`. |
| `scripts/osp.py`, `scripts/osp_branches.csv` | Monthly sector activity from Statistics Lithuania (osp.stat.gov.lt), using the method and branch groups of the Reali_ekonomika workbook: each branch's 2021 value × its seasonally adjusted volume index, summed by sector and chain-linked month to month. Edit the `group` column of the CSV to change what goes into a sector. |
| `scripts/fetch.py` | Small API helpers (Eurostat JSON-stat, ECB SDMX CSV) with retries and a local cache. |
| `scripts/series.py` | Assembles `site/data/series.json` (every series with its levels and metadata), `history.json` (when each series last got new data, for "Recently updated") and `calendar.json` (upcoming releases from Eurostat's release calendar plus `calendar_lt.csv`). |
| `scripts/decomp.py` | Decompositions for the "Costs and prices" section and the industry/income growth chart, for q/q, y/y, calendar years and (consumption deflator) since 2019 Q4: GDP deflator (additive: ULC + unit profits + unit taxes; multiplicative: ULC × markup × net indirect taxes), household consumption deflator (Bank of Lithuania equation (4) and Haskel-style, reproducing Lithuania_Inflation_Decompositions_1.xlsx exactly), productivity per person and per hour, unit labour costs and their decompositions for the whole economy, the open sector (A + C) and the closed sector (the rest). |
| `scripts/calendar_lt.csv` | Statistics Lithuania release dates, typed by hand (date, time, title, period, section); their calendar cannot be downloaded automatically. |
| `site/` | The website: `index.html`, `assets/app.js` (what each section and chart shows: edit `TILES` and `SECTIONS` at the top), `assets/charts.js` (drawing), `assets/style.css` (light and dark themes) and `data/`. Plain static files, no server needed. |
| `.github/workflows/update.yml` | Runs the build every morning, commits the new data and publishes `site/` to GitHub Pages. |

## Publish it (GitHub Pages, free)

1. Create a new repository on GitHub (e.g. `econvitals-lt`) and upload the contents of this folder,
   including the hidden `.github` folder. With git:
   ```
   git init && git add . && git commit -m "First version"
   git branch -M main
   git remote add origin https://github.com/<you>/econvitals-lt.git
   git push -u origin main
   ```
2. In the repository: **Settings → Pages → Build and deployment → Source: GitHub Actions**.
3. **Settings → Actions → General → Workflow permissions: Read and write permissions** (so the
   job can commit the refreshed data).
4. Open the **Actions** tab, pick *Update data and publish site*, press **Run workflow**.
   After a minute or two the site is live at `https://<you>.github.io/econvitals-lt/`.

From then on it rebuilds every morning by itself; any push to `main` also republishes.

### Your own domain (optional)
Add a `CNAME` file inside `site/` containing e.g. `econvitals.lt`, point the domain's DNS at
GitHub Pages (a CNAME record to `<you>.github.io`), and set the domain under Settings → Pages.

### Other hosts
`site/` is a plain static folder, so Netlify, Cloudflare Pages or any web server work too: run
`python3 scripts/build.py` on a schedule and upload `site/`.

## Run it locally

```
pip install numpy
python3 scripts/build.py          # writes site/data/*.json
cd site && python3 -m http.server 8000
# open http://localhost:8000
```
(Opening `index.html` directly from disk will not load the data; browsers block that, so use the
small server above.)

## Changing things

- **Add a series:** fetch it in the matching `build_*` function in `scripts/build.py`, add a column
  to that dataset, then add a chart card in `site/index.html` and a `reg('…', {…})` line in
  `site/assets/page.js`.
- **Add a chart:** if the series is new, add it in `scripts/series.py` (an `_es(...)` line for Eurostat, or in
  `add_osp` for Statistics Lithuania); then add a card to `SECTIONS` in `site/assets/app.js`, either by `concept`
  (all countries of one indicator) or as a list of series ids. Views (y/y, q/q, index, level...) come automatically.
- **Overview tiles:** the `TILES` list at the top of `site/assets/app.js`.
- **Colours:** the `--c1 … --c6` variables in `site/assets/style.css` (separately for light and dark).

## Features

View switch on every chart (y/y, q/q or m/m, q/q annualised, index 2019 = 100, level, 3-month average, change
on a year earlier), a global 3Y/5Y/10Y/20Y/All range, click a legend entry to hide a series, chart/table toggle
and CSV download on every chart, dark mode, overview tiles with sparklines, "Recently updated" list, release
calendar, data status with "Delayed data" flags, and a Beveridge curve. Range and theme are remembered per browser.

## Data notes

- GDP by industry and by income: Eurostat namq_10_a10 and namq_10_gdp, seasonally and calendar adjusted.
  Nominal contributions add up exactly; real industry contributions leave a small chain-linking residual
  (shown as its own bar); real income contributions deflate each component by the GDP deflator.
- Monthly sector index: Statistics Lithuania tables S8R918, S8R630 (industry), S8R931, S8R755 (services),
  S8R920, S8R757 (retail), S8R922, S8R758 (wholesale), S8R925, S8R468 (construction in Lithuania),
  S8R926, S8R300 (construction abroad). Each sector line ends at the last month for which all of its
  groups are published (for example, retail comes out a month before wholesale).

- Euro area = EA21. GDP and contributions are seasonally and calendar adjusted chain-linked volumes.
- Inflation contributions are approximate (annual item weight × annual rate).
