import { Twin, strip, hhmm, s } from "./twin.js";

const $ = id => document.getElementById(id), API = (window.SITEGATE_API || "") + "/api";
const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids.filter(k => k !== null)); return e; };
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function json(url, opt) {
  const r = await fetch(url, opt);
  if (!r.ok) throw Object.assign(new Error((await r.json().catch(() => ({}))).detail || `Request failed (${r.status})`), { status: r.status });
  return r.json();
}
const post = body => ({ method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });

let world, twin, frames = {}, recorded = {};
const S = { base: null, shown: [], approved: [], cur: [], t: 0, from: 0, to: 0, playing: false, speed: 4, mode: null, runId: null, token: 0, note: null, canLive: false };

// ---- page state ------------------------------------------------------------------------------------
function open(base) {
  S.token++; S.base = base; S.shown = []; S.approved = S.cur = base.approved.slots; S.note = null;
  S.t = base.now; S.from = base.now - 45; S.to = Math.min(base.now + 195, 1080); S.playing = false;
  Object.assign($("scrub"), { min: S.from, max: S.to, step: 1 });
  $("log").replaceChildren(); $("decision").hidden = true; $("decision").classList.remove("done");
  twin.clear(); caption(""); paint();
}
function paint(smooth = false) {
  const b = S.base; if (!b) return;
  twin.draw(S.t, b.deliveries, S.cur, b.now, smooth);
  strip($("strip"), { site: world.site, road: world.road, now: b.now, deliveries: b.deliveries, old: S.approved, cur: S.cur, t: S.t, from: S.from, to: S.to });
  $("time").textContent = hhmm(S.t); $("scrub").value = S.t; $("scrub").setAttribute("aria-valuetext", hhmm(S.t));
  $("play").textContent = S.playing ? "Pause" : "Play"; $("play").setAttribute("aria-label", S.playing ? "Pause" : "Play");
}
function caption(text, tone = "") { $("caption").textContent = text; $("caption").className = "caption " + tone; }

// ---- the log ---------------------------------------------------------------------------------------
function show(step) {
  S.shown.push(step);
  const i = S.shown.length - 1, d = step.data || {}, raw = { ...d };
  delete raw.slots;
  const meta = [step.tool, step.ms >= 1000 ? `${(step.ms / 1000).toFixed(1)} s` : `${step.ms} ms`, step.tokens_in ? `${step.tokens_in} tokens in, ${step.tokens_out} out` : "", step.note].filter(Boolean).join("; ");
  const li = el("li", { className: step.status },
    el("span", { className: "who", textContent: step.agent }),
    el("div", {},
      el("button", { type: "button", className: "pick", onclick: () => { S.playing = false; focus(i); } }, el("div", { className: "what", textContent: step.title }), el("div", { className: "why", textContent: step.summary })),
      el("details", {}, el("summary", { textContent: "Details" }), el("div", { textContent: meta }),
        step.offered ? el("div", { textContent: `Allowed here: ${step.offered.join(", ")}. Chosen: ${step.chose}.` }) : null,
        Object.keys(raw).length ? el("pre", { textContent: JSON.stringify(raw, null, 1) }) : null)),
    step.agent === "Gate Vision" ? evidence(d) : null);
  $("log").querySelector(".empty")?.remove();
  $("log").append(li);
  if (step.agent === "Scheduler" && d.slots) S.cur = d.slots;
  if (step.agent === "Site manager" && step.status === "ok") S.approved = S.cur;
  focus(i);
  $("log").scrollTop = $("log").scrollHeight;
}

