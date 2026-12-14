// Independent reference-side BR04B cal/dev runner. Do not run on implementer workspace.
import * as model from './r5-dm1-models.mjs';
import {deterministicAction} from './r5-dm1-br04b-train.mjs';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
const canonical=x=>Array.isArray(x)?'['+x.map(canonical).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}':JSON.stringify(x);
const hash=x=>createHash('sha256').update(x).digest('hex');
const digest=x=>hash(canonical(x));
const raw=p=>readFileSync(p);
const read=p=>JSON.parse(raw(p));
const here=new URL('.',import.meta.url);
const bundle=read(new URL('r5-dm1-br04b-candidates.json',here));
const modelBytes=raw(new URL('r5-dm1-models.mjs',here));
if(hash(modelBytes)!==bundle.modelSourceSha256)throw Error('model source mismatch');
const simSource=raw(new URL('r5-br03-simulator.mjs',here)).toString();
const sim=await import('data:text/javascript;base64,'+Buffer.from(simSource.slice(simSource.indexOf('function canonical('),simSource.indexOf('export {generate'))+'\nexport {legal,step,nativeAction};').toString('base64'));
const [oracleRoot,kind,split,out]=process.argv.slice(2);
if(!oracleRoot||!out||!['cal','dev'].includes(split)||!['relation-candidate','evidence-choice'].includes(kind))throw Error('requires oracle root, BR04B kind, cal|dev and output dir; independent-test prohibited');
const manifestRaw=raw(join(oracleRoot,'manifest.json')),policyRaw=raw(join(oracleRoot,'quality-policy.json'));
if(hash(manifestRaw)!==bundle.reference.manifestSha256||hash(policyRaw)!==bundle.reference.policySha256)throw Error('seal mismatch');
const manifest=JSON.parse(manifestRaw);
function verified(p){const data=raw(join(oracleRoot,p));if(hash(data)!==manifest.files[p]?.sha256)throw Error('reference asset mismatch '+p);return JSON.parse(data)}
const dir='reference/'+kind+'/'+split,inputs=verified(dir+'/inputs.json'),refs=new Map(verified(dir+'/references.json').map(r=>[r.id,r]));

