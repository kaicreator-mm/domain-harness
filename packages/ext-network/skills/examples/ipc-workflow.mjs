// Local framed JSON exchange. This proves transport only; not remote Workflow authority.
import assert from 'node:assert/strict';
import {createServer} from 'node:net';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {IpcElement,ipcWorkflowTransport} from '@kaicreator/dh-ext-network';
const dir=mkdtempSync(join(tmpdir(),'dh-skill-ipc-'));
const endpoint=process.platform==='win32'?'\\\\.\\pipe\\dh-skill-'+process.pid:join(dir,'s');
const server=createServer(socket=>{
 let data=Buffer.alloc(0);
 socket.on('data',chunk=>{
  data=Buffer.concat([data,chunk]);
  if(data.length>1028){socket.destroy();return;}
  if(data.length<4||data.length!==4+data.readUInt32BE(0))return;
  const request=JSON.parse(data.subarray(4).toString('utf8'));
  const response=Buffer.from(JSON.stringify({received:request.input}));
  const frame=Buffer.alloc(4+response.length);frame.writeUInt32BE(response.length);response.copy(frame,4);socket.end(frame);
 });
});
try{
 await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(endpoint,resolve);});
 const transport=ipcWorkflowTransport(new IpcElement({maxBytes:1024,timeoutMs:2000}),endpoint);
 assert.deepEqual(await transport({input:7},new globalThis.AbortController().signal),{received:7});
 console.log('COMPONENT_IPC_TRANSPORT_PASS');
}finally{if(server.listening)await new Promise(resolve=>server.close(resolve));rmSync(dir,{recursive:true,force:true});}
