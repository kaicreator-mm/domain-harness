import assert from 'node:assert/strict';
import {randomBytes,createHash} from 'node:crypto';
import {spawn} from 'node:child_process';
import {hostname} from 'node:os';
import {fileURLToPath} from 'node:url';

const token=randomBytes(32).toString('hex');
// This is a source regression control; the installed two-host witness supplies the actual archive digest.
const pin=createHash('sha256').update('local-source-protocol-regression').digest('hex');
const host=spawn(process.execPath,[fileURLToPath(new URL('./host.mjs',import.meta.url))],{
  env:{...process.env,DH_REMOTE_TOKEN:token,DH_PACK_PIN:pin,DH_REMOTE_PORT:'0'},stdio:['ignore','pipe','inherit']
});
const exited=new Promise(resolve=>host.once('exit',resolve));
try{
  const ready=await new Promise((resolve,reject)=>{
    let text='';
    const timer=setTimeout(()=>reject(Error('LOCAL_HOST_START_TIMEOUT')),10000);
    host.once('error',e=>{clearTimeout(timer);reject(e);});
    host.once('exit',()=>{clearTimeout(timer);reject(Error('LOCAL_HOST_EXITED'));});
    host.stdout.on('data',data=>{
      text+=data.toString();
      const i=text.indexOf('\n');
      if(i<0)return;
      clearTimeout(timer);
      try{resolve(JSON.parse(text.slice(0,i)));}catch(e){reject(e);}
    });
  });
  assert.equal(ready.status,'READY');
  const verify=spawn(process.execPath,[fileURLToPath(new URL('./verify.mjs',import.meta.url))],{
    env:{...process.env,DH_LOCAL_PROTOCOL_ONLY:'1',DH_REMOTE_TOKEN:token,DH_PACK_PIN:pin,DH_REMOTE_HOST:hostname(),DH_REMOTE_URL:'http://127.0.0.1:'+ready.port+'/quote'},stdio:'inherit'
  });
  const code=await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>{verify.kill('SIGKILL');reject(Error('LOCAL_VERIFY_TIMEOUT'));},20000);
    verify.once('error',e=>{clearTimeout(timer);reject(e);});
    verify.once('exit',n=>{clearTimeout(timer);resolve(n);});
  });
  assert.equal(code,0);
}finally{
  host.kill('SIGTERM');
  const timer=setTimeout(()=>host.kill('SIGKILL'),2000);
  await exited;
  clearTimeout(timer);
}
