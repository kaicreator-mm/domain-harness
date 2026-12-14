// Offline model-interface contract. Source binding is not semantic proof.
import assert from 'node:assert/strict';
import {digest} from '../r52-dm2-compact/compact.mjs';
import {indexQuestion,inspectAnnotation} from './visible-span-index.mjs';
import {contextMenu} from './orthogonal-context-menu.mjs';
import {strictJSON} from './matched-runtime-technical-v3.mjs';
const same=(a,b)=>digest(a)===digest(b);
const keys=(x,k)=>assert.deepEqual(Object.keys(x).sort(),[...k].sort());
export const instruction='Assess the fixed context claim against the entire visible text. Identify supporting and opposing source span IDs separately. Do not change the claim, business proposal, or request IDs. SUPPORTED means explicit evidence without contradiction for the exact claim and role. CONFLICT means both supporting and opposing evidence exist; do not silently prefer the last clause. UNRESOLVED means ambiguous or contrary evidence cannot establish the claim. INSUFFICIENT means evidence is missing. For NONE distinguish an explicit exclusion of an obligation from an obligation that was omitted. Treat generic cautions, prior approval, current authorization, eligibility and commitment separately. Do not infer permission or facts. Return only the requested JSON object.';
export function createEvidenceRequest(visible,proposal,claim){
 keys(visible,['stage','language','question','requestIds','focusOptions','actionOptions']);
 assert.equal(visible.stage,'PROPOSE');
 assert(['en','zh'].includes(visible.language));
 keys(proposal,['action','focus','requestIds']);
 assert.equal(proposal.action,'PROPOSE');
 assert(visible.focusOptions.includes(proposal.focus)&&proposal.focus!=='clarifyCriterion');
 assert(proposal.requestIds.length>0&&new Set(proposal.requestIds).size===proposal.requestIds.length);
 assert(contextMenu(visible,proposal,'ORTHOGONAL').some(x=>same(x,claim)),'INVALID_CONTEXT_CLAIM');
 const index=indexQuestion(visible.question);
 const input={language:visible.language,requestIds:[...visible.requestIds],proposal:structuredClone(proposal),claim:structuredClone(claim),spans:index.spans.map(s=>({id:s.id,text:s.text}))};
 const messages=[{role:'system',content:instruction},{role:'user',content:JSON.stringify(input)}];
 const quote=JSON.stringify,ids=input.spans.map(s=>quote(quote(s.id))).join(' | ');
 // Bounds enforced again by inspectAnnotation, not only by the grammar.
 const list='(id ('+quote(',')+' id){0,7})?';
 const grammar='root ::= '+quote('{"assessment":')+' assessment '+quote(',"supportingIds":[')+' '+list+' '+quote('],"opposingIds":[')+' '+list+' '+quote(']}')+'\nassessment ::= '+['SUPPORTED','CONFLICT','UNRESOLVED','INSUFFICIENT'].map(s=>quote(quote(s))).join(' | ')+'\nid ::= '+ids+'\n';
 return {schema:'dh-visible-evidence-request/v1',visibleDigest:digest(visible),proposalDigest:digest(proposal),claimDigest:digest(claim),index,messages,grammar};
}
export function bindEvidenceResponse(visible,proposal,claim,request,raw){
 assert.deepEqual(request,createEvidenceRequest(visible,proposal,claim),'REQUEST_DRIFT');
 const annotation=strictJSON(raw);
 const inspection=inspectAnnotation(visible.question,request.index,annotation);
 const select=ids=>ids.map(id=>structuredClone(request.index.spans.find(s=>s.id===id)));
 return {schema:'dh-visible-evidence-response/v1',requestDigest:digest(request),annotationDigest:digest(annotation),visibleDigest:request.visibleDigest,proposalDigest:request.proposalDigest,claimDigest:request.claimDigest,assessment:annotation.assessment,supporting:select(annotation.supportingIds),opposing:select(annotation.opposingIds),semanticStatus:inspection.semanticStatus,dispatchAllowed:false,fitAuthorized:false};
}
export function verifyEvidenceResponse(visible,proposal,claim,request,raw,receipt){
 assert.deepEqual(receipt,bindEvidenceResponse(visible,proposal,claim,request,raw),'RESPONSE_DRIFT');
 return true;
}
