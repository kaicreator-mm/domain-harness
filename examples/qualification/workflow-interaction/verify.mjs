import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {mkdtemp,rm} from 'node:fs/promises';
import {tmpdir,hostname} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {randomUUID,randomBytes} from 'node:crypto';
import {HttpElement,StandardWorkflowSession,ExternalWorkflowElement,httpWorkflowTransport} from '@kaicreator/domain-harness';
import {IpcElement,ipcWorkflowTransport} from '@kaicreator/dh-ext-network';
const identity={contract:'workshop.parts-cost/v1',revision:'cost-rule-r1',packagePin:process.env.DH_WORKFLOW_PIN??'a'.repeat(64)};
const token=process.env.DH_WORKFLOW_TOKEN??randomBytes(32).toString('hex');
const limits={maxCalls:6,maxSteps:8,maxDepth:1};
const ok=value=>({status:'COMPLETE',value});
const input={quantity:3};
async function parent(transport,expectedHost,expectedPid){
 let actual,scope;
 const link=new ExternalWorkflowElement(identity,transport);
 const out=await new StandardWorkflowSession(limits).run(root=>{
  scope={run:root.runId,scope:root.scopeId};
  return link.invoke(root,input,()=>true,(value,reply)=>{
   actual=reply;return value.total===3600&&value.host===expectedHost&&value.pid===expectedPid;
  });
 });
 assert.equal(out.status,'COMPLETE');assert.equal(out.value.total,3600);
 assert.equal(actual.parentRun,scope.run);assert.equal(actual.parentScope,scope.scope);
 assert.notEqual(actual.childRun,scope.run);assert.notEqual(actual.childScope,scope.scope);
 return {result:out.value,parentRun:actual.parentRun,parentScope:actual.parentScope,childRun:actual.childRun,childScope:actual.childScope,correlation:actual.correlation};
}
const http=new HttpElement({requestBytes:65536,responseBytes:65536,timeoutMs:4000,allowTrustedHttp:true});
if(process.env.DH_WORKFLOW_REMOTE_URL){
 const host=process.env.DH_WORKFLOW_REMOTE_HOST,pid=Number(process.env.DH_WORKFLOW_REMOTE_PID);
 assert.ok(host&&host!==hostname()&&Number.isInteger(pid));
 const remote=httpWorkflowTransport(http,process.env.DH_WORKFLOW_REMOTE_URL,{authorization:'Bearer '+token});
 const actual=await parent(remote,host,pid);
 console.log(JSON.stringify({status:'ACTUAL_TWO_HOST_WORKFLOW_PASS',localHost:hostname(),...actual}));
}else{
 const local=await new StandardWorkflowSession(limits).run(root=>root.child(0,async child=>{
  assert.equal(child.runId,root.runId);assert.notEqual(child.scopeId,root.scopeId);
  const out=await child.invoke(()=>input.quantity*1200);
  return out.status==='COMPLETE'?ok({total:out.value,run:child.runId,scope:child.scopeId}):out;
 }));
 assert.equal(local.status,'COMPLETE');assert.equal(local.value.total,3600);
 const dir=await mkdtemp(join(tmpdir(),'dh-workflow-'));
 const ipcPath=process.platform==='win32'?'\\\\.\\pipe\\dh-workflow-'+randomUUID():join(dir,'host.sock');
 const children=[];
 async function start(mode,address){
  const child=spawn(process.execPath,[fileURLToPath(new URL('./host.mjs',import.meta.url)),mode,address],{env:{...process.env,DH_WORKFLOW_PIN:identity.packagePin,DH_WORKFLOW_TOKEN:token},stdio:['ignore','pipe','inherit'],windowsHide:true});
  const exit=once(child,'exit');children.push({child,exit});
  const ready=await new Promise((resolve,reject)=>{
   let text='';const timer=setTimeout(()=>reject(Error('WORKFLOW_HOST_START')),5000);
   child.once('error',e=>{clearTimeout(timer);reject(e);});
   child.stdout.on('data',data=>{text+=data.toString();if(text.includes('\n')){clearTimeout(timer);resolve(JSON.parse(text.split('\n')[0]));}});
  });assert.notEqual(ready.pid,process.pid);return ready;
 }
 try{
  const ipcHost=await start('ipc',ipcPath);
  const ipc=ipcWorkflowTransport(new IpcElement({maxBytes:65536,timeoutMs:4000}),ipcPath);
  const crossProcess=await parent(ipc,ipcHost.host,ipcHost.pid);
  const httpHost=await start('http','0'),url='http://127.0.0.1:'+httpHost.port+'/workflow';
  const transport=httpWorkflowTransport(http,url,{authorization:'Bearer '+token});
  const remoteTransport=await parent(transport,httpHost.host,httpHost.pid);
  async function failure(t,current=()=>true,verify=()=>true){return new StandardWorkflowSession(limits).run(root=>new ExternalWorkflowElement(identity,t).invoke(root,input,current,verify));}
  assert.equal((await failure(async(q,s)=>({...await transport(q,s),correlation:'wrong'}))).status,'UNKNOWN');
  assert.equal((await failure(async(q,s)=>({...await transport(q,s),revision:'wrong'}))).status,'UNKNOWN');
  assert.equal((await failure(async(q,s)=>({...await transport(q,s),childScope:q.parentScope}))).status,'UNKNOWN');
  assert.equal((await failure(async(q,s)=>({...await transport(q,s),outcome:{status:42}}))).status,'UNKNOWN');
  assert.equal((await failure(transport,()=>true,()=>false)).status,'UNKNOWN');
  assert.equal((await failure(httpWorkflowTransport(http,url,{authorization:'Bearer wrong'}))).status,'UNKNOWN');
  let checks=0;assert.equal((await failure(transport,()=>++checks===1)).status,'UNKNOWN');
  assert.equal((await failure(httpWorkflowTransport(http,'http://127.0.0.1:1/workflow'))).status,'UNKNOWN');
  console.log(JSON.stringify({status:'WORKFLOW_INTERACTION_LOCAL_PASS',local:local.value,crossProcess,remoteTransport,foreignReply:'UNKNOWN',stale:'UNKNOWN',denied:'UNKNOWN',unavailable:'UNKNOWN'}));
 }finally{for(const {child,exit} of children){child.kill();await exit;}await rm(dir,{recursive:true,force:true});}
}
