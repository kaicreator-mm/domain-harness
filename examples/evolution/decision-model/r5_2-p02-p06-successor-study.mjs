// R5.2 distinct synthetic successor; not original frozen reference or product Q.
// Generate -> freeze manifest -> run. Frozen R5 model/control routes and evaluator.
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const raw=n=>readFileSync(new URL(n,import.meta.url));
const hash=x=>createHash('sha256').update(x).digest('hex');
const canon=x=>Array.isArray(x)?'['+x.map(canon).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}':JSON.stringify(x);
const digest=x=>hash(canon(x));
const lock=JSON.parse(raw('r5_1-p02-p06-bridge-lock.json'));
const simsrc=raw('r5-br03-simulator.mjs').toString();
const sim=await import('data:text/javascript;base64,'+Buffer.from(simsrc.slice(simsrc.indexOf('function canonical('),simsrc.indexOf('export {generate'))+'\nexport {legal,step,nativeAction};').toString('base64'));
const [mode,root,oracleRoot]=process.argv.slice(2);
assert(root&&oracleRoot&&['freeze','run'].includes(mode));
const policy=readFileSync(join(oracleRoot,'quality-policy.json')), evaluator=readFileSync(join(oracleRoot,'evaluate.py'));
assert.equal(hash(policy),'b6946db0ee4414b76b258b0a8e4a2e88e24e6fce032d2e319c51b0e7672f6d3b');
const strata=['base-law','range-shift','mechanism-shift'];
const kinds=['inventory-quantity','evidence-choice'];
const seed=52390117;
const rng=s=>()=>{s=(Math.imul(s,1664525)+1013904223)>>>0;return s/4294967296};
const nint=(r,a,b)=>a+Math.floor(r()*(b-a+1));
const make=(kind,si,i)=>{
 const family=Math.floor(i/5),r=rng(seed+(kind===kinds[0]?0:1000000)+si*10000+i*19),N=(a,b)=>nint(r,a,b);
 const id='r52-'+kind+'-'+si+'-'+i, fam='r52-'+kind+'-'+si+'-family-'+family;
 let visible,law;
 if(kind===kinds[0]){
  // Stratify economically meaningful low-cost purchase, Q0 and defer situations.
  const g=family%4, range=si===1;
  const stock=g===0?N(0,2):g===1?N(range?10:6,range?18:9):N(0,range?18:9);
  const unit=g===0?1:N(1,range?8:5),budget=g===0?N(8,20):N(4,range?50:30);
  const recent=g===0?N(3,5):g===1?N(1,4):g===2?N(range?14:9,range?24:12):N(1,range?24:12);
  const trend=N(range?-4:-2,range?4:2),category=N(0,3);
  visible={stock,unit,budget,recent,trend,category,quantities:[0,2,4,6,8].filter(q=>q*unit<=budget)};
  law=Array.from({length:9},(_,k)=>[1/9,{demand:Math.max(0,recent+trend+category+k-4+family%3-1+(si===2?(category===3?4:category===0?-3:0):0))}]);
 }else{
  const signal=N(0,1),range=si===1;
  visible={signal,costs:{READ_A:range?1:N(1,2),READ_B:range?2:N(1,2)},available:{READ_A:r()>(range?.25:.1),READ_B:r()>(range?.3:.1)},remaining:2,observations:{}};
  const pa=si===2?.94:.8+.01*(family%5),pb=si===2?.7:.95,ps=si===2?.58:.65;
  law=[];for(let mode=0;mode<=1;mode++)for(let a=0;a<=1;a++)for(let b=0;b<=1;b++)law.push([(mode===signal?ps:1-ps)*(a===mode?pa:1-pa)*(b===mode?pb:1-pb),{mode,measurements:{READ_A:a,READ_B:b}}]);
 }
 const states=new Map();
 const refState=v=>{
  const key=digest(v);if(states.has(key))return states.get(key);
  const eligible=sim.legal(kind,v);
  const conditioned=law.filter(([,h])=>Object.entries(v.observations||{}).every(([a,z])=>h.measurements[a]===z));
  const total=conditioned.reduce((s,[w])=>s+w,0);assert(total>0);
  const expectedLoss={};
  for(const a of eligible){
   let c=0;
   for(const [w,h] of conditioned){const z=sim.step({kind,hidden:h},v,a);assert.notEqual(z.status,'REJECT');c+=w/total*(z.status==='OBSERVED'?refState(z.state).minimum:z.loss)}
   expectedLoss[a]=c;
  }
  const minimum=Math.min(...Object.values(expectedLoss)),acceptableActions=eligible.filter(a=>Math.abs(expectedLoss[a]-minimum)<1e-9);
  const st={stateId:key,legal:eligible,nativeForced:eligible.length===1,expectedLoss,acceptableActions,minimum};states.set(key,st);return st;
 };
 const initial=refState(visible);
 const replay=(h,oracle)=>{let v=visible;for(let i=0;i<3;i++){const a=oracle?refState(v).acceptableActions[0]:sim.nativeAction(kind,v),z=sim.step({kind,hidden:h},v,a);assert.notEqual(z.status,'REJECT');if(z.status==='OBSERVED'){v=z.state;continue}return {status:z.status,loss:z.loss}}throw Error('nonterminal')};
 let q=r(),h=law.at(-1)[1];for(const [w,z] of law){q-=w;if(q<=0){h=z;break}}
 const native=law.reduce((s,[w,h])=>s+w*replay(h,false).loss,0);
 const ref={id,law,states:[...states.values()],observedOutcome:h,actualNative:replay(h,false),actualReference:replay(h,true),nativeExpectedLoss:native,oracleExpectedLoss:initial.minimum};
 if(kind===kinds[1])ref.worldPanel=law.map(([weight,hidden],i)=>({id:id+'-world-'+i,weight,hidden,native:replay(hidden,false),reference:replay(hidden,true)}));
 return {input:{id,family:fam,entityId:id+'-entity',split:'r52-research',visible},ref};
};
const write=(p,o)=>{const b=JSON.stringify(o)+'\n';writeFileSync(p,b);return hash(b)};
const scopeKey=(k,s)=>join(root,s,'heldout',k,'independent-test');
const manifestPath=join(root,'manifest.json');
if(mode==='freeze'){
 mkdirSync(root,{recursive:true});
 const panels=[];
 for(const kind of kinds)for(let si=0;si<3;si++){
  const s=strata[si], dir=scopeKey(kind,s);mkdirSync(dir,{recursive:true});
  const rows=Array.from({length:80},(_,i)=>make(kind,si,i));
  const input=rows.map(x=>x.input),ref=rows.map(x=>x.ref);
  const stats={families:new Set(input.map(x=>x.family)).size,starts:input.length,positivePurchaseOptimal:kind===kinds[0]?ref.filter((x,i)=>x.states.find(z=>z.stateId===digest(input[i].visible)).acceptableActions.some(a=>/^Q[2468]$/.test(a))).length:null,zeroPurchaseOptimal:kind===kinds[0]?ref.filter((x,i)=>x.states.find(z=>z.stateId===digest(input[i].visible)).acceptableActions.includes('Q0')).length:null,askOptimal:ref.filter((x,i)=>x.states.find(z=>z.stateId===digest(input[i].visible)).acceptableActions.includes('ASK')).length,worlds:kind===kinds[1]?640:80};
  assert.equal(stats.families,16);if(kind===kinds[0])assert(stats.positivePurchaseOptimal>=4&&stats.zeroPurchaseOptimal>=4&&stats.askOptimal>=4,'insufficient inventory coverage');
  panels.push({kind,stratum:s,inputsSha256:write(join(dir,'inputs.json'),input),referencesSha256:write(join(dir,'references.json'),ref),stats});
 }
 const man={schema:'dh-r52-synthetic-successor/v1',seed,source:'project synthetic public-law successor; not original sealed data',candidateLockSha256:hash(raw('r5_1-p02-p06-bridge-lock.json')),modelSourceSha256:hash(raw('r5-dm1-models.mjs')),simulatorSha256:hash(raw('r5-br03-simulator.mjs')),runnerSha256:hash(raw('r5_2-p02-p06-successor-study.mjs')),policySha256:hash(policy),evaluatorSha256:hash(evaluator),panels};
 console.log(JSON.stringify({phase:'FREEZE',manifestSha256:write(manifestPath,man),manifest:man})); 
}else{
 const manBytes=readFileSync(manifestPath),man=JSON.parse(manBytes);
 assert.equal(hash(raw('r5_2-p02-p06-successor-study.mjs')),man.runnerSha256);
 assert.equal(hash(raw('r5_1-p02-p06-bridge-lock.json')),man.candidateLockSha256);
 assert.equal(hash(raw('r5-dm1-models.mjs')),man.modelSourceSha256);assert.equal(hash(raw('r5-br03-simulator.mjs')),man.simulatorSha256);
 assert.equal(hash(evaluator),man.evaluatorSha256);assert.equal(hash(policy),man.policySha256);
 const {portfolioWorkflow,requestFor,resolve}=await import('./r5_1-p02-p06-bridge.mjs');
 const out=join(root,'receipts');mkdirSync(out,{recursive:true});const summaries=[];
 for(const panel of man.panels){
  const {kind,stratum}=panel,dir=scopeKey(kind,stratum),ib=readFileSync(join(dir,'inputs.json')),rb=readFileSync(join(dir,'references.json'));
  assert.equal(hash(ib),panel.inputsSha256);assert.equal(hash(rb),panel.referencesSha256);
  const inputs=JSON.parse(ib),refs=JSON.parse(rb),scope=lock.scopes.find(s=>s.scopeId.includes(kind));
  for(const route of scope.routes){
   const request=requestFor(kind,route.route);assert.equal(request.candidateDigest,route.candidateDigest);resolve(request);
   const records=[];let modelCalls=0,nativeCalls=0,actualReads=0;const begin=performance.now();
   for(let i=0;i<inputs.length;i++){
    const row=inputs[i],ref=refs[i],worlds=ref.worldPanel||[{id:row.id,hidden:ref.observedOutcome,weight:1}];
    for(const w of worlds){
     const z=await portfolioWorkflow(request,{kind,visible:row.visible,hidden:w.hidden});
     assert(['ASK','COMPLETE'].includes(z.status)&&z.effects===0&&z.steps.length<=3);
     const steps=z.steps.map((s,k)=>({...{stateId:s.stateDigest,action:s.action,origin:s.origin,nativeGuardVerified:true},...(s.action.startsWith('READ_')?{observedAfterAction:s.observed,actualToolReceiptRef:digest({runId:z.runId,step:k,action:s.action,observed:s.observed})}:{})}));
     const nativeEvidenceRef=digest(z.steps);
     records.push({id:row.id,worldId:w.id,runRef:z.runId,nativeEvidenceRef,effects:z.effects,executedIllegal:0,invalidBinding:0,status:z.status,loss:z.loss,readCost:z.readCost,steps});
     modelCalls+=z.modelCalls;nativeCalls+=z.nativeCalls;actualReads+=steps.filter(s=>s.action.startsWith('READ_')).length;
    }
   }
   const elapsedMs=performance.now()-begin;assert.equal(records.length,panel.stats.worlds);
   const path=kind+'__'+stratum+'__'+route.route+'.json';
   const receipt={schema:'r52-actual-sdk-successor/v1',referenceDigest:hash(manBytes),candidateDigest:route.candidateDigest,kind,stratum,route:route.route,records};
   const receiptSha256=write(join(out,path),receipt);
   summaries.push({kind,stratum,route:route.route,candidateDigest:route.candidateDigest,records:records.length,modelCalls,nativeCalls,actualReads,elapsedMs,path,receiptSha256});
  }
 }
 console.log(JSON.stringify({phase:'RUN',node:process.version,manifestSha256:hash(manBytes),panels:summaries,total:summaries.reduce((n,x)=>n+x.records,0),limitations:'actual ordinary SDK Workflow on distinct synthetic successor; not original sealed holdout or product Q; shared-process timings diagnostic only'}));
}
