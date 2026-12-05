import assert from 'node:assert/strict';
import {test} from 'node:test';
import {spawn,spawnSync} from 'node:child_process';
import {once} from 'node:events';
import {mkdtemp,rm,readFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {randomUUID} from 'node:crypto';
import {IpcElement} from '@kaicreator/dh-ext-network';
import {solveAssignment} from '@kaicreator/dh-ext-solver';
import {textSimilarity} from '@kaicreator/dh-ext-text';
import {MediaElement} from '@kaicreator/dh-ext-media';
import {CliElement} from '@kaicreator/domain-harness';
test('actual child process IPC on native local endpoint with framed bytes',async()=>{
  const dir=await mkdtemp(join(tmpdir(),'dh-ipc-'));
  const endpoint=process.platform==='win32'?'\\\\.\\pipe\\dh-ext-'+randomUUID():join(dir,'service.sock');
  const child=spawn(process.execPath,['--input-type=module','-e',`
import {createServer} from 'node:net';
const server=createServer(s=>{
  let b=Buffer.alloc(0);
  s.on('error',()=>{});
  s.on('data',d=>{
    b=Buffer.concat([b,d]);if(b.length<4)return;
    const n=b.readUInt32BE(0);if(b.length<4+n)return;
    const body=b.subarray(4,4+n).toString();
    if(body==='wait')return;
    const response=Buffer.from('worker:'+body),header=Buffer.alloc(4);
    header.writeUInt32BE(response.length);
    s.write(header.subarray(0,2));s.end(Buffer.concat([header.subarray(2),response]));
  });
});
server.listen(process.argv[1],()=>process.stdout.write('READY\\n'));
`,endpoint],{stdio:['ignore','pipe','ignore'],windowsHide:true});
  const exited=once(child,'exit');
  try{
    await new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>reject(Error('IPC_TEST_START_TIMEOUT')),5000);
      child.once('error',e=>{clearTimeout(timer);reject(e);});
      child.stdout.once('data',()=>{clearTimeout(timer);resolve();});
    });
    const ipc=new IpcElement({maxBytes:32,timeoutMs:1500});
    assert.equal(Buffer.from(await ipc.request(endpoint,Buffer.from('inventory'))).toString(),'worker:inventory');
    const ac=new globalThis.AbortController();const request=ipc.request(endpoint,Buffer.from('wait'),ac.signal);ac.abort();await assert.rejects(request,/NETWORK_CANCELLED/);
    await assert.rejects(new IpcElement({maxBytes:8,timeoutMs:1500}).request(endpoint,Buffer.from('abcdef')),/IPC_RESPONSE_LIMIT/);
    assert.equal(Buffer.from(await ipc.request(endpoint,Buffer.from('again'))).toString(),'worker:again');
  }finally{child.kill();await exited;await rm(dir,{recursive:true,force:true});}
});
test('minimum cost worker assignment beats greedy and rejects infeasible or exhausted',()=>{
  const tasks=[{id:'a',options:[{resource:'x',cost:1},{resource:'y',cost:2}]},{id:'b',options:[{resource:'x',cost:2},{resource:'y',cost:100}]},{id:'c',options:[{resource:'z',cost:3}]}];
  const limits={maxTransitions:1000,timeoutMs:1000};
  const r=solveAssignment(tasks,limits);assert.equal(r.status,'COMPLETE');assert.deepEqual(r.value,{assignments:{a:'y',b:'x',c:'z'},cost:7});
  assert.equal(solveAssignment([{id:'a',options:[{resource:'x',cost:1}]},{id:'b',options:[{resource:'x',cost:2}]}],limits).status,'REJECT');
  assert.equal(solveAssignment(tasks,{...limits,maxTransitions:1}).status,'UNKNOWN');
});
test('Unicode grapheme fuzzy matching with canonical normalization',()=>{
  assert.deepEqual(textSimilarity('Cafe\u0301','Café'),{distance:0,similarity:1});
  const v=textSimilarity('设备A','设备B');assert.equal(v.distance,1);assert.ok(Math.abs(v.similarity-2/3)<1e-12);
  assert.deepEqual(textSimilarity('👩‍💻','👩‍🔧'),{distance:1,similarity:0});
  assert.throws(()=>textSimilarity('abcd','efgh',4),/TEXT_MATCH_LIMIT/);
});
const ffmpeg=process.env.DH_EXT_FFMPEG,ffprobe=process.env.DH_EXT_FFPROBE;
test('actual audio offset clipping and video frame extraction', {skip:!ffmpeg||!ffprobe},async()=>{
  const dir=await mkdtemp(join(tmpdir(),'dh-media-segments-'));
  try{
    const cli=new CliElement(10000,65536),audio=join(dir,'tone.wav'),clip=join(dir,'clip.wav'),video=join(dir,'colors.mp4'),frame=join(dir,'frame.png');
    await cli.run(ffmpeg,['-nostdin','-v','error','-f','lavfi','-i','aevalsrc=if(lt(t\\,0.5)\\,0\\,0.5*sin(2*PI*440*t)):s=16000','-t','1','-c:a','pcm_s16le',audio]);
    await cli.run(ffmpeg,['-nostdin','-v','error','-f','lavfi','-i','color=red:s=64x32:r=10:d=1','-f','lavfi','-i','color=blue:s=64x32:r=10:d=1','-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0[v]','-map','[v]','-c:v','mpeg4',video]);
    const media=new MediaElement({ffmpeg,ffprobe,timeoutMs:10000,maxInputBytes:1048576});
    const a=await media.audioClipWav(audio,clip,0.6,16000,1,0.2);assert.ok(a.durationSeconds>0.19&&a.durationSeconds<0.21);
    const raw=await readFile(clip),offset=raw.indexOf('data');assert.ok(offset>=0);
    const samples=raw.subarray(offset+8);let nonzero=0;for(let i=0;i+1<samples.length;i+=2)if(Math.abs(samples.readInt16LE(i))>1000)nonzero++;
    assert.ok(nonzero>1000);
    const f=await media.frameAt(video,frame,1.2,32);assert.equal(f.streams[0].width,32);assert.equal(f.streams[0].height,16);
    const px=spawnSync(ffmpeg,['-v','error','-i',frame,'-f','rawvideo','-pix_fmt','rgb24','-frames:v','1','pipe:1'],{timeout:10000,maxBuffer:65536});
    assert.equal(px.status,0);assert.ok(px.stdout[2]>200&&px.stdout[0]<40);
  }finally{await rm(dir,{recursive:true,force:true});}
});
