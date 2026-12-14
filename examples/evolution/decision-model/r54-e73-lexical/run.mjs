import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {loadTechnicalRows,nativeProposal} from '../r52-dm2-compact/research_routes.mjs';
import {fitLexical,decide,exact} from './lexical.mjs';
const [out]=process.argv.slice(2);fs.mkdirSync(out);
const ref=new URL('../r52-dm2-reference/',import.meta.url),trainPath=new URL('../r52-dm2-compact/m113-compact-train.json',import.meta.url);
const hash=b=>createHash('sha256').update(b).digest('hex'),read=p=>fs.readFileSync(new URL(p,ref));
const m=JSON.parse(read('m125-reference-manifest.json'));
function load(name){const b=read(name);assert.equal(hash(b),m.files[name],name);return JSON.parse(b).cases}
const train=loadTechnicalRows(fs.readFileSync(trainPath)),predict=fitLexical(train),margins=[0,.03,.06,.10,.15];
const cal=load('compact-cal-inputs.json'),dev=load('compact-dev-inputs.json');
const families=rs=>new Set(rs.map(r=>r.family));const tf=families(train),cf=families(cal),df=families(dev);
assert.equal(cal.length,24);assert.equal(dev.length,24);assert.equal(cf.size,12);assert.equal(df.size,12);
assert([...cf].every(f=>!tf.has(f)&&!df.has(f))&&[...df].every(f=>!tf.has(f)));
const normalize=q=>q.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,'');
const tq=new Set(train.filter(r=>r.stage==='PROPOSE').map(r=>normalize(r.prompt.question))),cq=new Set(cal.map(r=>normalize(r.task.question)));
assert(cal.every(r=>!tq.has(normalize(r.task.question)))&&dev.every(r=>!tq.has(normalize(r.task.question))&&!cq.has(normalize(r.task.question))));
const prep=cases=>cases.map(r=>({id:r.id,family:r.family,language:r.task.language,task:r.task,ranking:predict(r.task),old:nativeProposal(train,r.task)}));
const calp=prep(cal);
fs.writeFileSync(out+'/cal-prescore.json',JSON.stringify(calp,null,2)+'\n');
const cr=new Map(load('compact-cal-references.json').map(r=>[r.id,r.expectedProposal]));
function summarize(rows,refs){
 const scored=rows.map(r=>{const e=refs.get(r.id);assert(e);return {id:r.id,family:r.family,language:r.language,status:r.decision.status,expectedAsk:e.action==='ASK',exact:exact(r.decision.proposal,e),explicitAsk:e.action==='ASK'&&r.decision.status==='RULE_MATCH'&&exact(r.decision.proposal,e),wrongNonAbstain:r.decision.status==='RULE_MATCH'&&!exact(r.decision.proposal,e),proposal:r.decision.proposal}});
 const stats=ss=>({cases:ss.length,exact:ss.filter(r=>r.exact).length,nonAbstain:ss.filter(r=>r.status==='RULE_MATCH').length,correctNonAbstain:ss.filter(r=>r.status==='RULE_MATCH'&&r.exact).length,wrongNonAbstain:ss.filter(r=>r.wrongNonAbstain).length,expectedAsk:ss.filter(r=>r.expectedAsk).length,explicitAsk:ss.filter(r=>r.explicitAsk).length});
 return {...stats(scored),byLanguage:Object.fromEntries(['en','zh'].map(l=>[l,stats(scored.filter(r=>r.language===l))])),pairConsistent:[...families(scored)].filter(f=>new Set(scored.filter(r=>r.family===f).map(r=>JSON.stringify(r.proposal))).size===1).length,rows:scored};
}
const evaluate=(p,refs,margin)=>summarize(p.map(r=>({...r,decision:decide(r.task,r.ranking,margin)})),refs);
const choices=margins.map(margin=>{const {rows,...s}=evaluate(calp,cr,margin);return {margin,...s,objective:s.correctNonAbstain-2*s.wrongNonAbstain}});
choices.sort((a,b)=>b.objective-a.objective||b.margin-a.margin);
const selected=choices[0].margin;
const freeze={selected,rule:'max correctNonAbstain - 2*wrongNonAbstain; tie greater margin',choices,trainSha256:hash(fs.readFileSync(trainPath))};
fs.writeFileSync(out+'/selection.json',JSON.stringify(freeze,null,2)+'\n');
const dp=prep(dev),prescore=dp.map(r=>({...r,decision:decide(r.task,r.ranking,selected)}));
fs.writeFileSync(out+'/dev-prescore.json',JSON.stringify(prescore,null,2)+'\n');
const dr=new Map(load('compact-dev-references.json').map(r=>[r.id,r.expectedProposal]));
const old=summarize(prescore.map(r=>({...r,decision:r.old})),dr),next=summarize(prescore,dr);
const result={status:'PROPOSAL_ONLY_RESEARCH_DIAGNOSTIC',selected,cal:choices,dev:{old,next},families:{train:tf.size,cal:cf.size,dev:df.size},newSDKCalls:0,newLLMCalls:0,gpuAttempts:0,heldout:'NOT_READ',qualification:'NOT_QUALIFIED'};
fs.writeFileSync(out+'/results.json',JSON.stringify(result,null,2)+'\n');console.log('RESULT '+JSON.stringify(result));
