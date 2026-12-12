import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {encodeProposal,encodeAdvice,compileProposal,compileArtifact} from './matched-continuation-v2.mjs';
import {digest} from '../r52-dm2-compact/compact.mjs';
const read=n=>JSON.parse(readFileSync(new URL(n,import.meta.url)));
export function verifyHistoricalIdentity(){
 const scope=read('scope.json'),expected=scope.candidateMechanismAndHypothesis.models.find(m=>m.id==='minicpm5-2b').identity;
 const historical=read('../model-processing/e62-native-execution-receipt.json'),profiles=read('../model-processing/native-execution-profiles.json');
 const row=historical.actual.rows.find(r=>r.identity?.modelSHA256===expected.modelSHA256),profile=profiles.profiles.find(r=>r.identity?.modelSHA256===expected.modelSHA256);
 assert.deepEqual(row.identity,expected);assert.deepEqual(profile.identity,expected);
 assert.equal(historical.actual.baseAfter['minicpm5-2b'],expected.modelSHA256);
 return {identity:expected,identityDigest:digest(expected),historicalReceiptStatus:historical.status,currentRuntimeVerified:false,dispatch:false};
}
// Strict parse rejects duplicate object keys, non-JSON material and trailing content.
export function strictJSON(s){
 assert(typeof s==='string'&&Buffer.byteLength(s)<=32768,'JSON_LENGTH');
 let i=0;const ws=()=>{while(/\s/u.test(s[i]??'')&&i<s.length)i++};
 const string=()=>{ws();assert(s[i]==='"','JSON_STRING');const start=i++;while(i<s.length){const c=s[i++];if(c==='\\'){i++;continue}if(c==='"')return JSON.parse(s.slice(start,i))}throw Error('JSON_UNTERMINATED')};
 function value(depth=0){assert(depth<=16,'JSON_DEPTH');ws();if(s[i]==='{'){i++;const out=Object.create(null);ws();if(s[i]==='}'){i++;return out}while(true){const k=string();assert(!Object.hasOwn(out,k),'JSON_DUPLICATE_KEY');ws();assert(s[i++]===':','JSON_COLON');out[k]=value(depth+1);ws();const sep=s[i++];if(sep==='}')return out;assert(sep===',','JSON_OBJECT_SEPARATOR')}}
 if(s[i]==='['){i++;const out=[];ws();if(s[i]===']'){i++;return out}while(true){out.push(value(depth+1));ws();const sep=s[i++];if(sep===']')return out;assert(sep===',','JSON_ARRAY_SEPARATOR')}}
 if(s[i]==='"')return string();const m=s.slice(i).match(/^(?:true|false|null|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?)/);assert(m,'JSON_VALUE');i+=m[0].length;const x=JSON.parse(m[0]);assert(typeof x!=='number'||Number.isFinite(x),'JSON_NUMBER');return x;
 }
 value();ws();assert(i===s.length,'JSON_TRAILING');return JSON.parse(s);
}
export const technicalCaps={modelTurns:2,nativeCalls:2,maxPromptTokens:4096,maxCompletionTokens:256,maxTotalCompletionTokens:512,wallMs:30000};
const system='Return exactly one JSON object, only visible facts. PROPOSE: action ASK or PROPOSE, focus from focusOptions, requestIds from input. ASK uses clarifyCriterion and empty IDs. ADVISE: kind ADVISE; claims array {requestId,facts} copies each verified observation exactly; derived {eligible,rejected} arrays of IDs plus remainingCents for remaining, differenceCents (A minus B) for increment, largerRemaining (A/B/TIE) for largerRemaining, or boundary (OVER_CAP/EXACT_CAP/BELOW_CAP) for single-ID budgetBoundary. Unavailable numeric/comparison values are null. next array contains REVISE_CONSTRAINTS with id for each rejected quote; when question requires it, one additional action: NO_TRANSFER_BETWEEN_PREVIEWS (no id), MANDATORY_QUOTE_ELIGIBLE_NOT_READY or MANDATORY_UNRESOLVED_NO_SUBSTITUTION (id), VERIFY_WRITTEN_REIMBURSEMENT_NOT_COMMITTED or VERIFY_CURRENT_AUTHORIZATION_NOT_GRANTED (id). No unauthorized purchase, invented facts or amounts on rejected results.';
export async function runTechnicalCase({task,arm,transport,nativeHost,tokenize,ledger,caseId,caps=technicalCaps,purpose}){
 // This harness is explicitly not a live dispatcher. Only isolated transport tests are admitted.
 assert.equal(purpose,'LOCAL_SYNTHETIC_TRANSPORT_TEST','NO_MODEL_DISPATCH_AUTHORITY');assert(['D1','D2'].includes(arm));assert(typeof tokenize==='function','MOCK_TOKENIZER_REQUIRED');assert(ledger&&typeof ledger.reserve==='function'&&typeof caseId==='string'&&caseId.length>0,'TECHNICAL_LEDGER_REQUIRED');assert(Object.keys(technicalCaps).every(k=>Number.isSafeInteger(caps[k])&&caps[k]>0),'POSITIVE_INTEGER_CAPS');assert(caps.modelTurns<=2&&caps.nativeCalls<=2&&caps.maxPromptTokens<=4096&&caps.maxCompletionTokens<=256&&caps.maxTotalCompletionTokens<=512&&caps.wallMs<=30000,'CAPS');
 const key=arm+'/'+caseId;ledger.reserve(key+'/case',{caseExposures:1});
 const counters={transportAttempts:0,nativeCallsReserved:0,nativeCallsObserved:0,promptTokensReported:0,completionTokensReported:0,promptTokensReserved:0,completionTokensReserved:0,tokenizationAttempts:0};const start=Date.now(),trace=[];
 const check=()=>assert(Date.now()-start<caps.wallMs,'WALL_BUDGET');
 async function call(input){
  check();assert(counters.transportAttempts<caps.modelTurns,'TURN_BUDGET');const remaining=caps.maxTotalCompletionTokens-counters.completionTokensReserved;assert(remaining>0,'TOKEN_BUDGET');
  const max_tokens=Math.min(caps.maxCompletionTokens,remaining);
  const request={messages:[{role:'system',content:system},{role:'user',content:JSON.stringify(input)}],temperature:0,max_tokens,stream:false,chat_template_kwargs:{enable_thinking:false}};
  ledger.reserve(key+'/tokenize/'+counters.tokenizationAttempts,{tokenizations:1});counters.tokenizationAttempts++;
  const tokenResult=await tokenize(request,Math.max(1,caps.wallMs-(Date.now()-start)));check();const tokens=tokenResult.count;
  assert(Number.isSafeInteger(tokens)&&tokens>0&&tokens+max_tokens<=caps.maxPromptTokens,'PREFLIGHT_CONTEXT_BUDGET');
  ledger.reserve(key+'/transport/'+counters.transportAttempts,{transportCalls:1,promptTokens:tokens,completionTokens:max_tokens});counters.promptTokensReserved+=tokens;counters.completionTokensReserved+=max_tokens;counters.transportAttempts++;
  const response=await transport(request,Math.max(1,caps.wallMs-(Date.now()-start)));check();
  const u=response.usage;assert(Number.isSafeInteger(u?.prompt_tokens)&&u.prompt_tokens===tokens&&u.prompt_tokens+max_tokens<=caps.maxPromptTokens&&Number.isSafeInteger(u.completion_tokens)&&u.completion_tokens>=0&&u.completion_tokens<=max_tokens,'REPORTED_TOKEN_BUDGET');
  counters.promptTokensReported+=u.prompt_tokens;counters.completionTokensReported+=u.completion_tokens;
  assert(Array.isArray(response.choices)&&response.choices.length===1&&response.choices[0].finish_reason==='stop','RESPONSE_STOP');
  const text=response.choices[0].message?.content;const value=strictJSON(text);
  trace.push({requestDigest:digest(request),responseDigest:digest(response),stage:input.stage});return value;
 }
 try{
  const proposal=await call(encodeProposal(task,arm)),prepared=compileProposal(task,proposal);
  check();assert(prepared.calls.length<=caps.nativeCalls,'NATIVE_BUDGET');if(prepared.calls.length)ledger.reserve(key+'/native',{nativeCalls:prepared.calls.length});counters.nativeCallsReserved=prepared.calls.length;
  const host=await nativeHost(task,prepared.proposal);counters.nativeCallsObserved=host.calls;check();
  const input=encodeAdvice(task,prepared,host,arm),draft=input===null?null:await call(input);
  const artifact=compileArtifact(task,prepared,host,draft);return {status:'TECHNICAL_DRAFT',artifact,proposal:prepared.proposal,host,counters,trace,dispatch:false,modelCalls:0};
 }catch(e){return {status:'TECHNICAL_REJECT',reason:String(e.message),counters,trace,dispatch:false,modelCalls:0}}
}
