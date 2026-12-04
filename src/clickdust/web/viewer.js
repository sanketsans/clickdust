/* clickdust viewer. Data arrives in window.CLICKDUST_MONTHS (see landscape/model.py).
   tree = one Claude Code session, cloud of leaves = one message, red = you, gold = Claude,
   left to right = the month, near and large = bigger sessions, dark mountains = typing per day, gold = Claude's output,
   sun flares = pointer movements, dry leaves = clicks, animals = focused days, free weekends, late nights. */
(() => {
"use strict";
const TAU = Math.PI * 2, FW = 1600, FH = 900, SS = 2;
const NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const $ = id => document.getElementById(id);
const rand = seed => { let a = seed >>> 0; return () => { a = (a + 0x6D2B79F5) >>> 0; let t = a; t = Math.imul(t ^ t >>> 15, t | 1); t ^= t + Math.imul(t ^ t >>> 7, t | 61); return ((t ^ t >>> 14) >>> 0) / 4294967296; }; };
const between = (r, a, b) => a + r() * (b - a);
const sum = list => list.reduce((a, b) => a + b, 0);
const clamp = (v, low, high) => Math.max(low, Math.min(high, v));
const fmt = n => n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1e4 ? Math.round(n / 1e3) + "k" : n.toLocaleString("en-US");
const plural = (n, word) => `${n.toLocaleString("en-US")} ${word}${n === 1 ? "" : "s"}`;
const along = (pts, f) => { const x = clamp(f, 0, 1) * (pts.length - 1), i = Math.min(pts.length - 2, x | 0), t = x - i; return [pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t]; };

/* ---------- names: made up in the browser from the tree's seed and what the page already shows ---------- */
const GIVEN = ("Mortimer Biscuit Pip Juniper Wobble Quill Fennel Marzipan Thistle Gizmo Noodle Bramble Pickle Sorrel Ptolemy Waffles " +
  "Mochi Cinder Hobnob Zephyr Kettle Umber Figment Dumpling Orrin Vesper Tofu Rune Clementine Barnaby Sprocket Yarrow " +
  "Nimbus Crumpet Ozymandias Peaches Lint Quasar Mulberry Sable Doodle Haiku Ferrule Parsnip Wren Obsidian Tuppence Gadget " +
  "Sassafras Ember Pudding Lichen Cobweb Nutmeg Vellum Turnip Echo Bumble Cipher Radish Moth Pemberton Fizz Oolong").split(" ");
const TITLES = [                              // the first line that fits decides which titles a tree can earn
  [s => s.msgs.length === 1, ["the One-Liner", "the Drive-By", "Who Spoke Once"]],
  [s => s.days >= 4, ["the Boomerang", "Who Would Not Stay Closed", "the Unfinished"]],
  [s => s.msgs.length >= 40, ["the Marathoner", "of a Thousand Follow-ups", "the Bottomless"]],
  [s => s.claude > s.you, ["the Oracle", "Who Mostly Listened", "of the Long Answers"]],
  [s => s.days >= 2, ["the Sequel", "of Second Thoughts", "Who Came Back"]],
  [s => s.you / s.msgs.length >= 11, ["the Long-Winded", "the Essayist", "of Many Words"]],
  [s => s.msgs.length <= 3, ["the Brief", "of the Quick Question", "the Passing Fancy"]],
  [s => s.you > s.claude * 4, ["the Chatterbox", "the Insistent", "the Backseat Driver"]],
  [() => true, ["the Tinkerer", "the Quietly Stubborn", "Keeper of Tabs", "the Patient", "of the Forked Path", "the Mildly Puzzled", "the Bug Whisperer", "Who Knows Too Much"]]
];
function christen(trees) {
  const taken = {};
  for (const s of trees) {
    const titles = TITLES.find(([fits]) => fits(s))[1];
    const name = `${GIVEN[s.seed % GIVEN.length]} ${titles[Math.floor(s.seed / GIVEN.length) % titles.length]}`;
    taken[name] = (taken[name] || 0) + 1;
    s.name = taken[name] > 1 ? `${name} (${taken[name]})` : name;
  }
  return trees;
}

/* ---------- data ---------- */
function prepare(data) {
  const [year, month] = data.month.split("-").map(Number);
  const trees = data.trees.map((t, id) => ({
    id, seed: t.seed, day: t.day, msgs: t.msgs, at: t.msgs.map(q => q[2]), days: new Set(t.msgs.map(q => q[3])).size,
    you: sum(t.msgs.map(q => q[0])), claude: sum(t.msgs.map(q => q[1])), facts: t.facts || null, owls: t.owls || []
  }));
  return { ...data, year, m: month - 1, trees: christen(trees) };
}
const MONTHS = (window.CLICKDUST_MONTHS || []).filter(d => d.v === 2).map(prepare).sort((a, b) => a.month.localeCompare(b.month));
let M = null, S = [], NOV = [], DAYS = 30;                // the month on screen
const south = document.body.dataset.hemisphere === "south";
const seasonOf = m => ["winter", "winter", "spring", "spring", "spring", "summer", "summer", "summer", "autumn", "autumn", "autumn", "winter"][(m + (south ? 6 : 0)) % 12];
const cv = $("art"), cx = cv.getContext("2d"), strip = $("strip"), sx2 = strip.getContext("2d");
const STILL = matchMedia("(prefers-reduced-motion: reduce)").matches;
const F = { style: "auto", season: "autumn", sky: "autumn", t: 0, playing: false, sel: -1, here: [], grow: 1e9, publicView: false, sound: false };
const cam = { x: 0, y: 0, z: 1 }, aim = { x: 0, y: 0, z: 1 };
const sheet = (w, h) => { const c = document.createElement("canvas"); c.width = Math.max(1, Math.ceil(w)); c.height = Math.max(1, Math.ceil(h)); return c; };
const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
const mix = (a, b, t) => { const p = hex(a), q = hex(b); return "#" + p.map((v, i) => Math.round(v + (q[i] - v) * t).toString(16).padStart(2, "0")).join(""); };

/* ---------- animals ---------- */
const SEASONS = { winter: { name: "winter" }, spring: { name: "spring" }, summer: { name: "summer" }, autumn: { name: "autumn" } };
function stroke(g, colour, width, ...path) { g.strokeStyle = colour; g.lineWidth = width; g.lineCap = "round"; g.lineJoin = "round"; g.beginPath(); path.forEach((p, i) => i === 0 ? g.moveTo(...p) : p.length === 2 ? g.lineTo(...p) : g.quadraticCurveTo(...p)); g.stroke(); }
function oval(g, x, y, rx, ry, colour, angle = 0) { g.fillStyle = colour; g.beginPath(); g.ellipse(x, y, rx, ry, angle, 0, TAU); g.fill(); }
function bird(g, x, y, s, phase, season) {
  const flap = Math.sin(phase);
  if (season === SEASONS.summer) {
    g.globalAlpha *= .6; for (const d of [-1, 1]) for (const off of [-.18, .22]) oval(g, x + off * s, y + d * s * .42, s * .15, s * (.42 + .08 * flap), "#f4fbf6", d * .35); g.globalAlpha /= .6;
    stroke(g, "#2f5f56", s * .14, [x - s * .75, y + s * .06], [x + s * .4, y]); oval(g, x + s * .45, y, s * .16, s * .14, "#2f5f56"); return;
  }
  const winter = season === SEASONS.winter, dark = winter ? "#59616d" : season === SEASONS.autumn ? "#4a352a" : "#262c46", lift = flap * s * .55;
  if (winter) oval(g, x, y, s * .42, s * .16, "#fbfcfd");
  stroke(g, winter ? "#fbfcfd" : dark, s * .2, [x - s, y - lift], [x - s * .45, y - s * .25 - lift * .35, x, y], [x + s * .45, y - s * .25 - lift * .35, x + s, y - lift]);
  if (winter) { for (const d of [-1, 1]) stroke(g, dark, s * .16, [x + d * s * .72, y - lift * .75], [x + d * s, y - lift]); stroke(g, dark, s * .08, [x, y], [x + s * .75, y - s * .12]); oval(g, x + s * .78, y - s * .14, s * .09, s * .09, "#c23a48"); }
  else { oval(g, x, y + s * .04, s * .24, s * .1, dark); if (season === SEASONS.spring) for (const d of [-.16, .16]) stroke(g, dark, s * .07, [x - s * .15, y], [x - s * .6, y + s * (.22 + d)]); }
}
function deer(g, x, y, s, t) {
  const ink = "#4a3628", dip = Math.max(0, Math.sin(t / 2600)) ** 3;
  for (const [lx, bend] of [[-.75, -.08], [-.5, .06], [.38, -.06], [.64, .1]]) stroke(g, ink, s * .1, [x + lx * s, y - s * .72], [x + (lx + bend) * s, y - s * .35], [x + lx * s, y]);
  oval(g, x - s * .05, y - s * .86, s * .84, s * .36, ink); oval(g, x - s * .86, y - s * .98, s * .12, s * .09, "#efe6d6", -.5);
  const hx = x + s * (1.02 + .22 * dip), hy = y - s * (1.62 - 1.15 * dip);
  stroke(g, ink, s * .27, [x + s * .55, y - s * .95], [hx, hy]); oval(g, hx + s * .13, hy, s * .27, s * .14, ink, .25 + dip * .6);
  for (const d of [-.16, .12]) { stroke(g, ink, s * .055, [hx, hy - s * .1], [hx + d * s, hy - s * .45], [hx + (d - .08) * s, hy - s * .72]); stroke(g, ink, s * .045, [hx + d * s * .85, hy - s * .43], [hx + (d + .25) * s, hy - s * .58]); }
}

const LOOKS = {
  ink: {
    winter: { sky: ["#d3d9dd", "#f2eee4"], haze: "#e9e6dd", hills: ["#8995a3", "#58687a"], ground: ["#e3e5e3", "#f3f2ec"], sun: "#bf4f5a" },
    spring: { sky: ["#eed9d8", "#f6efe2"], haze: "#efe7db", hills: ["#95ae9d", "#66866f"], ground: ["#d5dcb9", "#ecead2"], sun: "#d96a5b" },
    summer: { sky: ["#bfd7d3", "#f2eeda"], haze: "#e6e9d6", hills: ["#6e9b8a", "#3c6a60"], ground: ["#bccb92", "#dfe2b8"], sun: "#e08a2a" },
    autumn: { sky: ["#eccfa9", "#f6ead2"], haze: "#efe0c6", hills: ["#bd8661", "#865644"], ground: ["#d6bb8d", "#ead9b2"], sun: "#c24526" },
    trunk: "#241d24", bark: "#9a6a45", red: ["#a3202f", "#c4354a", "#861a2c"], gold: ["#d69a0e", "#eab437", "#bd8008"], hazeAt: [.6, .34, .14, 0], dry: "#7d5a36"
  },
  dusk: {
    winter: { sky: ["#18233f", "#d98f7c"], haze: "#8d6f8d", hills: ["#485585", "#2b3661"], ground: ["#252e52", "#0e1229"], sun: "#f6b48c" },
    spring: { sky: ["#2c3361", "#f0b0ac"], haze: "#a47f9d", hills: ["#6a5f91", "#41406c"], ground: ["#34345c", "#141430"], sun: "#ffc9ad" },
    summer: { sky: ["#0f3647", "#f2cf85"], haze: "#779183", hills: ["#2f6a6a", "#1b4a52"], ground: ["#17404a", "#08202a"], sun: "#ffdf8a" },
    autumn: { sky: ["#35193a", "#f09248"], haze: "#a25f57", hills: ["#7a3d55", "#512642"], ground: ["#46203a", "#1a0b1f"], sun: "#ffbe5c" },
    trunk: "#0b0c1a", bark: "#7a4a58", red: ["#ff4f68", "#ff7184", "#e8324f"], gold: ["#ffc23c", "#ffd877", "#f7a81f"], hazeAt: [.62, .4, .18, 0], dry: "#b9805a"
  }
};
const SHAPE = { winter: { wide: .9, kink: .2, droop: 0, petal: 0 }, spring: { wide: 1.12, kink: .08, droop: 0, petal: 1 }, summer: { wide: 1, kink: .05, droop: 1, petal: 2 }, autumn: { wide: 1.15, kink: .1, droop: 0, petal: 3 } };
const styleNow = () => F.style !== "auto" ? F.style : (h => h >= 7 && h < 18 ? "ink" : "dusk")(new Date().getHours());
const look = (sky = F.sky) => ({ ...LOOKS[styleNow()], ...LOOKS[styleNow()][sky], name: styleNow() });

/* ---------- one tree ---------- */
/* ---------- one tree ----------
   Each day you come back grows a new limb from the fork; a message adds one cloud to that day's limb.
   Every position depends only on the messages before it, so growth never moves what is already there. */
const TRUNK = 128;
const LIMB_ANGLES = [0, -.82, .82, -.42, .42, -1.22, 1.22, -.62, .62];     // from upright, in the order limbs appear
const limbAngle = k => k < LIMB_ANGLES.length ? LIMB_ANGLES[k] : (k % 2 ? -1 : 1) * (.2 + k * .618 % 1);
const widthOf = n => 1.2 + Math.sqrt(n) * .95;
function skeleton(s, count = s.msgs.length) {
  const shape = SHAPE[F.season], base = rand(s.seed * 7 + 3), fork = [between(base, -14, 14), -TRUNK];
  const pads = [], segments = [{ pts: null, parent: null, sum: 0, visit: 0 }], visits = [];
  let day = null, limb = null;
  const spineAt = (l, d) => { const w = 7 * Math.sin(d / 37 + l.phase * TAU) * Math.min(1, d / 50); return [fork[0] + l.dir[0] * d - l.dir[1] * w, fork[1] + l.dir[1] * d + l.dir[0] * w]; };
  for (let i = 0; i < Math.min(count, s.msgs.length); i++) {
    const [you, claude, , offset] = s.msgs[i];
    if (offset !== day) {
      day = offset;
      const k = visits.length, angle = limbAngle(k) + between(rand(s.seed * 53 + k), -.1, .1);
      limb = { dir: [Math.sin(angle), -Math.cos(angle)], phase: rand(s.seed * 59 + k)(), count: 0, carried: 0, reach: 34, nodes: [], seg: { parent: segments[0], sum: 0, visit: k, spine: true } };
      segments.push(limb.seg); visits.push(limb);
    }
    const k = limb.count++, r = rand(s.seed * 131 + limb.seg.visit * 1009 + k * 17), n = you + claude;
    const d = 62 + 14 * Math.sqrt(limb.carried) + between(r, -9, 9), u = (k * .618 + limb.phase) % 1 * 2 - 1, side = u * (30 + .42 * (d - 62)) * shape.wide + between(r, -7, 7);
    limb.carried += n;                           // a limb lengthens by what it already carries
    const x = fork[0] + limb.dir[0] * d - limb.dir[1] * side, y = Math.min(-TRUNK * .6, fork[1] + limb.dir[1] * d + limb.dir[0] * side);
    pads.push({ i, x, y, n, you, claude, R: 8 + Math.sqrt(n) * 5 });
    // a new twig starts from the nearest point of this limb that lies closer to the fork
    let from = null, best = Infinity;
    for (let at = 10; at <= d * .7; at += 12) { const q = spineAt(limb, at), far = Math.hypot(q[0] - x, q[1] - y) * .72; if (far < best) { best = far; from = { p: q, dist: at, seg: limb.seg, at }; } }
    for (const node of limb.nodes) { if (node.dist > d - 12) continue; const far = Math.hypot(node.p[0] - x, node.p[1] - y); if (far < best) { best = far; from = node; } }
    limb.reach = Math.max(limb.reach, d * .7);          // the leading wood follows the crown outward
    const dx = x - from.p[0], dy = y - from.p[1], len = Math.hypot(dx, dy) || 1, swing = between(r, -.2, .2) * len;
    const mid = [from.p[0] + dx * .5 - dy / len * swing, from.p[1] + dy * .5 + dx / len * swing], pts = [];
    for (let j = 0; j <= 10; j++) { const q = j / 10, a = (1 - q) * (1 - q), b = 2 * q * (1 - q), c = q * q, kink = j % 10 ? shape.kink * len * .06 : 0; pts.push([a * from.p[0] + b * mid[0] + c * x + between(r, -kink, kink), a * from.p[1] + b * mid[1] + c * y + between(r, -kink, kink)]); }
    const seg = { pts, parent: from.seg, at: from.at, f: from.f, sum: 0, visit: limb.seg.visit };
    segments.push(seg);
    for (let j = 2; j <= 8; j += 2) limb.nodes.push({ p: pts[j], dist: from.dist + len * j / 10, seg, f: j / 10 });
    for (let up = seg; up; up = up.parent) up.sum += n;          // wood thickens with what it carries
  }
  const total = Math.max(1, segments[0].sum), thick = 3.5 + Math.sqrt(total) * .8;
  Object.assign(segments[0], { w0: thick * 1.2, w1: thick * .92, pts: Array.from({ length: 11 }, (_, j) => { const q = j / 10; return [fork[0] * q * q, -TRUNK * q]; }) });
  for (const l of visits) {
    const L = l.reach + 8, steps = Math.max(4, Math.ceil(L / 10));
    l.length = L;
    Object.assign(l.seg, { pts: Array.from({ length: steps + 1 }, (_, j) => spineAt(l, L * j / steps)), w0: Math.min(thick * .9, widthOf(l.seg.sum) * 1.2), w1: 0 });
    l.seg.w1 = 1.2;                              // the leader thins to a twig at its tip
  }
  for (const seg of segments.slice(1)) {
    if (seg.spine) continue;                    // parents come before their twigs, so their widths are known
    const f = seg.parent.spine ? seg.at / visits[seg.parent.visit].length : seg.f, there = seg.parent.w0 + (seg.parent.w1 - seg.parent.w0) * f;
    seg.w0 = Math.min(widthOf(seg.sum) * 1.45, there * .85); seg.w1 = .9;
  }
  const left = Math.min(-thick * 2, ...pads.map(p => p.x - p.R * 1.9)) - 8, right = Math.max(thick * 2, ...pads.map(p => p.x + p.R * 1.9)) + 8;
  const top = Math.min(-TRUNK, ...pads.map(p => p.y - p.R * 1.6)) - 8;
  return { pads, limbs: segments, H: -top, thick, total, left, right, top, bottom: 12 };
}
const perBar = s => Math.max(1, Math.ceil(s.msgs.length / 56));      // the chart and the sound merge neighbours
function clouds(s, per) {
  const found = [];
  for (let i = 0; i < s.msgs.length; i += per) { const l = s.msgs.slice(i, i + per); found.push({ you: sum(l.map(q => q[0])), claude: sum(l.map(q => q[1])), day: l[0][3] }); }
  return found;
}
function petal(g, r, kind, x, y, d, colour) {
  g.fillStyle = colour; g.beginPath();
  if (kind === 2) g.ellipse(x, y, d * .42, d * 1.5, between(r, -.3, .3), 0, TAU);
  else if (kind === 3 && d > 2.6) { const turn = r() * TAU; for (let k = 0; k < 10; k++) { const q = d * (k % 2 ? .58 : 1.4), a = turn + k * TAU / 10; k ? g.lineTo(x + Math.cos(a) * q, y + Math.sin(a) * q) : g.moveTo(x + Math.cos(a) * q, y + Math.sin(a) * q); } }
  else if (kind === 1 && d > 3) { const turn = r() * TAU; for (let k = 0; k < 5; k++) { const a = turn + k * TAU / 5; g.moveTo(x + Math.cos(a) * d * .7 + d * .62, y + Math.sin(a) * d * .7); g.arc(x + Math.cos(a) * d * .7, y + Math.sin(a) * d * .7, d * .62, 0, TAU); } }
  else g.ellipse(x, y, d * between(r, .85, 1.3), d * between(r, .6, .95), r() * Math.PI, 0, TAU);
  g.fill();
}
function wood(g, pts, w0, w1, colour, r, flare) {
  if (flare) pts = Array.from({ length: 31 }, (_, i) => along(pts, i / 30));
  const sides = pts.map((p, i) => {
    const a = pts[Math.max(0, i - 1)], b = pts[Math.min(pts.length - 1, i + 1)], d = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
    const u = i / (pts.length - 1), root = flare && u < .22, noise = w0 > 7 ? .03 : .14;
    const w = (w0 + (w1 - w0) * u) * (root ? 1 + 1.25 * (1 - u / .22) ** 2.4 : 1) * between(r, 1 - noise, 1 + noise) / 2;
    const nx = root ? 1 : -(b[1] - a[1]) / d, ny = root ? 0 : (b[0] - a[0]) / d;       // roots spread level with the ground
    return { p, w, l: [p[0] + nx * w, p[1] + ny * w], r: [p[0] - nx * w, p[1] - ny * w] };
  });
  g.fillStyle = colour; g.strokeStyle = colour; g.lineWidth = .7;
  sides.slice(1).forEach((b, i) => {                // one piece per segment, so bends never leave holes
    const a = sides[i]; g.beginPath(); g.moveTo(...a.l); g.lineTo(...b.l); g.lineTo(...b.r); g.lineTo(...a.r); g.closePath(); g.fill(); g.stroke();
    if (i < sides.length - 2 && !(flare && i < 8)) { g.beginPath(); g.arc(b.p[0], b.p[1], b.w * .96, 0, TAU); g.fill(); }
  });
}
/* the tree as a picture, showing the first `count` messages; the frame stays the same while it grows */
function sprite(s, tree, scale, hazeAmount, count, sharp) {
  const L = look(), shape = SHAPE[F.season], tint = c => hazeAmount ? mix(c, L.haze, hazeAmount) : c;
  const w = (tree.right - tree.left) * scale, h = (tree.bottom - tree.top) * scale;
  const c = sheet(w * sharp, h * sharp), g = c.getContext("2d");
  g.scale(scale * sharp, scale * sharp); g.translate(-tree.left, -tree.top);
  const d = Math.max(3.4, 1.7 / scale), colours = { you: L.red.map(tint), claude: L.gold.map(tint) };
  const part = count < s.msgs.length ? skeleton(s, count) : tree, pads = part.pads;
  pads.forEach(p => { const col = colours[p.you >= p.claude ? "you" : "claude"][1], R = p.R * 1.75; g.save(); g.translate(p.x, p.y); g.scale(1, .66); const wash = g.createRadialGradient(0, 0, 0, 0, 0, R); wash.addColorStop(0, col + "4d"); wash.addColorStop(.6, col + "22"); wash.addColorStop(1, col + "00"); g.fillStyle = wash; g.fillRect(-R, -R, R * 2, R * 2); g.restore(); });
  part.limbs.map((l, i) => [l, i]).reverse().forEach(([l, i]) => {     // newest first, so older wood stays on top
    const r = rand(s.seed * 41 + i * 13), bark = tint(l.visit ? mix(L.trunk, L.bark, [.3, .46, .6][Math.min(2, l.visit - 1)]) : L.trunk);
    wood(g, l.pts, l.w0, l.w1, bark, r, !i);
    const joint = i ? [l.pts[0], l.w0 * .4] : [l.pts[l.pts.length - 1], l.w1 * .48];      // round the joins and the fork
    g.beginPath(); g.arc(joint[0][0], joint[0][1], joint[1], 0, TAU); g.fill();
    const a = l.pts[0], b = l.pts[l.pts.length - 1];
    if (F.season === "winter" && hazeAmount < .3 && Math.abs(b[0] - a[0]) > Math.abs(b[1] - a[1]) * .8) wood(g, l.pts.slice(1).map(q => [q[0], q[1] - l.w0 * .34]), l.w0 * .28, .3, tint("#f7f8fa"), r);
  });
  pads.forEach(p => {
    const r = rand(s.seed * 131 + p.i * 17);
    const spots = Array.from({ length: p.n }, () => { const a = r() * TAU, q = Math.sqrt(r()); return [Math.cos(a) * q * p.R * 1.25, Math.sin(a) * q * p.R * .8]; });
    spots.sort((a, b) => (b[0] * .55 - b[1]) - (a[0] * .55 - a[1]));   // gold gathers on the lit upper side
    spots.map((q, i) => ({ q, gold: i < p.claude })).reverse().forEach(({ q, gold }) => {
      const set = colours[gold ? "claude" : "you"], x = p.x + q[0], y = p.y + q[1]; g.globalAlpha = between(r, .78, .98);
      if (shape.droop) { g.strokeStyle = tint(L.trunk); g.lineWidth = .6; g.globalAlpha = .35; const fall = between(r, 8, 34); g.beginPath(); g.moveTo(x, y); g.quadraticCurveTo(x + 3, y + fall * .5, x + between(r, -2, 5), y + fall); g.stroke(); g.globalAlpha = .9; petal(g, r, 2, x + between(r, -1, 3), y + fall * between(r, .35, 1), d, set[r() * 3 | 0]); }
      else petal(g, r, shape.petal, x, y, d, set[r() * 3 | 0]);
    });
    g.globalAlpha = 1;
  });
  return { canvas: c, ox: -tree.left * scale, oy: -tree.top * scale, w, h };
}

/* ---------- placing: x = when, depth = how big ---------- */
const PLANE = [[570, 604, 55, 96, .7], [640, 686, 100, 150, .8], [738, 778, 165, 225, .9], [872, 888, 340, 420, 1]];
function arrange(ids) {
  const total = s => s.you + s.claude;
  const ranked = [...ids].sort((a, b) => total(S[b]) - total(S[a])), hero = Math.min(3, ids.length), near = Math.round(ids.length * .12), mid = Math.round(ids.length * .32);
  const out = ranked.map((id, rank) => {
    const s = S[id], layer = rank < hero ? 3 : rank < hero + near ? 2 : rank < hero + near + mid ? 1 : 0, q = rand(s.seed + 23), [y0, y1, h0, h1] = PLANE[layer];
    const tree = skeleton(s), tall = Math.min(layer === 3 ? h1 - rank * 38 : between(q, h0, h1), tree.H * 1.5);   // a small session stays a small tree
    return { id, layer, tree, x: 80 + (s.day - 1 + rand(s.seed + 11)()) / DAYS * 1440, y: between(q, y0, y1), scale: clamp(tall / tree.H, .14, 1.8) };
  });
  [[3, 420, 190, 1420], [2, 130, 90, 1510], [1, 58, 60, 1540]].forEach(([layer, want, low, high]) => {
    const row = out.filter(p => p.layer === layer).sort((a, b) => a.x - b.x), gap = Math.min(want, (high - low) / Math.max(1, row.length - 1));
    row.forEach((p, i) => p.x = Math.max(p.x, i ? row[i - 1].x + gap : low));
    for (let i = row.length - 1; i >= 0; i--) row[i].x = Math.min(row[i].x, i === row.length - 1 ? high : row[i + 1].x - gap);
  });
  return out.sort((a, b) => a.y - b.y);
}

/* ---------- time ---------- */
const ended = () => F.t >= M.through;
const shown = s => { if (ended()) return s.msgs.length; let n = 0; while (n < s.at.length && s.at[n] <= F.t) n++; return n; };
const sprouted = s => ended() ? 1 : (u => u * u * (3 - 2 * u))(clamp((F.t - s.at[0]) / .8, 0, 1));
let placed = [], byId = {}, grainSheet = null;
function picture(p) {
  const s = S[p.id], n = shown(s); if (!n) return null;
  if (p.step !== n) { p.step = n; p.s = sprite(s, p.tree, p.scale, look().hazeAt[p.layer], n, p.layer > 1 ? 1.7 : SS); }
  return p.s;
}

/* ---------- scenery ---------- */
function paintSun(L, upToDay) {
  const R = 84, c = sheet(R * 7, R * 7), g = c.getContext("2d"), x = c.width / 2, y = c.height / 2, r = rand(97), ink = L.sun;
  const glow = g.createRadialGradient(x, y, R * .4, x, y, R * 2.7); glow.addColorStop(0, ink + "66"); glow.addColorStop(1, ink + "00"); g.fillStyle = glow; g.fillRect(0, 0, c.width, c.height);
  const polar = (a, q) => [x + Math.cos(a) * q, y + Math.sin(a) * q];
  M.sweeps.slice(0, Math.ceil(M.sweeps.length * Math.min(1, upToDay / Math.max(1, M.through)))).forEach(([x1, y1, x2, y2]) => {
    const way = Math.atan2(y2 - y1, x2 - x1), far = R * (.8 + Math.hypot(x2 - x1, y2 - y1) * 1.35);
    g.globalAlpha = between(r, .2, .5); g.strokeStyle = ink; g.lineWidth = between(r, .6, 2.4) * R / 62; g.beginPath();
    g.moveTo(...polar(way - between(r, .15, .6), R * .66)); g.quadraticCurveTo(...polar(way + between(r, -.25, .25), far * 1.3), ...polar(way + between(r, .15, .6), R * .68)); g.stroke();
  });
  const disc = (rad, colour, alpha, rough) => { g.globalAlpha = alpha; g.fillStyle = colour; g.beginPath(); for (let i = 0; i <= 60; i++) { const a = i / 60 * TAU, q = rad * (1 + between(r, -rough, rough)); i ? g.lineTo(...polar(a, q)) : g.moveTo(...polar(a, q)); } g.fill(); };
  disc(R * .7, ink, .95, .015); disc(R * .46, "#fbe6b0", .34, .06);
  return c;
}
function land(g, y, wave, colour, seed) {
  const r = rand(seed), p = r() * 9, grad = g.createLinearGradient(0, y - wave, 0, FH + 60);
  grad.addColorStop(0, colour[0]); grad.addColorStop(1, colour[1]); g.fillStyle = grad; g.beginPath(); g.moveTo(-1400, FH + 900);
  for (let x = -1400; x <= FW + 1400; x += 16) g.lineTo(x, y + Math.sin(x / 260 + p) * wave + Math.sin(x / 83 + p * 2) * wave * .3);
  g.lineTo(FW + 1400, FH + 900); g.fill();
}
function paintMist(L) {
  const c = sheet(2400, 160), g = c.getContext("2d"), r = rand(21);
  for (let i = 0; i < 22; i++) { const w = between(r, 180, 440), x = between(r, 200, 2200); g.save(); g.translate(x, 80 + between(r, -14, 14)); g.scale(1, 42 / w); const grad = g.createRadialGradient(0, 0, 0, 0, 0, w); grad.addColorStop(0, L.haze + "b8"); grad.addColorStop(1, L.haze + "00"); g.fillStyle = grad; g.fillRect(-w, -w, w * 2, w * 2); g.restore(); }
  return c;
}
function grass(g, colour, y0, y1, n, seed) {
  const r = rand(seed); g.strokeStyle = colour; g.lineWidth = 1.1; g.lineCap = "round";
  for (let i = 0; i < n; i++) { const x = between(r, -400, FW + 400), y = between(r, y0, y1), h = between(r, 4, 13); g.globalAlpha = between(r, .14, .4); g.beginPath(); g.moveTo(x, y); g.quadraticCurveTo(x + 1, y - h * .6, x + between(r, -5, 5), y - h); g.stroke(); }
  g.globalAlpha = 1;
}
function fallenLeaves(g, L, layer, alpha = 1) {                  // more clicks in a day, more dry leaves under it
  if (layer < 2) return;
  const r = rand(61 + layer);
  for (let d = 0; d < DAYS; d++) {
    const n = Math.round((M.fallen[d] || 0) / 2 * clamp(F.t - d, 0, 1));
    for (let i = 0; i < n; i++) { const x = 80 + (d + r() * 1.3 - .15) / DAYS * 1440, y = layer === 2 ? between(r, 766, 830) : between(r, 858, 898); g.globalAlpha = .85 * alpha; const litter = { winter: "#8d94a0", spring: "#c98c98", summer: "#7f8c48", autumn: L.dry }[F.sky]; petal(g, r, { winter: 0, spring: 0, summer: 2, autumn: 3 }[F.sky], x, y, layer === 2 ? 3.2 : 4.6, i % 3 ? litter : mix(litter, L.name === "dusk" ? "#000000" : "#ffffff", .25)); }
  }
  g.globalAlpha = 1;
}

/* ---------- the frame: the canvas takes the stage's shape ---------- */
let CW = FW, CH = FH, OX = 0, OY = 0;      // canvas size, and where the 1600 x 900 scene sits in it
function fit() {
  const box = $("stage").getBoundingClientRect(); if (!box.width || !box.height) return;
  const aspect = box.width / box.height, w = Math.round(clamp(FH * aspect, FW, 3200)), h = Math.round(clamp(FW / aspect, FH, 3600));
  if (w !== cv.width || h !== cv.height) { cv.width = w; cv.height = h; }
  CW = w; CH = h; OX = (w - FW) / 2; OY = h - FH;
}
const flat = () => cx.setTransform(1, 0, 0, 1, OX, OY);     // scene coordinates without the camera

/* ---------- camera ---------- */
const lens = f => { const z = 1 + (cam.z - 1) * f; return { z, x: FW / 2 - (FW / 2 + cam.x * f) * z, y: FH / 2 - (FH / 2 + cam.y * f) * z }; };
const use = f => { const l = lens(f); cx.setTransform(l.z, 0, 0, l.z, l.x + OX, l.y + OY); };
function hold() {
  aim.z = clamp(aim.z, 1, 3.2);
  const rx = FW / 2 * (1 - 1 / aim.z) + 160, ry = FH / 2 * (1 - 1 / aim.z);
  aim.x = clamp(aim.x, -rx, rx); aim.y = clamp(aim.y, -ry, ry);
}
function zoomAt(factor, mx = FW / 2, my = FH * .8) {      // buttons and keys zoom toward the trees
  const wx = FW / 2 + aim.x + (mx - FW / 2) / aim.z, wy = FH / 2 + aim.y + (my - FH / 2) / aim.z;
  aim.z = clamp(aim.z * factor, 1, 3.2); aim.x = wx - FW / 2 - (mx - FW / 2) / aim.z; aim.y = wy - FH / 2 - (my - FH / 2) / aim.z; hold();
}

/* ---------- creatures: each one stands for something ---------- */
const arrived = list => list.filter(d => d - 1 < F.t - .5);
function owl(g, x, y, s, time) {
  oval(g, x, y, s * .62, s * .8, "#5a4130"); oval(g, x, y + s * .18, s * .4, s * .5, "#c9a87c");
  g.fillStyle = "#5a4130"; for (const d of [-1, 1]) { g.beginPath(); g.moveTo(x + d * s * .55, y - s * .45); g.lineTo(x + d * s * .5, y - s * 1.05); g.lineTo(x + d * s * .12, y - s * .72); g.fill(); }
  const blink = Math.sin(time / 1900) > .97 ? .12 : 1;
  for (const d of [-1, 1]) { oval(g, x + d * s * .25, y - s * .32, s * .24, s * .24 * blink, "#fbe28a"); oval(g, x + d * s * .25, y - s * .32, s * .1, s * .1 * blink, "#15101a"); }
}
const OWLS = ["Professor Hoot", "Madame Midnight", "Sir Blinksalot", "Nocturne", "Owlbert", "The Night Clerk", "Insomnia Jones", "Dame Twilight", "Mister Three A.M.", "Hootenanny"];
const owlName = s => OWLS[(s.seed >> 3) % OWLS.length];
/* drawn on the limb of the first late day, once the tree has grown that far */
function perchOwl(p, x, y, scale, size, count, time) {
  const s = S[p.id]; if (!s.owls.length || !s.msgs.slice(0, count).some(m => s.owls.includes(m[3]))) return;
  const days = [...new Set(s.msgs.map(m => m[3]))], limb = p.tree.limbs.filter(l => l.spine)[Math.max(0, days.indexOf(s.owls[0]))] || p.tree.limbs[0], q = along(limb.pts, .68);
  owl(cx, x + q[0] * scale, y + q[1] * scale - size * .7, size, time);
}
function glow(g, x, y, r, a) { const grad = g.createRadialGradient(x, y, 0, x, y, r); grad.addColorStop(0, `rgba(255,236,150,${a})`); grad.addColorStop(1, "rgba(255,236,150,0)"); g.fillStyle = grad; g.fillRect(x - r, y - r, r * 2, r * 2); }

/* ---------- one scene per month, so two can share the screen while the sun moves between them ---------- */
const scenes = new Map();
let P = 0, PT = 0, speed = 0, now_ = 0, guide = 0, hinted = false, current = null, wind = 0;
const ease = u => u * u * (3 - 2 * u);
function scene(i) {
  if (scenes.has(i)) return scenes.get(i);
  const month = MONTHS[i], sky = seasonOf(month.m), tree = document.body.dataset.trees === "maple" ? "autumn" : sky;
  const keep = current; const s = { i, M: month, sky, tree, t: month.through };
  enter(s); s.placed = arrange(month.trees.map((_, id) => id)); s.byId = Object.fromEntries(s.placed.map(q => [q.id, q]));
  const L = look(); s.mist = paintMist(L); s.sun = paintSun(L, month.through);
  scenes.set(i, s); if (keep) enter(keep);
  return s;
}
function enter(s) {                       // the drawing code reads these
  M = s.M; S = M.trees; NOV = S.map((_, id) => id); DAYS = M.days; F.season = s.tree; F.sky = s.sky; F.t = s.t;
  placed = s.placed || []; byId = s.byId || {};
}
const MID = ["sky", "hills", "ground"], ONE = ["haze", "sun", "trunk", "bark", "dry"];
function between_looks(a, b, f) {
  const out = { ...a };
  for (const k of MID) out[k] = a[k].map((c, i) => mix(c, b[k][i], f));
  for (const k of ONE) out[k] = mix(a[k], b[k], f);
  return out;
}
/* the sun's year: left to right is January to December, high in summer and low in winter */
const monthSpot = m => { const q = ((m + (south ? 6 : 0)) % 12 + .5) / 12; return { x: 170 + (m + .5) / 12 * 1260, y: 285 - 160 * Math.sin(Math.PI * q) }; };
function sunSpot(pos) {
  const n = MONTHS.length - 1, i = clamp(Math.floor(pos), 0, Math.max(0, n - 1)), f = clamp(pos - i, -.4, 1.4), a = MONTHS[i], b = MONTHS[Math.min(n, i + 1)];
  const from = monthSpot(a.m), to = monthSpot(b.m), lerp = (p, q, u) => ({ x: p.x + (q.x - p.x) * u, y: p.y + (q.y - p.y) * u });
  if (b.m >= a.m) return lerp(from, to, f);
  return f < .5 ? lerp(from, { x: 1780, y: 560 }, f * 2) : lerp({ x: -180, y: 560 }, to, f * 2 - 1);   // new year: it sets and rises again
}
const sunSize = sky => ({ winter: .84, spring: .98, summer: 1.14, autumn: 1 })[sky];
const onScreen = q => { const l = lens(.12); return [q.x * l.z + l.x, q.y * l.z + l.y]; };
const overSun = (mx, my) => { const [x, y] = onScreen(sunSpot(P)); return Math.hypot(mx - x, my - y) < 125; };

function mountainsBlend(g, L, A, B, f) {   // x is the day, as for the trees; two months blend while the sun moves
  const shape = (s, key, floor) => { const values = s.M[key] || [], daily = values.map((v, d) => v * clamp(s.t - d, 0, 1)), busiest = Math.max(floor, ...values), days = s.M.days;
    return x => { const i = (x - 80) / 1440 * days - .5; let v = 0, n = 0; daily.forEach((q, j) => { const k = Math.exp(-(((i - j) / .95) ** 2)); v += q * k; n += k; }); return v / (n + .02) / busiest; }; };
  const gold = mix(L.hills[0], L.name === "dusk" ? "#f2b33d" : "#e3a21c", L.name === "dusk" ? .45 : .55);
  // behind: what Claude wrote each day; in front: what was typed. Each against its own busiest day.
  [["claude", 100000, gold, .8, 505, 275, 3], ["daily", 9000, L.hills[1], .95, 566, 250, 8]].forEach(([key, floor, colour, alpha, base, tall, seed]) => {
    const one = shape(A, key, floor), two = f > 0 ? shape(B, key, floor) : one;
    const r = rand(seed), p = r() * 9, q = r() * 9, grad = g.createLinearGradient(0, base - tall - 40, 0, base + 30);
    grad.addColorStop(0, colour); grad.addColorStop(1, L.name === "dusk" ? colour : mix(colour, L.haze, .6));
    g.globalAlpha = L.name === "dusk" ? 1 : alpha; g.fillStyle = grad; g.beginPath(); g.moveTo(-900, FH + 600);
    for (let x = -900; x <= FW + 900; x += 8) { const h = one(x) * (1 - f) + (f > 0 ? two(x) * f : 0); g.lineTo(x, base - 36 - h * tall - Math.sin(x / 210 + p) * 18 - Math.sin(x / 53 + q) * 6); }
    g.lineTo(FW + 900, FH + 600); g.fill();
  });
  g.globalAlpha = 1;
}

/* weather: decoration that follows the season, pushed along by how fast the sun is dragged */
const SKIES = ["winter", "spring", "summer", "autumn"], CLOUD = { winter: .6, spring: .55, summer: .16, autumn: .34 };
const drops = (() => { const r = rand(404); return Array.from({ length: 300 }, (_, i) => ({ k: (i * .618) % 1, x: r(), y: r(), v: r(), phase: r() * TAU, size: r() })); })();
function weatherDraw(g, L, share, dt, time) {
  const wide = CW + 80, high = CH + 40;
  drops.forEach((d, n) => {
    let sum_ = 0, kind = SKIES[3]; for (const k of SKIES) { sum_ += share[k]; if (d.k < sum_) { kind = k; break; } }
    const rain = kind === "spring" && n % 3 === 0;
    const fall = rain ? 520 : kind === "winter" ? 34 + d.v * 60 : kind === "spring" ? 30 + d.v * 40 : kind === "summer" ? -(8 + d.v * 16) : 40 + d.v * 55;
    const drift = wind * (.6 + d.size) + (kind === "autumn" ? 46 : 10) + Math.sin(time / 900 + d.phase) * (rain ? 0 : 26);
    d.y = (d.y + fall * dt / high + 1) % 1; d.x = (d.x + drift * dt / wide + 1) % 1;
    const x = d.x * wide - 40 - OX, y = d.y * high - 20 - OY;
    if (rain) { g.globalAlpha = .38; g.strokeStyle = L.name === "dusk" ? "#cfd8ff" : "#6f8494"; g.lineWidth = 1.3; g.beginPath(); g.moveTo(x, y); g.lineTo(x - drift * .03, y - 20); g.stroke(); return; }
    if (kind === "winter") { g.globalAlpha = .9; g.fillStyle = "#ffffff"; g.beginPath(); g.arc(x, y, 1.6 + d.size * 3.2, 0, TAU); g.fill(); if (L.name !== "dusk") { g.globalAlpha = .35; g.strokeStyle = "#8fa3b8"; g.lineWidth = .8; g.stroke(); } return; }
    if (kind === "summer") { if (n % 5 > 1) return; const pulse = .45 + .35 * Math.sin(time / 500 + d.phase * 3); glow(g, x, Math.max(y, 380 + d.v * 480), 9 + d.size * 8, pulse); return; }
    if (kind === "spring" && n % 2) return;
    g.save(); g.translate(x, y); g.rotate(time / (500 + d.v * 700) + d.phase); g.globalAlpha = .85;
    if (kind === "spring") { g.fillStyle = "#ef9fb4"; g.beginPath(); g.ellipse(0, 0, 3.4 + d.size * 3, 2 + d.size * 1.6, 0, 0, TAU); g.fill(); }
    else if (n % 2) petal(g, rand(n), 3, 0, 0, 2.6 + d.size * 3.2, n % 6 === 1 ? L.red[1] : L.dry);
    g.restore();
  });
  g.globalAlpha = 1;
}
let burst = [];
function shed(p, L, amount) {                       // leaves blown off a tree that is sinking away
  if (burst.length > 260 || Math.random() > amount) return;
  const q = p.tree.pads[Math.random() * p.tree.pads.length | 0]; if (!q) return;
  burst.push({ x: p.x + q.x * p.scale, y: p.y + q.y * p.scale, vx: wind * .8 + (Math.random() - .5) * 90, vy: -40 - Math.random() * 90, life: 1.3, size: 2 + p.scale * 3, colour: (Math.random() < .6 ? L.red : L.gold)[1] });
}
function burstDraw(g, dt) {
  burst = burst.filter(b => (b.life -= dt) > 0);
  burst.forEach(b => { b.vy += 120 * dt; b.vx += wind * dt; b.x += b.vx * dt; b.y += b.vy * dt; g.globalAlpha = Math.min(1, b.life); petal(g, rand(b.size * 1000 | 0), 3, b.x, b.y, b.size, b.colour); });
  g.globalAlpha = 1;
}
function arcGuide(g, L, alpha) {
  if (alpha < .02) return;
  const ink = L.name === "dusk" ? "#f6ead2" : "#3b2f2a";
  g.globalAlpha = alpha * .5; g.strokeStyle = ink; g.lineWidth = 1.5; g.setLineDash([3, 9]); g.beginPath();
  for (let m = 0; m <= 11; m += .25) { const q = monthSpot(m); m ? g.lineTo(q.x, q.y) : g.moveTo(q.x, q.y); } g.stroke(); g.setLineDash([]);
  const near = MONTHS[clamp(Math.round(P), 0, MONTHS.length - 1)];
  for (let m = 0; m < 12; m++) {
    const q = monthSpot(m), has = MONTHS.some(d => d.m === m), here = near.m === m;
    g.globalAlpha = alpha * (has ? 1 : .3); g.fillStyle = ink; g.beginPath(); g.arc(q.x, q.y, here ? 6 : 3.5, 0, TAU); g.fill();
    g.font = `${here ? "bold 24px" : "18px"} Georgia, serif`; g.textAlign = "center"; g.fillText(NAMES[m].slice(0, 3), q.x, q.y + (here ? 112 : 30));
  }
  g.globalAlpha = 1;
}

/* ---------- one frame ---------- */
let portrait = null, hover = null, last = 0;
let under = [], at = 0, pinned = -1, lifted = false;      // trees under the pointer, and which one is picked
function frame(now) {
  const dt = Math.min(.05, (now - last) / 1000 || 0), time = STILL ? 0 : now; last = now; now_ = now;
  const top = MONTHS.length - 1;
  // the sun springs to the month it was sent to
  if (!(drag && drag.sun)) {
    if (STILL) { P = PT; speed = 0; } else { speed += ((PT - P) * 46 - speed * 12) * dt; P += speed * dt; if (Math.abs(PT - P) < .002 && Math.abs(speed) < .02) { P = PT; speed = 0; } }
  }
  wind += (clamp(speed * 420, -900, 900) - wind) * Math.min(1, dt * 4);
  const moving = Math.abs(P - Math.round(P)) > .001 || (drag && drag.sun) || Math.abs(speed) > .05;
  const ia = clamp(Math.floor(P + 1e-6), 0, top), ib = Math.min(top, ia + 1), f = ib > ia ? clamp(P - ia, 0, 1) : 0, near = clamp(Math.round(P), 0, top);
  const A = scene(ia), B = f > .001 ? scene(ib) : A;
  if (!current || current.i !== near || current.stale) settle(near);
  if (moving && (F.playing || F.sel >= 0)) { F.playing = false; current.t = current.M.through; open(-1); }
  if (F.playing) { current.t += dt * Math.max(current.M.through, 8) / playSeconds(); if (current.t >= current.M.through) { current.t = current.M.through; F.playing = false; } F.t = current.t; controls(); drawStrip(); }
  $("strip").style.opacity = moving ? .35 : 1;
  if (F.sel >= 0 && F.grow < S[F.sel].msgs.length) { F.grow += dt * Math.max(2, S[F.sel].msgs.length / 7); portrait = null; }
  for (const k of "xyz") cam[k] += (aim[k] - cam[k]) * (STILL ? 1 : Math.min(1, dt * 9));

  const LA = look(A.sky), L = B === A ? LA : between_looks(LA, look(B.sky), f);
  cx.setTransform(1, 0, 0, 1, 0, 0);
  const sky = cx.createLinearGradient(0, 0, 0, 600 + OY); sky.addColorStop(0, L.sky[0]); sky.addColorStop(1, L.sky[1]); cx.fillStyle = sky; cx.fillRect(0, 0, CW, CH);
  if (L.name === "dusk") { const r = rand(4); cx.fillStyle = "#fff"; for (let i = 0; i < 130; i++) { cx.globalAlpha = between(r, .1, .7); cx.fillRect(r() * CW, r() * r() * (330 + OY), 1.6, 1.6); } cx.globalAlpha = 1; }
  const share = { winter: 0, spring: 0, summer: 0, autumn: 0 }; share[A.sky] += 1 - f; share[B.sky] += f;
  guide += (((drag && drag.sun) || moving || sunHover ? 1 : 0) - guide) * Math.min(1, dt * 7);
  use(.12); arcGuide(cx, L, guide);
  const spot = sunSpot(P), size = sunSize(A.sky) * (1 - f) + sunSize(B.sky) * f;
  if (share.summer > .02) { cx.save(); cx.translate(spot.x, spot.y); cx.rotate(time / 9000); cx.fillStyle = L.sun; for (let i = 0; i < 14; i++) { cx.globalAlpha = .07 * share.summer; cx.beginPath(); cx.moveTo(0, 0); cx.arc(0, 0, 330 + 40 * Math.sin(time / 700 + i), i * TAU / 14, i * TAU / 14 + .17); cx.fill(); } cx.restore(); }
  [[A, 1 - f], [B, f]].forEach(([s, a]) => { if (a <= .001 || (B === A && s === B && a === 0)) return; enter(s); if (s === current && F.playing) { const day = Math.max(1, Math.ceil(s.t * 3) / 3); if (day !== s.sunDay) { s.sunDay = day; s.sun = paintSun(LA, day); } } cx.globalAlpha = B === A ? 1 : a; const w = s.sun.width * size, h = s.sun.height * size; cx.save(); cx.translate(spot.x, spot.y); cx.rotate((P - s.i) * 1.3); cx.drawImage(s.sun, -w / 2, -h / 2, w, h); cx.restore(); });
  cx.globalAlpha = 1;
  if (!hinted && F.sel < 0) { const nudge = Math.sin(time / 380) * 10; cx.globalAlpha = .75; cx.fillStyle = L.name === "dusk" ? "#fff2d8" : "#4a352a"; cx.font = "bold 22px Georgia, serif"; cx.textAlign = "center"; cx.fillText("‹   drag the sun   ›", spot.x + nudge, spot.y + 122); cx.globalAlpha = 1; }
  // clouds ride the same wind
  const cloud = CLOUD.winter * share.winter + CLOUD.spring * share.spring + CLOUD.summer * share.summer + CLOUD.autumn * share.autumn;
  flat(); cloudAt += (12 + wind * .5) * dt;
  [[150, 0, 1], [255, 900, .7]].forEach(([y, off, a]) => { const w = 1500, x = ((cloudAt + off) % (CW + w) + (CW + w)) % (CW + w) - w - OX; cx.globalAlpha = cloud * a; cx.drawImage(A.mist, x, y, w, 120); });
  cx.globalAlpha = 1;
  [[A, 1 - f], [B, f]].forEach(([s, a]) => { if (a <= .02) return; enter(s); use(.2); arrived(M.birds).forEach((d, i) => { const side = i % 2 ? 1 : -1, k = Math.ceil(i / 2), lead = (700 + time / 60) % (CW + 500) - 250 - OX + (s === A ? f * 900 : (f - 1) * 900); cx.globalAlpha = a; bird(cx, lead - k * 52, 205 + side * k * 21 + Math.sin(time / 800 + i) * 5, 17, time / 210 + i * .8, SEASONS[s.sky]); }); });
  cx.globalAlpha = 1;
  use(.3); mountainsBlend(cx, L, A, B, f);
  if (guide > .05) { use(.12); const s = f < .5 ? A : B, w = s.sun.width * size, h = s.sun.height * size; cx.globalAlpha = guide * .45; cx.save(); cx.translate(spot.x, spot.y); cx.rotate((P - s.i) * 1.3); cx.drawImage(s.sun, -w / 2, -h / 2, w, h); cx.restore(); cx.globalAlpha = 1; }

  [0, 1, 2, 3].forEach(layer => {
    const depth = PLANE[layer][4]; use(depth);
    if (layer === 0) land(cx, 576, 12, [mix(L.ground[0], L.haze, .5), mix(L.ground[1], L.haze, .25)], 2);
    if (layer === 1) land(cx, 652, 14, [mix(L.ground[0], L.haze, .3), mix(L.ground[1], L.haze, .15)], 5);
    if (layer === 2) land(cx, 748, 16, [mix(L.ground[0], L.haze, .1), L.ground[1]], 7);
    if (layer === 3) { land(cx, 842, 18, [mix(L.ground[0], L.ground[1], .35), L.ground[1]], 9); grass(cx, L.trunk, 846, FH, 700, 15); }
    [[A, false], [B, true]].forEach(([s, coming]) => {
      if (coming && B === A) return;
      enter(s); const SL = look(s.sky), a = B === A ? 1 : coming ? f : 1 - f;
      fallenLeaves(cx, SL, layer, a);
      if (layer === 2) arrived(M.deer).forEach((d, i) => { const x = 80 + (d - .2) / DAYS * 1440 + (coming ? (1 - f) * 500 : -f * 500), y = 806 + i % 2 * 14; cx.globalAlpha = a; if (L.name === "dusk") glow(cx, x, y - 34, 80, .5 * a); cx.save(); if (i % 2) { cx.translate(x * 2, 0); cx.scale(-1, 1); } cx.globalAlpha = a; deer(cx, x, y, 36, time + i * 3000 + (moving ? time : 0)); cx.restore(); cx.globalAlpha = 1; });
      placed.filter(p => p.layer === layer).forEach(p => {
        // a wave crosses the screen with the sun: old trees sink and shed, new ones rise behind it
        const local = B === A ? 0 : clamp(f * 1.6 - clamp(p.x / FW, 0, 1) * .6, 0, 1);
        const grown = B === A ? 1 : coming ? ease(clamp((local - .3) / .7, 0, 1)) : 1 - ease(clamp(local * 1.5, 0, 1));
        if (grown < .02) return;
        const pic = picture(p); if (!pic) return; const k = grown * (.25 + .75 * sprouted(S[p.id]));
        if (!coming && grown < .96 && grown > .15 && moving) shed(p, SL, dt * 7);
        cx.globalAlpha = (L.name === "dusk" ? .45 : .16) * k; cx.fillStyle = L.trunk; cx.beginPath(); cx.ellipse(p.x + 10 * p.scale, p.y + 2, 80 * p.scale * k, 8 * p.scale, 0, 0, TAU); cx.fill();
        cx.globalAlpha = B === A ? 1 : clamp(grown * 1.4, 0, 1);
        const sway = STILL ? 0 : Math.sin(time / 1300 + p.x * .012 + layer) * .007 + wind * .00009 * (1.2 - layer * .15);
        cx.save(); cx.translate(p.x, p.y); cx.rotate(sway); cx.translate(-p.x, -p.y);
        cx.drawImage(pic.canvas, p.x - pic.ox * k, p.y - pic.oy * k, pic.w * k, pic.h * k);
        perchOwl(p, p.x, p.y, p.scale * k, clamp(30 * p.scale, 7, 19) * grown, shown(S[p.id]), time);
        cx.restore(); cx.globalAlpha = 1;
      });
    });
    if (layer < 3) { const base = [.85, .65, .5][layer] * (L.name === "dusk" ? .8 : 1), x = -400 - OX + Math.sin(time / 9000 + layer * 2) * 60, y = [612, 704, 812][layer] - 80; cx.globalAlpha = base * (1 - f); cx.drawImage(A.mist, x, y, 2400 + OX * 2, 160); if (f > 0) { cx.globalAlpha = base * f; cx.drawImage(B.mist, x, y, 2400 + OX * 2, 160); } cx.globalAlpha = 1; }
    if (layer === 3) grass(cx, L.trunk, 886, FH + 8, 300, 16);
    if (hover && hover.layer === layer && F.sel < 0 && !moving) { cx.strokeStyle = L.gold[1]; cx.lineWidth = 3; cx.beginPath(); cx.ellipse(hover.x, hover.y + 2, 30 + 55 * hover.scale, 8 + 6 * hover.scale, 0, 0, TAU); cx.stroke(); }
  });
  enter(current);

  if (!moving && lifted && hover && F.sel < 0) {
    const pic = picture(hover), depth = PLANE[hover.layer][4];
    if (pic) {
      flat(); cx.fillStyle = L.name === "dusk" ? "rgba(14,8,22,.55)" : "rgba(244,239,227,.64)"; cx.fillRect(-OX, -OY, CW, CH);
      use(depth); const k = .25 + .75 * sprouted(S[hover.id]); cx.drawImage(pic.canvas, hover.x - pic.ox * k, hover.y - pic.oy * k, pic.w * k, pic.h * k);
      perchOwl(hover, hover.x, hover.y, hover.scale * k, clamp(30 * hover.scale, 7, 19), shown(S[hover.id]), time);
      cx.strokeStyle = L.gold[1]; cx.lineWidth = 3; cx.beginPath(); cx.ellipse(hover.x, hover.y + 2, 30 + 55 * hover.scale, 8 + 6 * hover.scale, 0, 0, TAU); cx.stroke();
    }
  }
  use(1); burstDraw(cx, dt);
  flat();
  if (!STILL) weatherDraw(cx, L, share, dt, time);
  if (guide > .05) { cx.globalAlpha = guide * .22; cx.fillStyle = L.name === "dusk" ? "#fff2d8" : "#3b2f2a"; cx.font = "bold 150px Georgia, serif"; cx.textAlign = "center"; cx.fillText(NAMES[MONTHS[near].m], 800, 470); cx.globalAlpha = 1; }
  cx.globalAlpha = 1; cx.drawImage(grainSheet, -OX, -OY, CW, CH);
  if (F.sel >= 0) drawPortrait(L, time); else if (hover && !moving) tip(hover);
  if (!moving) warm();
  requestAnimationFrame(frame);
}
let cloudAt = 0, sunHover = false;
function warm() {                                     // paint the neighbouring months' trees a few at a time
  const home = current, until = performance.now() + 5;
  for (const i of [home.i - 1, home.i + 1]) {
    if (i < 0 || i >= MONTHS.length) continue;
    const s = scene(i); enter(s);
    for (const p of s.placed) { if (p.step === undefined || p.step < 0) { picture(p); if (performance.now() > until) { enter(home); return; } } }
  }
  enter(home);
  for (const i of [...scenes.keys()]) if (Math.abs(i - home.i) > 2) scenes.delete(i);
}
function settle(i) {                                  // the month the page is "on": strip, caption and clicks follow it
  current = scene(i); current.t = current.M.through; enter(current);
  $("stage").dataset.look = styleNow();
  Object.assign(F, { sel: -1, playing: false }); portrait = null; under = []; hover = null; lifted = false; $("history").hidden = true;
  $("title").textContent = `${NAMES[M.m]} ${M.year}`;
  M.hint = "Drag the sun to travel through the year. Click a tree, or press play." + (M.sweeps.length ? "" : " No mouse movement recorded this month, so the sun has no flares.");
  layoutStrip(); drawStrip(); controls();
}
function tip(p) {
  const l = lens(PLANE[p.layer][4]), x = p.x * l.z + l.x, top = (p.y - p.tree.H * p.scale) * l.z + l.y, s = S[p.id];
  const lines = [s.name + (s.owls.length ? "  🦉" : ""), `${NAMES[M.m]} ${s.day} · ${plural(s.msgs.length, "message")} over ${plural(s.days, "day")}`, `${s.you} red (me) · ${s.claude} gold (Claude)`,
    under.length > 1 ? `${at + 1} of ${under.length} trees here · scroll or press B` : "Click to open"];
  cx.textAlign = "left"; cx.font = "bold 21px Georgia, serif"; const wide = Math.max(370, cx.measureText(lines[0]).width + 30);
  const bx = clamp(x - wide / 2, 10 - OX, FW + OX - wide - 10), by = clamp(top - 125, 10 - OY, FH - 130);
  cx.fillStyle = "rgba(25,22,33,.92)"; cx.beginPath(); cx.roundRect(bx, by, wide, 112, 10); cx.fill();
  cx.fillStyle = "#f4efe3"; lines.forEach((line, i) => { cx.font = i ? "18px Georgia, serif" : "bold 21px Georgia, serif"; cx.globalAlpha = i === 3 ? .65 : 1; cx.fillText(line, bx + 15, by + 30 + i * 24); }); cx.globalAlpha = 1;
}
function drawPortrait(L, time) {
  const s = S[F.sel], p = byId[F.sel];
  cx.fillStyle = L.name === "dusk" ? "rgba(14,8,22,.74)" : "rgba(244,239,227,.86)"; cx.fillRect(-OX, -OY, CW, CH);
  const narrow = matchMedia("(max-width: 700px)").matches;       // the panel then covers the lower part
  const at = narrow ? { x: 800, y: CH * .36 - OY, h: CH * .31, w: CW * .92 } : { x: 480, y: 850, h: 780, w: 860 };
  if (!portrait) { const t = p.tree, scale = Math.min(at.h / (t.bottom - t.top), at.w / (t.right - t.left), 2.6); portrait = { pic: sprite(s, t, scale, 0, Math.ceil(F.grow), 1.2), scale }; }
  const pic = portrait.pic, mid = (p.tree.left + p.tree.right) / 2 * portrait.scale;
  cx.fillStyle = L.name === "dusk" ? "rgba(255,255,255,.07)" : "rgba(40,30,30,.1)"; cx.beginPath(); cx.ellipse(at.x, at.y + 2, 190, 18, 0, 0, TAU); cx.fill();
  cx.drawImage(pic.canvas, at.x - mid - pic.ox, at.y - pic.oy, pic.w, pic.h);
  perchOwl(p, at.x - mid, at.y, portrait.scale, clamp(17 * portrait.scale, 16, 38), Math.ceil(F.grow), time);
}

/* ---------- the session strip: every tree is reachable, even hidden ones ---------- */
let dots = [];
const order = () => [...NOV].sort((a, b) => S[a].at[0] - S[b].at[0]);
function layoutStrip() {
  const seen = {};
  dots = order().map(id => { const s = S[id], k = seen[s.day] = (seen[s.day] || 0) + 1; return { id, x: 80 + (s.day - .5) / DAYS * 1440 + Math.floor((k - 1) / 6) * 15, y: 96 - ((k - 1) % 6) * 16, r: clamp(3 + Math.sqrt(s.you + s.claude) * .32, 4, 8) }; });
}
function drawStrip() {
  const g = sx2; g.clearRect(0, 0, FW, 130);
  g.fillStyle = "#5f5749"; g.font = "17px Georgia, serif"; g.textAlign = "center";
  for (let d = 1; d <= DAYS; d++) if (d === 1 || d % 5 === 0) g.fillText(d, 80 + (d - .5) / DAYS * 1440, 124);
  dots.forEach(q => { const s = S[q.id], born = shown(s) > 0; g.globalAlpha = born ? 1 : .16; g.fillStyle = mix(LOOKS.ink.red[0], LOOKS.ink.gold[0], s.claude / Math.max(1, s.you + s.claude)); g.beginPath(); g.arc(q.x, q.y, q.r * .9, 0, TAU); g.fill(); if (q.id === F.sel) { g.globalAlpha = 1; g.strokeStyle = "#1f1d26"; g.lineWidth = 3; g.beginPath(); g.arc(q.x, q.y, q.r + 3, 0, TAU); g.stroke(); } });
  g.globalAlpha = 1; if (!ended()) { g.fillStyle = "#1f1d26"; g.fillRect(80 + F.t / DAYS * 1440, 4, 2, 104); }
}

/* ---------- history of one tree ---------- */
function history() {
  const box = $("history"); box.hidden = F.sel < 0; if (F.sel < 0) return;
  const s = S[F.sel], list = order();
  $("hTitle").textContent = s.name;
  $("hPlace").textContent = `${NAMES[M.m]} ${s.day} · tree ${list.indexOf(F.sel) + 1} of ${list.length}`;
  $("hHere").innerHTML = F.here.length ? "<span>Also standing there:</span>" + F.here.map(id => `<button type="button" data-id="${id}">${S[id].name}</button>`).join("") : "";
  const nights = s.owls.map(n => { const d = new Date(M.year, M.m, s.day + n); return `${NAMES[d.getMonth()]} ${d.getDate()}`; });
  const times = s.facts && !F.publicView && s.facts.late.length ? ` The latest-night messages were sent at ${s.facts.late.slice(0, 4).join(", ")}${s.facts.late.length > 4 ? " and more" : ""}.` : "";
  $("hOwl").hidden = !nights.length;
  $("hOwl").innerHTML = nights.length ? `🦉 <b>${owlName(s)}</b> lives in this tree: I sent a message between midnight and 5 am on ${nights.join(" and ")}. The owl sits on that day’s limb.${times}` : "";
  const facts = [["messages", s.msgs.length], ["days visited", s.days], ["red leaves (me)", s.you], ["gold leaves (Claude)", s.claude]];
  if (s.facts && !F.publicView) facts.push(["keys or characters typed", fmt(s.facts.typed)], ["output tokens", fmt(s.facts.tokens)], ["active minutes", s.facts.minutes], ["memory compactions", s.facts.compactions], ["helper agents", s.facts.helpers]);
  $("hFacts").innerHTML = facts.map(([k, v]) => `<tr><td>${k}</td><td><b>${v}</b></td></tr>`).join("");
  const g = $("hChart").getContext("2d"); g.clearRect(0, 0, 560, 190);
  const bars = clouds(s, perBar(s)), top = Math.max(1, ...bars.map(b => b.you + b.claude)), w = Math.min(34, 548 / bars.length);
  let labelled = -99;
  bars.forEach((b, i) => {
    const x = 6 + i * w, hy = b.you / top * 140, hc = b.claude / top * 140; g.fillStyle = "#b8293f"; g.fillRect(x, 156 - hy, w * .76, hy); g.fillStyle = "#d39a12"; g.fillRect(x, 156 - hy - hc, w * .76, hc);
    if (!i || b.day !== bars[i - 1].day) { g.fillStyle = "#1f1d26"; g.fillRect(x - 2, 160, 1.5, 9); if (x - labelled > 52) { g.font = "15px Georgia, serif"; g.textAlign = "left"; g.fillText(b.day ? `+${b.day}d` : "start", x - 1, 184); labelled = x; } }
  });
  $("publicView").hidden = !s.facts; $("publicView").setAttribute("aria-pressed", F.publicView);
}
function open(id, here = []) { const changed = id !== F.sel; F.sel = id; F.here = here; F.grow = 1e9; portrait = null; pinned = -1; aimAt([]); history(); drawStrip(); if (changed && id >= 0) sing(S[id]); }
function centre() { if (F.sel >= 0) { aim.x = byId[F.sel].x - FW / 2; hold(); } }
function step(by) { const list = order().filter(id => shown(S[id])); if (!list.length) return; const at = list.indexOf(F.sel); open(list[at < 0 ? (by > 0 ? 0 : list.length - 1) : (at + by + list.length) % list.length]); centre(); }

/* ---------- controls ---------- */
const playSeconds = () => clamp(M.through * 1.2, 8, 36);
function controls() {
  $("play").textContent = F.playing ? "❚❚ Pause" : "▶ Play the month"; $("scrub").max = M.through; $("scrub").value = F.t;
  const born = NOV.filter(i => shown(S[i])).length, newest = order().filter(i => shown(S[i])).pop();
  $("hint").textContent = F.playing && newest !== undefined ? `${S[newest].name} sprouted` : M.hint;
  $("date").textContent = ended() ? `${M.through >= DAYS ? "whole month" : "so far"} · ${plural(born, "tree")}` : `${NAMES[M.m]} ${Math.min(DAYS, Math.floor(F.t) + 1)} · ${plural(born, "tree")}`;
}
function legend() {
  const red = '<span class="dot" style="background:#b8293f"></span>', gold = '<span class="dot" style="background:#d39a12"></span>';
  const rows = [["🌳", "<b>Tree</b>: one Claude Code session"], ["🏷", "<b>Name</b>: made up for each tree; its title hints at how the session went"], ["🌿", "<b>Limb</b>: a day I came back to that session (newer bark is lighter)"], ["❀", "<b>Cloud of leaves</b>: one message I sent"], [red, "<b>Red</b>: my side, from my messages and typing"], [gold, "<b>Gold</b>: Claude’s output"], ["↔", "<b>Left to right</b>: through the month"], ["↕", "<b>Near and large</b>: bigger sessions"], ["⛰", "<b>Mountains</b>: dark is my typing per day, gold behind is Claude’s output per day"], ["☀", "<b>Sun</b>: drag it to change month; its flares are how my mouse moved"], ["❄", "<b>Weather</b>: follows the season (decoration)"], ["🍂", "<b>Dry leaves</b>: mouse clicks"], ["🐦", "<b>Bird</b>: a focused day, 55 minutes of messages"], ["🦌", "<b>Deer</b>: a weekend without a message"], ["🦉", "<b>Owl</b>: lives in a tree whose session had a message after midnight"]];
  $("legend").innerHTML = rows.map(([i, text]) => `<tr><td>${i}</td><td>${text}</td></tr>`).join("");
}
function repaint() {
  if (!current) return;
  const i = current.i, sel = F.sel, here = F.here, t = F.t;
  scenes.clear(); current = null; settle(i); F.t = current.t = t; controls(); drawStrip(); if (sel >= 0) open(sel, here);
}
function play() { if (F.sel >= 0) open(-1); if (!F.playing && ended()) F.t = current.t = 0; F.playing = !F.playing; controls(); drawStrip(); }
function showMonth(i) { P = PT = clamp(i, 0, MONTHS.length - 1); speed = 0; current = null; Object.assign(cam, { x: 0, y: 0, z: 1 }); Object.assign(aim, cam); settle(P); }
const travel = to => { PT = clamp(to, 0, MONTHS.length - 1); hinted = true; };

/* ---------- sound: ticks are your leaves, plucked notes are Claude's ---------- */
const NOTES = [392, 440, 523.25, 587.33, 659.25, 783.99, 880, 1046.5];
let audio = null, noise = null;
function sing(s) {
  if (!F.sound || !audio) return;
  audio.resume();
  const list = clouds(s, perBar(s)), gap = Math.min(.28, 7 / list.length), start = audio.currentTime + .05;
  const tick = when => { const src = audio.createBufferSource(), f = audio.createBiquadFilter(), g = audio.createGain(); src.buffer = noise; f.type = "bandpass"; f.frequency.value = 1900; f.Q.value = 6; g.gain.setValueAtTime(.3, when); g.gain.exponentialRampToValueAtTime(.0001, when + .035); src.connect(f).connect(g).connect(audio.destination); src.start(when, (when * 7.3) % .4, .05); };
  const note = (freq, when) => { const o = audio.createOscillator(), g = audio.createGain(); o.frequency.value = freq; g.gain.setValueAtTime(.0001, when); g.gain.exponentialRampToValueAtTime(.12, when + .012); g.gain.exponentialRampToValueAtTime(.0001, when + .6); o.connect(g).connect(audio.destination); o.start(when); o.stop(when + .65); };
  list.forEach((c, i) => { for (let k = 0; k < Math.min(5, Math.ceil(c.you / 5)); k++) tick(start + i * gap + k * gap / 6); if (c.claude) note(NOTES[Math.min(7, Math.floor(Math.sqrt(c.claude)))], start + i * gap + gap / 2); });
}
function toggleSound() {
  F.sound = !F.sound;
  if (F.sound && !audio) {
    audio = new (window.AudioContext || window.webkitAudioContext)();
    noise = audio.createBuffer(1, audio.sampleRate / 2, audio.sampleRate);
    const data = noise.getChannelData(0), r = rand(9); for (let i = 0; i < data.length; i++) data[i] = r() * 2 - 1;
  }
  $("sound").textContent = `Sound: ${F.sound ? "on" : "off"}`; $("sound").setAttribute("aria-pressed", F.sound);
  if (F.sel >= 0) sing(S[F.sel]);
}
const scenePoint = e => { const [x, y] = point(e, cv, CW, CH); return [x - OX, y - OY]; };
const point = (e, c, w, h) => { const b = c.getBoundingClientRect(), k = Math.min(b.width / w, b.height / h); return [(e.clientX - b.left - (b.width - w * k) / 2) / k, (e.clientY - b.top - (b.height - h * k) / 2) / k]; };   // the picture keeps its shape inside the box
function touch(p, mx, my) {                  // 2: on its leaves or trunk, 1: only inside its outline, 0: neither
  if (!shown(S[p.id])) return 0;
  const l = lens(PLANE[p.layer][4]), t = p.tree, slack = 7 / p.scale, x = ((mx - l.x) / l.z - p.x) / p.scale, y = ((my - l.y) / l.z - p.y) / p.scale;
  if (x < t.left - slack || x > t.right + slack || y > 12 / p.scale || y < t.top - slack) return 0;
  const solid = y > -TRUNK && Math.abs(x) < t.thick * .7 + slack || t.pads.some(q => ((x - q.x) / (q.R * 1.3 + slack)) ** 2 + ((y - q.y) / (q.R * .9 + slack)) ** 2 < 1);
  return solid ? 2 : 1;
}
const stackAt = (mx, my) => placed.map(p => ({ p, hit: touch(p, mx, my) })).filter(q => q.hit).sort((a, b) => b.hit - a.hit || b.p.layer - a.p.layer || b.p.y - a.p.y).map(q => q.p);
function aimAt(stack) {                     // keep the tree chosen by scrolling while it stays under the pointer
  const kept = stack.findIndex(p => p.id === pinned);
  if (kept < 0) pinned = -1;
  under = stack; at = Math.max(0, kept); hover = stack[at] || null; lifted = at > 0;
}
function cycle(by) { if (F.sel >= 0 || under.length < 2) return; at = (at + by + under.length) % under.length; hover = under[at]; pinned = hover.id; lifted = true; }
let drag = null;
cv.onpointerdown = e => {
  cv.focus({ preventScroll: true }); const q = scenePoint(e);
  drag = { at: q, x: aim.x, y: aim.y, moved: false, sun: F.sel < 0 && overSun(...q), p: P, trail: [[e.timeStamp, P]] };
  if (drag.sun) { hinted = true; aimAt([]); cv.style.cursor = "grabbing"; }
  try { cv.setPointerCapture(e.pointerId); } catch {}
};
cv.onpointermove = e => {
  const [mx, my] = scenePoint(e);
  if (drag && drag.sun) {                                         // one month for each step along the arc
    const top = MONTHS.length - 1, raw = drag.p + (mx - drag.at[0]) / 150, next = raw < 0 ? raw * .25 : raw > top ? top + (raw - top) * .25 : raw;
    drag.trail.push([e.timeStamp, next]); while (drag.trail.length > 2 && e.timeStamp - drag.trail[0][0] > 90) drag.trail.shift();
    const [t0, p0] = drag.trail[0]; speed = (next - p0) / Math.max(.016, (e.timeStamp - t0) / 1000); P = next; PT = clamp(Math.round(next), 0, top); return;
  }
  sunHover = F.sel < 0 && !drag && overSun(mx, my);
  if (sunHover) { aimAt([]); cv.style.cursor = "ew-resize"; return; }
  if (drag && F.sel < 0) { const dx = mx - drag.at[0], dy = my - drag.at[1]; if (Math.hypot(dx, dy) > 8) drag.moved = true; if (drag.moved) { aim.x = drag.x - dx / aim.z; aim.y = drag.y - dy / aim.z; hold(); } }
  aimAt(F.sel < 0 && !(drag && drag.moved) ? stackAt(mx, my) : []); cv.style.cursor = drag && drag.moved ? "grabbing" : hover ? "pointer" : "grab";
};
cv.onpointerup = e => {
  const [mx, my] = scenePoint(e);
  if (drag && drag.sun) {                                         // let go: a flick carries on a little
    travel(Math.round(P + clamp(speed, -8, 8) * .16)); drag = null; sunHover = false; cv.style.cursor = "grab"; return;
  }
  if (drag && !drag.moved) {
    if (F.sel >= 0) open(-1);
    else { const stack = stackAt(mx, my), p = stack.find(q => q.id === pinned) || stack[0]; if (p) open(p.id, stack.filter(q => q !== p).slice(0, 6).map(q => q.id)); }
  }
  drag = null;
};
cv.onpointercancel = () => drag = null; cv.onpointerleave = () => { if (!drag) { aimAt([]); sunHover = false; } };
cv.ondblclick = e => { if (F.sel < 0 && !hover) zoomAt(1.5, ...scenePoint(e)); };
let turned = 0, turnedAt = 0, resting = 0;
cv.addEventListener("wheel", e => {
  if (e.ctrlKey || e.metaKey) { e.preventDefault(); zoomAt(Math.exp(-e.deltaY * .012), ...scenePoint(e)); }
  else if (F.sel < 0 && overSun(...scenePoint(e))) {            // swipe or scroll on the sun
    e.preventDefault(); const d = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY; hinted = true;
    PT = clamp(PT + d / 220, 0, MONTHS.length - 1); clearTimeout(resting); resting = setTimeout(() => travel(Math.round(PT)), 220);
  }
  else if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) { e.preventDefault(); aim.x += e.deltaX / aim.z; hold(); }
  else if (F.sel < 0 && under.length > 1) {                       // scroll through the trees standing here
    e.preventDefault(); turned += e.deltaY;
    if (Math.abs(turned) >= 30 && e.timeStamp - turnedAt > 180) { cycle(Math.sign(turned)); turned = 0; turnedAt = e.timeStamp; }
  }
}, { passive: false });
const dotAt = (e, reach) => { const [mx, my] = point(e, strip, FW, 130), near = dots.filter(q => shown(S[q.id])).map(q => [Math.hypot(q.x - mx, q.y - my), q]).sort((a, b) => a[0] - b[0])[0]; return near && near[0] < reach ? near[1] : null; };
strip.onpointermove = e => { const q = dotAt(e, 14); strip.title = q ? S[q.id].name : ""; under = q ? [byId[q.id]] : []; at = 0; hover = under[0] || null; lifted = !!q; };     // show where it stands
strip.onpointerleave = () => aimAt([]);
strip.onclick = e => { const [mx, my] = point(e, strip, FW, 130), near = dots.filter(q => shown(S[q.id])).map(q => [Math.hypot(q.x - mx, q.y - my), q]).sort((a, b) => a[0] - b[0])[0]; if (near && near[0] < 30) { open(near[1].id); centre(); } };
$("play").onclick = play; $("scrub").oninput = e => { F.t = current.t = +e.target.value; current.sunDay = -1; current.sun = paintSun(look(), Math.max(1, F.t)); F.playing = false; if (F.sel >= 0) open(-1); controls(); drawStrip(); };
$("zin").onclick = () => zoomAt(1.4); $("zout").onclick = () => zoomAt(1 / 1.4); $("zreset").onclick = () => Object.assign(aim, { x: 0, y: 0, z: 1 });
$("hHere").addEventListener("click", e => { const id = e.target.dataset.id; if (id !== undefined) open(+id, [F.sel, ...F.here.filter(q => q !== +id)]); });
$("prev").onclick = () => step(-1); $("next").onclick = () => step(1); $("close").onclick = () => open(-1);
$("regrow").onclick = () => { F.grow = 0; portrait = null; sing(S[F.sel]); }; $("publicView").onclick = () => { F.publicView = !F.publicView; history(); };
addEventListener("keydown", e => {
  if (e.target.matches?.("textarea, input, select") || e.metaKey || e.ctrlKey || e.altKey) return;
  const k = e.key, month = by => () => travel(Math.round(PT) + by);
  const act = k === " " && !e.target.matches?.("button, summary") ? play : k === "ArrowRight" || k === "l" ? () => step(1) : k === "ArrowLeft" || k === "h" ? () => step(-1)
    : k === "ArrowUp" || k === "k" ? month(1) : k === "ArrowDown" || k === "j" ? month(-1) : k === "Escape" ? () => open(-1)
    : k === "b" ? () => cycle(1) : k === "+" || k === "=" ? () => zoomAt(1.4) : k === "-" ? () => zoomAt(1 / 1.4) : k === "0" ? () => $("zreset").click() : null;
  if (act) { e.preventDefault(); act(); }
});
$("styles").addEventListener("click", e => { const v = e.target.dataset.v; if (!v) return; F.style = v; [...$("styles").children].forEach(b => b.setAttribute("aria-pressed", b.dataset.v === v)); repaint(); });
$("sound").onclick = toggleSound;
grainSheet = (() => { const c = sheet(FW, FH), g = c.getContext("2d"), r = rand(5); for (let i = 0; i < 9000; i++) { g.globalAlpha = .05; g.fillStyle = r() < .5 ? "#000" : "#fff"; g.fillRect(r() * FW, r() * FH, 1.5, 1.5); } return c; })();
legend();
if (window.ResizeObserver) new ResizeObserver(() => { fit(); portrait = null; }).observe($("stage")); else addEventListener("resize", fit);
fit();
if (MONTHS.length) {
  showMonth(MONTHS.length - 1); requestAnimationFrame(frame);
  window.clickdust = { state: F, aim, months: MONTHS, get position() { return P; }, travel, sunSpot, open, showMonth, get month() { return M; }, get placed() { return placed; } };
} else $("title").textContent = "Nothing has grown yet";
})();
