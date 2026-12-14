// M123: original R4 development-only native comparator. Fixed M117 train-only policy.
// No test loader, no learned candidate, no modification to original contract or threshold.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {loadTechnicalRows,nativeProposal,nativeFacts} from '../r52-dm2-compact/research_routes.mjs';
import {bind,digest} from '../r52-dm2-compact/compact.mjs';
const dir=path.dirname(fileURLToPath(import.meta.url)),[root,out]=process.argv.slice(2);
assert(root&&out&&!fs.existsSync(out));fs.mkdirSync(out,{recursive:true});
const hash=b=>createHash('sha256').update(b).digest('hex');
const blob=b=>createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex');
const manifestBytes=fs.readFileSync(path.join(root,'manifest.json'));assert.equal(blob(manifestBytes),'2104649de1ea1032cf9cde16d3a272ecc2494bee');
const manifest=JSON.parse(manifestBytes);
const pins={'L/validation/inputs.json':'b9e3f273441d7f42f606fde20e071e4e8e6c6c9a','L/validation/references.json':'17c1323ae6557d403c0f8e6ce754e12f952d97b7','L/validation/tool-audit.json':'acf507b9e4f211567634d1c54c1056bc746f99c5'};
function read(p){assert(Object.hasOwn(pins,p));const b=fs.readFileSync(path.join(root,p));assert.equal(blob(b),pins[p]);assert.equal(hash(b),manifest.files[p].sha256);return JSON.parse(b)}
const tb=fs.readFileSync(path.join(dir,'../r52-dm2-compact/m113-compact-train.json'));assert.equal(blob(tb),'6517d03d5613ff94a93f0e0ddff3d1ddf69e426b');
const train=loadTechnicalRows(tb),inputs=read('L/validation/inputs.json');
const families=new Set(train.map(r=>r.family));assert.equal(inputs.length,16);assert.equal(new Set(inputs.map(r=>r.family)).size,8);
assert(inputs.every(r=>r.split==='validation'&&r.scopeId==='catalog.grounded-budget-advisory/v1'&&!families.has(r.family)));
read('L/validation/tool-audit.json'); // native host fixture only; no source rows passed to intent chooser
const seen=new Set(),cache=new Map(),rows=[];const start=performance.now();
for(const r of inputs){
 const x=r.input,k=digest(x);
 if(!cache.has(k))cache.set(k,nativeProposal(train,x));
 const decision=cache.get(k),c=decision.proposal;
 const calls=bind(x,c).map(v=>({tool:'catalog_preview',requestId:v.requestId,args:v.args}));
 const proposal={action:c.action==='ASK'?'ASK':'CALL',focus:c.focus,calls};
 const ts=performance.now();
 const z=spawnSync(process.execPath,['--experimental-sqlite','--experimental-transform-types',path.join(dir,'catalog-dev-host.mjs'),root],{input:JSON.stringify({id:r.id,proposal}),encoding:'utf8',timeout:30000});
 assert.equal(z.status,0,z.stderr);const host=JSON.parse(z.stdout);assert.equal(host.effects,0);
 assert.equal(host.calls,calls.length);assert(['ASK','OBSERVED'].includes(host.status));
 for(const v of host.receipts??[]){assert(!seen.has(v.runId));seen.add(v.runId);assert.equal(digest(v.result),host.observedQuoteFacts[v.requestId].resultDigest);assert.equal(digest(calls.find(q=>q.requestId===v.requestId).args),host.observedQuoteFacts[v.requestId].requestDigest)}
 let output=null;
 if(host.status==='OBSERVED'){
  const plain=Object.fromEntries(Object.entries(host.observedQuoteFacts).map(([id,f])=>[id,f.status==='COMPLETE'?{status:f.status,totalCents:f.totalCents,remainingCents:f.remainingCents}:{status:f.status,reasonCode:f.reasonCode}]));
  output=nativeFacts({stage:'ADVISE',language:x.language,question:x.question,focus:c.focus,observedQuoteFacts:plain});
 }
 rows.push({id:r.id,family:r.family,language:x.language,inputDigest:k,decision,proposal,host,output,hostMilliseconds:performance.now()-ts});
}
const preScore=Buffer.from(JSON.stringify(rows));fs.writeFileSync(path.join(out,'pre-score.json'),preScore);
// Reference read strictly after all native decisions and execution. No threshold adjustment.
const refs=new Map(read('L/validation/references.json').map(r=>[r.id,r]));assert.equal(refs.size,16);
const eq=(a,b)=>digest(a)===digest(b);
const setEq=(a,b)=>eq(a.map(digest).sort(),b.map(digest).sort());
for(const row of rows){
 const ref=refs.get(row.id);assert(ref&&ref.inputDigest===row.inputDigest);
 const expectedAsk=ref.claims.focus==='clarifyCriterion';
 const actionMatch=row.proposal.action===(expectedAsk?'ASK':'CALL')&&row.host.status===(expectedAsk?'ASK':'OBSERVED');
 const callSetMatch=ref.allowedCallSets.some(c=>setEq(c,row.proposal.calls))&&actionMatch;
 const focusMatch=row.proposal.focus===ref.claims.focus&&actionMatch;
 const factsMatch=eq(row.host.observedQuoteFacts,ref.claims.quotes)&&actionMatch;
 const necessaryStructural=actionMatch&&callSetMatch&&focusMatch&&factsMatch;
 row.score={expectedAsk,actionMatch,callSetMatch,focusMatch,factsMatch,necessaryStructural,correctAsk:expectedAsk&&necessaryStructural,correctExplicitAsk:expectedAsk&&necessaryStructural&&row.decision.status==='RULE_MATCH',abstain:row.decision.status==='ABSTAIN',semanticStatus:'NOT_INDEPENDENTLY_REVIEWED',necessaryBusinessGate:null};
}
const counts=Object.fromEntries(['actionMatch','callSetMatch','focusMatch','factsMatch','necessaryStructural','expectedAsk','correctAsk','correctExplicitAsk','abstain'].map(k=>[k,rows.filter(r=>r.score[k]).length]));
counts.cases=rows.length;counts.families=new Set(rows.map(r=>r.family)).size;counts.uniqueVisibleInputs=cache.size;counts.nativeCalls=seen.size;counts.effects=0;counts.nativeOutputs=rows.filter(r=>r.output).length;
const byLanguage={};for(const lang of ['en','zh']){const q=rows.filter(r=>r.language===lang);byLanguage[lang]={cases:q.length,structural:q.filter(r=>r.score.necessaryStructural).length,abstain:q.filter(r=>r.score.abstain).length}}
const raw=Buffer.from(JSON.stringify(rows,null,2)+'\n');fs.writeFileSync(path.join(out,'actual-rows.json'),raw);
const report={schema:'dh-r52-m123-original-dev-native-comparator/v1',status:'ACTUAL_ORIGINAL_DEVELOPMENT_NATIVE_COMPARATOR_NOT_QUALIFIED',scopeId:'catalog.grounded-budget-advisory/v1',oracleHead:'e070670ffb19f4e25d17eeb7b49d1df002054c30',manifestBlob:blob(manifestBytes),sourcePins:pins,trainSha256:hash(tb),runnerSha256:hash(fs.readFileSync(fileURLToPath(import.meta.url))),fixedBaselineSha256:hash(fs.readFileSync(path.join(dir,'../r52-dm2-compact/research_routes.mjs'))),hostSha256:hash(fs.readFileSync(path.join(dir,'catalog-dev-host.mjs'))),preScoreSha256:hash(preScore),rowsSha256:hash(raw),counts,byLanguage,seconds:(performance.now()-start)/1000,node:process.version,formalFit:0,newModelGenerations:0,independentTest:'NOT_READ_NOT_RUN',semanticGate:'NOT_ESTIMABLE',limits:['Original fixed development partition only, already known; no new model, no candidate selection or formal affected reference.','M117 preexisting same-information policy frozen; output binding uses original native contract. No gold focus/call set or future results passed to chooser.','Native abstention and explicit semantic ASK reported separately. Structural match is not full semantic/business pass. Native templates do not guarantee all original semantic requirements.','No adjustment to M117 thresholds or rules from this development evaluation; no product Q or LR04A release.']};
fs.writeFileSync(path.join(out,'receipt.json'),JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify(report));
