// Animated SportVU possession on a full court, with an optional ball-height trace.
import { s, svgRoot, fullCourt, linear, h, cssVar, onTheme, svgPoint, tip, hideTip } from "./common.js";

export function replay(container, data, { heightChart = null, autoplay = true, crop = null } = {}) {
  const teams = [...new Set(data.players.map((p) => p.team))];
  const n = data.t.length;
  const releaseIdx = data.t.findIndex((t) => t <= data.release);
  const legacyIdx = data.t.findIndex((t) => t <= data.legacy_release);
  const shooterSlot = data.players.findIndex((p) => p.id === data.shooter);
  const defenderSlot = data.players.findIndex((p) => p.id === data.defender);
  const lastName = (p) => p.name.replace(/ (Sr\.|Jr\.|II|III|IV)$/, "").split(" ").slice(-1)[0];

  // Crop to the half the play happens in.
  const xs = data.xy.flatMap((f) => f.map((p) => p[0]));
  const right = xs.reduce((a, b) => a + b, 0) / xs.length > 47;
  const view = crop || (right ? [41, -2, 55, 54] : [-2, -2, 55, 54]);

  const wrap = h("div", { class: "chart" });
  container.append(wrap);
  const svg = svgRoot(wrap, 100, 100, "Animated player tracking for one possession");
  svg.style.overflow = "hidden";
  svg.setAttribute("viewBox", view.join(" "));
  fullCourt(s("g", {}, svg));
  const trail = s("polyline", { fill: "none", stroke: "var(--accent)", "stroke-width": 0.25, "stroke-opacity": 0.5, "stroke-linecap": "round" }, svg);
  const dots = data.players.map((p, i) => {
    const g = s("g", {}, svg);
    const color = p.team === teams[0] ? "var(--s1)" : "var(--s2)";
    const ring = s("circle", { r: 1.9, fill: "none", stroke: "var(--ink)", "stroke-width": 0.25, opacity: 0 }, g);
    s("circle", { r: 1.15, fill: color, stroke: "var(--surface)", "stroke-width": 0.3 }, g);
    const label = s("text", { y: -1.8, "text-anchor": "middle", style: "font: 600 1.7px var(--sans); fill: var(--ink-2)" }, g);
    label.textContent = lastName(p);
    return { g, ring, label };
  });
  const ballShadow = s("circle", { r: 0.7, fill: "var(--ink)", opacity: 0.15 }, svg);
  const ball = s("circle", { r: 0.8, fill: "var(--accent)", stroke: "var(--surface)", "stroke-width": 0.2 }, svg);
  const flash = s("circle", { r: 1, fill: "none", stroke: "var(--accent)", "stroke-width": 0.4, opacity: 0 }, svg);

  // Controls
  const controls = h("div", { class: "replay-cap" });
  const btn = h("button", { class: "btn", type: "button", "aria-label": "Pause" }, "Pause");
  const scrub = h("input", { type: "range", min: 0, max: n - 1, value: 0, "aria-label": "Moment", style: "flex:1;min-width:120px" });
  const clockOut = h("span", { class: "num" });
  controls.append(btn, scrub, clockOut);
  container.append(controls);

  let hc = null;
  if (heightChart) hc = drawHeight(heightChart, data, releaseIdx, legacyIdx, (i) => { stop(); frame = i; render(); });

  let frame = 0, playing = autoplay, last = 0, hold = 0;
  const fps = 1 / Math.abs(data.t[1] - data.t[0]);

  function render() {
    const f = Math.round(frame);
    const pos = data.xy[f];
    const b = data.ball[f];
    pos.forEach(([x, y], i) => {
      dots[i].g.setAttribute("transform", `translate(${x} ${y})`);
      const hl = i === shooterSlot || (i === defenderSlot && f >= releaseIdx - 12);
      dots[i].ring.setAttribute("opacity", hl ? 1 : 0);
      dots[i].ring.setAttribute("stroke", i === shooterSlot ? "var(--accent)" : "var(--ink-2)");
    });
    const r = 0.55 + b[2] * 0.07;
    ball.setAttribute("cx", b[0]); ball.setAttribute("cy", b[1]); ball.setAttribute("r", r);
    ballShadow.setAttribute("cx", b[0] + b[2] * 0.12); ballShadow.setAttribute("cy", b[1] + b[2] * 0.12);
    const from = Math.max(0, f - 20);
    trail.setAttribute("points", data.ball.slice(from, f + 1).map((p) => `${p[0]},${p[1]}`).join(" "));
    const sinceRelease = f - releaseIdx;
    if (sinceRelease >= 0 && sinceRelease < 10) {
      const rp = data.ball[releaseIdx];
      flash.setAttribute("cx", rp[0]); flash.setAttribute("cy", rp[1]);
      flash.setAttribute("r", 1 + sinceRelease * 0.5);
      flash.setAttribute("opacity", 1 - sinceRelease / 10);
    } else flash.setAttribute("opacity", 0);
    scrub.value = f;
    const left = data.t[f] - (4 - data.period) * 720;
    clockOut.textContent = `Q${data.period} ${Math.floor(left / 60)}:${(left % 60).toFixed(1).padStart(4, "0")}${f >= releaseIdx ? "  · released" : ""}`;
    if (hc) hc(f);
  }
  function tick(ts) {
    if (!playing) return;
    const dt = last ? (ts - last) / 1000 : 0;
    last = ts;
    if (hold > 0) hold -= dt;
    else {
      frame += dt * fps * 0.75;
      if (frame >= n - 1) { frame = n - 1; hold = 1.4; render(); frame = 0; last = 0; requestAnimationFrame(tick); return; }
    }
    render();
    requestAnimationFrame(tick);
  }
  function play() { playing = true; last = 0; btn.textContent = "Pause"; btn.setAttribute("aria-label", "Pause"); requestAnimationFrame(tick); }
  function stop() { playing = false; btn.textContent = "Play"; btn.setAttribute("aria-label", "Play"); }
  btn.addEventListener("click", () => (playing ? stop() : play()));
  scrub.addEventListener("input", () => { stop(); frame = +scrub.value; render(); });
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) { playing = false; frame = releaseIdx; btn.textContent = "Play"; }
  render();
  if (playing) requestAnimationFrame(tick);
  // pause when off-screen
  new IntersectionObserver(([e]) => { if (!e.isIntersecting && playing) { stop(); wrap.dataset.auto = "1"; } else if (e.isIntersecting && wrap.dataset.auto) { delete wrap.dataset.auto; play(); } }).observe(wrap);
}

