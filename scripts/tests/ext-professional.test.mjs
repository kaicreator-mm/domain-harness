/** 实际规则、评价、WebSocket 和可选专业工具消费。 */
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {createHash} from 'node:crypto';
import {createServer} from 'node:http';
import {mkdtemp,rm,writeFile,readFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {WebSocketElement} from '@kaicreator/dh-ext-network';
import {findRuleConflicts,matchDecisionRows} from '@kaicreator/dh-ext-rule';
import {classificationMetrics,splitDataset} from '@kaicreator/dh-ext-evaluation';
import {MediaElement} from '@kaicreator/dh-ext-media';
import {DocumentElement} from '@kaicreator/dh-ext-document';
import {CliElement} from '@kaicreator/domain-harness';
test('actual service eligibility decision table and conflicting policy',()=>{
  const rows=[
    {id:'standard',when:[{field:'region',values:['local']},{field:'member',values:[false]}],then:'standard-price'},
    {id:'member',when:[{field:'region',values:['local']},{field:'member',values:[true]}],then:'discount'},
    {id:'external',when:[{field:'region',values:['external']}],then:'review'}];
  assert.deepEqual(matchDecisionRows(rows,{region:'local',member:true}).map(x=>x.then),['discount']);
  assert.deepEqual(matchDecisionRows(rows,{region:'local'}),[]);
  assert.deepEqual(findRuleConflicts(rows),[]);
  assert.deepEqual(findRuleConflicts([...rows,{id:'overlap',when:[{field:'member',values:[true]}],then:'standard-price'}]),[{first:'member',second:'overlap'},{first:'external',second:'overlap'}]);
});
test('classification metrics from explicit independent reference and stable nonleaking group split',()=>{
  const pairs=[{expected:'a',predicted:'a'},{expected:'a',predicted:'b'},{expected:'b',predicted:'b'},{expected:'b',predicted:'b'}];
  const m=classificationMetrics(pairs,['a','b']);
  assert.deepEqual(m.matrix,[[1,1],[0,2]]);assert.equal(m.accuracy,0.75);
  assert.ok(Math.abs(m.macroF1-(2/3+0.8)/2)<1e-12);
  const records=Array.from({length:30},(_,i)=>({id:String(i),group:'conversation-'+Math.floor(i/2),value:i}));
  const result=splitDataset(records,'dataset-v1',0.2,0.2);
  assert.deepEqual(result,splitDataset(records,'dataset-v1',0.2,0.2));
  const assigned=new Map();
  for(const [name,rows] of Object.entries(result))for(const row of rows){assert.ok(!assigned.has(row.group)||assigned.get(row.group)===name);assigned.set(row.group,name);}
  assert.equal(Object.values(result).flat().length,records.length);
  assert.throws(()=>classificationMetrics([{expected:'unknown',predicted:'a'}],['a']),/EVALUATION_LABEL/);
});
test('real loopback websocket client text and binary message exchange',async()=>{
  // Minimal test peer only: trusted short final frames, no production server implementation.
  const server=createServer(),peers=new Set();
  server.on('upgrade',(req,socket,head)=>{
    peers.add(socket);socket.on('error',()=>{});socket.on('close',()=>peers.delete(socket));
    const accept=createHash('sha1').update(req.headers['sec-websocket-key']+'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest('base64');
    socket.write('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: '+accept+'\r\n\r\n');
    let pending=Buffer.alloc(0);
    const data=chunk=>{
      pending=Buffer.concat([pending,chunk]);
      while(pending.length>=6){
        const opcode=pending[0]&15,n=pending[1]&127;
        if(!(pending[0]&128)||!(pending[1]&128)||n>=126){socket.destroy();return;}
        if(pending.length<6+n)return;
        const mask=pending.subarray(2,6),payload=Buffer.from(pending.subarray(6,6+n));pending=pending.subarray(6+n);
        for(let i=0;i<n;i++)payload[i]^=mask[i%4];
        if(opcode===8){socket.end(Buffer.concat([Buffer.from([0x88,n]),payload]));return;}
        if(opcode!==1&&opcode!==2){socket.destroy();return;}
        socket.write(Buffer.concat([Buffer.from([0x80|opcode,n]),payload]));
      }
    };
    socket.on('data',data);if(head.length)data(head);
  });
  await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve);});
  const client=new WebSocketElement({maxBytes:64,timeoutMs:2000});
  try{
    await client.connect('ws://127.0.0.1:'+server.address().port);
    client.send('status:ready');assert.equal(await client.receive(),'status:ready');
    client.send(Uint8Array.from([1,4,8]));assert.deepEqual(await client.receive(),Uint8Array.from([1,4,8]));
    assert.throws(()=>client.send('a'.repeat(65)),/WEBSOCKET_LIMIT/);
    const abort=new globalThis.AbortController(),waiting=client.receive(abort.signal);abort.abort();await assert.rejects(waiting,/NETWORK_CANCELLED/);
    client.send('next');assert.equal(await client.receive(),'next');
  }finally{client.close();for(const peer of peers)peer.destroy();await new Promise(resolve=>server.close(resolve));}
});
const python=process.env.DH_EXT_DOCUMENT_PYTHON,ffmpeg=process.env.DH_EXT_FFMPEG,ffprobe=process.env.DH_EXT_FFPROBE;
test('actual DOCX XLSX and HTML content extraction', {skip:!python},async()=>{
  const dir=await mkdtemp(join(tmpdir(),'dh-document-'));
  try{
    // Generate representative actual ZIP/XML office files; independent expected data below.
    const script=`import sys,zipfile
from pathlib import Path
p=Path(sys.argv[1])
w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
s="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
rel="http://schemas.openxmlformats.org/package/2006/relationships"
ct="http://schemas.openxmlformats.org/package/2006/content-types"
with zipfile.ZipFile(p/"report.docx","w") as z:
 z.writestr("[Content_Types].xml",f'<Types xmlns="{ct}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
 z.writestr("_rels/.rels",f'<Relationships xmlns="{rel}"><Relationship Id="r1" Type="{r}/officeDocument" Target="word/document.xml"/></Relationships>')
 z.writestr("word/document.xml",f'<w:document xmlns:w="{w}"><w:body><w:p><w:r><w:t>维修报告</w:t></w:r></w:p><w:p><w:r><w:t>设备 A</w:t></w:r></w:p></w:body></w:document>')
with zipfile.ZipFile(p/"stock.xlsx","w") as z:
 z.writestr("[Content_Types].xml",f'<Types xmlns="{ct}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
 z.writestr("_rels/.rels",f'<Relationships xmlns="{rel}"><Relationship Id="r1" Type="{r}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
 z.writestr("xl/workbook.xml",f'<workbook xmlns="{s}" xmlns:r="{r}"><sheets><sheet name="Stock" sheetId="1" r:id="r1"/></sheets></workbook>')
 z.writestr("xl/_rels/workbook.xml.rels",f'<Relationships xmlns="{rel}"><Relationship Id="r1" Type="{r}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
 z.writestr("xl/worksheets/sheet1.xml",f'<worksheet xmlns="{s}"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>SKU</t></is></c><c r="C1" t="inlineStr"><is><t>qty</t></is></c></row><row r="2"><c r="A2" t="inlineStr"><is><t>A</t></is></c><c r="C2"><v>3</v></c></row></sheetData></worksheet>')
`;
    await new CliElement(5000,4096).run(python,['-c',script,dir]);
    await writeFile(join(dir,'report.html'),'<h1>维修</h1><script>ignore()</script><p>状态 &amp; 数量</p>');
    const reader=new DocumentElement(python,{timeoutMs:5000,maxInputBytes:1048576,maxOutputBytes:65536,maxRows:10});
    assert.equal((await reader.read(join(dir,'report.docx'),'docx')).sections[0].text,'维修报告\n设备 A');
    assert.deepEqual((await reader.read(join(dir,'stock.xlsx'),'xlsx')).sections[0].rows,[['SKU','','qty'],['A','','3']]);
    assert.equal((await reader.read(join(dir,'report.html'),'html')).sections[0].text,'维修\n状态 & 数量');
    const bounded=new DocumentElement(python,{timeoutMs:5000,maxInputBytes:1048576,maxOutputBytes:65536,maxRows:1});
    await assert.rejects(bounded.read(join(dir,'stock.xlsx'),'xlsx'),/CLI_EXIT/);
  }finally{await rm(dir,{recursive:true,force:true});}
});
test('actual FFmpeg image resize, media metadata, audio conversion and no overwrite',{skip:!ffmpeg||!ffprobe},async()=>{
  const dir=await mkdtemp(join(tmpdir(),'dh-media-'));
  try{
    const cli=new CliElement(10000,65536),input=join(dir,'tone.wav'),image=join(dir,'image.ppm'),out=join(dir,'small.wav'),thumb=join(dir,'small.png');
    await cli.run(ffmpeg,['-nostdin','-v','error','-f','lavfi','-i','sine=frequency=440:sample_rate=44100','-t','0.5','-ac','2','-c:a','pcm_s16le',input]);
    await writeFile(image,Buffer.concat([Buffer.from('P6\n120 60\n255\n'),Buffer.alloc(120*60*3,128)]));
    const media=new MediaElement({ffmpeg,ffprobe,timeoutMs:10000,maxInputBytes:1048576});
    const before=await media.probe(input);assert.equal(before.streams[0].sampleRate,44100);assert.equal(before.streams[0].channels,2);
    const audio=await media.audioWav(input,out,16000,1,0.25);assert.equal(audio.streams[0].sampleRate,16000);assert.equal(audio.streams[0].channels,1);assert.ok(audio.durationSeconds<=0.251);
    const result=await media.thumbnail(image,thumb,40);assert.equal(result.streams[0].width,40);assert.equal(result.streams[0].height,20);
    const original=await readFile(out);
    await assert.rejects(media.audioWav(input,out,16000,1,0.25),/MEDIA_OUTPUT_EXISTS/);
    assert.deepEqual(await readFile(out),original);
  }finally{await rm(dir,{recursive:true,force:true});}
});

