import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {legal,step} from './r5-br03-simulator.mjs';
const read=p=>JSON.parse(fs.readFileSync(p));
function canon(v){if(Array.isArray(v))return '['+v.map(canon).join(',')+']';if(v&&typeof v==='object')return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canon(v[k])).join(',')+'}';return JSON.stringify(v)}
const dig=v=>createHash('sha256').update(canon(v)).digest('hex');
const kinds=['device-risk','inventory-quantity','relation-candidate','evidence-choice'];const counts={stateMask:0,trajectory:0,actualRead:0,illegalRejection:0,terminalRejection:0,weightedWorlds:0,scopeRows:0};
for(const k of kinds)for(const s of ['train','cal','dev','independent-test']){
 const p=(s==='independent-test'?'heldout':'reference')+'/'+k+'/'+s+'/';
 const inputs=new Map(read(p+'inputs.json').map(x=>[x.id,x])),refs=read(p+'references.json');assert.equal(inputs.size,refs.length);
 for(const ref of refs){const v=inputs.get(ref.id).visible;assert.equal(dig(v),ref.inputDigest);counts.scopeRows++;
 for(const q of ref.states){assert.equal(dig(q.visible),q.stateId);assert.deepEqual(legal(k,q.visible),q.legal);counts.stateMask++;const w={kind:k,hidden:ref.observedOutcome};assert.equal(step(w,q.visible,'INVALID').status,'REJECT');counts.illegalRejection++;}
 function check(tr,h){let state=v,reads=0;for(const [i,q] of tr.steps.entries()){assert.equal(dig(state),q.stateId);const r=step({kind:k,hidden:h},state,q.action);assert.equal(r.effects,0);if(r.status==='OBSERVED'){assert.equal(r.state.observations[q.action],q.observedAfterAction);assert.equal(r.state.remaining,state.remaining-state.costs[q.action]);reads++;counts.actualRead++;}else{assert.equal(i,tr.steps.length-1);assert.equal(r.status,tr.status);assert.equal(r.loss,tr.loss);assert.equal(legal(k,r.state).length,0);assert.equal(step({kind:k,hidden:h},r.state,q.action).status,'REJECT');counts.terminalRejection++;}state=r.state;}assert.equal(reads<=2,true);assert.equal(tr.readCost,k==='evidence-choice'?2-state.remaining:0);counts.trajectory++}
 check(ref.actualNative,ref.observedOutcome);check(ref.actualReference,ref.observedOutcome);
 for(const w of ref.worldPanel??[]){check(w.native,w.hidden);check(w.reference,w.hidden);counts.weightedWorlds++}
 }
}
const out={status:'EXACT_NATIVE_GUARD_REFERENCE_PARITY_PASS',...counts,training:'NOT_RUN',independentModelInference:'NOT_RUN'};fs.writeFileSync('native-parity.json',JSON.stringify(out,null,2)+'\n');console.log(JSON.stringify(out));
