// Actual CPU representation inventory and fixture; no independent reference data.
// Usage: node r5-dm1-target-prepare.mjs /absolute/ext-solver/dist/index.js
import assert from 'node:assert/strict';
import {readFileSync,readdirSync,statSync,realpathSync,existsSync} from 'node:fs';
import {dirname,join,relative} from 'node:path';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {pathToFileURL,fileURLToPath} from 'node:url';
import {requestFor,portfolioWorkflow} from './r5-dm1-portfolio-workflow.mjs';
import {fixture} from './r5-dm1-models.mjs';
import {forecastWorkflow,loadPolicyFile} from './r4-small-dm1/forecast-workflow.mjs';
const here=dirname(fileURLToPath(import.meta.url)),solverPath=process.argv[2];
if(!solverPath)throw Error('solver path required');
const hash=x=>createHash('sha256').update(x).digest('hex');
const canonical=x=>Array.isArray(x)?'['+x.map(canonical).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}':JSON.stringify(x);
const digest=x=>hash(canonical(x));
const filePin=p=>({path:p,sha256:hash(readFileSync(join(here,p))),bytes:statSync(join(here,p)).size});
const filePins=names=>names.map(filePin);
function packageRoot(entry,name){let d=dirname(realpathSync(entry));while(d!==dirname(d)){const f=join(d,'package.json');if(existsSync(f)&&JSON.parse(readFileSync(f)).name===name)return d;d=dirname(d)}throw Error('package root not found '+name)}
function inventory(dir){const files=[];function walk(d){for(const e of readdirSync(d,{withFileTypes:true}).sort((a,b)=>a.name<b.name?-1:a.name>b.name?1:0)){if(['node_modules','.git'].includes(e.name))continue;const p=join(d,e.name);if(e.isDirectory())walk(p);else if(e.isFile()&&/\.(?:js|mjs|cjs|json|node|wasm)$/.test(e.name))files.push({path:relative(dir,p),sha256:hash(readFileSync(p))})}}walk(dir);return {files:files.length,digest:digest(files)}}
const sdkEntry=fileURLToPath(import.meta.resolve('@kaicreator/domain-harness')),sdkDir=packageRoot(sdkEntry,'@kaicreator/domain-harness');
const packages=[],visited=new Set(),optionalMissing=[];
function collect(dir){dir=realpathSync(dir);if(visited.has(dir))return;visited.add(dir);const meta=JSON.parse(readFileSync(join(dir,'package.json'))),runtime=inventory(dir);packages.push({name:meta.name,version:meta.version,manifestSha256:hash(readFileSync(join(dir,'package.json'))),runtime});const req=createRequire(join(dir,'package.json'));for(const n of Object.keys(meta.dependencies??{}).sort()){let resolved;try{resolved=req.resolve(n)}catch(e){if(n in (meta.optionalDependencies??{})){optionalMissing.push({package:meta.name,dependency:n});continue}throw e}collect(packageRoot(resolved,n))}}
collect(sdkDir);packages.sort((a,b)=>(a.name+'@'+a.version+'@'+a.runtime.digest).localeCompare(b.name+'@'+b.version+'@'+b.runtime.digest));
const target={node:process.version,nodeBinarySha256:hash(readFileSync(process.execPath)),platform:process.platform,arch:process.arch,versions:process.versions,packages,optionalMissing,sdkEntrySha256:hash(readFileSync(sdkEntry)),solverSha256:hash(readFileSync(solverPath))};
assert.equal(target.node,'v22.12.0');
assert.equal(target.solverSha256,'11044f45abec3adc0bb40e5891b5875841c34ddde1f2f5e2f2db08a4757cc4a5');
const {solveResourceSchedule:solver}=await import(pathToFileURL(solverPath).href);
const oldFiles=filePins(['r4-small-dm1/linear.json','r4-small-dm1/forecast-workflow.mjs','r4-small-dm1/structured-forecast-baseline.mjs','r4-small-dm1/structured-feature-runtime.mjs']);
assert.equal(oldFiles[0].sha256,'c467603ace28fe76b6f931a008226f0218befd5979a0d29fc24f5518961ab9e1');
assert.equal(oldFiles[1].sha256,'6ac55651d81d435af74c3a63848b7c6c8cdff2b555bdc5022ec8daf0d382a7e9');
assert.equal(oldFiles[3].sha256,'aa8ab07173f69af107693144ff273ecb927fe0e62ad8462ed5597b736155677e');
const original={scopeId:'workshop.forecast-evidence-policy/v1',role:'DM1',contractDigest:'7d73b06666881d6158fc9778c0c0dfc4c09c0430b9bae600a8f72ea0e2e75067',candidateDigest:oldFiles[0].sha256,referenceSealDigest:'a24cbe031d4910ed3e5e014f5190348a4a880bfa408121b66c6b1ab49dd3a97e',thresholdPolicyDigest:'9e4e971c4dc1ea244f12f803e214229b624da0a1b0bfb0852abfecba084bef3d'};
const originalRoute={...original,route:'linear-28',mode:'DEV_ONLY_HYPOTHETICAL_SIMULATOR',workflow:oldFiles[1].sha256,solver:target.solverSha256,guard:'native candidate binding and exact schedule; max2 evidence,1 solver; no effects'};
const projectionOld=digest({schema:'R4 structured 28-feature projection',featureSource:oldFiles[3].sha256,guardSource:oldFiles[2].sha256});
const oldRepresentation={...original,projectionSchemaAdapterDigest:projectionOld,routeManifestDigest:digest(originalRoute),runtimeRepresentationDigest:digest({target,files:oldFiles,route:originalRoute}),routeManifest:originalRoute,files:oldFiles};
const tasks=[['a','inspection',1],['a','repair',null],['a','qc',1],['b','inspection',1],['b','repair',2],['b','qc',1]].map(([o,m,d])=>({id:o+'-'+m,order:o,machine:m,duration:d,after:m==='inspection'?[]:[o+'-'+(m==='repair'?'inspection':'repair')],workload:o==='a'?4:8,readAvailable:true,provenance:d===null?'MISSING':'SIMULATED_KNOWN'}));
const state={confirmedHypothetical:true,allowEstimates:false,remainingEvidence:2,tolerance:0,readCost:1,estimateCost:0,dueSlot:10,policy:{revision:'TARGET_TECHNICAL_FIXTURE',horizon:12,closed:{}},tasks,history:[],failedReads:[],terminal:false,solved:false};
const first=loadPolicyFile(join(here,'r4-small-dm1/linear.json')),second=loadPolicyFile(join(here,'r4-small-dm1/linear.json'));
const wRuns=[];
for(const duration of [2,5]){const a=await forecastWorkflow(state,()=>duration,solver,first),b=await forecastWorkflow(state,()=>duration,solver,second);assert(a.runId&&b.runId&&a.status==='COMPLETE'&&b.status===a.status&&a.makespan===b.makespan&&a.cost===b.cost&&a.evidenceCalls===1&&a.solverCalls===1&&a.effects===0);wRuns.push({duration,makespan:a.makespan,cost:a.cost,trace:a.trace,reloadedMakespan:b.makespan,runIds:[a.runId,b.runId]})}
assert.notEqual(wRuns[0].makespan,wRuns[1].makespan);
const rejected=await forecastWorkflow(state,()=>{throw Error('must not invoke read')},solver,()=> 'invalid');assert.equal(rejected.status,'REJECT');assert.equal(rejected.reason,'NATIVE_MASK');assert.equal(rejected.evidenceCalls,0);
const relationReq=requestFor('relation-candidate','cost-mlp'),profile=JSON.parse(readFileSync(join(here,'r5-dm1-br05-portfolio.json'))).profiles.find(p=>p.kind==='relation-candidate'),selected=profile.options.find(o=>o.route==='cost-mlp');
const newFiles=filePins(['r5-dm1-models.mjs','r5-dm1-br04a-train.mjs','r5-dm1-br04b-train.mjs','r5-dm1-br04a-candidates.json','r5-dm1-br04b-candidates.json','r5-br03-simulator.mjs','r5-dm1-br05-portfolio.json','r5-dm1-portfolio-workflow.mjs']);
const newRoute={...relationReq,role:'DM1',guard:'ordinary Workflow + native sim legal mask, zero effects, opaque ID only; synthetic scope; no production',workflow:newFiles[7].sha256};
const newRepresentation={...relationReq,role:'DM1',routeManifestDigest:digest(newRoute),projectionSchemaAdapterDigest:digest({model:newFiles[0].sha256,workflow:newFiles[7].sha256,simulator:newFiles[5].sha256}),runtimeRepresentationDigest:digest({target:{...target,solverSha256:null},files:newFiles,route:newRoute}),routeManifest:newRoute,files:newFiles,developmentEvidence:{receipt:selected.panels.find(x=>x.split==='dev').receiptSha256,summary:profile.developmentSummarySha256,priorResearchRuntime:selected.panels.find(x=>x.split==='dev').researchRuntimeDigest},qualificationPrerequisite:'Actual matching development adapter/route bridge, then independent qualification; no assumed transfer from research runner.'};
const {rows}=fixture(),replays=[];for(let i=0;i<8;i++){const visible=rows['relation-candidate'][i].visible,hidden={outcomes:Object.fromEntries(visible.candidates.map(c=>[c.id,{success:c.relation[0]>=2}]))};const a=await portfolioWorkflow(relationReq,{kind:'relation-candidate',visible,hidden}),b=await portfolioWorkflow(relationReq,{kind:'relation-candidate',visible:{...visible,candidates:visible.candidates.slice().reverse()},hidden});assert(a.runId&&b.runId&&a.steps[0].action===b.steps[0].action&&a.status===b.status&&a.effects===0&&b.effects===0);replays.push({id:i,action:a.steps[0].action,status:a.status,runIds:[a.runId,b.runId]})}
console.log(JSON.stringify({schema:'dh-r5-dm1-target-preparation/v1',status:'ACTUAL_TARGET_CPU_TECHNICAL_PREPARED_NOT_QUALIFIED',target,original:{identity:oldRepresentation,fixture:{wRuns,rejected:{status:rejected.status,reason:rejected.reason,evidenceCalls:rejected.evidenceCalls},reloadAndChangedReturn:true}},relation:{identity:newRepresentation,fixture:{replays,reverseParity:replays.length}},limits:'Target SDK installed 0.11.9, Node22.12 Linux x64; research synthetic fixtures only, no cal/dev or independent test used, not a product qualification. Full research bundle loaded for relation reference; optimize only if evidence warrants.'}));
