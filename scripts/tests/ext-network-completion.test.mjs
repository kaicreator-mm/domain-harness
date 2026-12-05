import assert from 'node:assert/strict';
import {test} from 'node:test';
import {createServer as tcp} from 'node:net';
import {createServer as http} from 'node:http';
import {createHash} from 'node:crypto';
import {setTimeout as delay} from 'node:timers/promises';
import {TcpElement,WebSocketElement} from '@kaicreator/dh-ext-network';
test('TCP consumes ordinary FIN then stable EOF',async()=>{
 const server=tcp(s=>s.end('abc'));
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const client=new TcpElement({maxBytes:64,timeoutMs:1500});
 try{
  await client.connect('127.0.0.1',server.address().port);
  assert.equal(Buffer.from(await client.receive()).toString(),'abc');await delay(100);
  assert.equal(await client.receive(),null);assert.equal(await client.receive(),null);
 }finally{client.close();await new Promise(r=>server.close(r));}
});
test('WebSocket drains accepted messages after normal peer close',async()=>{
 const server=http(),peers=new Set();
 server.on('upgrade',(req,s)=>{
  peers.add(s);s.on('error',()=>{});s.once('close',()=>peers.delete(s));
  const accept=createHash('sha1').update(req.headers['sec-websocket-key']+'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest('base64');
  s.write('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: '+accept+'\r\n\r\n');
  setTimeout(()=>s.write(Buffer.concat([Buffer.from([0x81,3]),Buffer.from('one'),Buffer.from([0x81,3]),Buffer.from('two'),Buffer.from([0x88,2,3,232])])),50);
  s.on('data',()=>s.end());
 });
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const client=new WebSocketElement({maxBytes:64,timeoutMs:1500},4);
 try{
  await client.connect('ws://127.0.0.1:'+server.address().port);
  assert.equal(await client.receive(),'one');await delay(150);assert.equal(await client.receive(),'two');
  await assert.rejects(client.receive(),/WEBSOCKET_CLOSED/);
 }finally{client.close();for(const s of peers)s.destroy();await new Promise(r=>server.close(r));}
});