function evidence(ev) {
  const f = frames[ev.frame_id]; if (!f) return null;
  const [w, h] = f.size, pts = p => p.map(q => q.join()).join(" ");
  const g = s("svg", { viewBox: `0 0 ${w} ${h}`, role: "img", "aria-label": `Camera frame with ${ev.count} trucks in the queue zone` });
  g.append(s("image", { href: f.src, width: w, height: h }), s("polygon", { points: pts(f.queue_zone), fill: "#f5c400", "fill-opacity": .16, stroke: "#f5c400", "stroke-width": 4 }));
  for (const i of ev.detections) {
    const d = f.detections[i], [x0, y0, x1, y1] = d.box;
    g.append(d.mask ? s("polygon", { points: pts(d.mask), fill: "#1f8fff", "fill-opacity": .42, stroke: "#fff", "stroke-width": 3 }) : s("rect", { x: x0, y: y0, width: x1 - x0, height: y1 - y0, fill: "none", stroke: "#fff", "stroke-width": 4 }));
    const t = s("text", { x: x0 + 4, y: Math.max(y0 - 10, 30), "font-size": 30, "font-weight": 600, fill: "#fff", stroke: "#1b2830", "stroke-width": 6, "paint-order": "stroke", "font-family": "Barlow Semi Condensed, sans-serif" });
    t.textContent = `truck ${Math.round(d.score * 100)} %`; g.append(t);
  }
  return el("figure", {}, g, el("figcaption", { textContent: `Stand-in footage from a public dataset, recorded ${f.recorded}. Yellow is the queue zone.` }));
}

function focus(i) {
  const st = S.shown[i]; if (!st) return;
  [...$("log").children].forEach((li, k) => { li.classList.toggle("now", k === i); li.querySelector(".pick")?.setAttribute("aria-current", k === i ? "step" : "false"); });
  const d = st.data || {}, v = d.violations?.find(x => x.rule === "crane_load");
  if (st.agent === "Gate Vision") twin.showCamera(d.count);
  else if (st.agent === "City") twin.showRoad(d);
  else if (st.agent === "Sidewalk") twin.showSidewalk(d);
  else if (st.agent === "Scheduler" && d.changes) twin.showMoves(d.changes);
  else if (v) twin.showLift(v.cut.bay, S.base.deliveries.find(x => x.id === v.cut.delivery).load_t, v.detail);
  else twin.clear();
  caption(`${st.agent}: ${st.title}`, st.status === "rejected" ? "bad" : st.agent === "Site manager" ? "good" : "");
  paint();
}

// ---- feeding steps at a readable pace --------------------------------------------------------------
const pace = st => S.mode === "live" ? 900 : calm ? 500 : st.status === "rejected" ? 4200 : st.agent === "Gate Vision" ? 3600 : st.agent === "Coordinator" ? 2200 : 2700;
async function feed(steps, token) {
  for (const st of steps) {
    if (token !== S.token) return false;
    show(st);
    await sleep(pace(st));
  }
  return token === S.token;
}
async function replay() {
  const rec = recorded[$("scenario").value]; if (!rec) return;
  S.mode = "replay"; open(rec.base); busy(false);
  if (await feed(rec.steps, S.token)) settle(rec.end);
}
async function live() {
  S.mode = "live"; busy(true);
  try {
    const r = await json(`${API}/runs`, post({ scenario: $("scenario").value }));
    S.runId = r.id; open({ ...r, approved: r.approved_before || r.approved });
    await follow(S.token);
  } catch (e) {
    caption(e.status === 429 ? e.message : "The live server did not answer. Play the recorded run instead.", "bad");
  }
  busy(false);
}
async function follow(token) {
  while (token === S.token) {
    const r = await json(`${API}/runs/${S.runId}`);
    if (!await feed(r.steps.slice(S.shown.length), token)) return;
    if (r.status !== "running" && S.shown.length >= r.steps.length) return settle(r);
    await sleep(600);
  }
}
function busy(on) { $("live").disabled = on || !S.canLive; $("live").textContent = on ? "Running" : "Run it live"; }

