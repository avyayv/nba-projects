import { chrome, load, h, s, svgRoot, halfCourt, linear, pct, heatRamp, onTheme } from "./common.js";
import { replay } from "./replay.js";
import { winTable } from "./elam-solver.js";
import { prob } from "./wp-model.js";

chrome("home");

const PROJECTS = [
  {
    href: "elam.html", year: "March 2020", title: "Win probability without a clock",
    text: "The Elam ending turns off the clock and plays to a target score. Who wins from 4–8 with the ball? The original simulated 100,000 games per question; it's a small linear system, solved exactly here.",
    art: elamArt, stats: () => [["Trailing 4–8, with the ball", "17.7%"], ["States", "2 × 11²"]],
  },
  {
    href: "win-probability.html", year: "June 2020", title: "In-game win probability",
    text: "A logistic regression for every 3 seconds of game clock, written for the py_ball package. Its possession input was right 51% of the time. Fixed, the model is 18% better in the last minute.",
    art: wpArt, stats: (d) => [["Possession right", `${pct(d.wp.possession.legacy)} → ${pct(d.wp.possession.rebuilt)}`], ["Last-minute Brier", `${d.wp.brier[3].legacy} → ${d.wp.brier[3].rebuilt}`]],
  },
  {
    href: "shot-charts.html", year: "December 2019", title: "Five kinds of shooter",
    text: "K-means on where every player-season's shots come from, fit on 2016–19 and applied to 1999–2002. Mid-range creators were 54% of rotation players then and 24% now.",
    art: chartsArt, stats: (d) => [["Mid-range creators, 1999–02", pct(d.sc.era_share["1999-02"][2])], ["…in 2016–19", pct(d.sc.era_share["2016-19"][2])]],
  },
  {
    href: "last-pass.html", year: "July 2020", title: "Where the last pass comes from",
    text: "SportVU tracking finds the teammate who passed the ball before every shot in 631 games of 2015–16, and where they stood. The 2020 pipeline found the wrong moment; rewritten, it matches the official assister 90% of the time.",
    art: passArt, stats: (d) => [["Passes mapped", d.lp.rows.made.length.toLocaleString()], ["Match official assists", pct(d.lp.assist_match)]],
  },
  {
    href: "shot-model.html", year: "CMSAC 2020 poster", title: "What makes a jumper go in?",
    text: "XGBoost and SHAP on defender distance, closeout, shot distance and shooter quality. The data behind the poster had to be rebuilt from 6 GB of raw tracking first.",
    art: modelArt, stats: (d) => [["Shots rebuilt", d.sm.n_all.toLocaleString()], ["Wide open vs. tight", `${pct(d.sm.rebuild.rebuilt_by_defender[6])} vs ${pct(d.sm.rebuild.rebuilt_by_defender[0])}`]],
  },
];

const LESSONS = [
  ["A substring match triple-counted shots.", "Testing 'C' in \"Left Side Center(LC)\" is true, so the shot-chart features counted most mid-range and three-point shots in two or three zones at once."],
  ["A dictionary key was checked before it was fixed.", "Overtime moments were remapped onto the last five minutes of regulation, but the code checked the old key, so each overtime moment replaced its slice's training data instead of adding to it."],
  ["Possession was inferred from which side of the box score had text.", "After a made basket, the scoring team has the text and the other team has the ball. Right 51% of the time."],
  ["An index was counted from the wrong end.", "The shot detector found the right moment in a one-second window and then counted it from the end instead of the start."],
  ["A hoop was 3.75 feet out of place.", "Half the shots in the poster's data were measured to x = 85 ft instead of 88.75."],
  ["A loop stopped at the first match instead of the last.", "The pass finder stopped at the shooter's first touch, so any possession where they gave the ball up and got it back found the wrong pass."],
  ["A filter mask came from a different table.", "Filter, reset the index, then apply a mask computed before the filter: the rows it keeps are effectively random."],
];

const box = document.getElementById("projects");
const lessons = document.getElementById("lessons");
for (const [a, b] of LESSONS) lessons.append(h("li", {}, h("strong", {}, a), b));

