import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {sha} from './prepare-prediction.mjs';
export function parseSystemOne(request,response){
 const ids=Object.keys(request.questions.choice.criteria),a=response?.answers?.choice,p=a?.probabilities;
 assert.ok(a?.type==='choice'&&p&&Object.keys(p).length===ids.length&&ids.every(id=>Object.hasOwn(p,id)&&typeof p[id]==='number'&&Number.isFinite(p[id])&&p[id]>=0&&p[id]<=1),'MODEL_RESPONSE_CONTRACT');
 assert.ok(ids.includes(a.choice)&&p[a.choice]>=Math.max(...ids.map(id=>p[id]))-1e-6,'MODEL_CHOICE_ID');
 const sum=ids.reduce((s,id)=>s+p[id],0);
 // Known E08 HTTP contract permits small decimal rounding. Normalize only
 // validated probabilities; never synthesize a score from a chosen label.
 assert.ok(Math.abs(sum-1)<=0.001,'MODEL_PROBABILITY_SUM');
 return Object.fromEntries(ids.map(id=>[id,p[id]/sum]));
}
export async function inferPanel(panel,modelSha256,call){
 assert.ok(panel.schema==='dh-decision-prediction-input/v1'&&/^[a-f0-9]{64}$/.test(modelSha256),'PANEL_IDENTITY');
 const rows=[],trace=[],seen=new Set();
 for(const row of panel.rows){
  assert.ok(!seen.has(row.id),'ROW_IDENTITY');seen.add(row.id);
  const result={id:row.id};
  for(const order of ['normal','reversed']){
   const req=row[order];
   assert.deepEqual(Object.keys(req).sort(),['questions','state'],'INFERENCE_PROJECTION');
   const start=performance.now(),response=await call(req);
   result[order]=parseSystemOne(req,response);
   trace.push({id:row.id,order,requestSha256:sha(JSON.stringify(req)),responseSha256:sha(JSON.stringify(response)),milliseconds:performance.now()-start});
  }
  rows.push(result);
 }
 return {schema:'dh-decision-probability-panel/v1',modelSha256,profileSha256:panel.profileSha256,inputSha256:panel.inputSha256,split:panel.split,mode:panel.mode,rows,trace,status:'INFERENCE_COMPLETED_NOT_QUALIFIED'};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const [input,endpoint,modelSha,out]=process.argv.slice(2);
 assert.ok(input&&endpoint&&modelSha&&out);
 const url=new URL(endpoint);
 assert.ok(url.protocol==='http:'&&['127.0.0.1','localhost','[::1]'].includes(url.hostname)&&url.pathname==='/'&&!url.search&&!url.hash&&!url.username&&!url.password,'LOCAL_SYSTEMONE_ENDPOINT');
 const bytes=readFileSync(input),panel=JSON.parse(bytes);
 // Endpoint's actual loaded model/runtime identity must be verified by the
 // trusted host separately. Supplied digest alone is not a deployment proof.
 const result=await inferPanel(panel,modelSha,async body=>{
  const res=await fetch(new URL('/v1/systemone',url),{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body),redirect:'error',signal:AbortSignal.timeout(60000)});
  assert.ok(res.ok,'MODEL_HTTP_STATUS');return res.json();
 });
 result.predictionInputSha256=sha(bytes);
 writeFileSync(out,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
 console.log(JSON.stringify({status:result.status,rows:result.rows.length,requests:result.trace.length}));
}
