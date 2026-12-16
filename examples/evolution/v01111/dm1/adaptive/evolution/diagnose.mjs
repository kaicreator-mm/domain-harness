/** Reference Business policy, not an authority or second workflow engine. */
import {adaptiveInputDigest as H,pinAdaptiveFeedback,selectAdaptivePlan} from '../../../../../../packages/ext-model/dist/index.js';
import assert from 'node:assert/strict';

export class FeedbackJournal {
 #entries=new Map();
 observe(profile,manifest,plan,raw,observation,verify){
  assert.equal(raw.observationRef,H(observation));
  assert.equal(verify(observation,raw),true,'OBSERVATION_NOT_VERIFIED');
  const receipt=pinAdaptiveFeedback(profile,manifest,plan,raw),old=this.#entries.get(receipt.value.dedupeKey);
  if(old){assert.equal(old.ref,receipt.ref,'CONFLICTING_TERMINAL_FEEDBACK');return old;}
  this.#entries.set(receipt.value.dedupeKey,receipt);return receipt;
 }
 has(receipt){return this.#entries.get(receipt.value.dedupeKey)===receipt;}
 get size(){return this.#entries.size;}
}

/** Evaluate the actual observed outcome first. Compare only the same final-assessment calibration via AC01. */
export function proposeEvolution({journal,feedback,profile,manifest,request,activeId,acceptable,goal,recipeRef,allowTraining=false}){
 assert(journal.has(feedback),'UNOBSERVED_FEEDBACK');
 assert.equal(feedback.value.profileRef,profile.ref);
 assert.equal(feedback.value.manifestRef,manifest.ref);
 assert.equal(request.inputDigest,feedback.value.inputDigest,'FEEDBACK_INPUT_BINDING');
 assert.equal(request.factsRef,feedback.value.factsRef,'FEEDBACK_FACTS_BINDING');
 assert(['repair','growth'].includes(goal)&&Number.isFinite(acceptable));
 assert(!recipeRef||profile.value.recipeRefs.includes(recipeRef));
 const f=feedback.value,assessment=profile.value.assessments.find(x=>x.id===profile.value.finalAssessment);
 assert(assessment&&assessment.id===f.assessmentId);
 const qualityOk=f.verified&&(assessment.direction==='min'?f.quality<=acceptable:f.quality>=acceptable);
 const active=manifest.value.candidates.find(c=>c.value.id===activeId);
 const selected=selectAdaptivePlan(profile,manifest,request);
 const common={goal,feedbackRef:feedback.ref,profileRef:profile.ref,manifestRef:manifest.ref,activeId,authority:'PROPOSAL_ONLY',selection:selected,recipeRef:recipeRef??null};
 const answer=(action,reason)=>Object.freeze({...common,action,reason});
 if(qualityOk&&f.withinReservedBudget&&goal==='repair'&&active&&request.availableCandidateRefs.includes(active.ref)&&selected.selectedRoute==='direct:'+activeId)return answer('KEEP','verified acceptable active route and no preferable eligible alternative');
 if(selected.plan){
  const chosen=selected.plan.value.steps.map(s=>manifest.value.candidates.find(x=>x.ref===s.candidateRef)?.value);
  if(chosen.every(c=>c?.kind==='dm0'))return answer('DM0','comparable deterministic route selected');
  if(chosen.length>1)return answer('COMPOSE','calibrated whole route selected; no automatic authorization');
  if(chosen[0]?.id!==activeId)return answer('SWITCH','eligible alternative selected by comparable evidence and budget');
  if(qualityOk&&f.withinReservedBudget)return answer('KEEP','verified current route sufficient');
 }
 if(allowTraining&&recipeRef&&f.verified)return answer(goal==='growth'?'DERIVE':'RETRAIN','no sufficient alternative; admitted recipe may be executed separately');
 return answer('ABSTAIN','no sufficient authorized route or training evidence');
}
