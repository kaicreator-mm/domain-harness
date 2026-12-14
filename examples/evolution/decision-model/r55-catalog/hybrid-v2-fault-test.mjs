import assert from 'node:assert/strict';import fs from 'node:fs';import http from 'node:http';import {spawn} from 'node:child_process';import {execFileSync} from 'node:child_process';import {mkdtempSync} from 'node:fs';import {tmpdir} from 'node:os';import {join} from 'node:path';
import {digest} from '../r52-dm2-compact/compact.mjs';
const dir=mkdtempSync(join(tmpdir(),'dh-hybrid-fault-')),head=execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8'}).trim(),here=new URL('.',import.meta.url).pathname;
const fixtures=JSON.parse(fs.readFileSync(join(here,'hybrid-v2-fault-fixtures.json')));
const modes=['disconnect','http503','badJSON','timeout','usageMismatch','badTokenParity','positive'];
let results=[];
for(const mode of modes){
 let requests=[],generation=0,firstBusiness=false;
 const s=http.createServer(async(req,res)=>{
  let text='';for await(const chunk of req)text+=chunk;
  const body=JSON.parse(text);requests.push(req.url);
  const send=x=>{res.setHeader('content-type','application/json');res.end(JSON.stringify(x))};
  // First 12 requests are four fixed tokenizer probes. Business starts at 13.
  if(requests.length>12)firstBusiness=true;
  if(req.url==='/apply-template'){
   if(firstBusiness&&mode==='disconnect'){req.socket.destroy();return}
   if(firstBusiness&&mode==='http503'){res.writeHead(503);res.end();return}
   if(firstBusiness&&mode==='badJSON'){res.end('not json');return}
   if(firstBusiness&&mode==='timeout'){return}
   send({prompt:'neutral technical fixture'});return;
  }
  if(req.url==='/tokenize'){
   const bad=firstBusiness&&mode==='badTokenParity'&&body.add_special;
   send({tokens:body.add_special?(bad?[2,4]:[2,3]):[3]});return;
  }
  if(req.url==='/v1/chat/completions'){
   generation++;
   const input=JSON.parse(body.messages[1].content),p=input.allowedOutputs.find(x=>x.focus==='largerRemaining')??input.allowedOutputs.find(x=>x.focus==='budgetBoundary');
   // Positive control needs correct proposal per visible request, not hidden world.
   const chosen=input.question.includes('greater unused balance')?input.allowedOutputs.find(x=>x.focus==='largerRemaining'):input.allowedOutputs.find(x=>x.focus==='budgetBoundary');
   send({usage:{prompt_tokens:mode==='usageMismatch'?99:2,completion_tokens:5},choices:[{finish_reason:'stop',message:{content:JSON.stringify(chosen??p)}}]});return;
  }
  res.writeHead(404);res.end();
 });
 await new Promise(r=>s.listen(0,'127.0.0.1',r));const port=s.address().port,j=join(dir,mode+'.jsonl');
 const child=spawn(process.execPath,[join(here,'hybrid-v2-fault-controller.mjs'),String(port),j,head,'gemma-4-12b'],{stdio:['ignore','pipe','pipe']});let err='';child.stderr.on('data',x=>err+=x);child.stdout.resume();
 const code=await new Promise((r,j)=>{child.on('error',j);child.on('exit',r)});s.closeAllConnections();await new Promise(r=>s.close(r));assert.equal(code,0,err);
 const a=fs.readFileSync(j,'utf8').trim().split('\n').map(JSON.parse),end=a.at(-1),rs=a.filter(x=>x.kind==='RESULT'),nr=a.filter(x=>x.kind==='NOT_RUN');
 let chain=a[0].protocolSHA256;for(const {hash,...e} of a){assert.equal(e.previous,chain);assert.equal(digest(e),hash);chain=hash}
 if(mode==='positive'){
  assert.equal(end.stop,null);assert.equal(rs.length,4);assert.equal(nr.length,0);assert.equal(end.spent.nativeCalls,7);assert.equal(generation,2);
 }else{
  assert(end.stop,mode);assert.equal(rs.length,1,mode);assert.equal(nr.length,3,mode);assert.equal(end.spent.nativeCalls,0,mode);assert.equal(end.spent.exposures,1,mode);
  const after=a.findIndex(x=>x.kind==='RESULT');assert(a.slice(after+1).every(x=>['NOT_RUN','END'].includes(x.kind)),mode);
 }
 results.push({mode,actualHTTPRequests:requests.length,actualLocalModelResponses:generation,attempted:rs.length,notRun:nr.length,nativeCalls:end.spent.nativeCalls,stop:end.stop,events:a});
}
const result={schema:'dh-r55-hybrid-v2-transport-fault-test/v1',status:'ACTUAL_LOCAL_FAULT_INJECTION_PASS',head,scenarios:results.length,negative:6,positive:1,realModelCalls:0,qualification:'NOT_QUALIFIED',results};
fs.writeFileSync(join(here,'hybrid-v2-fault-receipt.json'),JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify({...result,results:results.map(({events,...x})=>x)}))
