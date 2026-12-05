import {BoundedExpressionElement,StandardWorkflowSession} from '@kaicreator/domain-harness';
import type {StandardWorkflowOutcome} from '@kaicreator/domain-harness';
import type {BookRequest,Plan} from '../../native-domain-app/combined/book-catalog.js';
import {openCatalogDemo,demoIsbn,demoRevision} from '../../native-domain-app/combined/catalog-demo-environment.js';
import {CandidateAssets} from './candidate.js';
import type {Asset,Selection} from './candidate.js';
import {evidenceDigest} from '../source-evidence/decision-feedback.js';
type Env=Awaited<ReturnType<typeof openCatalogDemo>>;
type Outcome<T>=StandardWorkflowOutcome<T>;
export const ok=<T>(value:T):Outcome<T>=>({status:'COMPLETE',value});
const reject=(code:string):Outcome<never>=>({status:'REJECT',reason:{code,message:code}});
const unknown=(code:string):Outcome<never>=>({status:'UNKNOWN',reason:{code,message:code}});
const expr=new BoundedExpressionElement();
export const asRecord=(v:unknown):Record<string,unknown>|undefined=>v!==null&&typeof v==='object'&&!Array.isArray(v)?v as Record<string,unknown>:undefined;
export type Demand=Required<BookRequest>;
export const demand=(quantity:number,budgetCents:number):Demand=>({isbn:demoIsbn,revision:demoRevision,quantity,budgetCents});
const fact=(env:Env)=>env.database.select<{price:number}>('SELECT price FROM books WHERE tenant=? AND revision=? AND isbn=?',['shop-a',demoRevision,demoIsbn],2);
const setPrice=(env:Env,p:number)=>env.database.transaction(tx=>tx.run('UPDATE books SET price=? WHERE tenant=? AND revision=? AND isbn=?',[p,'shop-a',demoRevision,demoIsbn]));
const managed=()=>new StandardWorkflowSession({maxCalls:10,maxSteps:20,maxDepth:2});
export type QuoteRow=Readonly<{runId:string;scopeId:string;input:Demand;terminal:Outcome<Plan>;guard:Outcome<Plan>|null;facts:readonly {price:number}[]}>;
export async function actualQuote(env:Env,input:Demand):Promise<Outcome<QuoteRow>>{
  return managed().run<QuoteRow>(async root=>{
    const planned=await env.catalog.planIn(root,input);
    if(planned.status!=='COMPLETE')return ok({runId:root.runId,scopeId:root.scopeId,input,terminal:planned,guard:null,facts:fact(env)});
    const verified=await root.invokeOutcome(()=>env.catalog.verifyCurrent(input,planned.value));
    return ok({runId:root.runId,scopeId:root.scopeId,input,terminal:planned,guard:verified,facts:fact(env)});
  });
}
export type QuoteWitness=Awaited<ReturnType<typeof actualQuote>>;
export function quoteCheck(row:QuoteRow,unit:number):boolean{
  const total=unit*row.input.quantity;
  if(total>row.input.budgetCents)return row.terminal.status==='REJECT'&&row.terminal.reason.code==='BOOK_OVER_BUDGET';
  return row.terminal.status==='COMPLETE'&&row.terminal.value.totalCents===total&&row.guard?.status==='COMPLETE';
}
export async function observedQuotes(env:Env,inputs:readonly Demand[]):Promise<QuoteRow[]>{
  const rows:QuoteRow[]=[];
  for(const input of inputs){
    const result=await actualQuote(env,input);
    if(result.status!=='COMPLETE')throw Error('QUOTE_WITNESS_UNAVAILABLE');
    rows.push(result.value);
  }
  return rows;
}
export type BudgetContent={readonly kind:'native'|'generated';readonly formula?:string};
export type BudgetResult={readonly quote:Plan;readonly remainingCents:number;readonly sourceRef:string};
const budgetRoot='catalog-budget-guidance/v1';
export function budgetAsset(revision:string,sourceRef:string,content:BudgetContent):Asset<BudgetContent>{
  return {id:'remaining-budget-content',revision,sourceRef,rootContract:budgetRoot,content};
}
export function budgetStore(dir:string){return new CandidateAssets<BudgetContent>(dir,budgetRoot);}
export function generatedBudget(value:unknown):BudgetContent|undefined{
  const r=asRecord(value);if(!r||Object.keys(r).length!==1||!r.expression||typeof r.expression!=='object')return undefined;
  const formula=JSON.stringify(r.expression);
  if(Buffer.byteLength(formula)>4096)return undefined;
  return {kind:'generated',formula};
}
/** New content is a reusable calculation over current facts, not a cached quote.
 * Baseline uses current quote total; generated content consumes price/quantity/budget.
 */
