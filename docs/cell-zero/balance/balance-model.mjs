// CELL ZERO - Phase 01 paper-balance model. Run: node balance-model.mjs
// Checks DESIGN NUMBERS only. It is not game code and says nothing about how the
// game feels. All values are fictional game units, not Gy and not clinical data.

// ---------- 1. Weapon depth-dose shapes (d = density-weighted depth, R = dialled range) ----------
export const WEAPONS = {
  photon:   { dmg: 26, flux: 2.0, period: 0.20, width: 1, dial: false, hypoxia: 0.40,
    f: d => d < 3 ? 0.4 + 0.2 * d : Math.exp(-0.022 * (d - 3)) },
  electron: { dmg: 56, flux: 1.5, period: 0.25, width: 3, dial: false, hypoxia: 0.40,
    f: d => d < 6 ? 0.9 : Math.max(0, 0.9 * (1 - (d - 6) / 3)) },
  proton:   { dmg: 80, flux: 6.0, period: 0.55, width: 1, dial: true, hypoxia: 0.45,
    f: (d, R) => d > R + 1.5 ? 0 : 0.28 + 0.72 * Math.exp(-(((d - R) / 1.6) ** 2)) },
  carbon:   { dmg: 210, flux: 18, period: 1.40, width: 1, dial: true, hypoxia: 0.90,
    f: (d, R) => d > R + 1.2 ? (d < R + 9 ? 0.15 : 0) : 0.13 + 0.87 * Math.exp(-(((d - R) / 1.3) ** 2)) },
};

const HP = 100;          // every cell
const TOLERANCE = 40;    // healthy cells recover fully from damage below this
const CRIT_TOLERANCE = 10; // critical structures barely recover: makes carbon's distal tail matter
const THICK = 2;         // cell thickness in depth units

// A line is a string, one char per cell along the beam:
// h healthy, T tumour, X hypoxic tumour, C critical structure, . empty
// lateral = how many neighbouring columns are tumour too (electron cone covers 3)
// angles  = approach directions the player may use (healthy path differs per angle)
const SCENARIOS = {
  'A shallow patch (3 wide)':          { line: 'hTThhhhhhh', lateral: 3, angles: 1 },
  'B deep single, critical behind':    { line: 'hhhhhhhhhhTC', lateral: 1, angles: 1 },
  'C long tumour column':              { line: 'hTTTTTTTTh', lateral: 1, angles: 1 },
  'D deep single, 4 open angles':      { line: 'hhhhhhhhhTh', lateral: 1, angles: 4 },
  'E deep hypoxic core':               { line: 'hhhhhhhhXXh', lateral: 1, angles: 1 },
  'F deep hypoxic, critical behind':   { line: 'hhhhhhhXXCC', lateral: 1, angles: 1 },
};

function run(w, s) {
  const cells = [...s.line];
  const dmg = Array.from({ length: s.angles }, () => cells.map(() => 0)); // healthy per angle
  const tum = cells.map(() => 0);
  let shots = 0;
  const alive = i => 'TX'.includes(cells[i]) && tum[i] < HP;
  while (cells.some((_, i) => alive(i)) && shots < 400) {
    const target = cells.findIndex((_, i) => alive(i));
    const R = (target + 0.5) * THICK;
    const a = shots % s.angles;
    cells.forEach((c, i) => {
      if (c === '.') return;
      const base = w.dmg * w.f((i + 0.5) * THICK, R);
      if (c === 'T') tum[i] += base;
      else if (c === 'X') tum[i] += base * w.hypoxia;
      else dmg[a][i] += base;
    });
    shots++;
  }
  if (shots >= 400) return null;
  const columns = Math.ceil(s.lateral / w.width);        // passes needed to cover the patch
  const spill = Math.max(0, w.width - s.lateral);        // healthy columns the cone also hits
  let harm = 0, critical = 0;
  dmg.forEach(row => row.forEach((x, i) => {
    const tol = cells[i] === 'C' ? CRIT_TOLERANCE : TOLERANCE;
    const over = Math.min(1, Math.max(0, x - tol) / (HP - tol));
    if (cells[i] === 'h') harm += over * s.lateral;
    if (cells[i] === 'C') critical += over * s.lateral;
  }));
  if (spill) harm += spill * cells.filter((c, i) => c !== '.' && w.dmg * shots * w.f((i + .5) * THICK) > HP).length;
  const n = shots * columns;
  const time = n * w.period, flux = n * w.flux;
  return { shots: n, time, flux, harm, critical, cost: time + 0.25 * flux + 4 * harm + 15 * critical };
}

