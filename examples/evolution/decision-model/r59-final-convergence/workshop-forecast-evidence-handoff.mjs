import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
const assert=(ok,msg)=>{if(!ok)throw Error(msg)};
export function forecastEvidenceHandoff(result){
 assert(result && Array.isArray(result.trace),'missing trace');
 const observed=[],estimated=[],unavailable=[];
 for(const step of result.trace){
  const id=step.choice;
  if(id.startsWith('read-duration:')){
   const task=id.slice('read-duration:'.length);
   if(step.status==='COMPLETE'){
    assert(Number.isSafeInteger(step.observedDuration)&&step.observedDuration>0,'bad measured duration');
    observed.push({task,duration:step.observedDuration});
   }else unavailable.push({task,status:step.status});
  }else if(id.startsWith('estimate-duration:')){
   assert(step.status==='COMPLETE'&&Number.isSafeInteger(step.observedDuration)&&step.observedDuration>0,'bad estimate');
   estimated.push({task:id.slice('estimate-duration:'.length),duration:step.observedDuration});
  }
 }
 const complete=result.status==='COMPLETE';
 const terminal=result.trace.at(-1);
 assert(terminal?.status===result.status,'terminal mismatch');
 if(complete) assert(terminal.choice==='solve-forecast'&&Number.isSafeInteger(result.makespan)&&result.makespan>0,'missing solver result');
 assert(result.effects===0,'non-read-only input');
 const evidenceClass=complete?(estimated.length?'PROVISIONAL_ESTIMATE':'NO_ESTIMATES_IN_TRACE'):'NO_COMPLETE_FORECAST';
 return {status:result.status,makespan:complete?result.makespan:null,evidenceClass,observed,estimated,unavailable,authority:'NONE',handoff:complete?(estimated.length?'REPORT_PROVISIONAL':'REPORT_READ_ONLY'):(unavailable.length?'REQUEST_MISSING_FACT':'RETAIN_NATIVE_STOP'),effects:0};
}
export function compareHistoricalPairs(rows){
 const metrics={},evidenceCounts={},out=[];
 const modes=['linear','read-first','empirical'];
 for(const row of rows){
  const handoffs=Object.fromEntries(modes.map(m=>[m,forecastEvidenceHandoff(row.outputs[m])]));
  // Offline paired replay only: observed empirical trace marks an estimate; matched read-first result is a counterfactual arm, not a new workflow execution.
  const chosen=handoffs.empirical.evidenceClass==='PROVISIONAL_ESTIMATE'?'read-first':'empirical';
  const selections={...Object.fromEntries(modes.map(m=>[m,m])),verificationFirstReplay:chosen};
  for(const [name,arm] of Object.entries(selections)){
   const v=row.outputs[arm],h=handoffs[arm],m=metrics[name]??={rows:0,complete:0,ask:0,absoluteError:0,evidenceCost:0,estimatedComplete:0,effects:0};
   m.rows++;m.complete+=+(v.status==='COMPLETE');m.ask+=+(v.status==='ASK');m.absoluteError+=v.truthError??0;m.evidenceCost+=v.cost;m.estimatedComplete+=+(h.evidenceClass==='PROVISIONAL_ESTIMATE');m.effects+=v.effects;
  }
  for(const h of Object.values(handoffs))evidenceCounts[h.evidenceClass]=(evidenceCounts[h.evidenceClass]??0)+1;
  out.push({id:row.id,handoffs,verificationFirstReplay:{selectedHistoricalArm:chosen,result:handoffs[chosen]}});
 }
 return {rows:rows.length,actualHistoricalOutputs:rows.length*3,evidenceCounts,metrics,rowsDetail:out,sha256:createHash('sha256').update(JSON.stringify(out)).digest('hex')};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const data=JSON.parse(readFileSync(process.argv[2]??0,'utf8'));
 console.log(JSON.stringify(compareHistoricalPairs(data)));
}
