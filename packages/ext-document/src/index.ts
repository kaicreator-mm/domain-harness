import {CliElement} from '@kaicreator/domain-harness';
import {stat} from 'node:fs/promises';
import {isAbsolute} from 'node:path';
import {fileURLToPath} from 'node:url';
export type DocumentFormat='docx'|'xlsx'|'html'|'pdf';
export interface DocumentSection {readonly name:string;readonly text:string;readonly rows?:readonly (readonly string[])[]}
export interface DocumentResult {readonly format:DocumentFormat;readonly sections:readonly DocumentSection[]}
export interface DocumentLimits {readonly timeoutMs:number;readonly maxInputBytes:number;readonly maxOutputBytes:number;readonly maxRows:number}
const runner=fileURLToPath(new URL('../python/read_document.py',import.meta.url));
/** 可选 Python 文档读取，固定脚本与明确资源预算；不执行宏，不请求外部链接。 */
export class DocumentElement{
  readonly #cli:CliElement;readonly #limits:DocumentLimits;
  constructor(private readonly python:string,limits:DocumentLimits){
    if(!python||!Number.isSafeInteger(limits.maxInputBytes)||limits.maxInputBytes<1||limits.maxInputBytes>64*1024*1024||
       !Number.isSafeInteger(limits.maxOutputBytes)||limits.maxOutputBytes<256||limits.maxOutputBytes>16*1024*1024||
       !Number.isSafeInteger(limits.maxRows)||limits.maxRows<1||limits.maxRows>100000)throw Error('DOCUMENT_LIMIT');
    this.#limits=Object.freeze({...limits});this.#cli=new CliElement(limits.timeoutMs,limits.maxOutputBytes);
  }
  async read(path:string,format:DocumentFormat,signal?:AbortSignal):Promise<DocumentResult>{
    if(!isAbsolute(path)||!['docx','xlsx','html','pdf'].includes(format))throw Error('DOCUMENT_INPUT');
    const st=await stat(path);if(!st.isFile()||st.size>this.#limits.maxInputBytes)throw Error('DOCUMENT_INPUT_LIMIT');
    const raw:unknown=JSON.parse(await this.#cli.run(this.python,[runner,path,format,String(this.#limits.maxInputBytes),String(this.#limits.maxOutputBytes),String(this.#limits.maxRows)],{...(signal?{signal}:{})}));
    if(!raw||typeof raw!=='object'||Array.isArray(raw))throw Error('DOCUMENT_RESPONSE');
    const r=raw as DocumentResult;
    if(r.format!==format||!Array.isArray(r.sections)||r.sections.some(s=>!s||typeof s.name!=='string'||typeof s.text!=='string'||s.rows!==undefined&&(!Array.isArray(s.rows)||s.rows.some((row:unknown)=>!Array.isArray(row)||!row.every(v=>typeof v==='string')))))throw Error('DOCUMENT_RESPONSE');
    return r;
  }
}
