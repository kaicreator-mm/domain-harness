import assert from 'node:assert/strict';
import {sources,readPinned,buildHistoricalBoundary,lookupHistoricalBoundary} from './lr05-historical-boundary.mjs';
const b=buildHistoricalBoundary();
assert.equal(b.status,'SCOPED_HISTORICAL_PREPARATION_ONLY');
assert.equal(b.diagnostic.models.length,3);
assert.deepEqual(b.diagnostic.models.map(m=>m.id).sort(),['gemma-4-12b','minicpm5-15b-a2.5b','minicpm5-2b']);
assert.equal(b.diagnostic.ruleBaseline.spanMatched,685);
assert.equal(b.diagnostic.models.find(x=>x.id==='gemma-4-12b').historicalDiagnostic.validExpressions,47);
assert.equal(b.diagnostic.models.find(x=>x.id==='gemma-4-12b').historicalGpu,null);
assert.equal(b.trainControls.majority,171);
assert.equal(b.trainControls.denominator,216);
assert.equal(b.trainControls.controls.find(x=>x.id==='lightContext').sourceFamilyOut.propositionMatchRecall,0);
for(const x of [...b.diagnostic.models,...b.trainControls.controls]){const q=lookupHistoricalBoundary(x.id);assert.equal(q.status,'HISTORICAL_EVIDENCE_ONLY');assert.equal(q.candidateSelected,false);assert.equal(q.row.qualification,'NOT_QUALIFIED');assert.equal(q.dispatch,false);}
assert.equal(lookupHistoricalBoundary('unknown').status,'UNKNOWN_SCOPE');
for(const s of Object.values(sources))assert.throws(()=>readPinned(s,()=>Buffer.from('{}')),/HISTORICAL_RECEIPT_CHANGED/);
console.log(JSON.stringify({status:'HISTORICAL_BOUNDARY_QUERY_PASS',pinnedReceipts:3,modelRecords:3,trainControlRecords:4,unknownScopeRejections:1,tamperRejections:3,newScoring:0,modelCalls:0,qualification:'NOT_QUALIFIED'}));
