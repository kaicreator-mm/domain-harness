import assert from 'node:assert/strict';
import test from 'node:test';
import { createServer } from 'node:http';
import { gzipSync } from 'node:zlib';
import { HttpElement } from '../../src/index.js';

test('真实 HTTP 状态、UTF-8、边界、取消和重定向',async()=>{
  let requests=0,redirected=0;
  let started!:()=>void;
  const active=new Promise<void>(resolve=>{started=resolve;});
  const server=createServer((req,res)=>{
    requests++;
    if(req.url==='/target'){redirected++;res.end('target');return;}
    if(req.url==='/redirect'){res.writeHead(302,{location:'/target'});res.end('redirect');return;}
    if(req.url==='/status'){res.writeHead(422);res.end('拒绝');return;}
    if(req.url==='/large'){res.write('12345');res.end('67890');return;}
    if(req.url==='/compressed'){res.writeHead(200,{'content-encoding':'gzip'});res.end(gzipSync('x'.repeat(200)));return;}
    if(req.url==='/bad'){res.end(Buffer.from([0xc3,0x28]));return;}
    if(req.url==='/slow'){res.write('x');return;}
    if(req.url==='/active'){res.write('x');started();return;}
    let body='';req.setEncoding('utf8');req.on('data',chunk=>{body+=String(chunk);});req.on('end',()=>res.end(body));
  });
  await new Promise<void>(resolve=>server.listen(0,'127.0.0.1',resolve));
  const address=server.address();assert.ok(address&&typeof address!=='string');
  const base='http://127.0.0.1:'+address.port;
  const limits={requestBytes:12,responseBytes:64,timeoutMs:2000,allowTrustedHttp:true};
  const http=new HttpElement(limits);
  const get=(path:string)=>({url:base+path,method:'GET' as const});
  try{
    await assert.rejects(new HttpElement({...limits,allowTrustedHttp:false}).request(get('/')), /HTTP_INVALID_REQUEST/);
    assert.equal(requests,0);
    assert.deepEqual(await http.request({url:base,method:'POST',body:'缅甸语'}),{status:200,body:'缅甸语'});
    assert.deepEqual(await http.request(get('/status')),{status:422,body:'拒绝'});
    const count=requests;
    await assert.rejects(http.request({url:base,method:'POST',body:'中文中文中'}),/HTTP_BYTE_LIMIT/);
    const pre=new AbortController();pre.abort();
    await assert.rejects(http.request(get('/'),pre.signal),/HTTP_CANCELLED/);
    assert.equal(requests,count);
    assert.equal((await http.request(get('/redirect'))).status,302);
    assert.equal(redirected,0);
    await assert.rejects(new HttpElement({...limits,responseBytes:8}).request(get('/large')),/HTTP_BYTE_LIMIT/);
    await assert.rejects(http.request(get('/compressed')),/HTTP_BYTE_LIMIT/);
    await assert.rejects(http.request(get('/bad')),/HTTP_INVALID_RESPONSE/);
    await assert.rejects(new HttpElement({...limits,timeoutMs:100}).request(get('/slow')),/HTTP_TIMEOUT/);
    const controller=new AbortController();
    const pending=http.request(get('/active'),controller.signal);
    await active;controller.abort();
    await assert.rejects(pending,/HTTP_CANCELLED/);
  }finally{await new Promise<void>(resolve=>{server.close(()=>resolve());server.closeAllConnections();});}
});