test('actual PDF page text via optional pypdf reader',{skip:!python||process.env.DH_EXT_PDF_TEST!=='1'},async()=>{
  const dir=await mkdtemp(join(tmpdir(),'dh-pdf-document-'));
  try{
    // Independent minimal valid PDF: known page text and explicit cross-reference offsets.
    const content='BT /F1 14 Tf 72 700 Td (Maintenance report A-17) Tj ET\n';
    const objects=['<< /Type /Catalog /Pages 2 0 R >>','<< /Type /Pages /Kids [3 0 R] /Count 1 >>','<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>','<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>','<< /Length '+Buffer.byteLength(content)+' >>\nstream\n'+content+'endstream'];
    let pdf='%PDF-1.4\n';const offsets=[0];
    for(const [i,v] of objects.entries()){offsets.push(Buffer.byteLength(pdf));pdf+=(i+1)+' 0 obj\n'+v+'\nendobj\n';}
    const start=Buffer.byteLength(pdf);
    pdf+='xref\n0 6\n0000000000 65535 f \n'+offsets.slice(1).map(n=>String(n).padStart(10,'0')+' 00000 n \n').join('')+'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n'+start+'\n%%EOF\n';
    const path=join(dir,'report.pdf');await writeFile(path,pdf);
    const reader=new DocumentElement(python,{timeoutMs:5000,maxInputBytes:1048576,maxOutputBytes:65536,maxRows:10});
    const result=await reader.read(path,'pdf');
    assert.equal(result.sections.length,1);assert.equal(result.sections[0].name,'1');
    assert.equal(result.sections[0].text.trim(),'Maintenance report A-17');
  }finally{await rm(dir,{recursive:true,force:true});}
});
