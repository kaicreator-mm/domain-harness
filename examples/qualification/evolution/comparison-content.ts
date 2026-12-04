import {BoundedExpressionElement,InteractionElement,StandardWorkflowSession} from '@kaicreator/domain-harness';
import type {ExecutionFlowSnapshot,StandardWorkflowOutcome} from '@kaicreator/domain-harness';
import {runCatalogReasoning} from '../../native-domain-app/combined/catalog-reasoning.js';
import {openCatalogDemo,demoRevision} from '../../native-domain-app/combined/catalog-demo-environment.js';
import {CandidateAssets} from './candidate.js';
import type {Asset} from './candidate.js';
import {asRecord,demand,ok} from './asset-business.js';
import {evidenceDigest} from '../source-evidence/decision-feedback.js';
type Env=Awaited<ReturnType<typeof openCatalogDemo>>;
type Outcome<T>=StandardWorkflowOutcome<T>;
type ComparisonInput=Readonly<{initialQuantity:number;revisedQuantity:number;budgetCents:number}>;
const fields=['initialCents','revisedCents','increaseCents','remainingCents','withinBudget'] as const;
type Field=typeof fields[number];
type Report=Readonly<{initialCents:number;revisedCents:number;increaseCents:number;remainingCents:number;withinBudget:boolean}>;
export type ComparisonContent={readonly kind:'baseline'|'generated';readonly formulas?:Readonly<Record<Field,string>>};
const rootContract='catalog-quote-comparison/v1';
export function comparisonAsset(revision:string,sourceRef:string,content:ComparisonContent):Asset<ComparisonContent>{
  return {id:'quote-comparison-report',revision,rootContract,sourceRef,content};
}
export const comparisonStore=(dir:string)=>new CandidateAssets<ComparisonContent>(dir,rootContract);
export function generatedComparison(v:unknown):ComparisonContent|undefined{
  const r=asRecord(v),f=asRecord(r?.fields);
  if(!r||Object.keys(r).length!==1||!f||Object.keys(f).length!==fields.length)return undefined;
  const pairs=fields.map(k=>[k,typeof f[k]==='object'&&f[k]!==null?JSON.stringify(f[k]):''] as const);
  if(pairs.some(([,v])=>!v||Buffer.byteLength(v)>4096))return undefined;
  return {kind:'generated',formulas:Object.fromEntries(pairs) as Record<Field,string>};
}
const reject=(code:string):Outcome<never>=>({status:'REJECT',reason:{code,message:code}});
export async function comparisonFacts(env:Env,input:ComparisonInput){
  let flow:ExecutionFlowSnapshot|undefined;
  const initialRequest=demand(input.initialQuantity,input.budgetCents),revisedRequest=demand(input.revisedQuantity,input.budgetCents);
  const out=await runCatalogReasoning(env.catalog,initialRequest,{previewIntent:'preview',topology:'fixed',current:()=>true,executionFlow:v=>{flow=v;},
    interaction:new InteractionElement({onPrompt:(p,i)=>{i.submit({intentId:p.intentId,revision:p.revision,decisionKey:p.decisionKey,action:'submit',values:{quantity:input.revisedQuantity}});}})});
  if(out.status!=='COMPLETE')return out;
  const initialGuard=env.catalog.verifyCurrent(initialRequest,out.value.initial),revisedGuard=env.catalog.verifyCurrent(revisedRequest,out.value.final);
  if(initialGuard.status!=='COMPLETE'||revisedGuard.status!=='COMPLETE'||!flow||flow.status!=='complete')return reject('COMPARISON_FACTS_NOT_CURRENT');
  return ok({input,initial:initialGuard.value,revised:revisedGuard.value,initialGuard:initialGuard.status,revisedGuard:revisedGuard.status,flow,revision:demoRevision});
}
export async function consumeComparison(env:Env,store:CandidateAssets<ComparisonContent>,ref:string,input:ComparisonInput){
  const facts=await comparisonFacts(env,input);
  if(facts.status!=='COMPLETE')return facts;
  return new StandardWorkflowSession({maxCalls:2,maxSteps:4,maxDepth:0}).run(async root=>{
    const loaded=await root.invoke(()=>store.read(ref));if(loaded.status!=='COMPLETE')return loaded;
    return root.invokeOutcome(()=>{
      const c=loaded.value.content;
      const f=facts.value;
      if(c.kind==='baseline')return ok({sourceRef:ref,facts:f,report:null as Report|null,runId:root.runId,scopeId:root.scopeId});
      if(!c.formulas)return reject('COMPARISON_FORMULAS_MISSING');
      const current=JSON.stringify({initial:{totalCents:f.initial.totalCents,quantity:f.initial.quantity},revised:{totalCents:f.revised.totalCents,quantity:f.revised.quantity},budgetCents:input.budgetCents});
      let values:Record<string,unknown>;
      try{const evaluator=new BoundedExpressionElement();values=Object.fromEntries(fields.map(k=>[k,evaluator.evaluate(c.formulas![k],current)]));}
      catch{return reject('COMPARISON_EXPRESSION_INVALID');}
      const initial=f.initial.totalCents,revised=f.revised.totalCents;
      const expected:Report={initialCents:initial,revisedCents:revised,increaseCents:revised-initial,remainingCents:input.budgetCents-revised,withinBudget:revised<=input.budgetCents};
      if(!fields.every(k=>values[k]===expected[k]))return reject('COMPARISON_REPORT_UNVERIFIED');
      return ok({sourceRef:ref,facts:f,report:values as Report|null,runId:root.runId,scopeId:root.scopeId});
    });
  });
}
export async function verifyComparison(env:Env,store:CandidateAssets<ComparisonContent>,asset:Asset<ComparisonContent>,input:ComparisonInput,observe:(v:unknown)=>void){
  const ref=await store.store(asset);
  const out=await consumeComparison(env,store,ref,input);
  if(out.status!=='COMPLETE')return out;
  // Bind actual source, independently rechecked facts and outcome, not a naked hash of a claim.
  const source=out.value;
  const validationRef='comparison-validation/'+evidenceDigest(source);
  observe({source,validationRef});
  return ok({validationRef});
}
