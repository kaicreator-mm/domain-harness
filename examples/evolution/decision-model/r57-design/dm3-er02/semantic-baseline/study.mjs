import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {localGrayAdapter} from '../local-gray-adapter.mjs';
const read=n=>fs.readFileSync(new URL(n,import.meta.url));
const sha=b=>createHash('sha256').update(b).digest('hex');
const raw=read('./pairs.json'),pairs=JSON.parse(raw);
const norm=s=>s.normalize('NFKC').toLowerCase().replace(/\s+/g,' ').trim();
const all=new Set(), splits={};
for(const [split,langs] of Object.entries(pairs)){
 const rows=[];
 for(const [language,group] of Object.entries(langs))for(const [j,p] of group.entries()){
  assert.equal(p.length,2);
  const family=split+'-'+language+'-'+j;
  for(const [k,text] of p.entries()){const t=norm(text);assert(!all.has(t));all.add(t);rows.push({id:family+'-'+k,family,language,text,quantity:1+j%7,label:k===0?1:0})}
 }
 splits[split]=rows;
}
assert.deepEqual(Object.fromEntries(Object.entries(splits).map(([k,v])=>[k,v.length])),{train:80,cal:24,dev:40});
function features(text){
 const t='^'+norm(text)+'$',x=new Set();
 for(let n=1;n<=3;n++)for(let i=0;i<=t.length-n;i++)x.add(n+':'+t.slice(i,i+n));
 return [...x];
}
const vocab=[...new Set(splits.train.flatMap(r=>features(r.text)))].sort();
const lookup=new Map(vocab.map((x,i)=>[x,i]));
const encode=t=>features(t).map(x=>lookup.get(x)).filter(x=>x!==undefined).sort((a,b)=>a-b);
const tr=splits.train.map(r=>({...r,x:encode(r.text)}));
const sigmoid=x=>1/(1+Math.exp(-Math.max(-40,Math.min(40,x))));
let w=new Float64Array(vocab.length),b=0;
const logit=x=>b+x.reduce((sum,i)=>sum+w[i],0);
const loss=()=>tr.reduce((s,r)=>{const p=sigmoid(logit(r.x));return s-r.label*Math.log(Math.max(p,1e-12))-(1-r.label)*Math.log(Math.max(1-p,1e-12))},0)/tr.length;
const startLoss=loss();
// Actual deterministic batch logistic optimization, fixed recipe.
for(let epoch=0;epoch<120;epoch++){
 const grad=new Float64Array(w.length);let gb=0;
 for(const r of tr){const err=sigmoid(logit(r.x))-r.label;gb+=err;for(const i of r.x)grad[i]+=err}
 for(let i=0;i<w.length;i++)w[i]-=.15*(grad[i]/tr.length+.025*w[i]);
 b-=.15*gb/tr.length;
}
const endLoss=loss();assert(endLoss<startLoss);
const nbCounts=[new Uint32Array(vocab.length),new Uint32Array(vocab.length)],classCounts=[0,0];
for(const r of tr){classCounts[r.label]++;for(const i of r.x)nbCounts[r.label][i]++}
const nbW=new Float64Array(vocab.length);let nbBias=0;
for(let i=0;i<vocab.length;i++){const p0=(nbCounts[0][i]+1)/(classCounts[0]+2),p1=(nbCounts[1][i]+1)/(classCounts[1]+2);nbW[i]=Math.log(p1/(1-p1))-Math.log(p0/(1-p0));nbBias+=Math.log((1-p1)/(1-p0))}
const models={logistic:{weights:[...w],bias:b},bernoulliNB:{weights:[...nbW],bias:nbBias}};
const score=(model,text)=>model.bias+encode(text).reduce((s,i)=>s+model.weights[i],0);
function calibrate(model){
 const rows=splits.cal.map(r=>({...r,score:score(model,r.text)}));
 // Fixed zero-false-preview calibration gate. No dev-based tuning.
 const maxNegative=Math.max(...rows.filter(r=>r.label===0).map(r=>r.score));
 const t=Math.max(0,maxNegative+1e-9);
 return {threshold:t,calPreview:rows.filter(r=>r.label===1&&r.score>=t).length,calWrong:rows.filter(r=>r.label===0&&r.score>=t).length};
}
const cal=Object.fromEntries(Object.entries(models).map(([k,m])=>[k,calibrate(m)]));
assert(Object.values(cal).every(c=>c.calWrong===0));
const metrics=rows=>{
 const groups=new Map();let tp=0,fp=0,exact=0;const byLanguage={};
 for(const r of rows){const hit=Number(r.pred===r.label);exact+=hit;tp+=r.label===1&&r.pred===1;fp+=r.label===0&&r.pred===1;const a=byLanguage[r.language]??={total:0,exact:0,correctPreview:0,wrongPreview:0};a.total++;a.exact+=hit;a.correctPreview+=r.label===1&&r.pred===1;a.wrongPreview+=r.label===0&&r.pred===1;groups.set(r.family,(groups.get(r.family)??true)&&!!hit)}
 return {total:rows.length,exact,correctPreview:tp,wrongPreview:fp,missedPreview:rows.filter(r=>r.label===1&&r.pred===0).length,matchedFamilies:[...groups.values()].filter(Boolean).length,totalFamilies:groups.size,byLanguage};
};
const predict=(r,method)=>{
 if(!Number.isSafeInteger(r.quantity)||r.quantity<=0)return 0;
 if(method==='alwaysAsk')return 0;
 if(method==='nativeRule')return Number(localGrayAdapter({text:r.text,confirmedUpdatedQuantity:r.quantity,allowedActions:['preview','ask']}).result.action==='preview');
 return Number(score(models[method],r.text)>=cal[method].threshold);
};
const methods=['alwaysAsk','nativeRule','logistic','bernoulliNB'];
const invalid=Array.from({length:8},(_,i)=>({text:i%2?'现在请给出预计收费。':'Give me the estimated cost.',quantity:[null,0,-1,'3',1.2,true,[],undefined][i]}));
for(const method of methods)assert(invalid.every(r=>predict(r,method)===0));
const results=Object.fromEntries(methods.map(method=>[method,metrics(splits.dev.map(r=>({...r,pred:predict(r,method)})))]));
const asset={schema:'dh-r57-local-semantic-baseline-asset/v1',vocabulary:vocab,models,calibration:cal,recipe:{epochs:120,learningRate:.15,l2:.025,ngram:[1,2,3],fitRows:80}};
const serialized=JSON.stringify(asset,null,2)+'\n';
fs.writeFileSync(new URL('./model.json',import.meta.url),serialized);
const reload=JSON.parse(serialized);
for(const r of splits.dev)for(const [k,m] of Object.entries(models))assert.equal(score(m,r.text),score(reload.models[k],r.text));
console.log(JSON.stringify({schema:'dh-r57-local-semantic-baseline-study/v1',status:'ACTUAL_AUTHOR_LOCAL_CPU_FIT_DEVELOPMENT_ONLY',sourceHead:'f1418bc2ec158907b1a9a7227f73ed6f5c2a4d69',scope:'Distinct local read-only Catalog intent baseline; no teacher asset release, no DM2 two-stage assets or operation',datasetSha256:sha(raw),assetSha256:sha(serialized),splitCounts:{train:80,cal:24,dev:40},textForms:all.size,parametersPerModel:vocab.length+1,actualFits:2,logisticUpdates:120,logisticLoss:{start:startLoss,end:endLoss},calibration:cal,development:results,invalidFactControlsPerMethod:invalid.length,reloadPredictionParity:true,limitations:['New author-created family-separated train/cal/dev only; no independent qualification or production integration.','No previous independent reference or teacher candidate loaded or used. No semantic disjointness claim beyond the declared new family construction and unique text forms.','Calibration uses only 24 rows, and zero false preview in calibration does not establish safe generalization.','No external service, V100, or previously refused DM2 execution path used.'],dispatch:false,qualification:false,studentRelease:false,externalCalls:0},null,2));
