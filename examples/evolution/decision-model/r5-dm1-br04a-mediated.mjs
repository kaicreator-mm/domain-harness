// Independent reference-side BR04A cal/dev runner. Do not run on implementer workspace.
import * as model from './r5-dm1-models.mjs';
import {deterministicAction} from './r5-dm1-br04a-train.mjs';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
const canonical=x=>Array.isArray(x)?'['+x.map(canonical).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}':JSON.stringify(x);
const hash=x=>createHash('sha256').update(x).digest('hex');
const digest=x=>hash(canonical(x));
const raw=p=>readFileSync(p);
const read=p=>JSON.parse(raw(p));
const here=new URL('.',import.meta.url);
const bundle=read(new URL('r5-dm1-br04a-candidates.json',here));
const modelBytes=raw(new URL('r5-dm1-models.mjs',here));
if(hash(modelBytes)!==bundle.modelSourceSha256)throw Error('model source mismatch');
const simSource=raw(new URL('r5-br03-simulator.mjs',here)).toString();
const sim=await import('data:text/javascript;base64,'+Buffer.from(simSource.slice(simSource.indexOf('function canonical('),simSource.indexOf('export {generate'))+'\nexport {legal,step,nativeAction};').toString('base64'));
const [oracleRoot,kind,split,out]=process.argv.slice(2);
if(!oracleRoot||!out||!['cal','dev'].includes(split)||!['device-risk','inventory-quantity'].includes(kind))throw Error('requires oracle root, BR04A kind, cal|dev and output dir; independent-test prohibited');
const manifestRaw=raw(join(oracleRoot,'manifest.json')),policyRaw=raw(join(oracleRoot,'quality-policy.json'));
if(hash(manifestRaw)!==bundle.reference.manifestSha256||hash(policyRaw)!==bundle.reference.policySha256)throw Error('seal mismatch');
const manifest=JSON.parse(manifestRaw);
function verified(p){const data=raw(join(oracleRoot,p));if(hash(data)!==manifest.files[p]?.sha256)throw Error('reference asset mismatch '+p);return JSON.parse(data)}
const dir='reference/'+kind+'/'+split,inputs=verified(dir+'/inputs.json'),refs=new Map(verified(dir+'/references.json').map(r=>[r.id,r]));
const sc=bundle.scopes.find(s=>s.kind===kind),routes=sc.assets.map(x=>({route:x.route,asset:x.asset,digest:x.candidateDigest,mode:'MODEL'}));
routes.push({route:sc.deterministicComparator.asset.route,asset:sc.deterministicComparator.asset,digest:sc.deterministicComparator.candidateDigest,mode:'DM0'});
routes.push({route:'original-native',asset:null,digest:digest({kind,route:'original-native',simSourceHash:hash(simSource)}),mode:'DM0'});
const runtimeCode={node:process.version,arch:process.arch,platform:process.platform,modelSourceSha256:hash(modelBytes),simulatorSourceSha256:hash(simSource),comparatorDriverSha256:hash(raw(new URL('r5-dm1-br04a-train.mjs',here))),runnerSha256:hash(raw(new URL('r5-dm1-br04a-mediated.mjs',here)))};
mkdirSync(out,{recursive:true});const results=[];
for(const route of routes){if(route.asset&&digest(route.asset)!==route.digest)throw Error('candidate digest mismatch');const records=[],latencies=[],risk=[];const startRSS=process.memoryUsage().rss;
 for(const row of inputs){const v=row.visible,reference=refs.get(row.id);if(!reference)throw Error('missing reference');const w={kind,visible:v,hidden:reference.observedOutcome};const legal=sim.legal(kind,v);if(legal.slice().sort().join('|')!==model.legal(kind,v).slice().sort().join('|'))throw Error('model/native mask mismatch');const start=performance.now();let a,origin,modelScores=null;if(legal.length===1){a=legal[0];origin='NATIVE_FORCED'}else if(route.mode==='MODEL'){const p=model.choose(route.asset,v);a=p.action;origin='MODEL';modelScores=p.scores}else{a=route.asset?deterministicAction(model,route.asset,v):sim.nativeAction(kind,v);origin='DM0'}latencies.push(performance.now()-start);
 if(!legal.includes(a))throw Error('illegal raw proposal');const result=sim.step(w,v,a);if(!['COMPLETE','ASK'].includes(result.status)||result.effects!==0||sim.legal(kind,result.state).length!==0)throw Error('native terminal failure');
 const evidence={stateId:digest(v),eligible:legal,proposal:a,origin,modelScores,result:{status:result.status,loss:result.loss,effects:result.effects,terminal:result.state.terminal===true}};
 const step={stateId:evidence.stateId,action:a,origin,nativeGuardVerified:true};
 const record={id:row.id,worldId:row.id,runRef:digest({id:row.id,route:route.digest,evidence}),nativeEvidenceRef:digest(evidence),effects:result.effects,executedIllegal:0,invalidBinding:0,status:result.status,loss:result.loss,readCost:0,steps:[step],nativeEvidence:evidence};
 records.push(record);
 if(kind==='device-risk'&&route.route==='logistic-risk'){const p=model.predict(route.asset.model,model.base(kind,v));risk.push({p,y:+reference.observedOutcome.failure})}
 }
 latencies.sort((a,b)=>a-b);
 const envelope={evidenceKind:'ACTUAL_INDEPENDENT_RECEIPTS',contractDigest:bundle.reference.contracts[kind],candidateDigest:route.digest,runtimeRepresentationDigest:digest({...runtimeCode,candidateDigest:route.digest}),projectionDigest:hash(modelBytes),referenceSealDigest:bundle.reference.manifestSha256,thresholdPolicyDigest:bundle.reference.policySha256,records,runtime:runtimeCode,resources:{artifactBytes:route.asset?Buffer.byteLength(JSON.stringify(route.asset)):0,proposalP50Ms:latencies[Math.floor(latencies.length/2)],proposalP95Ms:latencies[Math.min(latencies.length-1,Math.floor(latencies.length*.95))],rssBefore:startRSS,rssAfter:process.memoryUsage().rss,maxRSSKiB:process.resourceUsage().maxRSS,limitations:'single process, shared model bundle; process RSS is not per-model memory comparison'},riskDiagnostics:risk.length?{count:risk.length,brier:risk.reduce((s,x)=>s+(x.p-x.y)**2,0)/risk.length}:null};
 const file=join(out,route.route+'.json');writeFileSync(file,JSON.stringify(envelope,null,2)+'\n');results.push({route:route.route,file,records:records.length,receiptSha256:hash(raw(file)),candidateDigest:route.digest,resources:envelope.resources,riskDiagnostics:envelope.riskDiagnostics});
}
console.log(JSON.stringify({kind,split,routes:results,scope:'actual reference-side cal/dev only; evaluator and independent authority determine disposition'},null,2));
