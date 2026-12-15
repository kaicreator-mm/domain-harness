import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {SpecializedModelElement} from '../inference.js';
import type {SpecializedModelIdentity,SpecializedModelLimits} from '../inference.js';
export interface TemporalModelConfig {readonly identity:SpecializedModelIdentity;readonly limits:SpecializedModelLimits;readonly artifact:Uint8Array}
export interface TemporalRiskInput {readonly history:readonly {readonly signal:number;readonly load:number}[];readonly length?:number}
type Obj=Record<string,unknown>;
const check=(x:unknown):void=>{if(!x)throw Error('TEMPORAL_CONTRACT');};
const finite=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x);
const unit=(x:unknown):x is number=>finite(x)&&x>=0&&x<=1;
const obj=(x:unknown):Obj=>{check(x&&typeof x==='object'&&!Array.isArray(x));return x as Obj;};
function vec(x:unknown,n:number):number[]{check(Array.isArray(x)&&x.length===n&&x.every(finite));return x as number[];}
function mat(x:unknown,n:number,m:number):number[][]{check(Array.isArray(x)&&x.length===n);return (x as unknown[]).map(r=>vec(r,m));}
function tensor(x:unknown,n:number,m:number,k:number):number[][][]{check(Array.isArray(x)&&x.length===n);return (x as unknown[]).map(r=>mat(r,m,k));}
const dot=(a:readonly number[],b:readonly number[])=>a.reduce((s,x,i)=>s+x*b[i]!,0);
const sig=(x:number)=>1/(1+Math.exp(-x));
const runtime=()=>readFileSync(new URL(import.meta.url));
export const temporalRuntimeSha256=()=>createHash('sha256').update(runtime()).digest('hex');
function valid(v:unknown):v is TemporalRiskInput{
 if(!v||typeof v!=='object')return false;const {history,length}=v as TemporalRiskInput;if(!Array.isArray(history)||history.length<1||history.length>64)return false;
 const n=length??history.length;
 return Number.isSafeInteger(n)&&n>=1&&n<=history.length&&history.slice(0,n).every(x=>x&&unit(x.signal)&&unit(x.load));
}
function model(config:TemporalModelConfig,route:'gru'|'tcn'):SpecializedModelElement<TemporalRiskInput,number>{
 check(config.identity.architecture===route&&config.identity.schema==='dm1-temporal-risk/v1'&&config.limits.workUnits>=65536);
 return new SpecializedModelElement<TemporalRiskInput,number>({...config,runtime:runtime(),load:bytes=>{
  check(bytes.byteLength<=1048576);const a=obj(JSON.parse(Buffer.from(bytes).toString('utf8'))),c=obj(a.config),p=obj(a.params);
  check(a.schema===config.identity.schema&&c.route===route&&c.objective==='binary-outcome'&&c.seed===123&&typeof c.recipeDigest==='string'&&/^[a-f0-9]{64}$/.test(c.recipeDigest));
  const head=mat(p['head.weight'],1,8)[0]!,bias=vec(p['head.bias'],1)[0]!;
  let forward:(x:number[][])=>number[];
  if(route==='gru'){
   const wi=mat(p['gru.weight_ih_l0'],24,2),wh=mat(p['gru.weight_hh_l0'],24,8),bi=vec(p['gru.bias_ih_l0'],24),bh=vec(p['gru.bias_hh_l0'],24);
   forward=X=>{let h=Array<number>(8).fill(0);for(const x of X){const i=wi.map((w,j)=>dot(w,x)+bi[j]!),g=wh.map((w,j)=>dot(w,h)+bh[j]!);
    h=h.map((old,j)=>{const r=sig(i[j]!+g[j]!),z=sig(i[j+8]!+g[j+8]!),n=Math.tanh(i[j+16]!+r*g[j+16]!);return (1-z)*n+z*old;});}return h;};
  }else{
   const layers=[2,8,8].map((width,l)=>({w:tensor(p['conv.'+l+'.weight'],8,width,3),b:vec(p['conv.'+l+'.bias'],8),d:2**l}));
   forward=X=>{for(const {w,b,d} of layers)X=X.map((_,t)=>w.map((o,j)=>Math.max(0,o.reduce((s,k,i)=>s+k.reduce((q,z,r)=>{const u=t-(2-r)*d;return q+(u>=0?z*X[u]![i]!:0);},0),b[j]!))));return X.at(-1)!;};
  }
  return {validateInput:valid,validateOutput:(v):v is number=>unit(v),infer:v=>{const X=v.history.slice(0,v.length??v.history.length).map(x=>[x.signal,x.load]);return {kind:'prediction',value:sig(dot(head,forward(X))+bias)};}};
 }});
}
export const createGRUModelElement=(config:TemporalModelConfig)=>model(config,'gru');
export const createTCNModelElement=(config:TemporalModelConfig)=>model(config,'tcn');
