// Read-only equivalence-check harness. Imports the ARCHIVED, unmodified
// riskEngine.js snapshot (../evaluated_js_source/..., resolved relative to
// this file's own location via import.meta.url, so it works regardless of
// where the archive is extracted) and runs its real, exported functions
// against test vectors supplied on stdin as JSON, printing JSON results to
// stdout for a Python test to compare.
//
// Two DISTINCT kinds of equivalence are tested, per the independent
// review's explicit instruction to separate them:
//
//   1. APPLICATION-FUNCTION equivalence: calls the REAL, unmodified
//      computeAnomaly() directly with raw (room, procMult, rate, dur,
//      dist, shield) inputs -- the full pipeline, INCLUDING the
//      independently-confirmed double-correction bug in its
//      cumulativeDoseMsv computation (see Experiment 3). This is not a
//      hand-copied re-implementation of computeAnomaly()'s logic; it is
//      the function itself, executed.
//   2. FORMULA-level equivalence: linearForecast() (also the real,
//      imported function) and an ISOLATED classification-branch check,
//      which feeds a fixed (rate, baseline, cumulativeDoseMsv) triple
//      directly to computeAnomaly()'s classification logic. This is
//      still the REAL function (computeAnomaly is called with inputs
//      chosen so its OWN cumulativeDoseMsv/deviation computation produces
//      the exact triple under test), used to isolate the threshold
//      boundaries without the double-correction formula's confounding.
//
// Usage: node js_equivalence_harness.mjs < vectors.json
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const riskEnginePath = path.join(__dirname, '..', 'evaluated_js_source', 'src', 'domain', 'riskEngine.js');
const { computeAnomaly, linearForecast } = await import(`file://${riskEnginePath}`);

let input = '';
process.stdin.on('data', (d) => (input += d));
process.stdin.on('end', () => {
  const vectors = JSON.parse(input);
  const out = { linear_forecast_results: [], application_function_results: [] };

  for (const points of vectors.linear_forecast_cases) {
    const r = linearForecast(points);
    out.linear_forecast_results.push({ slope: r.slope, next: r.next });
  }

  // APPLICATION-FUNCTION equivalence: call the real computeAnomaly()
  // directly with raw inputs, full pipeline, bug included.
  for (const c of vectors.application_function_cases) {
    const r = computeAnomaly({
      room: c.room, procMult: c.procMult, rate: c.rate, dur: c.dur, dist: c.dist, shield: c.shield,
    });
    out.application_function_results.push({
      baseline: r.baseline, effectiveRate: r.effectiveRate, cumulativeDoseMsv: r.cumulativeDoseMsv,
      deviation: r.deviation, riskClass: r.riskClass, series: r.series,
      forecast_slope: r.forecast.slope, forecast_next: r.forecast.next,
    });
  }

  process.stdout.write(JSON.stringify(out));
});