Promise.all([load("winprob"), load("shotcharts"), load("lastpass"), load("shotmodel"), load("tracking")]).then(([wp, sc, lp, sm, tr]) => {
  const d = { wp, sc, lp, sm };
  replay(document.getElementById("hero-replay"), tr);
  const capt = h("div", { class: "replay-cap", style: "margin-top:4px" },
    h("span", {}, h("b", {}, tr.description.replace(/\s*\(.*$/, "")), ` · DET at ATL, Oct 27 2015 · SportVU, 25 frames/s`));
  document.getElementById("hero-replay").append(capt);
  const draw = () => {
    box.innerHTML = "";
    for (const p of PROJECTS) {
      const art = h("div", { class: "art" });
      const card = h("a", { class: "proj", href: p.href }, art,
        h("div", { class: "body" }, h("div", { class: "yr" }, p.year), h("h3", {}, p.title), h("p", {}, p.text)),
        h("div", { class: "foot" }, ...p.stats(d).map(([k, v]) => h("span", {}, `${k} `, h("b", {}, v)))));
      box.append(card);
      p.art(art, d);
    }
  };
  draw();
  onTheme(draw);
});

// --- card art ---------------------------------------------------------------------------
function elamArt(el) {
  const T = 11, W = 320, H = 168;
  const svg = svgRoot(el, W, H, "Elam ending win probability grid");
  const tab = winTable(T);
  const c = heatRamp();
  const cell = 12.5, x0 = (W - cell * T) / 2, y0 = (H - cell * T) / 2;
  for (let a = 0; a < T; a++) for (let b = 0; b < T; b++)
    s("rect", { x: x0 + b * cell, y: y0 + (T - 1 - a) * cell, width: cell - 1.5, height: cell - 1.5, rx: 2, fill: c(tab[a][b]) }, svg);
}

function wpArt(el, d) {
  const W = 320, H = 168;
  const svg = svgRoot(el, W, H, "Win probability curve");
  const g = d.wp.examples[0];
  const x = linear([2880, Math.min(...g.t)], [16, W - 16]);
  const y = linear([0, 1], [H - 18, 18]);
  const tab = d.wp.rebuilt;
  const p = g.t.map((t, i) => prob(tab, t, g.margin[i], g.ball[i]));
  s("line", { x1: 16, x2: W - 16, y1: y(0.5), y2: y(0.5), stroke: "var(--line-2)", "stroke-dasharray": "3 3" }, svg);
  s("path", { d: g.t.map((t, i) => `${i ? "L" : "M"}${x(t).toFixed(1)},${y(p[i]).toFixed(1)}`).join(""), fill: "none", stroke: "var(--s1)", "stroke-width": 2 }, svg);
}

function chartsArt(el, d) {
  const W = 320, H = 168;
  const svg = svgRoot(el, W, H, "Archetype share by era");
  const colors = ["--s1", "--s2", "--s3", "--s4", "--s5"].map((v) => `var(${v})`);
  const eras = d.sc.eras;
  const x = linear([0, eras.length - 1], [60, W - 60]);
  const y = linear([0, 0.6], [H - 16, 16]);
  for (let c = 0; c < 5; c++) {
    const pts = eras.map((e, i) => [x(i), y(d.sc.era_share[e][c])]);
    s("path", { d: pts.map((p, i) => `${i ? "L" : "M"}${p}`).join(""), fill: "none", stroke: colors[c], "stroke-width": c === 2 ? 3 : 1.8, opacity: c === 2 ? 1 : 0.75 }, svg);
    for (const p of pts) s("circle", { cx: p[0], cy: p[1], r: 3.5, fill: colors[c], stroke: "var(--surface-2)", "stroke-width": 2 }, svg);
  }
}

function passArt(el, d) {
  const svg = svgRoot(el, 320, 168, "Pass origins");
  svg.setAttribute("viewBox", "-2 -1 54 30");
  svg.setAttribute("preserveAspectRatio", "xMidYMin slice");
  halfCourt(s("g", {}, svg), { floor: false });
  const r = d.lp.rows;
  for (let i = 0; i < r.px.length; i += 9) {
    if (r.zone[i] !== 3) continue;
    s("circle", { cx: r.py[i], cy: r.px[i], r: 0.35, fill: "var(--accent)", opacity: 0.55 }, svg);
  }
}

function modelArt(el, d) {
  const W = 320, H = 168;
  const svg = svgRoot(el, W, H, "Make rate by defender distance");
  const v = d.sm.rebuild.rebuilt_by_defender;
  const bw = (W - 60) / v.length;
  const y = linear([0.25, 0.45], [H - 18, 18]);
  v.forEach((r, i) => s("rect", { x: 30 + i * bw + 3, y: y(r), width: bw - 6, height: H - 18 - y(r), rx: 4, fill: i === v.length - 1 ? "var(--accent)" : "var(--s1)", opacity: 0.4 + (0.6 * i) / v.length }, svg));
}
