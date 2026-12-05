/** Representative trusted host, not a production server framework. */
import {createServer as tcpServer} from 'node:net';
import {createServer as httpServer} from 'node:http';
import {timingSafeEqual} from 'node:crypto';
import {hostname} from 'node:os';
import {WorkflowEndpointElement} from '@kaicreator/dh-ext-workflow';
const identity={contract:'workshop.parts-cost/v1',revision:'cost-rule-r1',packagePin:process.env.DH_WORKFLOW_PIN};
const token=process.env.DH_WORKFLOW_TOKEN;
if(!token||token.length<32)throw Error('HOST_TOKEN');
const endpoint=new WorkflowEndpointElement({identity,limits:{maxCalls:2,maxSteps:4,maxDepth:0},
 authorize:q=>q.input&&typeof q.input==='object'&&q.input.quantity===3,
 handle:async(input,root)=>{
  const calculated=await root.invoke(()=>input.quantity*1200);
  return calculated.status==='COMPLETE'?{status:'COMPLETE',value:{total:calculated.value,host:hostname(),pid:process.pid}}:calculated;
 }});
async function consume(raw){return Buffer.from(JSON.stringify(await endpoint.handle(JSON.parse(new globalThis.TextDecoder('utf-8',{fatal:true}).decode(raw)))));}
const authorized=value=>{const a=Buffer.from(value??''),b=Buffer.from('Bearer '+token);return a.length===b.length&&timingSafeEqual(a,b);};
const mode=process.argv[2],address=process.argv[3];let server;
if(mode==='ipc'){
 server=tcpServer(socket=>{
  let bytes=Buffer.alloc(0),busy=false;
  socket.on('error',()=>{});
  socket.on('data',chunk=>{
   if(busy)return;
   if(bytes.length+chunk.length>65540){socket.destroy();return;}
   bytes=Buffer.concat([bytes,chunk]);if(bytes.length<4)return;
   const size=bytes.readUInt32BE(0);
   if(size>65536||bytes.length>size+4){socket.destroy();return;}
   if(bytes.length!==size+4)return;
   busy=true;
   void consume(bytes.subarray(4)).then(data=>{const h=Buffer.alloc(4);h.writeUInt32BE(data.length);socket.end(Buffer.concat([h,data]));},()=>socket.destroy());
  });
 });
 server.listen(address,()=>console.log(JSON.stringify({ready:true,mode,host:hostname(),pid:process.pid})));
}else if(mode==='http'){
 server=httpServer(async(req,res)=>{
  if(req.method!=='POST'||req.url!=='/workflow'||!authorized(req.headers.authorization)){res.writeHead(403);res.end();return;}
  try{
   const chunks=[];let bytes=0;
   for await(const chunk of req){bytes+=chunk.length;if(bytes>65536)throw Error('HOST_LIMIT');chunks.push(chunk);}
   const data=await consume(Buffer.concat(chunks));res.writeHead(200,{'content-type':'application/json'});res.end(data);
  }catch{res.writeHead(400);res.end();}
 });
 server.requestTimeout=5000;
 server.listen(Number(address??0),'127.0.0.1',()=>console.log(JSON.stringify({ready:true,mode,host:hostname(),pid:process.pid,port:server.address().port})));
}else throw Error('HOST_MODE');
process.on('SIGTERM',()=>server.close(()=>process.exit(0)));