// ---- the decision ----------------------------------------------------------------------------------
function settle(end) {
  const box = $("decision"), n = S.note = end.note;
  box.hidden = false; box.replaceChildren(); box.classList.toggle("done", end.status === "kept" || end.status === "approved");
  if (end.status === "stuck" || end.status === "failed") return box.append(el("h3", { textContent: "A person has to take over" }), el("p", { textContent: "No plan was applied. The approved plan stays in force." }));
  box.append(el("h3", { textContent: n.headline }), el("p", { textContent: n.because }));
  if (n.changes.length) box.append(el("ul", {}, ...n.changes.map(c => el("li", { textContent: c }))));
  if (n.rejected) box.append(el("p", { className: "no", textContent: n.rejected }));
  if (end.status !== "waiting") return;
  box.scrollTop = 0;
  setTimeout(() => $("log").scrollTo({ top: $("log").scrollHeight, behavior: "instant" }), 60);  // the box just took some of the log's height
  const no = el("button", { type: "button", textContent: "Send back", onclick: () => ask(box, no) });
  box.append(el("div", { className: "act" }, el("button", { type: "button", className: "yes", textContent: "Approve plan", onclick: () => act("approve") }), no));
}
function ask(box, btn) {
  if (box.querySelector("textarea")) return;
  const rec = S.mode === "replay" ? recorded[S.base.scenario].sent_back : null;
  if (S.mode === "replay" && (!rec || S.shown.some(x => x.agent === "Site manager"))) {
    btn.disabled = true;
    return box.append(el("p", { textContent: "The recording ends here. Run it live to send a plan back with your own reason." }));
  }
  const t = el("textarea", { id: "reason", maxLength: 300, value: rec ? rec.reason : "", readOnly: !!rec, placeholder: "For example: P2 must not use bay B" });
  box.append(el("label", { htmlFor: "reason", textContent: rec ? "Reason given in the recording" : "What is wrong with it?" }), t,
    el("div", { className: "act" }, el("button", { type: "button", textContent: "Send back with this reason", onclick: () => act("reject", t.value) })));
  t.focus();
}
async function act(decision, reason = "") {
  const box = $("decision"), token = S.token;
  box.querySelectorAll("button").forEach(b => b.disabled = true);
  if (S.mode === "replay") {
    const rec = recorded[S.base.scenario], back = S.shown.some(x => x.agent === "Site manager");
    if (decision === "reject") { box.hidden = true; if (await feed(rec.sent_back.steps, token)) settle(rec.sent_back.end); return; }
    show((back ? rec.sent_back : rec).approve);
    return finish();
  }
  try {
    const r = await json(`${API}/runs/${S.runId}/decision`, post({ decision, reason }));
    if (decision === "approve") { r.steps.slice(S.shown.length).forEach(show); finish(); }
    else { box.hidden = true; await follow(token); }
  } catch (e) {
    box.hidden = false;
    box.querySelectorAll("button").forEach(b => b.disabled = false);
    box.append(el("p", { className: "no", textContent: e.message }));
  }
}
function finish() {
  const box = $("decision");
  box.classList.add("done");
  box.replaceChildren(el("h3", { textContent: "Approved. The plan now runs on the site plan." }), el("p", { textContent: S.note.headline }));
  twin.clear(); S.t = S.base.now; paint();
  if (!calm) run();
}

// ---- clock -----------------------------------------------------------------------------------------
let last = 0;
function run() { S.playing = true; last = performance.now(); requestAnimationFrame(tick); }
function tick(now) {
  if (!S.playing) return;
  S.t += Math.min(now - last, 100) / 1000 * S.speed; last = now;
  if (S.t >= S.to) { S.t = S.to; S.playing = false; }
  paint(true);
  if (S.playing) requestAnimationFrame(tick);
}
$("play").onclick = () => {
  if (!S.base) return;
  if (S.playing) S.playing = false;
  else {
    if (S.t >= S.to) S.t = S.base.now;
    twin.clear(); caption(S.cur === S.approved ? "" : "Preview of the new plan. It is not approved yet."); run();
  }
  paint();
};
$("scrub").oninput = e => { S.playing = false; S.t = +e.target.value; paint(); };
document.querySelectorAll("[data-speed]").forEach(b => b.onclick = () => {
  S.speed = +b.dataset.speed;
  document.querySelectorAll("[data-speed]").forEach(o => o.setAttribute("aria-pressed", o === b));
});
$("replay").onclick = replay; $("live").onclick = live; $("scenario").onchange = pick;
addEventListener("resize", () => paint());

function pick() {
  const sc = world.scenarios.find(x => x.id === $("scenario").value), rec = recorded[sc.id];
  $("case-title").textContent = `${sc.title}, ${hhmm(sc.now)}`; $("case-summary").textContent = sc.summary;
  open(rec.base);
  $("log").append(el("li", { className: "empty", textContent: "Play the recorded run to watch the agents work through this case, or run it live." }));
}