console.log('## 1. Which weapon is best where (lower cost is better)\n');
console.log('cost = seconds + 0.25*flux + 4*healthy cells lost + 15*critical structures lost\n');
console.log('| Scenario | ' + Object.keys(WEAPONS).join(' | ') + ' | Best |');
console.log('|---|' + '---|'.repeat(5));
const wins = {};
for (const [name, s] of Object.entries(SCENARIOS)) {
  const r = Object.entries(WEAPONS).map(([k, w]) => [k, run(w, s)]);
  const best = r.filter(x => x[1]).sort((a, b) => a[1].cost - b[1].cost)[0][0];
  wins[best] = (wins[best] || 0) + 1;
  console.log(`| ${name} | ` + r.map(([, x]) => x
    ? `${x.cost.toFixed(1)} (${x.shots} shots, ${x.harm.toFixed(1)}h ${x.critical.toFixed(1)}c)` : 'cannot reach').join(' | ') + ` | **${best}** |`);
}
console.log('\nWins:', JSON.stringify(wins));
console.log('\nSensitivity: change one weapon damage by +/-15%, count weapons that still win somewhere (want 4)\n');
for (const k of Object.keys(WEAPONS)) for (const m of [0.85, 1.15]) {
  const old = WEAPONS[k].dmg; WEAPONS[k].dmg = old * m;
  const w = Object.values(SCENARIOS).map(s => Object.keys(WEAPONS).filter(n => run(WEAPONS[n], s))
    .sort((a, b) => run(WEAPONS[a], s).cost - run(WEAPONS[b], s).cost)[0]);
  console.log(`- ${k} x${m}: ${new Set(w).size}/4 (${w.join(', ')})`);
  WEAPONS[k].dmg = old;
}

// ---------- 2. Score formula ----------
const clamp = x => Math.max(0, Math.min(1, x));
export function score(m) {
  // m: tumour T, healthy H, precision P, modality M (0..1), fluxUsed/par, boss 0/1, tempo 0..1, streak 0..1, critical hits
  const healthy = clamp((m.H - 0.6) / 0.4);
  const eff = clamp(1.5 - m.flux / 2);       // 1.0 at or under par, 0 at 3x par
  const support = 2500 * healthy + 1500 * m.P + 1000 * m.M + 1000 * eff + 500 * m.tempo + 2000 * m.streak;
  const raw = 2500 * m.T + 1000 * m.boss + support * m.T ** 2;   // gate: no credit for not fighting
  const over = Math.max(0, m.flux - 1.5) * 1000;                 // unnecessary exposure
  return Math.max(0, Math.round(raw - 400 * Math.min(5, m.crit) - over));
}
export const stars = (s, m) => !m.boss ? 0 : s >= 9000 && m.H >= .92 ? 3 : s >= 6500 && m.H >= .8 ? 2 : 1;

const P = { // hand-assumed profiles, to stress the formula. NOT playtest data.
  'Pacifist (never fires)':      { T: 0,   H: 1,   P: 0,  M: 0,  flux: 0,   boss: 0, tempo: 0,  streak: 0,   crit: 0 },
  'Quits at half':               { T: .5,  H: .95, P: .7, M: .7, flux: .5,  boss: 0, tempo: 0,  streak: .3,  crit: 0 },
  'Sprayer (photon only)':       { T: 1,   H: .62, P: .3, M: .3, flux: 2.2, boss: 1, tempo: .9, streak: .05, crit: 4 },
  'First clear, new player':     { T: .95, H: .78, P: .45,M: .5, flux: 1.4, boss: 1, tempo: .3, streak: .1,  crit: 1 },
  'Competent':                   { T: 1,   H: .88, P: .6, M: .7, flux: 1.1, boss: 1, tempo: .5, streak: .3,  crit: 0 },
  'Slow perfectionist':          { T: 1,   H: .99, P: .85,M: .9, flux: .9,  boss: 1, tempo: 0,  streak: .7,  crit: 0 },
  'Speedrunner, some damage':    { T: 1,   H: .85, P: .65,M: .7, flux: 1.2, boss: 1, tempo: 1,  streak: .4,  crit: 1 },
  'Expert':                      { T: 1,   H: .97, P: .85,M: .92,flux: .95, boss: 1, tempo: .8, streak: .8,  crit: 0 },
};
console.log('\n## 2. Score formula against assumed player profiles\n\n| Profile | Score (max 12000) | Stars |\n|---|---|---|');
for (const [k, m] of Object.entries(P)) { const s = score(m); console.log(`| ${k} | ${s} | ${stars(s, m)} |`); }

// ---------- 3. XP pacing ----------
const xp = (s, st, first) => Math.round(s / 10) + st * 150 + (first ? 500 : 0);
const ranks = [0, 800, 2000, 3800, 6200, 9500, 14000, 20000, 28000, 40000];
let total = 0, log = [];
const session = [[3, 5500, 1, 1], [5, 7000, 2, 0], [8, 8200, 2, 0], [15, 9500, 3, 0]];
let missions = 0;
for (const [n, s, st, f] of session) for (let i = 0; i < n; i++) {
  total += xp(s, st, f); missions++;
  const r = ranks.filter(x => total >= x).length;
  if (!log.length || log.at(-1)[1] !== r) log.push([missions, r, total]);
}
console.log('\n## 3. XP pacing, assumed improving player\n\n| After mission | Rank reached | Total XP |\n|---|---|---|');
log.forEach(l => console.log(`| ${l.join(' | ')} |`));
