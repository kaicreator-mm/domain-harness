import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {WorkflowElement,StandardWorkflowSession,readJson} from '@kaicreator/domain-harness';
import {validateRecord} from '@kaicreator/dh-ext-data';
import {LexicalSearchElement} from '@kaicreator/dh-ext-knowledge';
import {matchDecisionRows,findRuleConflicts} from '@kaicreator/dh-ext-rule';
// Domain-owned, visible demonstration knowledge; not an authoritative external source.
const config=JSON.parse(readFileSync(new URL('../config/maintenance.json',import.meta.url)));
const fields=[{name:'query',type:'string'},{name:'region',type:'string'}];
const stop=(status,code)=>({status,reason:{code,message:code}}),ok=value=>({status:'COMPLETE',value});
export class MaintenanceWorkflow extends WorkflowElement{
 async run(input){
  const parsed=readJson(input);
  if(parsed.kind!=='SUCCEEDED'||!validateRecord(parsed.value,fields).valid)return stop('REJECT','INVALID_INPUT');
  const v=parsed.value;
  if(!v.query.trim()||v.query.length>128)return stop('REJECT','INVALID_QUERY');
  if(findRuleConflicts(config.rules).length)return stop('REJECT','CONFLICTING_RULES');
  const search=new LexicalSearchElement(config.documents,{maxDocuments:8,maxTokens:128});
  const tokens=v.query.trim().split(/\s+/u),hits=search.search(tokens,2),rules=matchDecisionRows(config.rules,{region:v.region});
  if(hits.length!==1||rules.length!==1)return stop('UNKNOWN','MISSING_OR_AMBIGUOUS_FACTS');
  const result={documentId:hits[0].id,matchedTerms:hits[0].matchedTerms,ruleId:rules[0].id,action:rules[0].then,source:config.revision};
  const guard=x=>config.documents.some(d=>d.id===x.documentId&&x.matchedTerms.every(t=>d.tokens.includes(t)&&tokens.includes(t)))&&config.rules.some(r=>r.id===x.ruleId&&r.then===x.action)&&x.source===config.revision;
  return new StandardWorkflowSession({maxCalls:4,maxSteps:8,maxDepth:0},{current:()=>true,knowledge:{current:()=>({epoch:1,context:{scope:'root',revisions:new Map()}}),equal:Object.is,maxItems:0},limits:{maxWork:1000000,maxEvents:40,maxActiveScopes:4,maxActiveMs:5000,maxSettlementMs:1000,maxNoProgress:8},executionFlow:{maxRecords:40}}).run(root=>root.invokeOutcome(()=>ok(result)),{goal:'maintenance advisory preview',requiredKnowledge:[],terminalReads:0,validate:x=>guard(x)?ok(undefined):stop('REJECT','INVALID_ADVISORY')});
 }
}
export async function verifyMaintenance(){
 const wf=new MaintenanceWorkflow();
 const good=await wf.run(JSON.stringify({query:'维修 时间',region:'local'}));assert.equal(good.status,'COMPLETE');assert.equal(good.value.documentId,'repair');assert.equal(good.value.action,'PREVIEW_SCHEDULE');
 const denied=await wf.run(JSON.stringify({query:1,region:'local'}));assert.equal(denied.status,'REJECT');
 const unknown=await wf.run(JSON.stringify({query:'不存在',region:'local'}));assert.equal(unknown.status,'UNKNOWN');
 const other=await wf.run(JSON.stringify({query:'维修',region:'unspecified'}));assert.equal(other.status,'UNKNOWN');
 return {status:'MAINTENANCE_APP_PASS',advisory:good.value,negativeCases:[denied.status,unknown.status,other.status]};
}
