import assert from 'node:assert/strict';
import {digest} from '../r52-dm2-compact/compact.mjs';
import {createEvidenceRequest} from './visible-evidence-request.mjs';
import {strictJSON} from './matched-runtime-technical-v3.mjs';
export const labels=['SUPPORT','OPPOSE','IRRELEVANT','UNCERTAIN'];
export const instruction='Classify each source span in order with exactly one label relative to the fixed claim, using the entire visible question as context. SUPPORT: explicitly supports the claim or its necessary role or condition. OPPOSE: explicitly contradicts the claim or establishes an obligation omitted by NONE. IRRELEVANT: neither supports nor contradicts the claim. UNCERTAIN: ambiguous, mixed polarity in the same span, or cannot determine the relationship. For NONE, explicit ordinary-scope exclusions may support; generic cautions alone do not prove absence of obligations. Distinguish eligibility from commitment and prior from current authorization. Do not change the proposal or claim. Return only the ordered JSON array of labels. Do not decide authorization or an overall assessment.';
export function requestFor(visible,proposal,claim){
 const base=createEvidenceRequest(visible,proposal,claim),input=JSON.parse(base.messages[1].content),q=JSON.stringify;
 const grammar='root ::= '+q('[')+' '+input.spans.map(()=> 'polarity').join(' '+q(',')+' ')+' '+q(']')+'\npolarity ::= '+labels.map(x=>q(q(x))).join(' | ')+'\n';
 return {...base,schema:'dh-visible-polarity-request/v1',messages:[{role:'system',content:instruction},{role:'user',content:JSON.stringify(input)}],grammar};
}
export function aggregate(xs){
 assert(Array.isArray(xs)&&xs.length>0&&xs.every(x=>labels.includes(x)));
 const has=x=>xs.includes(x);
 if(has('SUPPORT')&&has('OPPOSE'))return 'CONFLICT';
 if(has('OPPOSE')||has('UNCERTAIN'))return 'UNRESOLVED';
 if(has('SUPPORT'))return 'SUPPORTED';
 return 'INSUFFICIENT';
}
export function bindPolarity(visible,proposal,claim,request,raw){
 assert.deepEqual(request,requestFor(visible,proposal,claim),'REQUEST_DRIFT');
 const xs=strictJSON(raw);assert(Array.isArray(xs)&&xs.length===request.index.spans.length,'EXACT_SPAN_COUNT');assert(xs.every(x=>labels.includes(x)),'POLARITY_LABEL');
 return {schema:'dh-visible-polarity-response/v1',requestDigest:digest(request),claimDigest:request.claimDigest,rows:request.index.spans.map((s,i)=>({...s,polarity:xs[i]})),assessment:aggregate(xs),semanticStatus:'UNVERIFIED',authority:'NONE',dispatchAllowed:false,fitAuthorized:false};
}
