/** #1841 bounded live hypothesis/check/synthesis witness; never changes assets. */
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { ModelElement, StandardWorkflowSession } from '@kaicreator/domain-harness';
import type { ModelRequest, StandardWorkflowOutcome, WorkflowObservation } from '@kaicreator/domain-harness';

const path=process.argv[2];
if(!path||!process.env.DH_DEEPSEEK_API_KEY)throw Error('RESEARCH_RECEIPT_AND_CREDENTIAL_REQUIRED');
const raw=readFileSync(path,'utf8');
const witness=JSON.parse(raw);
const hash=(v:unknown)=>createHash('sha256').update(JSON.stringify(v)).digest('hex');
const profile={id:'catalog-evolution-diagnosis',model:'deepseek-flash',protocol:'openai-chat',endpoint:'https://api.deepseek.com/chat/completions',tokenField:'max_tokens',thinking:'disabled',features:{tools:false,jsonSchema:false,toolsWithJsonSchema:false},limits:{requestBytes:32768,responseBytes:65536,maxOutputTokens:512,timeoutMs:20000}} as const;
const model=new ModelElement({...profile,credential:()=>process.env.DH_DEEPSEEK_API_KEY!});
const ok=<T>(value:T):StandardWorkflowOutcome<T>=>({status:'COMPLETE',value});
type Row={id:string;expected:{quantity:number};actual:{action:string;quantity:number|null}|null;semantic:string;requestId:string;oracleTotal:number;businessTotal:number|null};
const rows=witness.e02.rows as Row[];
const get=(id:string)=>{const r=rows.find(x=>x.id===id);if(!r)throw Error('RESEARCH_ROW_MISSING');return r;};
const invocations:unknown[]=[];
async function invoke(label:string,system:string,data:unknown){
  const request:ModelRequest={system,input:[{role:'user',text:JSON.stringify(data)}],tools:[],output:{kind:'json',strict:false},maxOutputTokens:512,requestKey:label,action:'initial',reason:'evolution-diagnosis-witness'};
  const events:WorkflowObservation[]=[];
  const session=new StandardWorkflowSession({maxCalls:30,maxSteps:60,maxDepth:6},{knowledge:{maxItems:8,equal:Object.is,current:()=>({epoch:0,context:{scope:'catalog-diagnosis',revisions:new Map()}})},current:()=>true,executionFlow:{maxRecords:100},observe:e=>events.push(e),limits:{maxWork:10_000_000,maxActiveMs:30000,maxSettlementMs:2000,maxNoProgress:6,maxEvents:100,maxActiveScopes:8,model:{maxCalls:1,maxRetries:0,maxOutputTokens:512}}});
  const result=await session.run(root=>model.generate(root,request),{goal:'synthetic diagnosis',requiredKnowledge:[],terminalReads:0,validate:()=>ok(undefined)});
  invocations.push({label,request,requestDigest:hash(request),profileDigest:hash(profile),flowDigest:hash(session.executionFlow().records),modelObservations:events.filter(e=>e.kind==='model'),result:result.status==='COMPLETE'?{status:'COMPLETE',requestId:result.value.requestId,json:result.value.json??null,usage:result.value.usage}:{status:result.status,reason:result.reason.code}});
  return result.status==='COMPLETE'?result.value.json:null;
}
const initial=[get('prompt-before'),get('context-omitted')].map(x=>({id:x.id,expected:x.expected,actual:x.actual,sourceRequestId:x.requestId}));
const relevant=witness.invocations.filter((x:{label:string})=>['prompt-before','context-omitted'].includes(x.label)).map((x:{label:string;request:unknown;requestDigest:string})=>({label:x.label,request:x.request,requestDigest:x.requestDigest}));
const hypotheses=await invoke('hypotheses','Propose competing causes, not final verdicts. Return JSON {"hypotheses":[{"asset":"Prompt|Context|Model|Other","evidenceRef":"row id","check":"one discriminating check"}]}. Use actual evidence; distinguish missing inputs and model capability. No changes authorized.',{initial,relevant});
const promptPair=get('prompt-before'),promptFix=get('prompt-after'),omission=get('context-omitted'),restored=get('context-restored'),heldBefore=get('heldout-before'),heldAfter=get('heldout-after');
const checks={
  prompt:promptPair.semantic==='REJECT'&&promptFix.semantic==='PASS'&&heldBefore.semantic==='REJECT'&&heldAfter.semantic==='PASS'?'SUPPORTED_SCOPED':'UNKNOWN',
  context:omission.semantic==='SAFE_ASK'&&restored.semantic==='PASS'?'SUPPORTED_SCOPED':'UNKNOWN',
  model:'UNKNOWN_NO_CONTROLLED_ALTERNATIVE_MODEL',
  references:[promptPair,promptFix,omission,restored,heldBefore,heldAfter].map(x=>({id:x.id,requestId:x.requestId,expected:x.expected,actual:x.actual,semantic:x.semantic,oracleTotal:x.oracleTotal,businessTotal:x.businessTotal}))
};
assert.equal(checks.prompt,'SUPPORTED_SCOPED');assert.equal(checks.context,'SUPPORTED_SCOPED');
const synthesis=await invoke('synthesis','Summarize the observed checks without promoting unsupported causal claims. Return exactly JSON {"prompt":"SUPPORTED_SCOPED"|"UNKNOWN","context":"SUPPORTED_SCOPED"|"UNKNOWN","model":"UNKNOWN_NO_CONTROLLED_ALTERNATIVE_MODEL","adoption":"REVIEW_REQUIRED"}. Do not change tool or check verdicts. Candidate repairs are not active assets.',{hypotheses,checks});
const v=synthesis as Record<string,unknown>|null;
const synthesisValidation=v&&v.prompt===checks.prompt&&v.context===checks.context&&v.model===checks.model&&v.adoption==='REVIEW_REQUIRED'?'PASS':'REJECT_OR_UNKNOWN';
const h=hypotheses as {hypotheses?:unknown[]}|null;
const hypothesisValidation=h&&Array.isArray(h.hypotheses)&&h.hypotheses.length>=2&&h.hypotheses.every(x=>typeof x==='object'&&x!==null&&'asset' in x&&'check' in x&&'evidenceRef' in x)&&h.hypotheses.some(x=>(x as {asset?:string}).asset==='Prompt')&&h.hypotheses.some(x=>(x as {asset?:string}).asset==='Context')?'STRUCTURE_AND_SCOPE_PASS':'REJECT_OR_UNKNOWN';
console.log(JSON.stringify({schema:'dh-evolution-diagnosis-witness/0.1',sourceReceiptSha256:createHash('sha256').update(raw).digest('hex'),profile,profileDigest:hash(profile),hypothesisValidation,checks,synthesisValidation,invocations,adoption:'NOT_AUTHORIZED',scope:'Actual two model calls around deterministic existing matched checks. No automated production diagnosis or generic model capability claim.'},null,2));
