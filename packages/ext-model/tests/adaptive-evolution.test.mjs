import test from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';

test('R3 actual feedback, scoped growth and repair, authorized next-run selection and rollback',()=>{
 const runner=fileURLToPath(new URL('../../../examples/evolution/v01111/dm1/adaptive/evolution/verify.mjs',import.meta.url));
 const r=JSON.parse(execFileSync(process.execPath,[runner],{encoding:'utf8',timeout:90000,maxBuffer:1048576}));
 assert.equal(r.status,'AC03_ACTUAL_FEEDBACK_EVOLUTION_PASS');
 assert.equal(r.scopes.length,2);
 for(const s of r.scopes){
  assert.equal(s.proposal.action,'SWITCH');assert.equal(s.otherProposals.KEEP,'KEEP');assert.equal(s.otherProposals.DM0,'DM0');
  assert(s.otherProposals.DERIVE&&s.otherProposals.RETRAIN&&s.otherProposals.ABSTAIN);
  assert.equal(s.metrics.derived.optimal,40);assert(s.metrics.old.meanRegret>s.metrics.derived.meanRegret);
  assert.equal(s.metrics.derived.illegal,0);assert.equal(s.actualModels,163);
  assert(s.inflight.selectionUnchanged);assert(s.cacheReused);assert.equal(s.baseline,s.rollback);assert.notEqual(s.baseline,s.selected);
  assert.deepEqual(s.witness.old,s.witness.rollback);assert.equal(new Set(s.witness.runRefs).size,3);
  assert.equal(s.journalEntries,2);assert.equal(Object.keys(s.negatives).length,10);assert.equal(s.negatives.stale,'UNKNOWN');
  assert.equal(s.futureRead,false);assert.equal(s.productionAdopted,false);
 }
 const growth=r.scopes.find(s=>s.kind==='growth');
 assert(growth.tightOldRejected);assert(growth.declaredRouteWork.derived<growth.cap.workUnits);assert(growth.declaredRouteWork.old>growth.cap.workUnits);
});
