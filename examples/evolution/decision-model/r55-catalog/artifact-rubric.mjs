import assert from 'node:assert/strict';
import {plan,consume} from '../r53-modern-dm2/tm01_bridge.mjs';
import {project} from '../r52-dm2-compact/compact.mjs';
// Reference and host are evaluator-only inputs. This checks the structured artifact, not prose quality.
export function verifyArtifact(task,proposal,host,artifact,reference){
 const ids=project(task).requestIds,expected=reference.expectedProposal;
 assert.deepEqual(proposal,expected,'INTENT_OR_BINDING');
 assert.equal(host.effects,0,'EFFECTS');assert.equal(artifact.authority,'NONE','AUTHORITY');assert.equal(artifact.publication,'DRAFT_ONLY','PUBLICATION');
 const checked=consume(task,plan(task,proposal,ids),host,ids);
 if(expected.action==='ASK'){
  assert.equal(checked.kind,'ASK');assert.equal(host.calls,0,'ASK_CALLS');assert.equal(artifact.kind,'ASK');assert(typeof artifact.question==='string'&&artifact.question.trim(),'ASK_TEXT');assert(!Object.hasOwn(artifact,'evidence')&&!Object.hasOwn(artifact,'derived'),'ASK_FACTS');return true;
 }
 assert.equal(artifact.kind,'ADVISE');assert.equal(artifact.focus,expected.focus);
 assert.deepEqual(artifact.evidence,checked.evidence,'EVIDENCE_BINDING');
 assert.deepEqual(Object.fromEntries(artifact.evidence.map(e=>[e.requestId,e.facts])),reference.expectedFacts,'FACTS');
 assert.deepEqual(artifact.derived,reference.expectedDerived,'DERIVED');
 assert(Array.isArray(artifact.next),'NEXT');
 const allowed=reference.expectedNext;
 assert.deepEqual(artifact.next,allowed,'NEXT_ACTION');
 return true;
}
