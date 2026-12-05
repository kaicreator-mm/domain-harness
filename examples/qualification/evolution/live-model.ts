import {ModelElement,StandardWorkflowSession} from '@kaicreator/domain-harness';
import type {ModelRequest,StandardWorkflowOutcome,WorkflowObservation} from '@kaicreator/domain-harness';
import {evidenceDigest} from '../source-evidence/decision-feedback.js';
const profile={id:'catalog-evolution-assets',model:'deepseek-flash',protocol:'openai-chat',endpoint:'https://api.deepseek.com/chat/completions',tokenField:'max_tokens',thinking:'disabled',
  features:{tools:false,jsonSchema:false,toolsWithJsonSchema:false},limits:{requestBytes:32768,responseBytes:65536,maxOutputTokens:1024,timeoutMs:20000}} as const;
export async function proposeAsset(label:string,system:string,data:unknown){
  if(!process.env.DH_DEEPSEEK_API_KEY)throw Error('LIVE_PROFILE_REQUIRED');
  const model=new ModelElement({...profile,credential:()=>process.env.DH_DEEPSEEK_API_KEY!});
  const request:ModelRequest={system,input:[{role:'user',text:JSON.stringify(data)}],tools:[],output:{kind:'json',strict:false},maxOutputTokens:1024,requestKey:label,action:'initial',reason:'business-evolution'};
  const events:WorkflowObservation[]=[];
  const session=new StandardWorkflowSession({maxCalls:30,maxSteps:60,maxDepth:6},{
    knowledge:{maxItems:8,equal:Object.is,current:()=>({epoch:0,context:{scope:'catalog-evolution',revisions:new Map()}})},current:()=>true,
    executionFlow:{maxRecords:100},observe:e=>events.push(e),
    limits:{maxWork:10_000_000,maxActiveMs:30000,maxSettlementMs:2000,maxNoProgress:6,maxEvents:100,maxActiveScopes:8,model:{maxCalls:1,maxRetries:0,maxOutputTokens:1024}}
  });
  const out=await session.run(root=>model.generate(root,request),{goal:'bounded candidate generation',requiredKnowledge:[],terminalReads:0,validate:():StandardWorkflowOutcome<undefined>=>({status:'COMPLETE',value:undefined})});
  return {label,profile,profileDigest:evidenceDigest(profile),request,requestDigest:evidenceDigest(request),flow:session.executionFlow(),observations:events.filter(e=>e.kind==='model'),
    result:out.status==='COMPLETE'?{status:'COMPLETE' as const,requestId:out.value.requestId,json:out.value.json??null,usage:out.value.usage}:{status:out.status,reason:out.reason.code}};
}
