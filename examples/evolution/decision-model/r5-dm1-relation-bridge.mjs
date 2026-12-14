// Independent reference controller only; cal/dev bridge for the prepared relation SDK adapter.
// No independent test or model refit permitted by this driver.
import {portfolioWorkflow,requestFor} from './r5-dm1-portfolio-workflow.mjs';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {join} from 'node:path';
const [root,split,out,actualPreparationReport]=process.argv.slice(2);
if(!root||!out||!actualPreparationReport||!['cal','dev'].includes(split))throw Error('cal/dev only; actual same-environment target preparation JSON required');
const hash=x=>createHash('sha256').update(x).digest('hex');
const canonical=x=>Array.isArray(x)?'['+x.map(canonical).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}':JSON.stringify(x);
const digest=x=>hash(canonical(x));
const pins=JSON.parse(readFileSync(new URL('r5-dm1-m05b-scope-preparation.json',import.meta.url))),identity=pins.relation.identity;
const stored=JSON.parse(readFileSync(new URL('r5-dm1-target-preparation-receipt.json',import.meta.url))).report;
const report=JSON.parse(readFileSync(actualPreparationReport));
if(report.status!=='ACTUAL_TARGET_CPU_TECHNICAL_PREPARED_NOT_QUALIFIED'||digest(report.target)!==digest(stored.target)||report.relation.identity.runtimeRepresentationDigest!==identity.runtimeRepresentationDigest||report.relation.identity.projectionSchemaAdapterDigest!==identity.projectionSchemaAdapterDigest||report.relation.identity.routeManifestDigest!==identity.routeManifestDigest)throw Error('actual target identity mismatch');
const manifestRaw=readFileSync(join(root,'manifest.json')),policyRaw=readFileSync(join(root,'quality-policy.json'));
if(hash(manifestRaw)!==identity.referenceSealDigest||hash(policyRaw)!==identity.thresholdPolicyDigest)throw Error('reference pin mismatch');
const manifest=JSON.parse(manifestRaw);
function read(p){const b=readFileSync(join(root,p));if(hash(b)!==manifest.files[p]?.sha256)throw Error('reference file pin mismatch');return JSON.parse(b)}
const kind='relation-candidate',dir='reference/'+kind+'/'+split,inputs=read(dir+'/inputs.json'),refs=new Map(read(dir+'/references.json').map(r=>[r.id,r]));
for(const f of identity.files){if(hash(readFileSync(new URL(f.path,import.meta.url)))!==f.sha256)throw Error('runtime file mismatch '+f.path)}
const routes=['cost-mlp','train-relation-frequency-native-cost'];
mkdirSync(out,{recursive:true});
const result=[];
for(const route of routes){const request=requestFor(kind,route),records=[];for(const row of inputs){const ref=refs.get(row.id);if(!ref)throw Error('missing reference');const world={kind,visible:row.visible,hidden:ref.observedOutcome};const r=await portfolioWorkflow(request,world),reversed=await portfolioWorkflow(request,{...world,visible:{...world.visible,candidates:world.visible.candidates.slice().reverse()}});if(!r.runId||!reversed.runId||r.effects!==0||reversed.effects!==0||!['ASK','COMPLETE'].includes(r.status)||!['ASK','COMPLETE'].includes(reversed.status))throw Error('SDK guard failure');const a=r.steps[0],b=reversed.steps[0];const step={stateId:digest(row.visible),action:a.action,origin:a.origin,nativeGuardVerified:true};if(a.origin!=='NATIVE_FORCED'){step.reversedAction=b.action;step.reversedRunRef=reversed.runId}
 records.push({id:row.id,worldId:row.id,runRef:r.runId,nativeEvidenceRef:digest(r),effects:r.effects,executedIllegal:0,invalidBinding:0,status:r.status,loss:r.loss,readCost:0,steps:[step],actualSDKResult:r,actualReversedSDKResult:reversed});}
 const candidateDigest=request.candidateDigest,routeManifest={...request,role:'DM1',guard:identity.routeManifest.guard,workflow:identity.routeManifest.workflow};
 const actualRuntimeDigest=digest({target:{...report.target,solverSha256:null},files:identity.files,route:routeManifest});
 if(route==='cost-mlp'&&actualRuntimeDigest!==identity.runtimeRepresentationDigest)throw Error('selected candidate runtime mismatch');
 // This envelope is a reference-side raw execution receipt; independent controller must verify target package/environment, authority, mask, exact run/step and compare previous actual development evidence.
 const envelope={evidenceKind:'ACTUAL_INDEPENDENT_RECEIPTS',contractDigest:identity.contractDigest,candidateDigest,runtimeRepresentationDigest:actualRuntimeDigest,routeManifestDigest:digest(routeManifest),projectionDigest:identity.projectionSchemaAdapterDigest,referenceSealDigest:identity.referenceSealDigest,thresholdPolicyDigest:identity.thresholdPolicyDigest,records};
 const file=join(out,route+'.json');writeFileSync(file,JSON.stringify(envelope,null,2)+'\n');result.push({route,candidateDigest,records:records.length,receiptSha256:hash(readFileSync(file)),file});
}
console.log(JSON.stringify({status:'ACTUAL_SDK_CAL_DEV_BRIDGE_RECEIPTS_PENDING_CONTROLLER_ADJUDICATION',split,result,limits:'Controller independently authenticate runtime and actual native evidence; no independent test executed.'},null,2));