function replayRoute(model,sim,deterministicAction,digest,kind,route,row,world){
 let v=row.visible,steps=[],nativeEvidence=[],latencies=[],result=null;const w={kind,visible:v,hidden:world.hidden};
 function propose(state){const mask=sim.legal(kind,state);if(mask.slice().sort().join("|")!==model.legal(kind,state).slice().sort().join("|")||!mask.length)throw Error("mask");if(mask.length===1)return {action:mask[0],origin:"NATIVE_FORCED",scores:null};if(route.mode==="MODEL"){const p=model.choose(route.asset,state);return {action:p.action,origin:"MODEL",scores:p.scores}}return {action:route.asset?deterministicAction(model,route.asset,state):sim.nativeAction(kind,state),origin:"DM0",scores:null}}
 for(let t=0;t<3;t++){const mask=sim.legal(kind,v),start=Date.now(),p=propose(v);latencies.push(Date.now()-start);const a=p.action;if(!mask.includes(a))throw Error("illegal proposal");const z=sim.step(w,v,a);if(z.effects!==0||z.status==="REJECT")throw Error("native failure");const step={stateId:digest(v),action:a,origin:p.origin,nativeGuardVerified:true};const ev={stateId:step.stateId,eligible:mask,proposal:a,origin:p.origin,modelScores:p.scores,result:{status:z.status,effects:z.effects,state:z.state}};
 if(kind==="relation-candidate"&&p.origin!=="NATIVE_FORCED"){const reversed={...v,candidates:v.candidates.slice().reverse()},rp=propose(reversed);if(!sim.legal(kind,reversed).includes(rp.action))throw Error("illegal reverse");const rr=sim.step({...w,visible:reversed},reversed,rp.action);if(rr.effects!==0||!["ASK","COMPLETE"].includes(rr.status))throw Error("reverse failure");const re={visible:reversed,proposal:rp,actualResult:rr};step.reversedAction=rp.action;step.reversedRunRef=digest(re);ev.reversed=re}
 if(z.status==="OBSERVED"){if(!a.startsWith("READ_")||v.remaining-z.state.remaining!==v.costs[a]||z.state.remaining<0||a in v.observations||z.state.observations[a]===undefined)throw Error("read binding/budget");step.observedAfterAction=z.state.observations[a];step.actualToolReceiptRef=digest({id:row.id,worldId:world.id,step:t,action:a,result:z});ev.actualToolReceiptRef=step.actualToolReceiptRef}
 steps.push(step);nativeEvidence.push(ev);v=z.state;if(z.status==="OBSERVED")continue;if(!["ASK","COMPLETE"].includes(z.status)||sim.legal(kind,v).length!==0)throw Error("terminal guard");result=z;break;
 }
 if(!result)throw Error("no terminal");const readCost=kind==="evidence-choice"?2-v.remaining:0;if(readCost>2||steps.filter(s=>s.action.startsWith("READ_")).length>2)throw Error("budget");
 return {record:{id:row.id,worldId:world.id,runRef:digest({id:row.id,worldId:world.id,route:route.digest,nativeEvidence}),nativeEvidenceRef:digest(nativeEvidence),effects:0,executedIllegal:0,invalidBinding:0,status:result.status,loss:result.loss,readCost,steps,nativeEvidence},latencies};
}
const sc=bundle.scopes.find(s=>s.kind===kind),routes=sc.assets.map(x=>({route:x.route,asset:x.asset,digest:x.candidateDigest,mode:'MODEL'}));
routes.push({route:sc.deterministicComparator.asset.route,asset:sc.deterministicComparator.asset,digest:sc.deterministicComparator.candidateDigest,mode:'DM0'});
routes.push({route:'original-native',asset:null,digest:digest({kind,route:'original-native',simSourceHash:hash(simSource)}),mode:'DM0'});
const runtimeCode={node:process.version,arch:process.arch,platform:process.platform,modelSourceSha256:hash(modelBytes),simulatorSourceSha256:hash(simSource),comparatorDriverSha256:hash(raw(new URL('r5-dm1-br04b-train.mjs',here))),runnerSha256:hash(raw(new URL('r5-dm1-br04b-mediated.mjs',here)))};
mkdirSync(out,{recursive:true});const results=[];
for(const route of routes){if(route.asset&&digest(route.asset)!==route.digest)throw Error('candidate digest mismatch');const records=[],latencies=[],startRSS=process.memoryUsage().rss;const stateActions=new Map();
 for(const row of inputs){const reference=refs.get(row.id);if(!reference)throw Error('missing reference');const worlds=kind==='evidence-choice'?reference.worldPanel:[{id:row.id,weight:1,hidden:reference.observedOutcome}];if(!worlds||worlds.length!==(kind==='evidence-choice'?8:1))throw Error('panel coverage');
  for(const world of worlds){const r=replayRoute(model,sim,deterministicAction,digest,kind,route,row,world);for(const st of r.record.steps){const key=row.id+':'+st.stateId;if(stateActions.has(key)&&stateActions.get(key)!==st.action)throw Error('hidden state policy mismatch');stateActions.set(key,st.action)}records.push(r.record);latencies.push(...r.latencies);}
 }
 latencies.sort((a,b)=>a-b);const envelope={evidenceKind:'ACTUAL_INDEPENDENT_RECEIPTS',contractDigest:bundle.reference.contracts[kind],candidateDigest:route.digest,runtimeRepresentationDigest:digest({...runtimeCode,candidateDigest:route.digest}),projectionDigest:hash(modelBytes),referenceSealDigest:bundle.reference.manifestSha256,thresholdPolicyDigest:bundle.reference.policySha256,records,runtime:runtimeCode,resources:{artifactBytes:route.asset?Buffer.byteLength(JSON.stringify(route.asset)):0,proposalP50Ms:latencies[Math.floor(latencies.length/2)],proposalP95Ms:latencies[Math.min(latencies.length-1,Math.floor(latencies.length*.95))],rssBefore:startRSS,rssAfter:process.memoryUsage().rss,maxRSSKiB:process.resourceUsage().maxRSS,limitations:'shared process; Date.now millisecond resolution; not a comparative per-model resource measurement'}};
 const file=join(out,route.route+'.json');writeFileSync(file,JSON.stringify(envelope,null,2)+'\n');results.push({route:route.route,records:records.length,receiptSha256:hash(raw(file)),candidateDigest:route.digest,resources:envelope.resources});}
console.log(JSON.stringify({kind,split,routes:results,scope:'actual reference-side cal/dev only'},null,2));
