import { createHash } from 'node:crypto';
import { open } from 'node:fs/promises';
import { types } from 'node:util';

/** 受信普通数据的稳定内容表示，与既有 Catalog 排序序列化兼容；不是通用对象序列化。 */
export type FingerprintValue = undefined | null | boolean | number | string |
  readonly FingerprintValue[] | {readonly [key:string]:FingerprintValue};
/** 稳定 SHA256 内容指纹；不代表来源、授权或匿名化。 */
export function contentFingerprint(value:FingerprintValue,maxBytes=1024*1024):string {
  if(!Number.isSafeInteger(maxBytes)||maxBytes<1)throw Error('FINGERPRINT_LIMIT');
  let bytes=0,items=0;
  const seen=new Set<object>(),hash=createHash('sha256');
  const append=(s:string)=>{bytes+=Buffer.byteLength(s);if(bytes>maxBytes)throw Error('FINGERPRINT_LIMIT');hash.update(s);};
  const visit=(v:FingerprintValue,depth:number):void=>{
    if(depth>32||++items>8192)throw Error('FINGERPRINT_LIMIT');
    if(v===undefined||v===null||typeof v==='boolean'||typeof v==='number'||typeof v==='string'){
      if(typeof v==='number'&&!Number.isFinite(v))throw Error('FINGERPRINT_VALUE');
      if(typeof v==='string'&&v.length>maxBytes)throw Error('FINGERPRINT_LIMIT');
      append(JSON.stringify(v)??'undefined');return;
    }
    if(typeof v!=='object'||types.isProxy(v)||seen.has(v))throw Error('FINGERPRINT_VALUE');
    seen.add(v);
    try{
      if(Array.isArray(v)){
        if(v.length>8192-items)throw Error('FINGERPRINT_LIMIT');
        append('[');
        for(let i=0;i<v.length;i++){
          const d=Object.getOwnPropertyDescriptor(v,String(i));
          if(!d||!('value' in d))throw Error('FINGERPRINT_VALUE');
          if(i)append(',');visit(d.value as FingerprintValue,depth+1);
        }
        append(']');return;
      }
      const proto:unknown=Object.getPrototypeOf(v);
      if(proto!==Object.prototype&&proto!==null)throw Error('FINGERPRINT_VALUE');
      const keys=Object.keys(v).sort();
      if(keys.length>8192-items)throw Error('FINGERPRINT_LIMIT');
      append('{');
      for(const [i,k] of keys.entries()){
        const d=Object.getOwnPropertyDescriptor(v,k);
        if(!d||!('value' in d))throw Error('FINGERPRINT_VALUE');
        if(i)append(',');append(JSON.stringify(k));append(':');visit(d.value as FingerprintValue,depth+1);
      }
      append('}');
    }finally{seen.delete(v);}
  };
  visit(value,0);return hash.digest('hex');
}
/** 计算实际普通文件的有界 SHA256；路径与文件使用权限由宿主提供。 */
export async function fileFingerprint(path:string,maxBytes:number):Promise<string>{
  if(!Number.isSafeInteger(maxBytes)||maxBytes<1)throw Error('FILE_LIMIT');
  const file=await open(path,'r');
  try{
    const before=await file.stat();
    if(!before.isFile()||before.size>maxBytes)throw Error('FILE_LIMIT');
    const hash=createHash('sha256'),buf=Buffer.allocUnsafe(64*1024);
    let total=0;
    for(;;){
      const {bytesRead}=await file.read(buf,0,Math.min(buf.length,maxBytes-total+1),null);
      if(!bytesRead)break;
      total+=bytesRead;if(total>maxBytes)throw Error('FILE_LIMIT');
      hash.update(buf.subarray(0,bytesRead));
    }
    const after=await file.stat();
    if(total!==before.size||after.size!==before.size||after.mtimeMs!==before.mtimeMs||after.ctimeMs!==before.ctimeMs)throw Error('FILE_CHANGED');
    return hash.digest('hex');
  }finally{await file.close();}
}

export {parseCsv,formatCsv,diffRecords} from './records.js';
export type {CsvLimits,KeyedRecord} from './records.js';
export {summarizeNumbers,aggregateGroups,validateRecord} from './aggregate.js';
export type {NumericSummary,NumericGroupRow,FieldType,RecordField,RecordIssue} from './aggregate.js';