export async function consumeBudget(env:Env,assets:CandidateAssets<BudgetContent>,ref:string,input:Demand):Promise<Outcome<BudgetResult>>{
  return managed().run(async root=>{
    const loaded=await root.invoke(()=>assets.read(ref));if(loaded.status!=='COMPLETE')return loaded;
    const planned=await env.catalog.planIn(root,input);if(planned.status!=='COMPLETE')return planned;
    return root.invokeOutcome(()=>{
      const verified=env.catalog.verifyCurrent(input,planned.value);
      if(verified.status!=='COMPLETE')return verified;
      const rows=fact(env);
      if(rows.length!==1||!Number.isSafeInteger(rows[0]!.price))return unknown('PRICE_SOURCE_UNAVAILABLE');
      const content=loaded.value.content,expected=input.budgetCents-verified.value.totalCents;
      let actual:unknown;
      try{actual=content.kind==='native'?expected:content.kind==='generated'&&content.formula?
        expr.evaluate(content.formula,JSON.stringify({unitPriceCents:rows[0]!.price,quantity:input.quantity,budgetCents:input.budgetCents})):undefined;}
      catch{return reject('GENERATED_CONTENT_INVALID');}
      if(typeof actual!=='number'||!Number.isSafeInteger(actual)||actual!==expected||expected<0)return reject('GENERATED_CONTENT_NOT_VERIFIED');
      return ok({quote:verified.value,remainingCents:actual,sourceRef:ref});
    });
  });
}
export async function verifyBudget(env:Env,assets:CandidateAssets<BudgetContent>,asset:Asset<BudgetContent>,inputs:readonly Demand[],observe?:(source:unknown)=>void){
  const ref=await assets.store(asset),outcomes=[];
  for(const input of inputs){
    const out=await consumeBudget(env,assets,ref,input);
    if(out.status!=='COMPLETE')return out;
    outcomes.push({input,output:out.value});
  }
  const source={ref,outcomes};
  const validationRef='budget-validation/'+evidenceDigest(source);
  observe?.({validationRef,source});
  return ok({validationRef});
}
export type PriceContent={readonly isbn:string;readonly unitCents:number;readonly priceSource:string};
const priceRoot='catalog-price-knowledge/v1';
export function priceAsset(revision:string,sourceRef:string,unitCents:number,priceSource:string):Asset<PriceContent>{
  return {id:'catalog-price/'+demoIsbn,revision,rootContract:priceRoot,sourceRef,content:{isbn:demoIsbn,unitCents,priceSource}};
}
export function priceStore(dir:string){return new CandidateAssets<PriceContent>(dir,priceRoot);}
/** The existing Catalog verifier is unchanged. Each candidate is evaluated in its own isolated actual SQLite Consumer. */
export async function evaluatePrice(asset:Asset<PriceContent>,inputs:readonly Demand[]){
  const env=await openCatalogDemo();
  try{
    const c=asset.content;
    if(c.isbn!==demoIsbn||!Number.isSafeInteger(c.unitCents)||c.unitCents<0)throw Error('PRICE_ASSET_INVALID');
    setPrice(env,c.unitCents);
    const rows=await observedQuotes(env,inputs);
    const effects=env.owner.inspect('shop-a','book-a');
    return {asset,rows,effects};
  }finally{await env.close();}
}
export async function verifyPrice(asset:Asset<PriceContent>,inputs:readonly Demand[],authority:Readonly<{unitCents:number;sourceRef:string}>,observe?:(source:unknown)=>void){
  const evaluated=await evaluatePrice(asset,inputs);
  if(asset.content.priceSource!==authority.sourceRef||evaluated.rows.some(row=>!quoteCheck(row,authority.unitCents)))return reject('PRICE_KNOWLEDGE_NOT_VERIFIED');
  const validationRef='price-validation/'+evidenceDigest(evaluated);
  observe?.({validationRef,source:evaluated});
  return ok({validationRef});
}
export function selected(out:Outcome<Selection>):Selection{
  if(out.status!=='COMPLETE')throw Error('ASSET_SELECTION_'+out.status);
  return out.value;
}
