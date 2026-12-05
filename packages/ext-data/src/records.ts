import {contentFingerprint,type FingerprintValue} from './index.js';
/** CSV string records, explicit resource limits. No implicit header or scalar coercion. */
export interface CsvLimits {readonly maxBytes:number;readonly maxRows:number;readonly maxColumns:number}
function check(l:CsvLimits){if(![l.maxBytes,l.maxRows,l.maxColumns].every(n=>Number.isSafeInteger(n)&&n>0))throw Error('CSV_LIMIT');}
export function parseCsv(text:string,l:CsvLimits):string[][]{
  check(l);if(Buffer.byteLength(text)>l.maxBytes)throw Error('CSV_LIMIT');
  if(text.charCodeAt(0)===0xfeff)text=text.slice(1);
  if(!text.length)return [];
  const rows:string[][]=[];let row:string[]=[],field='',quoted=false,closed=false,started=false;
  const push=()=>{if(row.length>=l.maxColumns)throw Error('CSV_LIMIT');row.push(field);field='';closed=false;started=false;};
  const end=()=>{push();if(rows.length>=l.maxRows)throw Error('CSV_LIMIT');rows.push(row);row=[];};
  for(let i=0;i<text.length;i++){
    const c=text[i]!;
    if(quoted){if(c==='"'){if(text[i+1]==='"'){field+='"';i++;}else{quoted=false;closed=true;}}else field+=c;continue;}
    if(c===','){push();continue;}
    if(c==='\n'||c==='\r'){if(c==='\r'&&text[i+1]==='\n')i++;end();continue;}
    if(closed)throw Error('CSV_SYNTAX');
    if(c==='"'){if(started)throw Error('CSV_SYNTAX');quoted=true;started=true;}else{field+=c;started=true;}
  }
  if(quoted)throw Error('CSV_SYNTAX');
  if(row.length||started||closed||field)end();
  return rows;
}
/** Serialize literal CSV cells; callers decide spreadsheet formula-injection policy. */
export function formatCsv(rows:readonly (readonly string[])[],l:CsvLimits):string{
  check(l);if(rows.length>l.maxRows)throw Error('CSV_LIMIT');let bytes=0;const out:string[]=[];
  for(const row of rows){
    if(!row.length||row.length>l.maxColumns)throw Error('CSV_LIMIT');
    const cells:string[]=[];
    for(const v of row){
      if(typeof v!=='string')throw Error('CSV_VALUE');
      const raw=Buffer.byteLength(v);if(raw>l.maxBytes-bytes)throw Error('CSV_LIMIT');
      const s=/[",\r\n]/u.test(v)||v===''?'"'+v.replaceAll('"','""')+'"':v;
      bytes+=Buffer.byteLength(s)+(cells.length?1:0);if(bytes>l.maxBytes)throw Error('CSV_LIMIT');cells.push(s);
    }
    bytes+=2;if(bytes>l.maxBytes)throw Error('CSV_LIMIT');out.push(cells.join(',')+'\r\n');
  }
  return out.join('');
}
export interface KeyedRecord {readonly id:string;readonly value:FingerprintValue}
/** Compare immutable keyed values; duplicate or missing identities are rejected. */
export function diffRecords(before:readonly KeyedRecord[],after:readonly KeyedRecord[],maxRows=4096){
  if(!Number.isSafeInteger(maxRows)||maxRows<1||before.length+after.length>maxRows)throw Error('RECORD_LIMIT');
  function index(rows:readonly KeyedRecord[]){
    const m=new Map<string,string>();for(const r of rows){
      if(typeof r.id!=='string'||!r.id||r.id.length>1024||m.has(r.id))throw Error('RECORD_ID');
      m.set(r.id,contentFingerprint(r.value,65536));
    }return m;
  }
  const a=index(before),b=index(after);
  return {added:[...b.keys()].filter(k=>!a.has(k)),removed:[...a.keys()].filter(k=>!b.has(k)),changed:[...b.keys()].filter(k=>a.has(k)&&a.get(k)!==b.get(k)),unchanged:[...b.keys()].filter(k=>a.has(k)&&a.get(k)===b.get(k))};
}
