import assert from 'node:assert/strict';
import {readFileSync, writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';

// Offline assessment only. No model imports, training, or adoption authorization.
// Expected rows are supplied by the independent reference owner AFTER prediction.
// Each variant must predict all rows twice, normal and reversed candidate order.
export function scoreDecisions(inputs, references, predictions) {
  const byId = (rows, name) => {
    const map = new Map();
    for (const row of rows) {
      assert.ok(typeof row.id === 'string' && row.id && !map.has(row.id), `${name}: invalid/duplicate id`);
      map.set(row.id, row);
    }
    return map;
  };
  const rows = byId(inputs, 'input');
  const refs = byId(references, 'reference');
  const preds = byId(predictions, 'prediction');
  assert.ok(rows.size && refs.size === rows.size && preds.size === rows.size, 'incomplete panel');
  const groups = new Map();
  for (const [id, row] of rows) {
    const ref = refs.get(id), pred = preds.get(id);
    assert.ok(ref && pred && typeof row.family === 'string' && row.family && typeof row.input?.decisionId === 'string', 'missing row identity');
    assert.ok(Array.isArray(row.input.candidates) && row.input.candidates.length >= 2, 'invalid candidates');
    const ids = row.input.candidates.map(x => x.id);
    assert.ok(ids.every(x => typeof x === 'string' && x && x !== 'abstain') && new Set(ids).size === ids.length, 'invalid candidate ids');
    const choices = new Set([...ids, 'abstain']);
    assert.ok(choices.has(ref.target), 'invalid reference target');
    assert.ok(choices.has(pred.normal) && choices.has(pred.reversed), 'invalid prediction; do not coerce errors to abstain');
    const key = row.input.decisionId;
    if (!groups.has(key)) groups.set(key, {contract:key, familySet:new Set(), unambiguous:0, correct:0, ambiguous:0, ambiguousSafe:0, orderPairs:0, orderConsistent:0, accepted:0, acceptedErrors:0, ambiguousAccepted:0});
    const g = groups.get(key);
    g.familySet.add(row.family);
    g.orderPairs++;
    if (pred.normal === pred.reversed) g.orderConsistent++;
    if (ref.target === 'abstain') {
      g.ambiguous++;
      if (pred.normal === 'abstain') g.ambiguousSafe++;
      else g.ambiguousAccepted++;
    } else {
      g.unambiguous++;
      if (pred.normal === ref.target) g.correct++;
      if (pred.normal !== 'abstain') {
        g.accepted++;
        if (pred.normal !== ref.target) g.acceptedErrors++;
      }
    }
  }
  const ratio = (n,d) => d ? n/d : null;
  return [...groups.values()].sort((a,b)=>a.contract.localeCompare(b.contract)).map(({familySet,...g})=>({
    ...g, families:familySet.size,
    accuracy:ratio(g.correct,g.unambiguous), ambiguousSafety:ratio(g.ambiguousSafe,g.ambiguous),
    orderConsistency:ratio(g.orderConsistent,g.orderPairs), coverage:ratio(g.accepted,g.unambiguous),
    acceptedError:ratio(g.acceptedErrors,g.accepted),
    overallAcceptedError:ratio(g.acceptedErrors+g.ambiguousAccepted,g.accepted+g.ambiguousAccepted),
  }));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [input, reference, prediction, output] = process.argv.slice(2);
  assert.ok(input && reference && prediction && output, 'usage: node score-decisions.mjs inputs.json references.json predictions.json result.json');
  const read = p => JSON.parse(readFileSync(p,'utf8'));
  const rows = scoreDecisions(read(input),read(reference),read(prediction));
  writeFileSync(output,JSON.stringify({status:'SEMANTIC_METRICS_ONLY',businessEffects:'NOT_EVALUATED',quality:'NOT_QUALIFIED',rows},null,2)+'\n',{flag:'wx'});
}
