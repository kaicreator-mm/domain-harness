import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {SQLiteDatabaseElement} from '@kaicreator/domain-harness';
import {TransportPlanningElement,EnergyMonitoringElement,EducationPlanningElement,SupportPlanningElement,DocumentComplianceElement} from '../r55-wave3/wave3-native.mjs';
import {digest} from './pipeline.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');
const read=p=>JSON.parse(fs.readFileSync(p,'utf8'));
const root=process.argv[2],batch=process.argv[3];assert(['b002','b003'].includes(batch));
const intake= batch==='b002'?read(new URL('gemini-current-delivery-receipt.json',import.meta.url)):read(new URL('gemini-b003-intake-receipt.json',import.meta.url));
const rootSHA256=batch==='b002'?intake.roots['BATCH-002'].manifest.sha256:intake.root.sha256;
const domains=batch==='b002'?intake.results['BATCH-002']:intake.domains;
assert.equal(sha(fs.readFileSync(join(root,'manifest.json'))),rootSHA256);
const defs=[
 ['transport-logistics',TransportPlanningElement,{routes:'src TEXT,dst TEXT,distance INTEGER,minutes INTEGER,capacity INTEGER,openFrom INTEGER,openUntil INTEGER'}],
 ['energy-monitoring',EnergyMonitoringElement,{meter_rules:'meter TEXT,threshold INTEGER',meter_readings:'meter TEXT,slot INTEGER,reading INTEGER,unit TEXT'}],
 ['education-learning',EducationPlanningElement,{topics:'topic TEXT,chapter TEXT',prerequisites:'topic TEXT,prerequisite TEXT',questions:'topic TEXT,questionId TEXT,answer INTEGER'}],
 ['customer-support',SupportPlanningElement,{tickets:'ticketId TEXT,state TEXT,level TEXT,opened INTEGER,topic TEXT',knowledge:'topic TEXT,article TEXT',sla:'level TEXT,minutes INTEGER'}],
 ['document-compliance',DocumentComplianceElement,{documents:'documentId TEXT,fileKey TEXT',document_rules:'requiredAttachment TEXT'}]
];
const results=[];
for(const [domain,Element,schemas] of defs){
 const p=join(root,domain),i=domains.find(x=>x.domain===domain).structural;
 assert.equal(i.status,'QUARANTINE_PENDING_NATIVE_AND_SEMANTIC_REVIEW');
 const manifestBytes=fs.readFileSync(join(p,'manifest.json'));assert.equal(sha(manifestBytes),i.manifestSHA256);
 const m=JSON.parse(manifestBytes);const files=Array.isArray(m.files)?Object.fromEntries(m.files.map(x=>[x.path,x])):m.files;
 for(const name of ['inputs.json','references.json','host-worlds.json']){
  const bytes=fs.readFileSync(join(p,name));assert.equal(sha(bytes),files[name].sha256);assert.equal(bytes.length,files[name].bytes);
 }
 const rows=read(join(p,'inputs.json')),refs=new Map(read(join(p,'references.json')).map(r=>[r.id,r])),worlds=read(join(p,'host-worlds.json'));
 assert.equal(rows.length,500);assert.deepEqual(rows.map(x=>x.id).sort(),i.candidateIds);
 const outcomes=[];
 for(const row of rows){
  const ref=refs.get(row.id),world=worlds[row.id];assert.equal(row.split,'train');assert.equal(row.hostScope,'fixture');
  const tmp=fs.mkdtempSync(join(tmpdir(),'dh-r55-gemini-native-'));let db,result,sourceUnchanged=false,error=null;
  try{
   assert.deepEqual(Object.keys(world.tables).sort(),Object.keys(schemas).sort());
   assert(world.files&&typeof world.files==='object'&&!Array.isArray(world.files));
   db=new SQLiteDatabaseElement(join(tmp,'source.sqlite'));
   db.transaction(tx=>{for(const [table,schema] of Object.entries(schemas)){
    const vals=world.tables[table];assert(Array.isArray(vals)&&vals.length<=128,'BOUNDED_TABLE');
    tx.run('CREATE TABLE '+table+' (tenant TEXT,revision TEXT,'+schema+')',[]);
    for(const v of vals){assert(Array.isArray(v)&&v.length===schema.split(',').length&&v.every(x=>x===null||['string','number'].includes(typeof x)),'TABLE_ROW');
     tx.run('INSERT INTO '+table+' VALUES ('+Array(v.length+2).fill('?').join(',')+')',['fixture','v1',...v])}
   }});
   const paths=Object.create(null);
   assert(Object.keys(world.files).length<=32);
   for(const [k,v] of Object.entries(world.files)){
    assert(/^[A-Za-z0-9_-]{1,40}$/.test(k),'FILE_KEY');paths[k]=join(tmp,k+'.json');
    const content=typeof v==='string'?v:JSON.stringify(v);assert(Buffer.byteLength(content)<=65536);fs.writeFileSync(paths[k],content)
   }
   const snap=()=>({tables:Object.fromEntries(Object.keys(schemas).map(t=>[t,db.select('SELECT * FROM '+t+' ORDER BY rowid',[],128)])),files:Object.fromEntries(Object.entries(paths).map(([k,p])=>[k,fs.readFileSync(p,'utf8')]))});
   const before=snap();result=await new Element(db,'fixture','v1',paths).run(row.task.request);
   sourceUnchanged=digest(snap())===digest(before);
  }catch(e){error=String(e.message??e).slice(0,240)}
  finally{db?.close();fs.rmSync(tmp,{recursive:true,force:true})}
  let comparison='EXECUTION_ERROR';
  if(result&&!error){
   if(!sourceUnchanged)comparison='SOURCE_MUTATION';
   else if(result.status!==ref.expectedStatus)comparison='STATUS_MISMATCH';
   else if(result.status==='COMPLETE')comparison=ref.expectedFacts&&digest(result.value)===digest(ref.expectedFacts)?'MATCH':'FACT_MISMATCH';
   else comparison=!Object.hasOwn(result,'value')&&result.reason?.code===ref.expectedReason?'MATCH':'REASON_MISMATCH';
  }
  outcomes.push({id:row.id,family:row.family,caseDigest:digest(row),referenceDigest:digest(ref),worldDigest:digest(world),comparison,sourceUnchanged,actualResult:result??null,error,...(comparison!=='MATCH'?{expectedStatus:ref.expectedStatus,expectedFacts:ref.expectedFacts??null,expectedReason:ref.expectedReason??null}:{})});
 }
 const counts=Object.fromEntries([...new Set(outcomes.map(x=>x.comparison))].map(k=>[k,outcomes.filter(x=>x.comparison===k).length]));
 const families=new Map();for(const x of outcomes){if(!families.has(x.family))families.set(x.family,[]);families.get(x.family).push(x)}
 const passedFamilies=[...families.values()].filter(xs=>xs.length===2&&xs.every(x=>x.comparison==='MATCH')).length;
 const receipt={schema:'dh-r55-gemini-native-replay/v1',batch,rootSHA256,domain,status:'QUARANTINED_NATIVE_REPLAY_NOT_SEALED',manifestSHA256:i.manifestSHA256,cases:rows.length,attempted:outcomes.length,actualWorkflowExecutions:outcomes.filter(x=>x.actualResult!==null).length,counts,passedFamilies,heldFamilies:families.size-passedFamilies,sourceUnchanged:outcomes.filter(x=>x.sourceUnchanged).length,authority:'NONE',admitted:0,modelCalls:0,heldout:'NOT_READ',outcomes};
 fs.writeFileSync(new URL('gemini-'+batch+'-native-'+domain+'.json',import.meta.url),JSON.stringify(receipt,null,2)+'\n');
 results.push({domain,cases:500,actual:receipt.actualWorkflowExecutions,counts,passedFamilies,heldFamilies:receipt.heldFamilies,sourceUnchanged:receipt.sourceUnchanged});
 console.log(JSON.stringify(results.at(-1)));
}
fs.writeFileSync(new URL('gemini-'+batch+'-native-wave3-summary.json',import.meta.url),JSON.stringify({schema:'dh-r55-gemini-native-summary/v1',status:'ACTUAL_NATIVE_REPLAY_NOT_SEALED',batch,rootSHA256,results,admitted:0,dispatch:false,modelCalls:0,heldout:'NOT_READ'},null,2)+'\n');