function drawHeight(container, data, releaseIdx, legacyIdx, onPick) {
  const W = 640, H = 170, m = { l: 40, r: 12, t: 14, b: 28 };
  const svg = svgRoot(container, W, H, "Ball height over the possession");
  const x = linear([0, data.t.length - 1], [m.l, W - m.r]);
  const y = linear([0, 16], [H - m.b, m.t]);
  for (const v of [0, 4, 8, 12, 16]) {
    s("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), stroke: "var(--line)" }, svg);
    s("text", { x: m.l - 8, y: y(v) + 4, "text-anchor": "end" }, svg).textContent = `${v} ft`;
  }
  s("line", { x1: m.l, x2: W - m.r, y1: y(10), y2: y(10), stroke: "var(--ink-3)", "stroke-dasharray": "3 3" }, svg);
  s("text", { x: W - m.r, y: y(10) - 5, "text-anchor": "end" }, svg).textContent = "rim";
  const marks = [
    { i: legacyIdx, label: "2020 detector", color: "var(--ink-3)", dash: "4 3" },
    { i: releaseIdx, label: "release (rebuilt)", color: "var(--accent)" },
  ];
  for (const mk of marks) {
    s("line", { x1: x(mk.i), x2: x(mk.i), y1: m.t, y2: H - m.b, stroke: mk.color, "stroke-width": 1.5, "stroke-dasharray": mk.dash }, svg);
  }
  const lbl1 = s("text", { x: x(releaseIdx) - 6, y: m.t + 10, "text-anchor": "end", class: "lbl-strong" }, svg);
  lbl1.textContent = "release";
  const lbl2 = s("text", { x: x(legacyIdx) + 6, y: m.t + 10, "text-anchor": "start", class: "lbl" }, svg);
  lbl2.textContent = "2020 detector";
  if (Math.abs(x(releaseIdx) - x(legacyIdx)) < 60) { lbl2.setAttribute("y", m.t + 26); }
  s("path", { d: data.ball.map((b, i) => `${i ? "L" : "M"}${x(i)},${y(b[2])}`).join(""), fill: "none", stroke: "var(--s1)", "stroke-width": 2, "stroke-linejoin": "round" }, svg);
  const cursor = s("line", { y1: m.t, y2: H - m.b, stroke: "var(--ink)", "stroke-width": 1, opacity: 0.5 }, svg);
  const dot = s("circle", { r: 4, fill: "var(--s1)", stroke: "var(--surface)", "stroke-width": 2 }, svg);
  s("text", { x: m.l, y: H - 6 }, svg).textContent = "← earlier";
  s("text", { x: W - m.r, y: H - 6, "text-anchor": "end" }, svg).textContent = "later →";
  const hit = s("rect", { x: m.l, y: m.t, width: W - m.l - m.r, height: H - m.t - m.b, fill: "transparent", style: "cursor: crosshair" }, svg);
  hit.addEventListener("pointermove", (ev) => {
    const p = svgPoint(svg, ev);
    const i = Math.round(Math.max(0, Math.min(data.t.length - 1, x.invert(p.x))));
    tip(`<b>${(data.t[releaseIdx] - data.t[i]).toFixed(2)} s</b> from release<br>ball height ${data.ball[i][2].toFixed(1)} ft`, ev);
  });
  hit.addEventListener("pointerleave", hideTip);
  hit.addEventListener("click", (ev) => onPick(Math.round(x.invert(svgPoint(svg, ev).x))));
  return (f) => {
    cursor.setAttribute("x1", x(f)); cursor.setAttribute("x2", x(f));
    dot.setAttribute("cx", x(f)); dot.setAttribute("cy", y(data.ball[f][2]));
  };
}
