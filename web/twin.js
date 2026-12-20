// Draws the site plan and puts every truck where the plan says it is at a given minute.
const NS = "http://www.w3.org/2000/svg";
export const s = (tag, attrs = {}, ...kids) => {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined) e.setAttribute(k, v);
  for (const k of kids) e.append(k);
  return e;
};
export const hhmm = m => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(Math.floor(m % 60)).padStart(2, "0")}`;
export const KIND = { mixer: "#2f6f93", dump: "#a65a17", precast: "#6a5596", rebar: "#656c1c" };
const L = 10.5, LANE = -5.8, EAST = 112, WEST = -30;
const pt = (x, y) => `${x},${-y}`;
const font = "Barlow Semi Condensed, Arial Narrow, sans-serif";

export class Twin {
  constructor(svg, world) {
    this.svg = svg; this.site = world.site; this.road = world.road;
    this.trucks = new Map();
    svg.setAttribute("viewBox", "-16 -50 116 67.5");
    this.base(); this.fx = s("g"); this.fleet = s("g");
    svg.append(this.fx, this.fleet);
  }

  text(x, y, t, size = 1.9, extra = {}) {
    const e = s("text", { x, y: -y, "font-size": size, "font-family": font, "font-weight": 600, fill: "#1b2830", ...extra });
    e.textContent = t; return e;
  }

  base() {
    const { site } = this, g = s("g"), gx = site.gate.x, gw = site.gate.width, [x0, y0, x1, y1] = site.block;
    const box = (x, y, w, h, a) => s("rect", { x, y: -(y + h), width: w, height: h, ...a });
    const hatch = s("pattern", { id: "hatch", width: 1.6, height: 1.6, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" }, s("line", { x1: 0, y1: 0, x2: 0, y2: 1.6, stroke: "#aab6b6", "stroke-width": .35 }));
    this.svg.append(s("defs", {}, hatch));
    // neighbours, street, sidewalks
    g.append(box(-16, 0, 13, 50, { fill: "#cbd4d3" }), box(78, 0, 22, 50, { fill: "#cbd4d3" }),
      box(-16, -4, 116, 4, { fill: "#f3f6f5" }), box(-16, -18, 116, 3.5, { fill: "#f3f6f5" }), box(-16, -14.5, 116, 10.5, { fill: "#49535b", id: "street" }));
    for (const y of [-7.5, -11]) g.append(s("line", { x1: -16, x2: 100, y1: -y, y2: -y, stroke: "#fff", "stroke-width": .22, "stroke-dasharray": "3 3", opacity: .8 }));
    const cw = site.crosswalk;
    for (let y = -14; y < -4.5; y += 1.5) g.append(box(cw.x0, y, cw.x1 - cw.x0, .8, { fill: "#fff" }));
    // site ground, building under construction, fence with a gap for the gate
    g.append(box(x0, y0, x1 - x0, y1 - y0, { fill: "#f3f6f5" }), box(4, 7, 17, 31, { fill: "url(#hatch)", stroke: "#8b999b", "stroke-width": .25 }));
    g.append(s("path", { d: `M${pt(gx, 0)} L${pt(x0, 0)} L${pt(x0, y1)} L${pt(x1, y1)} L${pt(x1, 0)} L${pt(gx + gw, 0)}`, fill: "none", stroke: "#17735a", "stroke-width": .7 }));
    g.append(this.text(5, 35, "Building", 1.8, { fill: "#53626b" }), this.text(gx + gw / 2, 1.2, "Gate", 1.8, { "text-anchor": "middle", fill: "#17735a" }));
    // bays
    for (const [k, b] of Object.entries(site.bays)) {
      g.append(box(b.x - 6.4, b.y - 1.8, 12.8, 3.6, { fill: k === "C" ? "#fff6cc" : "#e3e9e8", stroke: "#1b2830", "stroke-width": .18, "stroke-dasharray": k === "C" ? "1 .6" : null }));
      g.append(k === "C" ? this.text(b.x - 13.2, b.y + .2, "Bay C", 1.9) : this.text(b.x - 6.4, b.y + 2.4, `Bay ${k}`, 1.9));
    }
    // crane
    const c = site.crane;
    g.append(s("line", { x1: c.x - 5, y1: -(c.y - 3), x2: c.x + 9, y2: -(c.y + 5.4), stroke: "#1b2830", "stroke-width": .5 }), box(c.x - 1.1, c.y - 1.1, 2.2, 2.2, { fill: "#f5c400", stroke: "#1b2830", "stroke-width": .3 }), this.text(c.x + 2, c.y - 3, "Crane", 1.8));
    // holding area, away from the site
    g.append(box(79.5, 20, 19, 17, { fill: "#f3f6f5", stroke: "#8b999b", "stroke-width": .2 }), this.text(80.4, 34.6, "Holding area", 1.9), this.text(80.4, 32.6, `${site.holding.distance_km} km away`, 1.6, { fill: "#53626b", "font-weight": 500 }));
    this.svg.append(g);
  }

  // ---- what the agents point at --------------------------------------------------------------------
  clear() { this.fx.replaceChildren(); this.svg.querySelector("#street").setAttribute("fill", "#49535b"); }

  showCamera(count) {
    this.clear();
    const q = this.site.queue.slots, x0 = q[0][0] - 1.5, x1 = q[Math.max(count, 1) - 1][0] + L + 1.5;
    this.fx.append(s("rect", { x: x0, y: 4.2, width: x1 - x0, height: 3.2, fill: "none", stroke: "#1f5fa8", "stroke-width": .5 }), s("path", { d: `M${pt(57, 0.3)} L${pt(x0, -4.2)} L${pt(x1, -4.2)} Z`, fill: "#1f5fa8", opacity: .18 }),
      s("circle", { cx: 57, cy: -.3, r: .9, fill: "#1f5fa8" }));
  }

  showRoad(r) {
    this.clear();
    this.svg.querySelector("#street").setAttribute("fill", r.discouraged_now ? "#8a4034" : "#3f6a5c");
    this.fx.append(this.text(2, -13.3, `${r.speed_kmh} km/h this hour, ${r.daytime_mean_kmh} on an average daytime hour`, 2.3, { fill: "#fff" }));
  }

  showSidewalk(r) {
    this.clear();
    const { crosswalk: cw, bays } = this.site, b = bays.C;
    const dim = (x, a, z, t) => [s("line", { x1: x, x2: x, y1: -a, y2: -z, stroke: "#1f5fa8", "stroke-width": .35 }), s("path", { d: `M${x - .6} ${-a}h1.2M${x - .6} ${-z}h1.2`, stroke: "#1f5fa8", "stroke-width": .35 }), this.text(x + .8, (a + z) / 2 - .6, t, 1.8, { fill: "#1f5fa8" })];
    this.fx.append(s("rect", { x: -16, y: 0, width: 116, height: 4, fill: "#1f5fa8", opacity: .12 }), ...dim(32, -4, 0, `${r.full_width_m} m`), ...dim(b.x + 7.6, -4 + (r.full_width_m - r.street_bay_left_m), 0, `${r.street_bay_left_m} m left`),
      s("rect", { x: cw.x0 - .6, y: 3.6, width: cw.x1 - cw.x0 + 1.2, height: 11.2, fill: "none", stroke: "#f5c400", "stroke-width": .7 }), this.text(cw.x1 + 1.6, -13.3, "Must stay clear", 1.9, { fill: "#fff" }));
  }

  capacityRadius(load) {
    const c = this.site.crane.chart;
    for (let i = 1; i < c.length; i++) if (load >= c[i][1]) return c[i - 1][0] + (c[i][0] - c[i - 1][0]) * (c[i - 1][1] - load) / (c[i - 1][1] - c[i][1]);
    return this.site.crane.jib_m;
  }

  showLift(bay, load, detail) {
    this.clear();
    const c = this.site.crane, b = this.site.bays[bay], r = Math.hypot(b.x - c.x, b.y - c.y), ok = this.capacityRadius(load);
    const cap = detail.match(/lifts ([\d.]+) t/)?.[1] ?? "";
    this.fx.append(s("circle", { cx: c.x, cy: -c.y, r: ok, fill: "#17735a", "fill-opacity": .1, stroke: "#17735a", "stroke-width": .4, "stroke-dasharray": "1.4 1" }), this.text(c.x + ok + .9, c.y - 2, "Inside the circle", 1.8, { fill: "#17735a" }), this.text(c.x + ok + .9, c.y - 4.2, `it can lift ${load} t`, 1.8, { fill: "#17735a" }),
      s("line", { x1: c.x, y1: -c.y, x2: b.x, y2: -b.y, stroke: "#c2331f", "stroke-width": .6 }), s("circle", { cx: b.x, cy: -b.y, r: 1.1, fill: "#c2331f" }));
    const tx = (c.x + b.x) / 2 + 3, ty = (c.y + b.y) / 2 - 5;
    this.fx.append(s("rect", { x: tx - .8, y: -(ty + 2.6), width: 23, height: 5.6, fill: "#fff", stroke: "#c2331f", "stroke-width": .3 }), this.text(tx, ty + .4, `Limit here ${cap} t at ${r.toFixed(1)} m`, 1.9, { fill: "#c2331f" }), this.text(tx, ty - 2, `The load is ${load} t`, 1.9, { fill: "#c2331f" }));
  }

  showMoves(changes) {
    this.clear();
    const used = {};
    for (const c of changes) {
      const bay = c.bay[1], b = this.site.bays[bay], n = used[bay] = (used[bay] ?? 0) + 1;
      const y = bay === "C" ? b.y + 5.2 + (n - 1) * 2.4 : b.y - 4.2 - (n - 1) * 2.4;
      this.fx.append(this.text(b.x - 6.4, y, `${c.delivery} at ${hhmm(c.start[1])}${c.hold[1] ? ", waits at the holding area" : ""}`, 2, { fill: "#1f5fa8" }));
    }
  }

  // ---- trucks --------------------------------------------------------------------------------------
  truck(d) {
    if (this.trucks.has(d.id)) return this.trucks.get(d.id);
    const col = KIND[d.kind], g = s("g"), body = s("g"), w = 2.6;
    body.append(s("rect", { x: -L / 2, y: -w / 2, width: 2.3, height: w, rx: .5, fill: "#1b2830" }));
    if (d.kind === "mixer") body.append(s("rect", { x: -2.7, y: -.9, width: 7.9, height: 1.8, fill: col }), s("ellipse", { cx: 1.4, cy: 0, rx: 3.5, ry: 1.5, fill: col, stroke: "#fff", "stroke-width": .25 }), s("path", { d: "M-.6 -1.2 L.8 1.2 M1.4 -1.4 L2.8 1.4", stroke: "#fff", "stroke-width": .25 }));
    else if (d.kind === "dump") body.append(s("rect", { x: -2.7, y: -w / 2, width: 7.9, height: w, fill: col }), s("rect", { x: -2.1, y: -.85, width: 6.7, height: 1.7, fill: "#fff", opacity: .35 }));
    else if (d.kind === "precast") body.append(s("rect", { x: -2.7, y: -w / 2, width: 7.9, height: w, fill: col }), s("path", { d: "M-2 -.6h6.6M-2 .6h6.6", stroke: "#fff", "stroke-width": .65 }));
    else body.append(s("rect", { x: -2.7, y: -w / 2, width: 7.9, height: w, fill: col }), s("path", { d: "M-2.3 -.8h7.2M-2.3 -.25h7.2M-2.3 .3h7.2M-2.3 .85h7.2", stroke: "#fff", "stroke-width": .18 }));
    const label = this.text(0, 0, d.id, 2.1, { "text-anchor": "middle", stroke: "#fff", "stroke-width": .55, "paint-order": "stroke" });
    g.append(body, label); this.fleet.append(g);
    const t = { g, body, label, at: null }; this.trucks.set(d.id, t); return t;
  }

  path(bay) {
    const gx = this.site.gate.x + this.site.gate.width / 2, b = this.site.bays[bay];
    return bay === "C" ? [[EAST, LANE], [b.x + 14, LANE], [b.x + 8, b.y], [b.x, b.y], [b.x - 8, b.y], [b.x - 14, LANE], [WEST, LANE]]
      : [[EAST, LANE], [gx + 2.5, LANE], [gx, LANE + 2.5], [gx, b.y - 2.5], [gx - 2.5, b.y], [b.x, b.y], [b.x - 4, b.y]];
  }
  static along(p, d) {
    for (let i = 1; i < p.length; i++) {
      const a = p[i - 1], b = p[i], l = Math.hypot(b[0] - a[0], b[1] - a[1]);
      if (d <= l || i === p.length - 1) return [a[0] + (b[0] - a[0]) * d / l, a[1] + (b[1] - a[1]) * d / l];
      d -= l;
    }
  }
  static len(p) { return p.slice(1).reduce((n, q, i) => n + Math.hypot(q[0] - p[i][0], q[1] - p[i][1]), 0); }

  /** Puts each truck where it is at minute t: on the street, at the holding area, in a bay or between them. */
  draw(t, deliveries, slots, now, smooth = false) {
    const by = Object.fromEntries(slots.map(x => [x.delivery, x])), gate = this.site.gate.pass_min;
    const trip = Math.ceil(this.site.holding.distance_km / this.road.speed_kmh[Math.floor(now / 60)] * 60);
    const stop = EAST - this.site.queue.slots[0][0] - L / 2, held = [], queue = [];
    this.paths ??= Object.fromEntries(Object.keys(this.site.bays).map(b => [b, this.path(b)]));
    const place = (d, p, dist) => {
      const tr = this.truck(d), path = this.paths[p];
      if (smooth && tr.at && tr.at.key === p && Math.abs(tr.at.dist - dist) < 30) dist = tr.at.dist + (dist - tr.at.dist) * .25;
      tr.at = { key: p, dist };
      const f = Twin.along(path, dist + 3.6), r = Twin.along(path, dist - 3.6), a = Math.atan2(-(f[1] - r[1]), f[0] - r[0]) * 180 / Math.PI;
      tr.g.removeAttribute("display");
      tr.g.setAttribute("transform", `translate(${((f[0] + r[0]) / 2).toFixed(2)} ${(-(f[1] + r[1]) / 2).toFixed(2)})`);
      tr.body.setAttribute("transform", `rotate(${(a + 180).toFixed(1)})`); tr.label.setAttribute("x", 0); tr.label.setAttribute("y", -2.1);
    };
    for (const tr of this.trucks.values()) tr.g.setAttribute("display", "none");
    for (const d of deliveries) {
      const x = by[d.id];
      if (!x || t < d.eta - 2 || t > x.end + 3 && !(d.state === "waiting" && x.start <= now)) continue;
      const p = this.paths[x.bay], end = Twin.len(p.slice(0, x.bay === "C" ? 4 : 6)), into = x.start - gate;
      const stood = d.state === "waiting" && (t <= now || x.start <= now);  // the old plan may say "in the bay", the truck is still outside
      if (t < d.eta) { if (!x.hold || stood) place(d, x.bay, Math.max(0, (t - d.eta + 2) / 2) * stop); continue; }
      if (t < into || stood) {
        if (!x.hold || stood) queue.push([x.start, d, x]);
        else if (t < into - trip) held.push(d);
        continue;
      }
      const from = x.hold ? 0 : stop;
      if (t < x.start) place(d, x.bay, from + (end - from) * (t - into) / gate);
      else if (t <= x.end) place(d, x.bay, end);
      else if (x.bay === "C") place(d, x.bay, end + (t - x.end) / 3 * 50);
      else {
        const out = "out" + x.bay;
        this.paths[out] ??= [...p.slice(2, 6).reverse(), [this.site.gate.x + 1, LANE], [WEST, LANE]];
        place(d, out, 4 + (t - x.end) / 3 * Twin.len(this.paths[out]));
      }
    }
    queue.sort((a, b) => a[0] - b[0] || (a[1].id < b[1].id ? -1 : 1));
    queue.forEach(([, d, x], i) => place(d, x.bay, EAST - this.site.queue.slots[Math.min(i, 2)][0] - L / 2));
    held.forEach((d, i) => {
      const tr = this.truck(d); tr.at = null; tr.g.removeAttribute("display");
      tr.g.setAttribute("transform", `translate(91 ${-(28.5 - i * 4.4)})`); tr.body.setAttribute("transform", "rotate(0)"); tr.label.setAttribute("y", .8); tr.label.setAttribute("x", -8.2);
    });
    return { queue: queue.length, held: held.length };
  }
}

/** Bay schedule: the approved plan in outline, the plan under discussion filled in. */
export function strip(svg, { site, road, now, deliveries, old, cur, t, from, to }) {
  const cs = getComputedStyle(svg), W = svg.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
  const left = 64, row = 27, top = 24, rows = ["Bay A", "Bay B", "Bay C", "Street", "Holding"], H = top + rows.length * row + 4, wide = W > 620;
  const x = m => left + (m - from) / (to - from) * (W - left - 20), kind = Object.fromEntries(deliveries.map(d => [d.id, d])), gate = site.gate.pass_min;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.style.height = `${H + parseFloat(cs.paddingBottom)}px`; svg.replaceChildren();
  const put = (X, Y, str, a = {}) => { const e = s("text", { x: X, y: Y, "font-size": 14, "font-family": font, "font-weight": 600, fill: "#1b2830", ...a }); e.textContent = str; svg.append(e); };
  const clip = (a, b) => [Math.max(a, from), Math.min(b, to)];
  const mean = road.speed_kmh.slice(7, 18).reduce((a, b) => a + b) / 11;
  for (let h = 7; h < 18; h++) if (road.speed_kmh[h] < .8 * mean) {
    const [a, b] = clip(h * 60, h * 60 + 60);
    if (b > a) { svg.append(s("rect", { x: x(a), y: top, width: x(b) - x(a), height: rows.length * row, fill: "#c2331f", opacity: .08 })); if (wide) put(x(b) - 5, top + 13, "Slowest hour", { fill: "#a3301e", "font-size": 12.5, "font-weight": 500, "text-anchor": "end" }); }
  }
  for (const [a0, b0] of site.sidewalk_rule.no_street_unloading) {
    const [a, b] = clip(a0, b0);
    if (b > a) { svg.append(s("rect", { x: x(a), y: top + 2 * row, width: x(b) - x(a), height: row, fill: "#f5c400", opacity: .35 })); if (wide) put(x(a) + 5, top + 2 * row + 18, "Closed, school walk", { "font-size": 12.5, "font-weight": 500 }); }
  }
  for (let m = Math.ceil(from / 30) * 30; m <= to; m += 30) if (wide || m % 60 === 0) { svg.append(s("line", { x1: x(m), x2: x(m), y1: top, y2: H - 4, stroke: "#b9c4c4" })); put(x(m), 15, hhmm(m), { "text-anchor": "middle", "font-weight": 500, fill: "#53626b" }); }
  rows.forEach((r, i) => { svg.append(s("line", { x1: 0, x2: W, y1: top + (i + 1) * row, y2: top + (i + 1) * row, stroke: "#b9c4c4" })); put(0, top + i * row + 18, r); });
  const R = { A: 0, B: 1, C: 2 };
  const bar = (a0, b0, r, d, ghost, half = null) => {
    const [a, b] = clip(a0, b0); if (b <= a) return;
    const w = Math.max(x(b) - x(a), 2), h = half === null ? row - 6 : (row - 7) / 2, y = top + r * row + 3 + (half ? h + 1 : 0);
    svg.append(s("rect", { x: x(a), y, width: w, height: h, rx: 2, fill: ghost ? "none" : KIND[d.kind], stroke: ghost ? "#53626b" : "none", "stroke-dasharray": ghost ? "3 3" : null }));
    if (!ghost && w > 24) put(x(a) + 5, y + (half === null ? 15.5 : 9), d.id, { fill: "#fff", "font-size": half === null ? 14 : 10.5 });
  };
  const trip = Math.ceil(site.holding.distance_km / road.speed_kmh[Math.floor(now / 60)] * 60), waits = [];
  if (old && cur !== old) for (const o of old) { const c = cur.find(q => q.delivery === o.delivery); if (c && (c.start !== o.start || c.bay !== o.bay)) bar(o.start, o.end, R[o.bay], kind[o.delivery], true); }
  for (const c of cur) {
    const d = kind[c.delivery], into = c.start - gate, stood = d.state === "waiting", missed = stood && c.start <= now;
    bar(c.start, c.end, R[c.bay], d, missed);
    if (missed || c.hold && stood) waits.push([d.eta, now, 3, d]);
    if (c.hold) waits.push([stood ? now : d.eta, into - trip, 4, d]); else if (!missed && into > d.eta) waits.push([d.eta, into, 3, d]);
  }
  waits.forEach((w, i) => {
    const same = waits.filter((v, k) => v[2] === w[2] && v[0] < w[1] && w[0] < v[1]);
    bar(...w, false, same.length > 1 ? same.indexOf(w) % 2 : null);
  });
  if (t >= from && t <= to) svg.append(s("line", { x1: x(t), x2: x(t), y1: top - 4, y2: H - 4, stroke: "#1f5fa8", "stroke-width": 2 }));
}
