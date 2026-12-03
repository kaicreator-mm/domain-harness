// E08-D1 R2 analysis: compare Q8_0 vs float receipts per model.
// Usage: node analyze.mjs <receipts-dir> <out-json>
import {readFileSync, writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';

const [dir = '/home/cc/e08-d1/receipts', out = '/home/cc/e08-d1/logs/analysis.json'] = process.argv.slice(2);
const load = f => JSON.parse(readFileSync(`${dir}/${f}`, 'utf8'));
const pairs = [
  {model: 'Julia-1-144M', q8Tag: 'Julia-1-Q8_0', q8: 'julia-q8.json', float: 'julia-bf16.json', floatKind: 'BF16'},
  {model: 'Laya-322M', q8Tag: 'Laya-Q8_0', q8: 'laya-q8.json', float: 'laya-f16.json', floatKind: 'F16'},
];
const KEYS = ['preview', 'clarify', 'reservation', 'other'];

const summary = receipt => {
  const m = receipt.metrics ?? {};
  return {status: receipt.status, attempted: m.attempted, valid: m.valid, errors: m.errors,
    correct: m.correct, accuracyAll: m.accuracyAll, p50ms: m.p50ms, p95ms: m.p95ms,
    orderPairs: m.orderPairs, orderChanges: m.orderChanges, meanBrier: m.meanBrier,
    groups: m.groups};
};

const drift = (a, b) => { // per-matched-row probability drift
  let l1 = 0, maxD = 0;
  for (const k of KEYS) { const d = Math.abs((a.probabilities[k] ?? 0) - (b.probabilities[k] ?? 0)); l1 += d; maxD = Math.max(maxD, d); }
  return {l1, maxD};
};

const report = {generatedAt: new Date().toISOString(), keys: KEYS, models: []};
for (const p of pairs) {
  let q8, fl;
  try { q8 = load(p.q8); fl = load(p.float); } catch (e) { report.models.push({model: p.model, pairState: 'MISSING_RECEIPT', error: String(e)}); continue; }
  const map = r => { const m = new Map(); for (const row of (r.rows ?? [])) m.set(`${row.id}|${row.reverse}`, row); return m; };
  const qm = map(q8), fm = map(fl);
  const matched = [...qm.keys()].filter(k => fm.has(k)).sort();
  let flips = [], drifts = [], confDrift = [];
  for (const k of matched) {
    const a = qm.get(k), b = fm.get(k);
    if (a.error || b.error) continue;
    if (a.choice !== b.choice) flips.push({id: a.id, reverse: a.reverse, expected: a.expected, q8: a.choice, float: b.choice, q8conf: a.confidence, floatconf: b.confidence});
    const d = drift(a, b); drifts.push(d); confDrift.push(Math.abs(a.confidence - b.confidence));
  }
  const sum = arr => arr.reduce((s, x) => s + x, 0);
  const l1s = drifts.map(d => d.l1), maxDs = drifts.map(d => d.maxD);
  const stat = arr => arr.length ? {n: arr.length, mean: sum(arr) / arr.length, max: Math.max(...arr)} : null;
  const tokenRows = matched.map(k => qm.get(k)).filter(r => !r.error && r.inputTokens != null).map(r => r.inputTokens);
  const tokenRowsF = matched.map(k => fm.get(k)).filter(r => !r.error && r.inputTokens != null).map(r => r.inputTokens);
  // order sensitivity within each receipt: pairs of original vs reversed criteria order
  const withinReceiptOrder = r => {
    const rows = (r.rows ?? []).filter(x => !x.error);
    const orig = rows.filter(x => !x.reverse), rev = rows.filter(x => x.reverse);
    let changes = 0; const details = [];
    for (const a of orig) { const b = rev.find(x => x.id === a.id); if (!b) continue;
      if (a.choice !== b.choice) { changes++; details.push({id: a.id, expected: a.expected, orig: a.choice, rev: b.choice, origConf: a.confidence, revConf: b.confidence}); } }
    return {orderPairsCompared: Math.min(orig.length, rev.length), orderChanges: changes, details};
  };
  report.models.push({
    model: p.model, floatKind: p.floatKind,
    q8: {tag: p.q8Tag, summary: summary(q8), warmupError: q8.warmup?.error ?? null, withinReceiptOrder: withinReceiptOrder(q8), inputTokens: {n: tokenRows.length, min: tokenRows.length ? Math.min(...tokenRows) : null, max: tokenRows.length ? Math.max(...tokenRows) : null}},
    float: {tag: p.floatKind, summary: summary(fl), warmupError: fl.warmup?.error ?? null, withinReceiptOrder: withinReceiptOrder(fl), inputTokens: {n: tokenRowsF.length, min: tokenRowsF.length ? Math.min(...tokenRowsF) : null, max: tokenRowsF.length ? Math.max(...tokenRowsF) : null}},
    crossQuantization: {
      matchedRows: matched.length,
      choiceFlips: flips.length, flips,
      probDrift: {meanL1: stat(l1s)?.mean ?? null, maxL1: stat(l1s)?.max ?? null, meanMaxDelta: stat(maxDs)?.mean ?? null, globalMaxDelta: stat(maxDs)?.max ?? null, meanConfidenceDrift: stat(confDrift)?.mean ?? null},
      brierQ8: summary(q8).meanBrier, brierFloat: summary(fl).meanBrier,
    },
  });
}
writeFileSync(out, JSON.stringify(report, null, 2) + '\n');
// printed digest
for (const m of report.models) {
  console.log(`\n## ${m.model} (float=${m.floatKind})`);
  if (m.pairState === 'MISSING_RECEIPT') { console.log('  MISSING: ' + m.error); continue; }
  const f = (x, d = 4) => x == null ? 'null' : Number(x).toFixed(d);
  console.log(`  q8   : status=${m.q8.summary.status} acc=${m.q8.summary.correct}/${m.q8.summary.valid} p50=${f(m.q8.summary.p50ms, 1)}ms p95=${f(m.q8.summary.p95ms, 1)}ms orderFlips=${m.q8.summary.orderChanges}/${m.q8.summary.orderPairs} brier=${f(m.q8.summary.meanBrier)}`);
  console.log(`  float: status=${m.float.summary.status} acc=${m.float.summary.correct}/${m.float.summary.valid} p50=${f(m.float.summary.p50ms, 1)}ms p95=${f(m.float.summary.p95ms, 1)}ms orderFlips=${m.float.summary.orderChanges}/${m.float.summary.orderPairs} brier=${f(m.float.summary.meanBrier)}`);
  console.log(`  cross: matched=${m.crossQuantization.matchedRows} choiceFlips=${m.crossQuantization.choiceFlips} meanL1Drift=${f(m.crossQuantization.probDrift.meanL1)} maxDelta=${f(m.crossQuantization.probDrift.globalMaxDelta)}`);
  if (m.crossQuantization.flips.length) for (const fl of m.crossQuantization.flips) console.log(`    flip: ${fl.id} rev=${fl.reverse} expected=${fl.expected} q8=${fl.q8}(${f(fl.q8conf, 3)}) float=${fl.float}(${f(fl.floatconf, 3)})`);
}
assert.ok(report.models.length === 2);
console.log('\nANALYSIS_OK -> ' + out);
