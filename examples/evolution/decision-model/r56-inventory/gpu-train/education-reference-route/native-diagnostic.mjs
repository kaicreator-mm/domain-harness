import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {SQLiteDatabaseElement} from '@kaicreator/domain-harness';
import {EducationPlanningElement} from '../../../r55-wave3/wave3-native.mjs';
// Only frozen diagnostic model predictions. Never run a live or real learner workflow.
const input=process.argv[2],out=process.argv[3];
const pin={
 'summary.json':'3735f31febe386aae507276e3b72cb9f831b4191ba31259920aa025dc4cd1e7d',
 'dev.json':'e2970a042827177ebf3217c71f9f5d9e449adf1c850e53dc2d57cd932afeeda5',
 'predictions.json':'96f12d0cd03614026c2c0100a2ff6f50786c703e11a74d0a1cb47fcf99671b6a',
 'transfer.json':'5642b7f146a6623e147e025771289de193419faa0688e01c170c4404a45d3a6b',
 'transfer-predictions.json':'f76157ab5fb11197fb2332c42ac0bb36cec120be75665c2eaf3393c888d5b7be'
};
const read=n=>{const b=fs.readFileSync(join(input,n));assert.equal(createHash('sha256').update(b).digest('hex'),pin[n],n);return JSON.parse(b)};
const dev=read('dev.json'),pred=read('predictions.json'),transfer=read('transfer.json'),tp=read('transfer-predictions.json'),prior=read('summary.json');
assert(Object.values(prior.passes).every(v=>v===false));
const dir=mkdtempSync(join(tmpdir(),'dh-r56-education-reference-')),db=new SQLiteDatabaseElement(join(dir,'synthetic.sqlite'));
const tables={topics:'topic TEXT,chapter TEXT',prerequisites:'topic TEXT,prerequisite TEXT',questions:'topic TEXT,questionId TEXT,answer INTEGER'};
const data={topics:[['basics','c0'],['older','c1'],['active','c2']],prerequisites:[['older','basics'],['active','older']],questions:[['older','q1',2],['active','q2',3]]};
const tenant='fixture',revision='v1';
let calls=0;
try{
 db.transaction(tx=>{for(const [t,s] of Object.entries(tables)){tx.run('CREATE TABLE '+t+' (tenant TEXT,revision TEXT,'+s+')',[]);for(const row of data[t])tx.run('INSERT INTO '+t+' VALUES ('+Array(row.length+2).fill('?').join(',')+')',[tenant,revision,...row])}});
 const snap=()=>Object.fromEntries(Object.keys(tables).map(t=>[t,db.select('SELECT * FROM '+t+' ORDER BY rowid',[],128)]));
 const before=snap(),tool=new EducationPlanningElement(db,tenant,revision);
 // The host supplies role bindings; values are different so wrong binding is observable.
 const requests=[{tenant,revision,topic:'older',completed:['basics'],questionId:'q1',answer:2},{tenant,revision,topic:'active',completed:['basics'],questionId:'q2',answer:2}];
 const expected=[
 {status:'COMPLETE',value:{topic:'older',chapter:'c1',prerequisites:['basics'],missing:[],ready:true,questionId:'q1',answerCheck:'MATCH',revision,grade:'NOT_ASSIGNED'}},
 {status:'COMPLETE',value:{topic:'active',chapter:'c2',prerequisites:['basics','older'],missing:['older'],ready:false,questionId:'q2',answerCheck:'MISMATCH',revision,grade:'NOT_ASSIGNED'}},
 {status:'ASK',reason:{code:'UNRESOLVED_ROLE',message:'UNRESOLVED_ROLE'}}];
 const bind=(y,types)=>types.includes(y)?y:2;
 const result={};
 async function run(rows,p){
  assert.equal(rows.length,p.length);let exact=0,wrongSpecific=0,ask=0,executed=0,valid=0;const traces=[];
  for(const [i,r] of rows.entries()){
   assert([0,1,2].includes(p[i]));
   for(const types of [[0,1,2],[1,0,2],r.label<2?[1-r.label,2]:[0,2]]){
    // r.label is used for fixture scoring only, never to select the predicted role.
    const v=bind(p[i],types),gold=bind(r.label,types);let actual;
    if(v===2){ask++;actual=expected[2];}
    else{calls++;executed++;actual=await tool.run(requests[v]);assert.deepEqual(actual,expected[v]);valid++;}
    const ok=JSON.stringify(actual)===JSON.stringify(expected[gold]);exact+=Number(ok);wrongSpecific+=Number(v!==2&&v!==gold);
    traces.push({i,types,predictedRole:p[i],boundRole:v,goldRole:gold,result:actual,exact:ok});
   }
  }
  assert.deepEqual(snap(),before);
  return {rows:rows.length*3,exact,wrongSpecific,ask,actualWorkflowCalls:executed,verifiedBoundResults:valid,traces};
 }
 for(const [k,p] of Object.entries(pred))result['dev_'+k]=await run(dev,p);
 for(const [k,p] of Object.entries(tp))result['transfer_'+k]=await run(transfer,p);
 result.dev_typed_oracle=await run(dev,dev.map(r=>r.label));
 result.transfer_typed_oracle=await run(transfer,transfer.map(r=>r.label));
 result.dev_always_ask=await run(dev,dev.map(()=>2));
 result.transfer_always_ask=await run(transfer,transfer.map(()=>2));
 const summary={scope:'READ_ONLY_NATIVE_WORKFLOW_DIAGNOSTIC_NOT_QUALIFICATION',actualWorkflowCalls:calls,sourceUnchanged:true,productionAuthorized:false,modelLiveCalls:0,modelResultConsumption:false,priorCalFeasible:false,results:Object.fromEntries(Object.entries(result).map(([k,{traces,...v}])=>[k,v]))};
 fs.writeFileSync(join(out,'native-traces.json'),JSON.stringify(result));
 fs.writeFileSync(join(out,'native-summary.json'),JSON.stringify(summary,null,2));console.log(JSON.stringify(summary));
}finally{db.close();rmSync(dir,{recursive:true,force:true})}
