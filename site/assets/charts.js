// Charts for Econvitals Lithuania (d3 v7). Every function draws into a container and redraws from scratch.
window.EVCharts = (function () {
  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const slot = (s) => (s === "headline" ? css("--fg") : css(`--c${s}`) || css("--c-other"));
  const fmtNum = (v, unit) => {
    if (v === null || v === undefined || Number.isNaN(v)) return "–";
    const a = Math.abs(v);
    const d = unit === "ratio" || (a < 1 && a > 0 && unit !== "%" && unit !== "pp") ? 2 : a >= 1000 ? 0 : 1;
    return d3.format(`,.${d}f`)(v).replace(/,/g, " ").replace("−", "-");
  };
  const fmtDate = (d, freq) => freq === "M" ? d3.utcFormat("%b %Y")(d)
    : freq === "Q" ? `Q${Math.floor(d.getUTCMonth() / 3) + 1} ${d.getUTCFullYear()}` : String(d.getUTCFullYear());

  function frame(node, height) {
    node.replaceChildren();
    const W = Math.max(280, node.clientWidth || 600);
    const H = height || (W < 480 ? 220 : 260);
    const wrap = d3.select(node).append("div").attr("class", "ev-chartwrap");
    const svg = wrap.append("svg").attr("viewBox", `0 0 ${W} ${H}`).attr("width", "100%").attr("height", H);
    const tip = wrap.append("div").attr("class", "ev-tip").style("display", "none");
    return { wrap, svg, tip, W, H };
  }

  function yAxis(svg, y, unit, W, m) {
    const ticks = y.ticks(5);
    const step = ticks.length > 1 ? Math.abs(ticks[1] - ticks[0]) : 1;
    const dec = step < 0.1 ? 2 : step < 1 ? 1 : 0;
    const f = (t) => d3.format(`,.${dec}f`)(t).replace(/,/g, " ").replace("−", "-");
    const g = svg.append("g").attr("class", "ev-axis");
    let maxw = 0;
    ticks.forEach((t) => {
      const tx = g.append("text").text(f(t));
      maxw = Math.max(maxw, tx.node().getComputedTextLength() || f(t).length * 6.5);
    });
    g.remove();
    m.l = Math.ceil(maxw) + 12;
    return { ticks, f };
  }

  function drawFrame(svg, x, y, m, W, H, ticks, f, freq, span) {
    const g = svg.append("g");
    g.append("g").attr("class", "ev-grid").selectAll("line").data(ticks).join("line")
      .attr("x1", m.l).attr("x2", W - m.r).attr("y1", (t) => y(t)).attr("y2", (t) => y(t));
    g.append("g").attr("class", "ev-axis").attr("transform", `translate(${m.l},0)`)
      .call(d3.axisLeft(y).tickValues(ticks).tickSize(0).tickPadding(6).tickFormat(f)).select(".domain").remove();
    const nx = Math.max(2, Math.min(8, Math.floor((W - m.l - m.r) / 75)));
    const years = span / (365.25 * 864e5);
    let ticks2, tf;
    if (years >= 3.5 || freq === "A") {
      const every = Math.max(1, Math.ceil(years / nx));
      ticks2 = x.ticks(d3.utcYear.every(every)); tf = d3.utcFormat("%Y");
    } else {
      const months = Math.max(3, Math.ceil((years * 12) / nx / 3) * 3);
      ticks2 = x.ticks(d3.utcMonth.every(months)).filter((d) => d.getUTCMonth() % 3 === 0); tf = d3.utcFormat("%b %y");
    }
    g.append("g").attr("class", "ev-axis").attr("transform", `translate(0,${H - m.b})`)
      .call(d3.axisBottom(x).tickValues(ticks2).tickSize(0).tickPadding(8).tickFormat(tf)).select(".domain").remove();
    const [y0, y1] = y.domain();
    if (y0 < 0 && y1 > 0) g.append("line").attr("class", "ev-zero").attr("x1", m.l).attr("x2", W - m.r).attr("y1", y(0)).attr("y2", y(0));
    return g;
  }

  function placeTip(tip, node, px, W) {
    const scale = node.clientWidth / W;
    const tw = tip.node().offsetWidth || 160;
    let left = px * scale + 12;
    if (left + tw > node.clientWidth) left = px * scale - tw - 12;
    tip.style("left", `${Math.max(0, left)}px`).style("top", "4px");
  }

  // series: [{label, color, data: [[Date, v]], bars?, dash?, width?}], opts: {unit, freq, refs:[]}
  function lines(node, series, opts) {
    const all = series.flatMap((s) => s.data);
    if (!all.length) { node.replaceChildren(Object.assign(document.createElement("p"), { className: "ev-empty", textContent: "No data in this range" })); return; }
    const { svg, tip, W, H } = frame(node, opts.height);
    const m = { t: 10, r: 14, b: 26, l: 40 };
    let lo = d3.min(all, (d) => d[1]), hi = d3.max(all, (d) => d[1]);
    (opts.refs || []).forEach((r) => { lo = Math.min(lo, r); hi = Math.max(hi, r); });
    if (series.some((s) => s.bars) || opts.zero) { lo = Math.min(lo, 0); hi = Math.max(hi, 0); }
    const pad = (hi - lo) * 0.08 || 1;
    const y = d3.scaleLinear().domain([lo >= 0 ? Math.max(0, lo - pad) : lo - pad, hi + pad]).nice(5);
    const { ticks, f } = yAxis(svg, y, opts.unit, W, m);
    y.range([H - m.b, m.t]);
    const x0 = d3.min(all, (d) => d[0]), x1 = d3.max(all, (d) => d[0]);
    const stepDays = opts.freq === "M" ? 31 : opts.freq === "A" ? 365 : 92;
    const half = series.some((s) => s.bars) ? stepDays * 864e5 * 0.5 : 0;
    const x = d3.scaleUtc().domain([new Date(+x0 - half), new Date(+x1 + half)]).range([m.l, W - m.r]);
    drawFrame(svg, x, y, m, W, H, ticks, f, opts.freq, +x1 - +x0);
    (opts.refs || []).forEach((r) => svg.append("line").attr("class", "ev-ref").attr("x1", m.l).attr("x2", W - m.r).attr("y1", y(r)).attr("y2", y(r)));
    const bw = Math.max(1, (x(new Date(+x0 + stepDays * 864e5)) - x(x0)) * 0.7);
    series.filter((s) => s.bars).forEach((s) => {
      svg.append("g").selectAll("rect").data(s.data).join("rect")
        .attr("x", (d) => x(d[0]) - bw / 2).attr("width", bw)
        .attr("y", (d) => y(Math.max(0, d[1]))).attr("height", (d) => Math.max(0.5, Math.abs(y(d[1]) - y(0))))
        .style("fill", s.color).style("opacity", 0.85);
    });
    series.filter((s) => !s.bars).forEach((s) => {
      const ln = d3.line().defined((d) => d[1] !== null).x((d) => x(d[0])).y((d) => y(d[1]));
      svg.append("path").datum(s.data).attr("fill", "none").attr("d", ln)
        .style("stroke", s.color).style("stroke-width", s.width || 2).style("stroke-dasharray", s.dash || null)
        .style("stroke-linejoin", "round");
      if (s.data.length === 1) svg.append("circle").attr("cx", x(s.data[0][0])).attr("cy", y(s.data[0][1])).attr("r", 3).style("fill", s.color);
    });
    hover(svg, tip, node, x, y, m, W, H, series, opts);
  }

  function hover(svg, tip, node, x, y, m, W, H, series, opts) {
    const dates = Array.from(new Set(series.flatMap((s) => s.data.map((d) => +d[0])))).sort((a, b) => a - b);
    const maps = series.map((s) => new Map(s.data.map((d) => [+d[0], d[1]])));
    const rule = svg.append("line").attr("class", "ev-hover").attr("y1", m.t).attr("y2", H - m.b).style("display", "none");
    svg.append("rect").attr("x", m.l).attr("y", m.t).attr("width", W - m.l - m.r).attr("height", H - m.t - m.b)
      .attr("fill", "transparent")
      .on("pointermove", (ev) => {
        const [mx] = d3.pointer(ev);
        const t = +x.invert(mx);
        const i = d3.bisectCenter(dates, t);
        const d = dates[i];
        if (d === undefined) return;
        rule.style("display", null).attr("x1", x(new Date(d))).attr("x2", x(new Date(d)));
        tip.style("display", null).selectAll("*").remove();
        tip.append("div").attr("class", "ev-tip-h").text(fmtDate(new Date(d), opts.freq));
        series.forEach((s, k) => {
          const v = maps[k].get(d);
          if (v === undefined || v === null) return;
          const r = tip.append("div").attr("class", "ev-tip-r");
          r.append("span").attr("class", "ev-sw").style("background", s.color);
          r.append("span").text(s.label);
          r.append("b").text(fmtNum(v, s.unit || opts.unit) + (s.suffix ?? opts.suffix ?? ""));
        });
        placeTip(tip, node, x(new Date(d)), W);
      })
      .on("pointerleave", () => { tip.style("display", "none"); rule.style("display", "none"); });
  }

  // bars: [{label, color, data}], total: {label, data, asLine}
  function contrib(node, bars, total, opts) {
    const dates = Array.from(new Set([...bars.flatMap((b) => b.data.map((d) => +d[0]))])).sort((a, b) => a - b);
    if (!dates.length) { node.replaceChildren(Object.assign(document.createElement("p"), { className: "ev-empty", textContent: "No data in this range" })); return; }
    const maps = bars.map((b) => new Map(b.data.map((d) => [+d[0], d[1]])));
    const tmap = new Map(total.data.map((d) => [+d[0], d[1]]));
    let lo = 0, hi = 0;
    dates.forEach((d) => {
      let p = 0, n = 0;
      maps.forEach((mp) => { const v = mp.get(d) || 0; if (v > 0) p += v; else n += v; });
      lo = Math.min(lo, n, tmap.get(d) ?? 0); hi = Math.max(hi, p, tmap.get(d) ?? 0);
    });
    const { svg, tip, W, H } = frame(node, opts.height);
    const m = { t: 10, r: 14, b: 26, l: 40 };
    const pad = (hi - lo) * 0.06 || 1;
    const y = d3.scaleLinear().domain([lo - pad, hi + pad]).nice(5);
    const { ticks, f } = yAxis(svg, y, "pp", W, m);
    y.range([H - m.b, m.t]);
    const stepDays = opts.freq === "M" ? 31 : opts.freq === "A" ? 365 : 92;
    const x0 = new Date(dates[0]), x1 = new Date(dates[dates.length - 1]);
    const half = stepDays * 864e5 * 0.5;
    const x = d3.scaleUtc().domain([new Date(+x0 - half), new Date(+x1 + half)]).range([m.l, W - m.r]);
    drawFrame(svg, x, y, m, W, H, ticks, f, opts.freq, +x1 - +x0);
    const bw = Math.max(1, (x(new Date(+x0 + stepDays * 864e5)) - x(x0)) * 0.72);
    const g = svg.append("g");
    dates.forEach((d) => {
      let p = 0, n = 0;
      bars.forEach((b, k) => {
        const v = maps[k].get(d);
        if (v === undefined || v === null) return;
        const a = v >= 0 ? p : n, e = a + v;
        if (v >= 0) p = e; else n = e;
        g.append("rect").attr("x", x(new Date(d)) - bw / 2).attr("width", bw)
          .attr("y", y(Math.max(a, e))).attr("height", Math.max(0.5, Math.abs(y(a) - y(e)))).style("fill", b.color);
      });
    });
    const tdata = total.data.filter((d) => +d[0] >= dates[0] && +d[0] <= dates[dates.length - 1]);
    if (total.asLine) {
      svg.append("path").datum(tdata).attr("fill", "none").style("stroke", css("--fg")).style("stroke-width", 2)
        .attr("d", d3.line().x((d) => x(d[0])).y((d) => y(d[1])));
    } else {
      svg.append("g").selectAll("circle").data(tdata).join("circle").attr("cx", (d) => x(d[0])).attr("cy", (d) => y(d[1]))
        .attr("r", Math.min(4, Math.max(2, bw / 3))).style("fill", css("--fg")).style("stroke", css("--panel")).style("stroke-width", 1);
    }
    const series = [{ label: total.label, color: css("--fg"), data: total.data, unit: "%", suffix: total.suffix ?? "%" },
      ...bars.map((b) => ({ label: b.label, color: b.color, data: b.data, unit: "pp", suffix: " pp" }))];
    hover(svg, tip, node, x, y, m, W, H, series, { freq: opts.freq });
  }

  // connected scatter of two series on common dates; the last `recent` points highlighted
  function scatter(node, xs, ys, opts) {
    const ym = new Map(ys.data.map((d) => [+d[0], d[1]]));
    const pts = xs.data.filter((d) => ym.has(+d[0])).map((d) => ({ t: d[0], x: d[1], y: ym.get(+d[0]) }));
    if (!pts.length) { node.replaceChildren(); return; }
    const { svg, tip, W, H } = frame(node, opts.height || 300);
    const m = { t: 12, r: 18, b: 40, l: 44 };
    const xd = d3.extent(pts, (p) => p.x), yd = d3.extent(pts, (p) => p.y);
    const x = d3.scaleLinear().domain([xd[0] - 0.5, xd[1] + 0.5]).nice().range([m.l, W - m.r]);
    const y = d3.scaleLinear().domain([Math.max(0, yd[0] - 0.3), yd[1] + 0.3]).nice().range([H - m.b, m.t]);
    svg.append("g").attr("class", "ev-grid").selectAll("line").data(y.ticks(5)).join("line")
      .attr("x1", m.l).attr("x2", W - m.r).attr("y1", (t) => y(t)).attr("y2", (t) => y(t));
    svg.append("g").attr("class", "ev-axis").attr("transform", `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(5).tickSize(0).tickPadding(6)).select(".domain").remove();
    svg.append("g").attr("class", "ev-axis").attr("transform", `translate(0,${H - m.b})`).call(d3.axisBottom(x).ticks(6).tickSize(0).tickPadding(8)).select(".domain").remove();
    svg.append("text").attr("class", "ev-axlabel").attr("x", W - m.r).attr("y", H - 6).attr("text-anchor", "end").text(opts.xLabel);
    svg.append("text").attr("class", "ev-axlabel").attr("x", m.l).attr("y", m.t - 2).attr("dy", "0.9em").attr("dx", "4").text(opts.yLabel);
    const recent = opts.recent || 8;
    const old = pts.slice(0, Math.max(0, pts.length - recent + 1)), rec = pts.slice(-recent);
    const ln = d3.line().x((p) => x(p.x)).y((p) => y(p.y));
    svg.append("path").datum(old).attr("fill", "none").style("stroke", css("--muted-line")).style("stroke-width", 1.2).attr("d", ln);
    svg.append("g").selectAll("circle").data(old).join("circle").attr("cx", (p) => x(p.x)).attr("cy", (p) => y(p.y)).attr("r", 2.2).style("fill", css("--muted-line"));
    svg.append("path").datum(rec).attr("fill", "none").style("stroke", slot(1)).style("stroke-width", 2).attr("d", ln);
    svg.append("g").selectAll("circle").data(rec).join("circle").attr("cx", (p) => x(p.x)).attr("cy", (p) => y(p.y)).attr("r", 3.5).style("fill", slot(1));
    const last = pts[pts.length - 1];
    svg.append("text").attr("class", "ev-ptlabel").attr("x", x(last.x) + 6).attr("y", y(last.y) - 6).text(fmtDate(last.t, "Q"));
    const first = rec[0];
    svg.append("text").attr("class", "ev-ptlabel").attr("x", x(first.x) + 6).attr("y", y(first.y) + 12).text(fmtDate(first.t, "Q"));
    const del = d3.Delaunay.from(pts, (p) => x(p.x), (p) => y(p.y));
    svg.append("rect").attr("x", m.l).attr("y", m.t).attr("width", W - m.l - m.r).attr("height", H - m.t - m.b).attr("fill", "transparent")
      .on("pointermove", (ev) => {
        const [mx, my] = d3.pointer(ev);
        const p = pts[del.find(mx, my)];
        tip.style("display", null).selectAll("*").remove();
        tip.append("div").attr("class", "ev-tip-h").text(fmtDate(p.t, "Q"));
        tip.append("div").attr("class", "ev-tip-r").call((r) => { r.append("span").text(opts.xLabel); r.append("b").text(fmtNum(p.x, "%")); });
        tip.append("div").attr("class", "ev-tip-r").call((r) => { r.append("span").text(opts.yLabel); r.append("b").text(fmtNum(p.y, "%")); });
        placeTip(tip, node, x(p.x), W);
      })
      .on("pointerleave", () => tip.style("display", "none"));
  }

  function spark(node, data, color) {
    node.replaceChildren();
    if (data.length < 2) return;
    const W = Math.max(120, node.clientWidth || 160), H = 34;
    const svg = d3.select(node).append("svg").attr("viewBox", `0 0 ${W} ${H}`).attr("width", "100%").attr("height", H).attr("aria-hidden", "true");
    const x = d3.scaleUtc().domain(d3.extent(data, (d) => d[0])).range([2, W - 4]);
    const y = d3.scaleLinear().domain(d3.extent(data, (d) => d[1])).nice().range([H - 3, 3]);
    const [y0, y1] = y.domain();
    if (y0 < 0 && y1 > 0) svg.append("line").attr("x1", 0).attr("x2", W).attr("y1", y(0)).attr("y2", y(0)).attr("class", "ev-zero");
    svg.append("path").datum(data).attr("fill", "none").style("stroke", color).style("stroke-width", 1.6).attr("d", d3.line().x((d) => x(d[0])).y((d) => y(d[1])));
    const l = data[data.length - 1];
    svg.append("circle").attr("cx", x(l[0])).attr("cy", y(l[1])).attr("r", 2.5).style("fill", color);
  }

  return { lines, contrib, scatter, spark, slot, css, fmtNum, fmtDate };
})();
