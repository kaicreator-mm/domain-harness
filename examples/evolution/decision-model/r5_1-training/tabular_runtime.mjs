// Data-only, bounded tabular inference outside the SDK. Model output is advisory.
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { resolve } from 'node:path';
const finite = x => typeof x === 'number' && Number.isFinite(x);
const keys = (o, k) => o && typeof o === 'object' && Object.keys(o).sort().join('|') === k.slice().sort().join('|');
function assert(ok, msg) { if (!ok) throw new Error(msg); }
function validateTree(t, p) {
  assert(keys(t, ['left','right','feature','threshold','value']), 'tree keys');
  const n = t.left.length;
  assert(Number.isInteger(n) && n > 0 && n <= 31 && ['left','right','feature','threshold','value'].every(k => Array.isArray(t[k]) && t[k].length === n), 'tree shape');
  const seen = new Set();
  function walk(i, depth) {
    assert(Number.isInteger(i) && i >= 0 && i < n && !seen.has(i) && depth <= 4, 'tree topology');
    seen.add(i); assert(finite(t.value[i]) && finite(t.threshold[i]), 'tree number');
    if (t.left[i] === -1 && t.right[i] === -1) return;
    assert(Number.isInteger(t.feature[i]) && t.feature[i] >= 0 && t.feature[i] < p, 'tree feature');
    walk(t.left[i], depth+1); walk(t.right[i], depth+1);
  }
  walk(0,0); assert(seen.size === n, 'unreachable nodes');
}
export function loadModel(path, digest) {
  const bytes = readFileSync(path);
  assert(bytes.length <= 1048576 && /^[a-f0-9]{64}$/.test(digest) && createHash('sha256').update(bytes).digest('hex') === digest, 'artifact identity');
  const a = JSON.parse(bytes.toString('utf8'));
  assert(keys(a,['schema','config','params']) && a.schema === 'dm1-tabular-model/v1', 'schema');
  const c = a.config;
  assert(keys(c,['route','objective','features','seed']) && ['linear','tree','rf'].includes(c.route) && ['binary-outcome','cost-regression'].includes(c.objective), 'recipe');
  assert(Array.isArray(c.features) && c.features.length > 0 && c.features.length <= 64 && c.features.every(x => typeof x === 'string' && x.length > 0) && new Set(c.features).size === c.features.length && Number.isInteger(c.seed) && c.seed >= 0 && c.seed < 2**32, 'projection');
  if (c.route === 'linear') {
    assert(keys(a.params,['coef','bias']) && Array.isArray(a.params.coef) && a.params.coef.length === c.features.length && a.params.coef.every(finite) && finite(a.params.bias), 'linear params');
  } else {
    assert(keys(a.params,['trees']) && Array.isArray(a.params.trees) && a.params.trees.length === (c.route === 'rf' ? 16 : 1), 'forest shape');
    for (const t of a.params.trees) {
      validateTree(t,c.features.length);
      if (c.objective === 'binary-outcome') assert(t.value.every(v => v >= 0 && v <= 1), 'probability');
    }
  }
  return a;
}
function treeScore(t,x) {
  let i=0;
  while(t.left[i] !== -1) i = Math.fround(x[t.feature[i]]) <= t.threshold[i] ? t.left[i] : t.right[i];
  return t.value[i];
}
export function predict(a,x) {
  assert(Array.isArray(x) && x.length === a.config.features.length && x.every(finite), 'projection');
  let y;
  if (a.config.route === 'linear') {
    y = a.params.coef.reduce((s,w,i) => s+w*x[i],a.params.bias);
    if (a.config.objective === 'binary-outcome') y = 1/(1+Math.exp(-y));
  } else y = a.params.trees.reduce((s,t) => s+treeScore(t,x),0)/a.params.trees.length;
  assert(finite(y),'nonfinite prediction'); return y;
}
export function selectLegal(scores,legal) {
  assert(Array.isArray(legal) && legal.length > 0 && new Set(legal).size === legal.length && legal.every(a => typeof a === 'string'), 'legal mask');
  assert(legal.every(a => Object.hasOwn(scores,a) && finite(scores[a])), 'missing legal score');
  return legal.slice().sort((a,b) => scores[a]-scores[b] || (a<b?-1:a>b?1:0))[0];
}
if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const [path,digest,inputs] = process.argv.slice(2);
  const a = loadModel(path,digest), rows = JSON.parse(readFileSync(inputs,'utf8'));
  console.log(JSON.stringify(rows.map(x => predict(a,x))));
}
