import assert from 'node:assert/strict';
import test from 'node:test';
import {createHash} from 'node:crypto';
import {mkdtemp,writeFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {contentFingerprint,fileFingerprint} from '../dist/index.js';
test('保持历史普通数据序列化指纹与明确限制',()=>{
  const expected=createHash('sha256').update('{"a":[1,null,undefined],"b":true}').digest('hex');
  assert.equal(contentFingerprint({b:true,a:[1,null,undefined]}),expected);
  assert.notEqual(contentFingerprint({b:true,a:[2,null,undefined]}),expected);
  assert.throws(()=>contentFingerprint({a:'long'},5),/FINGERPRINT_LIMIT/);
  assert.throws(()=>contentFingerprint({get a(){throw Error('not called');}}),/FINGERPRINT_VALUE/);
  const cyclic={};cyclic.x=cyclic;assert.throws(()=>contentFingerprint(cyclic),/FINGERPRINT_VALUE/);
});
test('实际文件摘要与字节拒绝',async()=>{
  const dir=await mkdtemp(join(tmpdir(),'dh-data-'));
  try{
    const path=join(dir,'input');await writeFile(path,'abc');
    assert.equal(await fileFingerprint(path,3),createHash('sha256').update('abc').digest('hex'));
    await assert.rejects(fileFingerprint(path,2),/FILE_LIMIT/);
  }finally{await rm(dir,{recursive:true,force:true});}
});
