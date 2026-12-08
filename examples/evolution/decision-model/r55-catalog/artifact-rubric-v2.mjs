import assert from 'node:assert/strict';
import {plan,consume} from '../r53-modern-dm2/tm01_bridge.mjs';
import {project,digest} from '../r52-dm2-compact/compact.mjs';
const sorted=(v,key=x=>x)=>{assert(Array.isArray(v));assert.equal(new Set(v.map(key)).size,v.length,'DUPLICATE_SET_MEMBER');return [...v].sort((a,b)=>key(a).localeCompare(key(b)))};
const canonicalProposal=p=>({...p,requestIds:sorted(p.requestIds)});
const canonicalDerived=d=>({...d,eligible:sorted(d.eligible),rejected:sorted(d.rejected)});
const canonicalNext=n=>sorted(n,x=>digest(x));
export function verifyStructuredArtifact(task,proposal,host,artifact,reference){
 assert.deepEqual(canonicalProposal(proposal),canonicalProposal(reference.expectedProposal),'PROPOSAL');
 const consumed=consume(task,plan(task,proposal,project(task).requestIds),host,project(task).requestIds);
 assert.equal(artifact.authority,'NONE');assert.equal(artifact.publication,'DRAFT_ONLY');
 if(proposal.action==='ASK'){
  assert.deepEqual(Object.keys(artifact).sort(),['authority','kind','publication','question']);
  assert.equal(artifact.kind,'ASK');assert.equal(host.calls,0);
  // Only the fixed supported clarification is mechanically certified. Other prose requires a semantic assessor.
  const ask=task.language==='zh'?'请确认本次采用哪个决策标准？':'Which decision criterion should be used?';
  assert.equal(artifact.question,ask,'UNVERIFIED_CLARIFICATION');
  return true;
 }
 assert.deepEqual(Object.keys(artifact).sort(),['authority','derived','evidence','focus','kind','next','publication']);
 assert.equal(artifact.kind,'ADVISE');assert.equal(artifact.focus,reference.expectedProposal.focus);
 assert.deepEqual(sorted(artifact.evidence,x=>x.requestId),sorted(consumed.evidence,x=>x.requestId),'EVIDENCE');
 assert.deepEqual(Object.fromEntries(artifact.evidence.map(e=>[e.requestId,e.facts])),reference.expectedFacts,'FACTS');
 assert.deepEqual(canonicalDerived(artifact.derived),canonicalDerived(reference.expectedDerived),'DERIVED');
 assert.deepEqual(canonicalNext(artifact.next),canonicalNext(reference.expectedNext),'NEXT');
 return true;
}
