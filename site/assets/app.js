// Econvitals Lithuania: page logic. Reads data/series.json and data/calendar.json and builds every section.
(function () {
  const C = window.EVCharts;

  // ── what the site shows ───────────────────────────────────────────────────────────────────────────
  const TILES = [
    { id: "gdp_real.LT", view: "yoy", label: "Real GDP growth" },
    { id: "hicp.LT", view: "yoy", label: "HICP inflation" },
    { id: "hicp_core.LT", view: "yoy", label: "Core inflation" },
    { id: "unemp_rate.LT", view: "level", label: "Unemployment rate" },
    { id: "wages.LT", view: "yoy", label: "Gross wages" },
    { id: "real_wages.LT", view: "yoy", label: "Real wages" },
    { id: "esi.LT", view: "level", label: "Economic sentiment" },
    { id: "gov_debt_q.LT", view: "level", label: "Government debt" },
  ];
  const PER = { q: "q/q", y: "y/y", a: "calendar year", c: "since 2019 Q4" };
  const PER_OPTS = (keys) => keys.map((k) => [k, { q: "q/q", y: "y/y", a: "Annual", c: "Since 2019 Q4" }[k]]);
  const perYears = (p) => (p === "a" ? 16 : p === "c" ? 20 : 6);
  const contribVariant = (tag, label) => ({
    label, subtitle: `Contributions to real GDP growth, ${label}, percentage points; dots are GDP growth`,
    bars: [["hh", "Households", 1], ["gov", "Government", 2], ["inv", "Fixed investment", 3], ["nx", "Net exports", 4],
      ["stocks", "Inventories and residual", "other"]].map(([k, l, s]) => ({ id: `gdp_contrib_${tag}_${k}.LT`, label: l, slot: s })),
    total: { id: `gdp_contrib_${tag}_total.LT`, label: `Real GDP, ${label}` },
  });
  const PROD = [["industry", "Industry", 1], ["construction", "Construction", 2], ["trade", "Trade, transport, hospitality", 3],
    ["business", "ICT, finance, real estate, business services", 4], ["public", "Public services", 5], ["other", "Agriculture and other", 6],
    ["taxes", "Net taxes on products", "other"]];
  const INC = [["comp", "Compensation of employees", 1], ["gos", "Operating surplus and mixed income", 3], ["taxes", "Net taxes on production and imports", "other"]];
  const supplyVariant = (kind, real, p) => {
    const pre = (kind === "prod" ? (real ? "pr" : "pn") : (real ? "ir" : "in"));
    const parts = (kind === "prod" ? PROD : INC).map(([k, l, s]) => ({ id: `gdp_${kind}_${pre}_${k}_${p}.LT`, label: l, slot: s }));
    if (kind === "prod" && real) parts.push({ id: `gdp_prod_pr_resid_${p}.LT`, label: "Chain-linking residual", slot: "resid" });
    return {
      subtitle: `Contributions to ${real ? "real" : "nominal"} GDP growth, ${PER[p]}, percentage points; dots are GDP growth` +
        (kind === "inc" && real ? ". Income components deflated by the GDP deflator" : ""),
      bars: parts, total: { id: `gdp_${real ? "real" : "nom"}_growth_${p}.LT`, label: `${real ? "Real" : "Nominal"} GDP, ${PER[p]}` },
      maxYears: perYears(p),
    };
  };
  const SECT = [["T", "Whole economy", 1], ["O", "Open sector (A+C)", 2], ["K", "Closed sector", 3]];
  const SECT_NAME = { T: "whole economy", O: "open sector (agriculture and manufacturing)", K: "closed sector (rest of the economy)" };
  const MEASURE = [["pers", "Per person"], ["hours", "Per hour"]];
  const deflVariant = ({ p, m }) => ({
    subtitle: m === "add"
      ? `Contributions to GDP deflator growth, ${PER[p]}, additive (unit labour costs + unit profits + unit taxes), pp; dots are the deflator`
      : `Contributions to GDP deflator growth, ${PER[p]}, multiplicative (ULC x markup x net indirect taxes), pp; dots are the deflator`,
    bars: (m === "add"
      ? [["add_ulc", "Unit labour costs", 1], ["add_up", "Unit profits", 3], ["add_uts", "Unit taxes", "other"], ["add_resid", "Statistical discrepancy", "resid"]]
      : [["mult_ulc", "Unit labour costs", 1], ["mult_markup", "Markup", 3], ["mult_tax", "Net indirect taxes", "other"]])
      .map(([k, l, s]) => ({ id: `defl_${k}_${p}.LT`, label: l, slot: s })),
    total: { id: `defl_total_${p}.LT`, label: `GDP deflator, ${PER[p]}` }, maxYears: perYears(p),
  });
  const cdefVariant = ({ p, m }) => ({
    subtitle: (m === "bol" ? "Bank of Lithuania method, equation (4)" : "Haskel-style method, with a TFP proxy") +
      `: contributions to household consumption deflator growth, ${PER[p]}, pp; dots are the deflator`,
    bars: (m === "bol"
      ? [["bol_labour", "Unit labour", 1], ["bol_surplus", "Unit surplus", 3], ["bol_taxes", "Unit net taxes", "other"], ["bol_trade", "Import and export prices", 2], ["bol_other", "Other prices and weights", "resid"]]
      : [["hask_labour", "Labour price", 1], ["hask_capital", "Capital price", 3], ["hask_productivity", "Productivity (minus)", 4], ["hask_taxes", "Unit net taxes", "other"],
        ["hask_trade", "Terms of trade", 2], ["hask_other", "Other relative prices and residuals", "resid"]])
      .map(([k, l, s]) => ({ id: `cdef_${k}_${p}.LT`, label: l, slot: s })),
    total: { id: `cdef_total_${p}.LT`, label: `Consumption deflator, ${PER[p]}` }, maxYears: perYears(p),
  });
  const ulcVariant = ({ s, m, p }) => ({
    subtitle: `Unit labour costs, ${SECT_NAME[s]}, ${PER[p]}: ` + (m === "share"
      ? "labour share and value-added price contributions, pp; dots are ULC growth"
      : `compensation ${m === "pers" ? "per employee" : "per hour"} and productivity ${m === "pers" ? "per person" : "per hour"} (minus), pp; dots are ULC growth`),
    bars: (m === "share" ? [["share_ls", "Labour share", 3], ["share_price", "Value-added prices", 4]]
      : [[`${m}_wages`, m === "pers" ? "Compensation per employee" : "Compensation per hour", 1], [`${m}_prod`, "Productivity (minus)", 2]])
      .map(([k, l, sl]) => ({ id: `ulcd_${s}_${k}_${p}.LT`, label: l, slot: sl })),
    total: { id: `ulcd_${s}_${m === "share" ? "share" : m}_total_${p}.LT`, label: `Unit labour costs, ${PER[p]}` }, maxYears: perYears(p),
  });

  const SECTIONS = [
    { id: "growth", nav: "Growth", heading: "Economic growth", intro: "Output, what drove it from the spending, production and income sides, and productivity.",
      cards: [
        { type: "lines", title: "Real GDP", concept: "gdp_real", view: "yoy" },
        { type: "contrib", title: "What drove GDP growth: spending", dims: [{ id: "p", label: "Period", options: PER_OPTS(["q", "y", "a"]), def: "y" }],
          build: ({ p }) => ({ ...contribVariant({ q: "qq", y: "yy", a: "a" }[p], PER[p]), maxYears: perYears(p) }) },
        { type: "contrib", title: "What drove GDP growth: industries and incomes", dims: [
          { id: "b", label: "Breakdown", options: [["pr", "Industries, real"], ["pn", "Industries, nominal"], ["ir", "Incomes, real"], ["in", "Incomes, nominal"]], def: "pr" },
          { id: "p", label: "Period", options: PER_OPTS(["q", "y", "a"]), def: "y" }],
          build: ({ b, p }) => supplyVariant(b[0] === "p" ? "prod" : "inc", b[1] === "r", p) },
        { type: "lines", title: "GDP components, real", view: "yoy", series: [
          { id: "consumption_real.LT", label: "Household consumption" }, { id: "government_real.LT", label: "Government consumption" },
          { id: "investment_real.LT", label: "Fixed investment" }, { id: "exports_real.LT", label: "Exports" }, { id: "imports_real.LT", label: "Imports" }] },
        { type: "lines", title: "Labour productivity", series: [{ id: "productivity_yy.LT", label: "Real GDP per person employed" }], bars: true },
        { type: "lines", title: "Nominal GDP", concept: "gdp_nominal", view: "yoy" },
      ] },
    { id: "activity", nav: "Activity", heading: "Activity and sentiment", intro: "Monthly output by sector, industry and retail compared with the euro area, and business and consumer surveys.",
      cards: [
        { type: "lines", wide: true, title: "Real activity by sector, monthly", view: "level", series: [
          { id: "sector_trade.LT", label: "Trade (retail and wholesale)" }, { id: "sector_manufacturing.LT", label: "Manufacturing (excl. refined petroleum)" },
          { id: "sector_construction.LT", label: "Construction" }, { id: "sector_services.LT", label: "Market services" }], refs: [100] },
        { type: "lines", title: "Industrial production", concept: "industrial_production", view: "yoy" },
        { type: "lines", title: "Retail trade volume", concept: "retail_trade", view: "yoy" },
        { type: "lines", title: "Construction output", concept: "construction", view: "yoy" },
        { type: "lines", title: "Economic sentiment", concept: "esi", refs: [100] },
        { type: "lines", title: "Consumer confidence", concept: "consumer_confidence" },
        { type: "lines", title: "Business confidence by sector", series: [
          { id: "industry_confidence.LT", label: "Industry" }, { id: "services_confidence.LT", label: "Services" },
          { id: "retail_confidence.LT", label: "Retail" }, { id: "construction_confidence.LT", label: "Construction" }] },
      ] },
    { id: "labour", nav: "Labour market", heading: "Labour market", intro: "Unemployment, employment and vacancies, compared with Latvia, Estonia and the euro area.",
      cards: [
        { type: "lines", title: "Unemployment rate", concept: "unemp_rate" },
        { type: "lines", title: "Youth unemployment rate", concept: "youth_unemp_rate" },
        { type: "lines", title: "Employment rate (20-64)", concept: "emp_rate" },
        { type: "lines", title: "Job vacancy rate", concept: "jvr" },
        { type: "scatter", title: "Beveridge curve", x: { id: "unemp_rate_q.LT", label: "Unemployment rate, %" }, y: { id: "jvr.LT", label: "Job vacancy rate, %" },
          subtitle: "Lithuania, quarterly; the last eight quarters highlighted" },
        { type: "lines", title: "Vacancies per unemployed person", series: [{ id: "vu_ratio.LT", label: "Lithuania" }] },
        { type: "lines", title: "Job vacancies, monthly (experimental)", series: [{ id: "vacancies_m.LT", label: "Lithuania" }] },
        { type: "lines", title: "Activity rate (20-64)", series: [{ id: "act_rate.LT", label: "Lithuania" }] },
        { type: "lines", title: "Employment (national accounts)", concept: "employment", view: "yoy" },
      ] },
    { id: "wages", nav: "Wages", heading: "Wages and labour costs", intro: "Average earnings from Statistics Lithuania, labour costs and compensation per employee.",
      cards: [
        { type: "lines", title: "Average gross monthly earnings", view: "yoy", series: [
          { id: "wages.LT", label: "Nominal" }, { id: "real_wages.LT", label: "Real (HICP-deflated)" }] },
        { type: "lines", title: "Gross monthly earnings, monthly (experimental)", view: "yoy", series: [
          { id: "wages_m.LT", label: "Whole economy" }, { id: "wages_m_public.LT", label: "Public sector" }, { id: "wages_m_private.LT", label: "Private sector" }] },
        { type: "lines", title: "Labour cost index, wages and salaries", concept: "lci", view: "yoy" },
        { type: "lines", title: "Compensation per employee", series: [
          { id: "cpe_yy.LT", label: "Nominal" }, { id: "cpe_real_yy.LT", label: "Real (HICP-deflated)" }] },
      ] },
    { id: "inflation", nav: "Inflation", heading: "Inflation", intro: "Consumer prices (HICP), what drives them, and the GDP deflator.",
      cards: [
        { type: "lines", title: "HICP inflation", concept: "hicp", view: "yoy", refs: [2] },
        { type: "lines", title: "Core inflation", concept: "hicp_core", view: "yoy", refs: [2] },
        { type: "lines", title: "Inflation by component, Lithuania", view: "yoy", series: [
          { id: "hicp.LT", label: "All items", headline: true }, { id: "hicp_services.LT", label: "Services" }, { id: "hicp_goods.LT", label: "Non-energy goods" },
          { id: "hicp_food.LT", label: "Food, alcohol, tobacco" }, { id: "hicp_energy.LT", label: "Energy" }] },
        { type: "contrib", title: "What drives inflation", maxYears: 6, variants: [{
          label: "Headline", subtitle: "Approximate contributions to annual HICP inflation, percentage points; line is headline inflation",
          bars: [["food", "Food, alcohol, tobacco", 1], ["energy", "Energy", 2], ["goods", "Non-energy goods", 3], ["services", "Services", 4]]
            .map(([k, l, s]) => ({ id: `hicp_contrib_${k}.LT`, label: l, slot: s })),
          total: { id: "hicp_yy.LT", label: "HICP inflation", asLine: true } }] },
        { type: "lines", title: "Services inflation", concept: "hicp_services", view: "yoy" },
        { type: "lines", title: "GDP deflator", concept: "gdp_deflator", view: "yoy" },
      ] },
    { id: "costs", nav: "Costs and prices", heading: "Productivity, costs and prices",
      intro: "What drives the GDP and consumption deflators, unit labour costs and profits, and productivity in the open and closed sectors.",
      cards: [
        { type: "contrib", wide: true, title: "GDP deflator decomposition", dims: [
          { id: "m", label: "Method", options: [["add", "Additive"], ["mult", "Multiplicative"]], def: "add" },
          { id: "p", label: "Period", options: PER_OPTS(["q", "y", "a"]), def: "y" }], build: deflVariant },
        { type: "lines", wide: true, title: "Unit labour costs and unit profits", view: "level", series: [
          { id: "unit_ulc.LT", label: "Unit labour costs" }, { id: "unit_up.LT", label: "Unit profits" }, { id: "unit_uts.LT", label: "Unit taxes" },
          { id: "unit_p.LT", label: "GDP deflator", headline: true }],
          subtitles: { level: "EUR per EUR 100 of real GDP (2020 prices); unit items add up to the GDP deflator" } },
        { type: "lines", title: "Markup", view: "index:2019", series: [{ id: "unit_markup.LT", label: "Value-added deflator / unit labour costs" }] },
        { type: "lines", title: "Labour share by sector", view: "level", series: SECT.map(([s, l]) => ({ id: `ls_${s}.LT`, label: l })) },
        { type: "contrib", wide: true, title: "Household consumption deflator decomposition", dims: [
          { id: "m", label: "Method", options: [["bol", "Bank of Lithuania"], ["hask", "Haskel"]], def: "bol" },
          { id: "p", label: "Period", options: PER_OPTS(["q", "y", "a", "c"]), def: "y" }], build: cdefVariant },
        { type: "lines", title: "Consumption deflator and HICP", view: "yoy", series: [
          { id: "cons_deflator.LT", label: "Household consumption deflator" }, { id: "hicp.LT", label: "HICP" }] },
        { type: "lines", wide: true, title: "Labour productivity by sector", view: "level",
          dims: [{ id: "m", label: "Measure", options: [["pers", "Per person employed"], ["hours", "Per hour worked"]], def: "pers" }],
          build: ({ m }) => SECT.map(([s, l]) => ({ id: `prod_${m}_${s}.LT`, label: l })) },
        { type: "contrib", wide: true, title: "Unit labour cost decomposition", dims: [
          { id: "s", label: "Sector", options: SECT.map(([s, l]) => [s, l]), def: "T" },
          { id: "m", label: "Method", options: [["pers", "Per person"], ["hours", "Per hour"], ["share", "Labour share and prices"]], def: "pers" },
          { id: "p", label: "Period", options: PER_OPTS(["q", "y", "a"]), def: "y" }], build: ulcVariant },
        { type: "lines", title: "Unit labour costs by sector", view: "index:2019",
          dims: [{ id: "m", label: "Measure", options: MEASURE, def: "pers" }],
          build: ({ m }) => SECT.map(([s, l]) => ({ id: `ulc_${m}_${s}.LT`, label: l })) },
        { type: "lines", title: "Compensation by sector", view: "yoy",
          dims: [{ id: "m", label: "Measure", options: [["pers", "Per employee"], ["hours", "Per hour"]], def: "pers" }],
          build: ({ m }) => SECT.map(([s, l]) => ({ id: `comp_${m}_${s}.LT`, label: l })) },
      ] },
    { id: "fiscal", nav: "Public finances", heading: "Public finances", intro: "General government balance and debt, and defence spending across the region.",
      cards: [
        { type: "lines", title: "Budget balance, last four quarters", series: [{ id: "gov_balance_4q.LT", label: "Lithuania" }], bars: true },
        { type: "lines", title: "Government debt", series: [{ id: "gov_debt_q.LT", label: "Lithuania" }] },
        { type: "lines", title: "Budget balance by country", concept: "gov_balance_a" },
        { type: "lines", title: "Government debt by country", concept: "gov_debt_a" },
        { type: "lines", title: "Defence spending", concept: "defence" },
      ] },
    { id: "external", nav: "External", heading: "External balance", intro: "The current account and the balance of goods and services.",
      cards: [
        { type: "lines", title: "Current account and trade balance", series: [
          { id: "current_account_4q.LT", label: "Current account" }, { id: "goods_services_4q.LT", label: "Goods and services" }] },
      ] },
  ];
  const GEO_SLOT = { LT: 1, EA21: 2, LV: 3, EE: 4, PL: 5 };
  const RANGES = [["3y", "3Y", 3], ["5y", "5Y", 5], ["10y", "10Y", 10], ["20y", "20Y", 20], ["all", "All", null]];

  // ── state and helpers ─────────────────────────────────────────────────────────────────────────────
  const store = {
    get: (k, d) => { try { return localStorage.getItem(`evlt.${k}`) ?? d; } catch (e) { return d; } },
    set: (k, v) => { try { localStorage.setItem(`evlt.${k}`, v); } catch (e) { /* private mode */ } },
  };
  const S = { cat: null, byId: new Map(), range: store.get("range", "10y"), charts: [], cardOf: new Map(), wins: [] };
  const parse = d3.utcParse("%Y-%m-%d");
  const el = (tag, attrs = {}, ...kids) => {
    const n = document.createElement(tag);
    Object.entries(attrs).forEach(([k, v]) => {
      if (v === null || v === undefined || v === false) return;
      if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else if (k === "class") n.className = v;
      else n.setAttribute(k, v);
    });
    kids.flat().forEach((c) => c !== null && c !== undefined && n.append(c.nodeType ? c : document.createTextNode(String(c))));
    return n;
  };
  const meta = (id) => S.byId.get(id);
  const lagOf = (freq) => (freq === "M" ? 12 : freq === "Q" ? 4 : 1);
  const viewShort = (v, freq) => ({ level: "Level", yoy: "y/y", pop: freq === "M" ? "m/m" : freq === "Q" ? "q/q" : "y/y",
    pop_ann: "q/q ann.", "index:2019": "2019=100", "ma:3": "3m avg", "ma:4": "4q avg", yoy4: "y/y, 4q avg", yoy_diff: "Change y/y" }[v] || v);
  const viewUnit = (s, v) => (["yoy", "pop", "pop_ann", "yoy4"].includes(v) ? "%" : v === "index:2019" ? "index"
    : v === "yoy_diff" ? (s.unit.includes("%") ? "pp" : s.unit) : s.unit);
  const viewLabel = (s, v) => ({
    yoy: "% change on a year earlier", pop: `% change on the previous ${s.freq === "M" ? "month" : "quarter"}`,
    pop_ann: "% change on the previous quarter, annualised", "index:2019": "Index, average 2019 = 100",
    "ma:3": `${s.unit}, 3-month moving average`, "ma:4": `${s.unit}, 4-quarter moving average`,
    yoy4: "% change of the 4-quarter average on a year earlier", yoy_diff: `Change on a year earlier, ${s.unit.includes("%") ? "percentage points" : s.unit}`,
    level: s.unit,
  }[v]);
  const suffixOf = (u) => (u === "%" || u.startsWith("% ") ? "%" : u === "pp" ? " pp" : "");
  const periodLabel = (iso, freq) => C.fmtDate(parse(iso), freq);

  function transform(s, view) {
    if (s.overrides && s.overrides[view]) return s.overrides[view].map(([d, v]) => [parse(d), v]);
    const pts = s.data.map(([d, v]) => [parse(d), v]);
    if (view === "level") return pts;
    const byKey = new Map(s.data.map(([d, v]) => [d, v]));
    const shift = (iso, months) => { const t = parse(iso); t.setUTCMonth(t.getUTCMonth() - months); return d3.utcFormat("%Y-%m-%d")(t); };
    const step = s.freq === "M" ? 1 : s.freq === "Q" ? 3 : 12;
    const out = [];
    if (view === "index:2019") {
      const base = s.data.filter(([d]) => d.startsWith("2019")).map(([, v]) => v);
      const need = s.freq === "M" ? 12 : s.freq === "Q" ? 4 : 1;
      if (base.length < need) return [];
      const b = d3.mean(base);
      return pts.map(([d, v]) => [d, v / b * 100]);
    }
    s.data.forEach(([iso, v]) => {
      const t = parse(iso);
      if (view === "yoy" || view === "yoy_diff") {
        const p = byKey.get(shift(iso, 12));
        if (p === undefined) return;
        out.push([t, view === "yoy" ? (v / p - 1) * 100 : v - p]);
      } else if (view === "pop" || view === "pop_ann") {
        const p = byKey.get(shift(iso, step));
        if (p === undefined) return;
        out.push([t, view === "pop" ? (v / p - 1) * 100 : ((v / p) ** (12 / step) - 1) * 100]);
      } else if (view === "ma:4" || view === "yoy4") {
        const w = [0, 3, 6, 9].map((k) => (k ? byKey.get(shift(iso, k)) : v));
        if (w.some((x) => x === undefined)) return;
        if (view === "ma:4") { out.push([t, d3.mean(w)]); return; }
        const w0 = [12, 15, 18, 21].map((k) => byKey.get(shift(iso, k)));
        if (w0.some((x) => x === undefined)) return;
        out.push([t, (d3.sum(w) / d3.sum(w0) - 1) * 100]);
      } else if (view === "ma:3") {
        const a = byKey.get(shift(iso, 1)), b = byKey.get(shift(iso, 2));
        if (a === undefined || b === undefined) return;
        out.push([t, (v + a + b) / 3]);
      }
    });
    return out;
  }
  function cut(data, years, endAt) {
    if (!years || !data.length) return data;
    const end = endAt || data[data.length - 1][0];
    const start = new Date(Date.UTC(end.getUTCFullYear() - years, end.getUTCMonth(), 1));
    return data.filter((d) => d[0] > start);
  }
  const rangeYears = (maxYears) => {
    const r = RANGES.find((x) => x[0] === S.range)[2];
    return maxYears ? (r ? Math.min(r, maxYears) : maxYears) : r;
  };

  // ── cards ─────────────────────────────────────────────────────────────────────────────────────────
  function seriesOf(c, sel) {
    if (c.build) { let k = 0; return c.build(sel).filter((s) => meta(s.id)).map((s) => ({ ...s, slot: s.headline ? "headline" : ++k })); }
    if (c.concept) {
      return S.cat.series.filter((s) => s.concept === c.concept)
        .sort((a, b) => (GEO_SLOT[a.geo] ?? 9) - (GEO_SLOT[b.geo] ?? 9))
        .map((s) => ({ id: s.id, label: s.geo_name, slot: GEO_SLOT[s.geo] ?? "other" }));
    }
    let k = 0;
    return c.series.filter((s) => meta(s.id)).map((s) => ({ ...s, slot: s.headline ? "headline" : ++k }));
  }
  const color = (slot) => (slot === "headline" ? C.css("--fg") : slot === "resid" ? C.css("--resid") : slot === "other" ? C.css("--c-other") : C.css(`--c${slot}`));

  function segmented(options, current, onPick, label) {
    return el("div", { class: "ev-seg", role: "group", "aria-label": label },
      options.map(([id, text]) => el("button", {
        type: "button", "aria-pressed": String(id === current), "data-id": id,
        onclick: (e) => {
          e.currentTarget.parentNode.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.id === id)));
          onPick(id);
        },
      }, text)));
  }
  function dimControls(c, st, onChange) {
    if (!c.dims) return null;
    return el("div", { class: "ev-dims" }, c.dims.map((d) => segmented(d.options, st.sel[d.id], (v) => { st.sel[d.id] = v; onChange(); }, d.label)));
  }
  // Two-handle period slider under a chart. st.win = [start, end] once the user drags it; null follows the range buttons.
  const monthsBetween = (a, b) => (b.getUTCFullYear() - a.getUTCFullYear()) * 12 + b.getUTCMonth() - a.getUTCMonth();
  function periodSlider(st, onChange) {
    const lo = el("input", { type: "range", "aria-label": "Start of period" }), hi = el("input", { type: "range", "aria-label": "End of period" });
    const fill = el("div", { class: "ev-fill" }), label = el("span", { class: "ev-win-label" });
    const reset = el("button", { type: "button", class: "ev-link", onclick: () => { st.win = null; onChange(); } }, "Reset period");
    const node = el("div", { class: "ev-win" }, el("div", { class: "ev-slider" }, el("div", { class: "ev-track" }), fill, lo, hi),
      el("div", { class: "ev-win-row" }, label, reset));
    let x0 = null, step = 3;
    const toDate = (k) => new Date(Date.UTC(x0.getUTCFullYear(), x0.getUTCMonth() + k * step, 1));
    const onInput = (e) => {
      let a = +lo.value, b = +hi.value;
      if (a > b) { if (e.target === lo) a = b; else b = a; lo.value = a; hi.value = b; }
      st.win = [toDate(a), toDate(b)];
      onChange();
    };
    lo.addEventListener("input", onInput); hi.addEventListener("input", onInput);
    node.update = (min, max, from, to, freq) => {
      if (!min || !max || !from || !to) { node.hidden = true; return; }
      node.hidden = false;
      step = freq === "M" ? 1 : freq === "A" ? 12 : 3; x0 = min;
      const n = Math.max(1, Math.round(monthsBetween(min, max) / step));
      const idx = (d) => Math.max(0, Math.min(n, Math.round(monthsBetween(min, d) / step)));
      [lo, hi].forEach((i) => { i.min = 0; i.max = n; i.step = 1; });
      lo.value = idx(from); hi.value = idx(to);
      lo.style.zIndex = +lo.value >= n ? 3 : 1;   // so the start handle can still be dragged when both sit at the right end
      fill.style.left = `${(lo.value / n) * 100}%`; fill.style.right = `${100 - (hi.value / n) * 100}%`;
      label.textContent = `${C.fmtDate(from, freq)} – ${C.fmtDate(to, freq)}`;
      reset.hidden = !st.win;
    };
    S.wins.push(st);
    return node;
  }
  const inWin = (data, win) => data.filter((d) => d[0] >= win[0] && d[0] <= win[1]);
  const span = (arrs) => {
    const all = arrs.flat();
    return all.length ? [d3.min(all, (d) => d[0]), d3.max(all, (d) => d[0])] : [null, null];
  };
  const initSel = (c) => Object.fromEntries((c.dims || []).map((d) => [d.id, d.def ?? d.options[0][0]]));
  const allSel = (c) => (c.dims || []).reduce((acc, d) => acc.flatMap((a) => d.options.map(([v]) => ({ ...a, [d.id]: v }))), [{}]);
  const freqTag = (ids) => {
    const f = Array.from(new Set(ids.map((i) => meta(i)?.freq).filter(Boolean)));
    return el("span", { class: "ev-freq", title: "Frequency of the data" }, f.map((x) => ({ M: "Monthly", Q: "Quarterly", A: "Annual" }[x])).join(" / "));
  };

  function foot(node, ids, st, redraw, csv) {
    const ms = ids.map(meta).filter(Boolean);
    const sources = Array.from(new Set(ms.map((m) => `${m.source} (${m.ref})`)));
    const latest = ms.reduce((a, m) => (m.last_date > a.last_date ? m : a), ms[0]);
    const stale = ms.filter((m) => m.stale);
    const notes = Array.from(new Set(ms.map((m) => m.notes).filter(Boolean)));
    node.replaceChildren(
      el("div", {}, el("div", {}, `Source: ${sources.join("; ")}. Latest: ${periodLabel(latest.last_date, latest.freq)}.`),
        notes.length ? el("div", { class: "ev-notes" }, notes[0]) : null),
      el("div", { class: "ev-foot-btns" },
        stale.length ? el("span", { class: "ev-badge", title: stale.map((m) => `${m.geo_name}: latest ${periodLabel(m.last_date, m.freq)}`).join("\n") }, "Delayed data") : null,
        el("button", { type: "button", class: "ev-link", onclick: () => { st.table = !st.table; redraw(); } }, st.table ? "Chart" : "Table"),
        el("button", { type: "button", class: "ev-link", onclick: csv }, "CSV")));
  }

  function table(node, cols, freq) {
    const dates = Array.from(new Set(cols.flatMap((c) => c.data.map((d) => +d[0])))).sort((a, b) => b - a);
    const maps = cols.map((c) => new Map(c.data.map((d) => [+d[0], d[1]])));
    node.replaceChildren(el("div", { class: "ev-tablewrap" }, el("table", { class: "ev-table" },
      el("thead", {}, el("tr", {}, el("th", {}, "Period"), cols.map((c) => el("th", {}, c.label)))),
      el("tbody", {}, dates.map((d) => el("tr", {}, el("td", {}, C.fmtDate(new Date(d), freq)),
        maps.map((mp, k) => el("td", {}, mp.has(d) ? C.fmtNum(mp.get(d), cols[k].unit) : ""))))))));
  }

  function downloadCsv(title, cols, freq) {
    const dates = Array.from(new Set(cols.flatMap((c) => c.data.map((d) => +d[0])))).sort((a, b) => a - b);
    const maps = cols.map((c) => new Map(c.data.map((d) => [+d[0], d[1]])));
    const q = (s) => `"${String(s).replace(/"/g, '""')}"`;
    const lines = [["period", ...cols.map((c) => q(c.label))].join(",")]
      .concat(dates.map((d) => [C.fmtDate(new Date(d), freq), ...maps.map((mp) => (mp.has(d) ? +mp.get(d).toFixed(4) : ""))].join(",")));
    const a = el("a", { href: URL.createObjectURL(new Blob([lines.join("\n") + "\n"], { type: "text/csv" })),
      download: `${title.toLowerCase().replace(/[^a-z0-9]+/g, "_")}.csv` });
    document.body.append(a); a.click(); a.remove();
  }

  function linesCard(c) {
    let slider;
    const st0 = { sel: initSel(c) };
    let series = seriesOf(c, st0.sel);
    if (!series.length) return null;
    let ms = series.map((s) => meta(s.id));
    const common = ms.map((m) => m.views).reduce((a, b) => a.filter((v) => b.includes(v)));
    const st = { sel: st0.sel, view: c.view && common.includes(c.view) ? c.view : common.includes(ms[0].default_view) ? ms[0].default_view : common[0], hidden: new Set(), table: false };
    const freq = ms[0].freq;
    const sub = el("p", { class: "ev-sub" }), legend = el("div", { class: "ev-legend" }), chart = el("div", { class: "ev-chart" }), ft = el("div", { class: "ev-foot" });
    const card = el("article", { class: c.wide ? "ev-card ev-wide" : "ev-card", id: `card-${slug(c.title)}` },
      el("div", { class: "ev-card-head" }, el("h3", {}, c.title, " ", freqTag(series.map((s) => s.id))),
        common.length > 1 ? segmented(common.map((v) => [v, viewShort(v, freq)]), st.view, (v) => { st.view = v; draw(); }, "Transformation") : null),
      dimControls(c, st, () => { series = seriesOf(c, st.sel); ms = series.map((s) => meta(s.id)); st.hidden.clear(); draw(); }),
      sub, legend, chart, slider = periodSlider(st, () => draw()), ft);
    const shown = () => {
      const vis = series.filter((s) => !st.hidden.has(s.id)).map((s) => ({ s, m: meta(s.id), d: transform(meta(s.id), st.view) }));
      const end = d3.max(vis, (v) => (v.d.length ? v.d[v.d.length - 1][0] : null));  // one window for all series
      const out = vis.map(({ s, m, d }) => ({ label: s.label, color: color(s.slot), unit: viewUnit(m, st.view), suffix: suffixOf(viewUnit(m, st.view)),
        data: st.win ? inWin(d, st.win) : cut(d, rangeYears(c.maxYears), end), bars: c.bars && series.length === 1, width: s.slot === 1 || s.slot === "headline" ? 2.4 : 1.7 }));
      const [min, max] = span(vis.map((v) => v.d)), [from, to] = span(out.map((o) => o.data));
      slider.update(min, max, from, to, ms[0].freq);
      return out;
    };
    const draw = () => {
      sub.textContent = c.subtitles?.[st.view] || c.subtitle || viewLabel(ms[0], st.view);
      legend.replaceChildren(...(series.length > 1 ? series.map((s) => el("button", {
        type: "button", "aria-pressed": String(!st.hidden.has(s.id)), title: "Show or hide",
        onclick: () => { st.hidden.has(s.id) ? st.hidden.delete(s.id) : st.hidden.add(s.id); draw(); },
      }, el("span", { class: "ev-sw", style: `background:${color(s.slot)}` }), s.label)) : []));
      const data = shown();
      const unit = viewUnit(ms[0], st.view);
      if (st.table) table(chart, data, freq);
      else C.lines(chart, data, { unit, freq, suffix: suffixOf(unit), refs: st.view === "level" || (st.view === "yoy" && c.refs?.[0] === 2) ? c.refs : st.view === "index:2019" ? [100] : [] });
      foot(ft, series.map((s) => s.id), st, draw, () => downloadCsv(`${c.title}_${st.view}`, data, freq));
    };
    S.charts.push(draw);
    (c.build ? allSel(c).flatMap((x) => seriesOf(c, x)) : series).forEach((s) => S.cardOf.has(s.id) || S.cardOf.set(s.id, card.id));
    return card;
  }

  function contribCard(c) {
    const st = { vi: 0, table: false, sel: initSel(c) };
    const cur = () => (c.build ? c.build(st.sel) : c.variants[st.vi]);
    if (!meta(cur().total.id)) return null;
    const variants = c.build ? allSel(c).map(c.build) : c.variants;
    const ftag = freqTag([cur().total.id]);
    const slider = periodSlider(st, () => draw());
    const sub = el("p", { class: "ev-sub" }), legend = el("div", { class: "ev-legend" }), chart = el("div", { class: "ev-chart" }), ft = el("div", { class: "ev-foot" });
    const card = el("article", { class: c.wide ? "ev-card ev-wide" : "ev-card", id: `card-${slug(c.title)}` },
      el("div", { class: "ev-card-head" }, el("h3", {}, c.title, " ", ftag),
        !c.build && c.variants.length > 1 ? segmented(c.variants.map((v, i) => [String(i), v.label]), "0", (i) => { st.vi = +i; draw(); }, "Breakdown") : null),
      dimControls(c, st, () => draw()), sub, legend, chart, slider, ft);
    const draw = () => {
      const v = cur();
      const freq = meta(v.total.id).freq;
      ftag.textContent = freqTag([v.total.id]).textContent;
      sub.textContent = v.subtitle;
      legend.replaceChildren(...v.bars.filter((b) => meta(b.id)).map((b) => el("span", { class: "ev-leg" }, el("span", { class: "ev-sw", style: `background:${color(b.slot)}` }), b.label)),
        el("span", { class: "ev-leg" }, el("span", { class: v.total.asLine ? "ev-sw ev-sw-line" : "ev-sw ev-sw-dot", style: `background:${C.css("--fg")}` }), v.total.label));
      const yrs = rangeYears(v.maxYears ?? c.maxYears);
      const full = v.bars.filter((b) => meta(b.id)).map((b) => ({ b, d: transform(meta(b.id), "level") }));
      const tfull = transform(meta(v.total.id), "level");
      const fend = d3.max(full, (x) => (x.d.length ? x.d[x.d.length - 1][0] : null));
      const win = (d) => (st.win ? inWin(d, st.win) : cut(d, yrs, fend));
      const bars = full.map(({ b, d }) => ({ label: b.label, color: color(b.slot), unit: "pp", data: win(d) }));
      const total = { label: v.total.label, asLine: v.total.asLine, unit: "%", data: win(tfull) };
      { const [min, max] = span(full.map((x) => x.d)), [from, to] = span(bars.map((b) => b.data)); slider.update(min, max, from, to, freq); }
      const lastBar = d3.max(bars.flatMap((b) => b.data.map((d) => +d[0])));
      total.data = total.data.filter((d) => +d[0] <= lastBar);
      if (st.table) table(chart, [total, ...bars], freq);
      else C.contrib(chart, bars, total, { freq });
      foot(ft, [v.total.id, ...v.bars.map((b) => b.id)].filter(meta), st, draw, () => downloadCsv(`${c.title}_${v.label}`, [total, ...bars], freq));
    };
    S.charts.push(draw);
    variants.forEach((v) => [v.total, ...v.bars].forEach((b) => S.cardOf.has(b.id) || S.cardOf.set(b.id, card.id)));
    return card;
  }

  function scatterCard(c) {
    if (!meta(c.x.id) || !meta(c.y.id)) return null;
    const chart = el("div", { class: "ev-chart" }), ft = el("div", { class: "ev-foot" });
    const st = { table: false };
    const card = el("article", { class: "ev-card", id: `card-${slug(c.title)}` },
      el("div", { class: "ev-card-head" }, el("h3", {}, c.title, " ", freqTag([c.x.id]))), el("p", { class: "ev-sub" }, c.subtitle), chart, ft);
    const draw = () => {
      const xs = { label: c.x.label, unit: "%", data: cut(transform(meta(c.x.id), "level"), rangeYears(null)) };
      const ys = { label: c.y.label, unit: "%", data: cut(transform(meta(c.y.id), "level"), rangeYears(null)) };
      if (st.table) table(chart, [xs, ys], "Q");
      else C.scatter(chart, xs, ys, { xLabel: c.x.label, yLabel: c.y.label, recent: 8 });
      foot(ft, [c.x.id, c.y.id], st, draw, () => downloadCsv(c.title, [xs, ys], "Q"));
    };
    S.charts.push(draw);
    [c.x.id, c.y.id].forEach((i) => S.cardOf.has(i) || S.cardOf.set(i, card.id));
    return card;
  }
  const slug = (t) => t.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "");

  // ── overview ──────────────────────────────────────────────────────────────────────────────────────
  function overview() {
    const tiles = el("div", { class: "ev-tiles" });
    TILES.forEach((t) => {
      const m = meta(t.id);
      if (!m) return;
      const d = transform(m, t.view);
      if (!d.length) return;
      const [last, prev] = [d[d.length - 1], d[d.length - 2]];
      const unit = viewUnit(m, t.view);
      const chg = prev ? last[1] - prev[1] : null;
      const spark = el("div", { class: "ev-spark" });
      const tile = el("button", { type: "button", class: "ev-tile", onclick: () => goTo(S.cardOf.get(t.id)) },
        el("div", { class: "ev-tile-l" }, t.label),
        el("div", { class: "ev-tile-v" }, C.fmtNum(last[1], unit), el("small", {}, suffixOf(unit) || (unit.startsWith("%") ? "% GDP" : ""))),
        el("div", { class: "ev-tile-m" }, `${t.view === "level" ? "" : viewShort(t.view, m.freq) + " · "}${C.fmtDate(last[0], m.freq)}`,
          chg !== null ? el("span", { class: "ev-chg" }, Math.abs(chg) < 0.05 ? " · no change"
            : ` · ${chg > 0 ? "▲" : "▼"} ${C.fmtNum(Math.abs(chg), "pp")} ${unit === "index" || unit.startsWith("Index") ? "pts" : "pp"}`) : null),
        spark);
      tiles.append(tile);
      S.charts.push(() => C.spark(spark, cut(d, 5), C.css("--c1")));
    });
    const since = (s) => s.new_data_since || "";
    const recent = S.cat.series.filter((s) => s.geo === "LT" && S.cardOf.has(s.id) && !s.id.includes("contrib") && !s.id.startsWith("gdp_prod") && !s.id.startsWith("gdp_inc"))
      .sort((a, b) => since(b).localeCompare(since(a)) || b.last_date.localeCompare(a.last_date)).slice(0, 12);
    const rel = el("ul", { class: "ev-releases" }, recent.map((s) => {
      const v = s.default_view, d = transform(s, v), unit = viewUnit(s, v);
      const last = d[d.length - 1];
      return el("li", {}, el("a", { href: `#${S.cardOf.get(s.id)}`, onclick: (e) => { e.preventDefault(); goTo(S.cardOf.get(s.id)); },
        title: s.new_data_since ? `New data on ${s.new_data_since}` : null },
      el("span", {}, s.title, s.new_data_since && (parse(S.cat.today) - parse(s.new_data_since)) / 864e5 <= 7 ? el("span", { class: "ev-new" }, "new") : null),
      el("span", { class: "ev-when" }, periodLabel(s.last_date, s.freq)),
      el("span", { class: "ev-val" }, last ? `${C.fmtNum(last[1], unit)}${suffixOf(unit)}${v === "yoy" ? " y/y" : ""}` : "")));
    }));
    const stale = S.cat.series.filter((s) => s.stale && S.cardOf.has(s.id));
    const status = el("details", { class: "ev-status" },
      el("summary", {}, `Data status: ${S.cat.series.length} series · built ${S.cat.today}${stale.length ? ` · ${stale.length} delayed` : " · all current"}`),
      stale.length ? el("ul", {}, stale.map((s) => el("li", {}, `${s.title}, ${s.geo_name}: latest ${periodLabel(s.last_date, s.freq)}`))) : el("p", {}, "Every series has its usual latest period."));
    const sec = el("section", { class: "ev-sec", id: "overview" },
      el("h2", {}, "Overview"), el("p", { class: "ev-intro" }, "The latest readings for Lithuania. Changes are against the previous period. Click a tile for its chart."),
      tiles,
      el("div", { class: "ev-two" },
        el("div", { class: "ev-card" }, el("h3", {}, "Recently updated"), el("p", { class: "ev-sub" }, "Lithuanian series, newest figures first. Click to see the chart"), rel, status),
        calendarCard()));
    return sec;
  }

  function calendarCard() {
    const box = el("div", { class: "ev-cal" }, el("p", { class: "ev-sub" }, "Loading…"));
    const card = el("div", { class: "ev-card", id: "calendar" }, el("h3", {}, "Coming up"),
      el("p", { class: "ev-sub" }, "Scheduled releases. Eurostat release calendar (EU-wide releases that include Lithuania) and Statistics Lithuania dates listed in calendar_lt.csv"), box);
    fetch("data/calendar.json", { cache: "no-cache" }).then((r) => r.json()).then((cal) => {
      const ev = cal.events || [];
      if (!ev.length) { box.replaceChildren(el("p", {}, cal.errors?.length ? "The release calendar could not be read at the last update." : "No releases scheduled in the coming weeks.")); return; }
      let showAll = false;
      const render = () => {
        const list = showAll ? ev : ev.slice(0, 10);
        const byDay = d3.group(list, (e) => e.date);
        box.replaceChildren(...Array.from(byDay, ([day, items]) => el("div", { class: "ev-cal-day" },
          el("div", { class: "ev-cal-date" }, new Date(day + "T12:00:00Z").toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" })),
          el("ul", {}, items.map((e) => el("li", {},
            el("a", { href: `#${e.section}`, onclick: (x) => { x.preventDefault(); goTo(e.section); } }, e.title),
            e.period ? el("span", { class: "ev-when" }, ` ${e.period}`) : null,
            el("span", { class: "ev-src" }, ` · ${e.source}${e.time ? ", " + e.time : ""}`)))))),
        ev.length > 10 ? el("button", { type: "button", class: "ev-link", onclick: () => { showAll = !showAll; render(); } }, showAll ? "Show fewer" : `Show all ${ev.length} releases`) : null);
      };
      render();
    }).catch(() => box.replaceChildren(el("p", {}, "The release calendar could not be loaded.")));
    return card;
  }

  function goTo(id) {
    const t = id && document.getElementById(id);
    if (!t) return;
    t.scrollIntoView({ behavior: "smooth", block: "start" });
    history.replaceState(null, "", `#${id}`);
    t.classList.add("ev-flash"); setTimeout(() => t.classList.remove("ev-flash"), 1600);
  }

  // ── page ──────────────────────────────────────────────────────────────────────────────────────────
  function build() {
    const root = document.getElementById("ev-root");
    root.replaceChildren();
    S.charts = []; S.cardOf = new Map();
    const secs = SECTIONS.map((sec) => {
      const grid = el("div", { class: "ev-grid" });
      sec.cards.forEach((c) => {
        const card = c.type === "lines" ? linesCard(c) : c.type === "contrib" ? contribCard(c) : c.type === "scatter" ? scatterCard(c) : null;
        if (card) grid.append(card);
      });
      return el("section", { class: "ev-sec", id: sec.id }, el("h2", {}, sec.heading), el("p", { class: "ev-intro" }, sec.intro), grid);
    });
    root.append(overview(), ...secs);
    document.getElementById("ev-updated").textContent = new Date(S.cat.generated).toLocaleString("en-GB",
      { day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Europe/Vilnius" }) + " (Vilnius time)";
    redrawAll();
    if (location.hash) setTimeout(() => { const t = document.getElementById(location.hash.slice(1)); if (t) t.scrollIntoView({ block: "start" }); }, 200);
  }
  const redrawAll = () => S.charts.forEach((d) => { try { d(); } catch (e) { console.error(e); } });

  function controls() {
    const nav = document.getElementById("ev-nav");
    nav.replaceChildren(...[["overview", "Overview"], ...SECTIONS.map((s) => [s.id, s.nav]), ["calendar", "Calendar"], ["about", "About"]]
      .map(([id, t]) => el("a", { href: `#${id}`, "data-sec": id, onclick: (e) => { e.preventDefault(); goTo(id); } }, t)));
    const rng = document.getElementById("ev-range");
    rng.replaceChildren(segmented(RANGES.map(([id, t]) => [id, t]), S.range, (id) => { S.range = id; store.set("range", id); S.wins.forEach((w) => { w.win = null; }); redrawAll(); }, "Time range"));
    const btn = document.getElementById("ev-theme");
    const setTheme = (t) => {
      document.documentElement.dataset.theme = t;
      btn.setAttribute("aria-pressed", String(t === "dark"));
      btn.textContent = t === "dark" ? "Light mode" : "Dark mode";
    };
    setTheme(store.get("theme", matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
    btn.addEventListener("click", () => {
      const t = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      store.set("theme", t); setTheme(t); redrawAll();
    });
    const obs = new IntersectionObserver((entries) => entries.forEach((e) => {
      if (e.isIntersecting) nav.querySelectorAll("a").forEach((a) => a.classList.toggle("active", a.dataset.sec === e.target.id));
    }), { rootMargin: "-40% 0px -55% 0px" });
    document.querySelectorAll(".ev-sec, #about").forEach((s) => obs.observe(s));
    let w = innerWidth;
    addEventListener("resize", () => { if (Math.abs(innerWidth - w) < 30) return; w = innerWidth; clearTimeout(S.rt); S.rt = setTimeout(redrawAll, 150); });
  }

  fetch("data/series.json", { cache: "no-cache" }).then((r) => r.json()).then((cat) => {
    S.cat = cat;
    cat.series.forEach((s) => S.byId.set(s.id, s));
    build();
    controls();
  }).catch((e) => {
    document.getElementById("ev-root").replaceChildren(el("p", { class: "ev-error" }, "The data could not be loaded. Please try again later."));
    console.error(e);
  });
})();
