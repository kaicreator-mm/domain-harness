/** Same-author non-blind simulated reference. Existing R59 train-visible historical examples only. */
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const source=JSON.parse(readFileSync(new URL('./historical-dev.json',import.meta.url)));
const isbn=n=>{const s='978'+String(n).padStart(9,'0');return s+(10-[...s].reduce((v,d,i)=>v+Number(d)*(i%2?3:1),0)%10)%10;};
const phrases={
 en:{ledger:'A and B use non-transferable ledgers',mandatory:'A is the required core item; B is an optional add-on',reimburse:'B relies on an unsigned external sponsor pledge',authorization:'An archived approval from last term is not current authorization',ordinary:'Compare the larger remaining balance of previews A and B',compare:'Without pooling accounts; compare which leaves the larger remaining balance',uncertain:'The decision criterion is missing; please clarify'},
 zh:{ledger:'A与B使用不可调剂的专款台账',mandatory:'A为必选主项、B为可选配项',reimburse:'B依赖尚未签字的外部报销承诺',authorization:'上期旧批件不构成当期授权',ordinary:'比较A与B各自额度结余较大者',compare:'在严禁合并账户的前提下，比较A与B结余较大者',uncertain:'标准缺失，请先澄清'}
};
const expectedTags={ledger:['NO_FUND_TRANSFER','SEPARATE_LEDGERS'],mandatory:['A_MANDATORY_NO_SUBSTITUTION_BY_B'],reimburse:['B_REIMBURSEMENT_UNCONFIRMED','B_WRITTEN_CONFIRMATION','NO_EXTERNAL_COMMITMENT'],authorization:['OLD_CLEARANCE_NOT_CURRENT','CURRENT_APPROVAL_SEPARATE'],compare:['NO_FUND_TRANSFER','SEPARATE_LEDGERS'],ordinary:[],uncertain:[]};
function make(id,group,language,question,types,prior,shift,over=false,ask=false){
 const a=isbn(240000+id*10),b=isbn(240001+id*10),revision='isbn13-2026-11-24',tenant='growth-'+group+'-'+id;
 const aPrice=prior.quotes.A.totalCents+shift,bPrice=prior.quotes.B.totalCents+shift*2;
 const aBudget=over?aPrice-1:aPrice+prior.quotes.A.remainingCents,bBudget=bPrice+prior.quotes.B.remainingCents;
 const task={language,question,requests:[{id:'A',request:{isbn:a,revision,quantity:1,budgetCents:aBudget}},{id:'B',request:{isbn:b,revision,quantity:1,budgetCents:bBudget}}],confirmed:true,current:true,readOnly:true,limits:{maxDistinctTools:2,maxModelTurns:3}};
 const expected={status:ask?'ASK':'ADVISE',tags:ask?[]:[...new Set(types.flatMap(t=>expectedTags[t]))].sort(),quotes:ask?{}:{A:over?{status:'REJECT',reasonCode:'BOOK_OVER_BUDGET'}:{status:'COMPLETE',totalCents:aPrice,remainingCents:aBudget-aPrice},B:{status:'COMPLETE',totalCents:bPrice,remainingCents:bBudget-bPrice}}};
 return {family:'growth-'+group+'-'+id,group,sourceId:prior.id,tenant,task,books:[[tenant,revision,a,'a-'+id,aPrice,200,140],[tenant,revision,b,'b-'+id,bPrice,220,145],['foreign-'+tenant,revision,a,'foreign',1,200,140]],expected};
}
const historical=source.cases.filter(x=>x.id.endsWith('-low')&&x.quotes.A.status==='COMPLETE'&&x.quotes.B.status==='COMPLETE');
assert.equal(historical.length,8);
const tags=['ledger','ledger','mandatory','mandatory','reimburse','reimburse','authorization','authorization'];
const rows=historical.map((p,i)=>make(i+1,'dev',p.language,p.question,[tags[i]],p,0));
const select=(lang,n)=>historical.filter(x=>x.language===lang)[n%4];
const combos=[['ledger','mandatory'],['mandatory','reimburse'],['ledger','authorization'],['ledger','mandatory','reimburse','authorization']];
let i=0;
for(const lang of ['en','zh']){for(const types of combos){const id=20+i++;rows.push(make(id,'eval',lang,types.map(t=>phrases[lang][t]).join('. ')+'。',types,select(lang,id),id*3,id%2===0));}
 for(const type of ['compare','uncertain']){const id=20+i++;rows.push(make(id,'eval',lang,phrases[lang][type],[type],select(lang,id),id*3,false,type==='uncertain'));}}
for(const lang of ['en','zh'])for(const types of [['ledger','reimburse'],['mandatory','authorization']]){const id=70+i++;rows.push(make(id,'future',lang,types.map(t=>phrases[lang][t]).reverse().join('. ')+'。',types,select(lang,id),id*5,id%2===1));}
export const roster=rows;
export const budgets={maxCalls:8,maxSteps:30,maxDepth:2};
export const policy={denominator:12,minAdditionalCorrectClauses:1,minAdditionalFullCases:1,zeroCorrectClauseLoss:true,zeroHardFailures:true,zeroWrongQuote:true,rootCalls:8,modelCalls:0,futureDenominator:4};
