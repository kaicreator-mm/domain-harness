/** 有限数值聚合：不隐式转换字符串或缺失值。 */
export interface NumericSummary {
  readonly count:number;readonly sum:number;readonly min:number|null;readonly max:number|null;readonly mean:number|null;
}
export function summarizeNumbers(values:readonly number[],maxRows=100000):NumericSummary{
  if(!Number.isSafeInteger(maxRows)||maxRows<1||maxRows>1000000||values.length>maxRows)throw Error('AGGREGATE_LIMIT');
  let sum=0,compensation=0,min=Infinity,max=-Infinity;
  for(const v of values){
    if(typeof v!=='number'||!Number.isFinite(v))throw Error('AGGREGATE_VALUE');
    const y=v-compensation,t=sum+y;compensation=(t-sum)-y;sum=t;
    if(!Number.isFinite(sum))throw Error('AGGREGATE_OVERFLOW');
    min=Math.min(min,v);max=Math.max(max,v);
  }
  return {count:values.length,sum,min:values.length?min:null,max:values.length?max:null,mean:values.length?sum/values.length:null};
}
export interface NumericGroupRow {readonly group:string;readonly value:number}
export function aggregateGroups(rows:readonly NumericGroupRow[],maxRows=100000,maxGroups=4096){
  if(!Number.isSafeInteger(maxRows)||maxRows<1||maxRows>1000000||rows.length>maxRows||!Number.isSafeInteger(maxGroups)||maxGroups<1||maxGroups>10000)throw Error('AGGREGATE_LIMIT');
  const groups=new Map<string,number[]>();
  for(const r of rows){
    if(typeof r.group!=='string'||!r.group||r.group.length>1024)throw Error('AGGREGATE_GROUP');
    let group=groups.get(r.group);if(!group){if(groups.size>=maxGroups)throw Error('AGGREGATE_LIMIT');group=[];groups.set(r.group,group);}
    group.push(r.value);
  }
  return [...groups].map(([group,values])=>({group,...summarizeNumbers(values,maxRows)}));
}
export type FieldType='string'|'number'|'integer'|'boolean'|'null';
export interface RecordField {readonly name:string;readonly type:FieldType;readonly required?:boolean}
export interface RecordIssue {readonly field:string;readonly code:'MISSING'|'TYPE'|'UNKNOWN'|'ACCESSOR'}
/** 只校验显式平面字段，不隐式转换、执行 getter 或提供通用 JSON Schema 引擎。 */
export function validateRecord(value:unknown,fields:readonly RecordField[],allowUnknown=false):{readonly valid:boolean;readonly issues:readonly RecordIssue[]}{
  if(!value||typeof value!=='object'||Array.isArray(value))throw Error('RECORD_OBJECT');
  if(fields.length>256||Object.keys(value).length>256)throw Error('RECORD_LIMIT');
  const names=new Set<string>(),issues:RecordIssue[]=[];
  for(const f of fields){
    if(typeof f.name!=='string'||!f.name||f.name.length>256||names.has(f.name)||!['string','number','integer','boolean','null'].includes(f.type))throw Error('RECORD_SCHEMA');
    names.add(f.name);const d=Object.getOwnPropertyDescriptor(value,f.name);
    if(!d){if(f.required!==false)issues.push({field:f.name,code:'MISSING'});continue;}
    if(!('value' in d)){issues.push({field:f.name,code:'ACCESSOR'});continue;}
    const v:unknown=d.value;
    const correct=f.type==='null'?v===null:f.type==='integer'?typeof v==='number'&&Number.isSafeInteger(v):f.type==='number'?typeof v==='number'&&Number.isFinite(v):typeof v===f.type;
    if(!correct)issues.push({field:f.name,code:'TYPE'});
  }
  if(!allowUnknown)for(const name of Object.keys(value))if(!names.has(name))issues.push({field:name,code:'UNKNOWN'});
  return {valid:issues.length===0,issues};
}