// ---- measured results ------------------------------------------------------------------------------
function table(head, rows) {
  const cells = (tag, r) => el("tr", {}, ...r.map((c, i) => el(tag, { textContent: c, className: i ? "n" : "" })));
  return el("div", { className: "scroll" }, el("table", {}, el("thead", {}, cells("th", head)), el("tbody", {}, ...rows.map(r => cells("td", r)))));
}
function measured(m) {
  const box = $("tables"), h = t => el("h3", { textContent: t }), p = t => el("p", { textContent: t });
  const pct = x => `${(x * 100).toFixed(1)} %`, ci = c => ` (${(c[0] * 100).toFixed(0)} to ${(c[1] * 100).toFixed(0)})`;
  if (m.vision) {
    const [ft, base] = Object.values(m.vision.models), z = ft.queue_zone, none = "no such class";
    box.append(h("Seeing trucks, on real images"),
      p(`${ft.images} images from ${ft.clips} clips, recorded on days the detector was not trained on, at the same site and with the same cameras. 95 % intervals in brackets, by clip.`),
      table(["Class", "Objects", "Precision", "Recall", "Precision without fine-tuning", "Recall without fine-tuning"], ["truck", "car", "machine"].map(c => [c === "machine" ? "heavy machine" : c, ft[c].objects,
        pct(ft[c].precision) + ci(ft[c].precision_ci), pct(ft[c].recall) + ci(ft[c].recall_ci), base[c] ? pct(base[c].precision) : none, base[c] ? pct(base[c].recall) : none])),
      p(`The agents use the number of trucks in the queue zone. It was exactly right in ${pct(z.exact_count)} of ${z.frames} frames. Of ${z.two_or_more.true} frames with two or more trucks, ${z.two_or_more.found} were found, with ${z.two_or_more.false_alarms} false alarms. Without fine-tuning the count was right in ${pct(base.queue_zone.exact_count)}, with ${base.queue_zone.two_or_more.found} found and ${base.queue_zone.two_or_more.false_alarms} false alarms.`));
  }
  if (m.month) {
    const a = m.month.per_day, d = m.month.twin_minus_phone_ahead;
    const rows = [["Waiting on the street, min", "street_wait_min"], ["Crosswalk blocked by a second truck, min", "crosswalk_blocked_min"], ["Sidewalk narrowed at bay C, min", "sidewalk_narrowed_min"], ["Trucks sent to the holding area", "held"], ["Extra driving to the holding area, min", "holding_drives_min"], ["Mean delay per truck, min", "delay_min"], ["Crane idle between lifts, min", "crane_idle_min"]];
    box.append(h("Rescheduling, simulated"),
      p(`${m.month.days} invented working days with ${m.month.trucks} trucks, the same trucks and delays for all three ways of working. These numbers compare rules on an invented site. They are not savings on a real one.`),
      table(["Average per day", "First come, first served", "Phone the next truck", "Site Gate Twin", "Difference to phoning (95 %)"], rows.map(([n, k]) => [n, a.first_come[k], a.phone_ahead[k], a.site_gate_twin[k], `${d[k][0] > 0 ? "+" : ""}${d[k][0]} (${d[k][1]} to ${d[k][2]})`])),
      p("Less waiting on the street is paid for with more driving to the holding area and more use of the bay that narrows the sidewalk."));
  }
  if (m.verifier) box.append(h("The Verifier"), p(`${m.verifier.broken_plans} plans were broken on purpose, half of them by the smallest step over a limit. The Verifier caught ${m.verifier.caught}. It refused ${m.verifier.good_plans_refused} of ${m.verifier.good_plans} good plans. This shows that the written rules are checked correctly. It cannot show a rule that nobody wrote down.`));
  if (m.latency) box.append(h("From alarm to a plan on the manager's desk"), p(`${m.latency.runs} full runs with the language model: median ${m.latency.median_s} s, longest ${m.latency.max_s} s, about $${m.latency.usd_per_run} per run. Without the model the same steps take ${m.latency.rule_median_s} s.`));
}

// ---- start -----------------------------------------------------------------------------------------
async function boot() {
  const d = await json("replay/data.json");
  world = d.world; recorded = d.runs; frames = d.frames; twin = new Twin($("plan"), world);
  for (const sc of world.scenarios) $("scenario").append(el("option", { value: sc.id, textContent: sc.title }));
  measured(d.measured); pick(); busy(false);
  document.fonts?.ready.then(() => paint());
  try { S.canLive = (await json(`${API}/health`, { signal: AbortSignal.timeout(90000) })).ok; } catch { S.canLive = false; }
  busy(false);
  if (!S.canLive) $("live").title = "The live server is not reachable right now";
}
boot();
