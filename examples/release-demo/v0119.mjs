/** Release demo: synthetic repair order; real installed SDK/Ext, I/O and processes. */
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {mkdtemp,readFile,writeFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {StandardWorkflowSession,CliElement} from '@kaicreator/domain-harness';
import {parseCsv,validateRecord,contentFingerprint} from '@kaicreator/dh-ext-data';
import {normalizeText,textSimilarity} from '@kaicreator/dh-ext-text';
import {LexicalSearchElement,fuseRankings} from '@kaicreator/dh-ext-knowledge';
import {rankVectors} from '@kaicreator/dh-ext-model';
import {matchDecisionRows,findRuleConflicts} from '@kaicreator/dh-ext-rule';
import {solveResourceSchedule,planDependencies} from '@kaicreator/dh-ext-solver';
import {classificationMetrics} from '@kaicreator/dh-ext-evaluation';
import {CandidateAssetElement} from '@kaicreator/dh-ext-asset';
import {SourceEvidenceElement} from '@kaicreator/dh-ext-evidence';
import {DocumentElement} from '@kaicreator/dh-ext-document';
import {MediaElement} from '@kaicreator/dh-ext-media';
const dir=await mkdtemp(join(tmpdir(),'dh-release-demo-'));
const python=process.env.DH_EXT_DOCUMENT_PYTHON??'python3';
const ffmpeg=process.env.DH_EXT_FFMPEG??'ffmpeg',ffprobe=process.env.DH_EXT_FFPROBE??'ffprobe';
const pins=JSON.parse(await readFile('pins.json','utf8'));
const sdkPin=pins['@kaicreator/domain-harness'].sha256;
const limits={maxCalls:8,maxSteps:14,maxDepth:1};
const complete=value=>({status:'COMPLETE',value});
function checked(out){assert.equal(out.status,'COMPLETE');return out.value;}
try{
  // The intake document and attached recording are synthetic business fixtures.
  const intake=join(dir,'repair.html'),audio=join(dir,'inspection.wav'),clip=join(dir,'review.wav');
  await writeFile(intake,'<h1>设备维修时间安排</h1><p>工单 R17</p>');
  const document=new DocumentElement(python,{timeoutMs:5000,maxInputBytes:1048576,maxOutputBytes:65536,maxRows:10});
  const text=normalizeText((await document.read(intake,'html')).sections[0].text);
  assert.ok(text.includes('工单 R17'));assert.equal(textSimilarity('设备维修','设备维修').similarity,1);
  await new CliElement(10000,65536).run(ffmpeg,['-nostdin','-v','error','-f','lavfi','-i','sine=frequency=440:sample_rate=44100','-t','1','-ac','2','-c:a','pcm_s16le',audio]);
  const media=new MediaElement({ffmpeg,ffprobe,timeoutMs:10000,maxInputBytes:1048576});
  const reviewed=await media.audioClipWav(audio,clip,0.25,16000,1,0.5);
  assert.equal(reviewed.streams[0].sampleRate,16000);assert.equal(reviewed.streams[0].channels,1);
  const rows=parseCsv('order,quantity,budget\nR17,3,4000',{maxBytes:1024,maxRows:5,maxColumns:3});
  const facts={order:rows[1][0],quantity:Number(rows[1][1]),budget:Number(rows[1][2])};
  assert.equal(validateRecord(facts,[{name:'order',type:'string'},{name:'quantity',type:'integer'},{name:'budget',type:'integer'}]).valid,true);
  const docs=[{id:'repair',tokens:['设备','维修','时间','安排']},{id:'stock',tokens:['图书','库存']}];
  const vectorBytes=await readFile(new URL('../../scripts/tests/fixtures/ext-embedding-actual.json',import.meta.url));
  assert.equal(createHash('sha256').update(vectorBytes).digest('hex'),'c69ecab5d208bef512d0841890b91da22770d7c3a21bd933164024c000894898');
  const archive=JSON.parse(vectorBytes);
  const lexical=new LexicalSearchElement(docs,{maxDocuments:2,maxTokens:12}).search(['维修','时间'],2);
  const semantic=rankVectors(archive.vectors[0],docs.map((v,i)=>({id:v.id,vector:archive.vectors[i+1]})),2);
  const selected=fuseRankings([{ids:lexical.map(x=>x.id)},{ids:semantic.map(x=>x.id)}],2)[0].id;
  assert.equal(selected,'repair');
  // Actual native/IPC/HTTP subprocess witness, from the same installed SDK.
  const witness=fileURLToPath(new URL('../qualification/workflow-interaction/verify.mjs',import.meta.url));
  const child=spawnSync(process.execPath,[witness],{env:{...process.env,DH_WORKFLOW_PIN:sdkPin},encoding:'utf8',timeout:20000});
  if(child.status!==0)throw Error(child.stderr);
  const calls=JSON.parse(child.stdout.trim());assert.equal(calls.status,'WORKFLOW_INTERACTION_LOCAL_PASS');
  for(const total of [calls.local.total,calls.crossProcess.result.total,calls.remoteTransport.result.total])assert.equal(total,3600);
  const store=new CandidateAssetElement(join(dir,'assets'),'repair/v1');
  const asset=(revision,cost)=>({id:'price',revision,rootContract:'repair/v1',sourceRef:'approved-price-'+revision,content:{cost}});
  const original=await store.store(asset('r1',1200)),next=await store.store(asset('r2',1500));
  // Independent business reference for the revised price, not supplied by model.
  const verify=async a=>a.content.cost===1500?complete({validationRef:'price-sheet-r2'}):{status:'REJECT',reason:{code:'PRICE',message:'not current'}};
  const initial={activeRef:original,baselineRef:original};
  const adopted=checked(await store.adopt(initial,next,verify,()=>true,()=>true));
  const policy=[{id:'within',when:[{field:'withinBudget',values:[true]}],then:'approve'},{id:'over',when:[{field:'withinBudget',values:[false]}],then:'review'}];
  assert.deepEqual(findRuleConflicts(policy),[]);
  const tasks=[{id:'inspect',duration:2,after:[],machine:'bench'},{id:'parts',duration:3,after:[],machine:'bench'},{id:'repair',duration:4,after:['inspect','parts'],machine:'repair'},{id:'test',duration:1,after:['repair'],machine:'bench'}];
  const critical=planDependencies(tasks);assert.equal(critical.makespan,8);
  async function run(ref,quantity,budget,quote){
    return checked(await new StandardWorkflowSession(limits).run(async root=>{
      const recorder=new SourceEvidenceElement('repair','r17');
      const obs=(stage,input,outcome,fromStage)=>({stage,runId:root.runId,scopeId:root.scopeId,implementation:'repair-demo',revision:'1',input,outcome,...(fromStage?{fromStage}:{})});
      const source=await root.invoke(async()=>({quantity,budget,cost:(await store.read(ref)).content.cost}));
      if(source.status!=='COMPLETE')return source;recorder.observe(obs('source',{quantity,budget,ref},source));
      const plan=await root.invoke(()=>({total:source.value.quantity*source.value.cost,withinBudget:source.value.quantity*source.value.cost<=source.value.budget}));
      if(plan.status!=='COMPLETE')return plan;recorder.observe(obs('plan',source.value,plan,'source'));
      const validation=await root.invoke(()=>{assert.equal(plan.value.total,quote);return {...plan.value,decision:matchDecisionRows(policy,plan.value)[0].then};});
      if(validation.status!=='COMPLETE')return validation;recorder.observe(obs('verify',plan.value,validation,'plan'));
      const result=recorder.finish(validation);
      assert.equal(result.validation,'PASSED');assert.equal(result.lineage.length,2);
      return complete({value:validation.value,evidence:result.lineage.length,ref});
    }));
  }
  const before=await run(original,facts.quantity,facts.budget,calls.crossProcess.result.total);
  const after=await run(adopted.activeRef,2,2800,3000);
  assert.deepEqual(before.value,{total:3600,withinBudget:true,decision:'approve'});
  assert.deepEqual(after.value,{total:3000,withinBudget:false,decision:'review'});
  const schedule=checked(solveResourceSchedule({tasks,horizon:12,closed:{}},{maxNodes:100000,timeoutMs:2000}));assert.equal(schedule.makespan,10);
  const metrics=classificationMetrics([{expected:'approve',predicted:before.value.decision},{expected:'review',predicted:after.value.decision}],['approve','review']);assert.equal(metrics.accuracy,1);
  const report={status:'V0119_DEMO_PASS',node:process.version,platform:process.platform,sdkPin,syntheticBusinessInputs:true,document:text,media:{sampleRate:reviewed.streams[0].sampleRate,channels:reviewed.streams[0].channels,duration:reviewed.durationSeconds},retrieval:{selected,actualArchivedEmbedding:true,newModelCalls:0},workflow:calls,initial:before,changedInput:after,criticalPath:critical.makespan,scheduledMakespan:schedule.makespan,fixtureAccuracy:metrics.accuracy,reportDigest:contentFingerprint({before,after}),scope:'12 Ext used in a repair-order demo; same-host subprocess HTTP; earlier independently accepted physical two-host evidence not rerun; no claim production model quality'};
  console.log(JSON.stringify(report));
}finally{await rm(dir,{recursive:true,force:true});}
