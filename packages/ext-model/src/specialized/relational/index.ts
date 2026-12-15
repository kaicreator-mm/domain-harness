import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {SpecializedModelElement} from '../inference.js';
import type {SpecializedModelIdentity,SpecializedModelLimits} from '../inference.js';
export interface RelationalModelConfig {readonly identity:SpecializedModelIdentity;readonly limits:SpecializedModelLimits;readonly artifact:Uint8Array}
export interface SetRankingInput {readonly candidates:readonly {readonly id:string;readonly eligible:boolean;readonly quality:number;readonly load:number;readonly capacity:number}[]}
export interface GraphRankingInput {readonly nodes:readonly {readonly id:string;readonly signal:number;readonly candidate:boolean;readonly eligible:boolean}[];readonly edges:readonly (readonly [string,string])[]}
export type CandidateScores=Readonly<Record<string,number>>;
type Obj=Record<string,unknown>;
const check=(x:unknown):void=>{if(!x)throw Error('RELATIONAL_CONTRACT');};
const finite=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x);
const unit=(x:unknown):x is number=>finite(x)&&x>=0&&x<=1;
const obj=(x:unknown):Obj=>{check(x&&typeof x==='object'&&!Array.isArray(x));return x as Obj;};
const id=(x:unknown):x is string=>typeof x==='string'&&x.length>0&&x.length<=1024&&x!=='ASK';
function vec(x:unknown,n:number):number[]{check(Array.isArray(x)&&x.length===n&&x.every(finite));return x as number[];}
function mat(x:unknown,n:number,m:number):number[][]{check(Array.isArray(x)&&x.length===n);return (x as unknown[]).map(r=>vec(r,m));}
const dot=(a:readonly number[],b:readonly number[])=>a.reduce((s,x,i)=>s+x*b[i]!,0);
const dense=(x:number[],w:number[][],b:number[],relu:boolean)=>b.map((z,j)=>{const y=x.reduce((s,v,i)=>s+v*w[i]![j]!,z);return relu?Math.max(0,y):y;});
const runtime=()=>readFileSync(new URL(import.meta.url));
export const relationalRuntimeSha256=()=>createHash('sha256').update(runtime()).digest('hex');
function setValid(v:unknown):v is SetRankingInput{
 if(!v||typeof v!=='object')return false;const x=(v as SetRankingInput).candidates;
 return Array.isArray(x)&&x.length>=1&&x.length<=64&&x.every(c=>c&&id(c.id)&&typeof c.eligible==='boolean'&&unit(c.quality)&&unit(c.load)&&unit(c.capacity))&&new Set(x.map(c=>c.id)).size===x.length;
}
function graphValid(v:unknown):v is GraphRankingInput{
 if(!v||typeof v!=='object')return false;const {nodes,edges}=v as GraphRankingInput;
 if(!Array.isArray(nodes)||nodes.length<1||nodes.length>128||!nodes.every(n=>n&&id(n.id)&&unit(n.signal)&&typeof n.candidate==='boolean'&&typeof n.eligible==='boolean')||!Array.isArray(edges)||edges.length>8128)return false;
 const by=new Map(nodes.map((n,i)=>[n.id,i]));if(by.size!==nodes.length)return false;const seen=new Set<string>();
 for(const e of edges){if(!Array.isArray(e)||e.length!==2||!by.has(e[0])||!by.has(e[1])||e[0]===e[1])return false;const a=by.get(e[0])!,b=by.get(e[1])!,k=Math.min(a,b)+':'+Math.max(a,b);if(seen.has(k))return false;seen.add(k);}
 return true;
}
function scoresValid(v:unknown,ids:string[]):v is CandidateScores{
 if(!v||typeof v!=='object'||Array.isArray(v))return false;const o=v as Obj;
 return Object.keys(o).length===ids.length&&ids.every(k=>Object.hasOwn(o,k)&&finite(o[k]));
}
function asset(bytes:Uint8Array,schema:string,route:string):Obj{
 check(bytes.byteLength<=1048576);const a=obj(JSON.parse(Buffer.from(bytes).toString('utf8'))),c=obj(a.config);
 check(a.schema===schema&&c.route===route&&c.seed===123&&typeof c.recipeDigest==='string'&&/^[a-f0-9]{64}$/.test(c.recipeDigest));return a;
}
function setModel(config:RelationalModelConfig,route:'mlp'|'deep_sets'):SpecializedModelElement<SetRankingInput,CandidateScores>{
 check(config.identity.architecture===route&&config.identity.schema==='dm1-set-ranking/v1'&&config.limits.workUnits>=65536);
 return new SpecializedModelElement<SetRankingInput,CandidateScores>({...config,runtime:runtime(),load:bytes=>{
  const a=asset(bytes,config.identity.schema,route),c=obj(a.config),p=a.params;
  check(c.objective==='pointwise-expected-cost'||route==='deep_sets'&&c.objective==='pairwise-ranking');
  const dims=route==='mlp'?[[3,12],[12,1]]:[[3,8],[11,8],[8,1]];
  check(Array.isArray(p)&&p.length===2*dims.length);const params=p as unknown[];
  const layers=dims.map(([i,o],k)=>({w:mat(params[2*k],i!,o!),b:vec(params[2*k+1],o!)}));
  const d=(x:number[],i:number,relu:boolean)=>dense(x,layers[i]!.w,layers[i]!.b,relu);
  return {validateInput:setValid,validateOutput:(v,x):v is CandidateScores=>scoresValid(v,x.candidates.filter(c=>c.eligible).map(c=>c.id)),
   infer:v=>{const c=v.candidates.filter(x=>x.eligible);if(!c.length)return {kind:'prediction',value:{}};
    const x=c.map(z=>[z.quality,z.load,z.capacity]);let s:number[];
    if(route==='mlp')s=x.map(z=>d(d(z,0,true),1,false)[0]!);
    else{const h=x.map(z=>d(z,0,true)),pool=h[0]!.map((_,j)=>h.reduce((sum,z)=>sum+z[j]!,0)/h.length);
      s=x.map(z=>d(d(z.concat(pool),1,true),2,false)[0]!);}
    return {kind:'prediction',value:Object.fromEntries(c.map((z,i)=>[z.id,s[i]!]))};}};
 }});
}
export const createSetMLPModelElement=(config:RelationalModelConfig)=>setModel(config,'mlp');
export const createDeepSetsModelElement=(config:RelationalModelConfig)=>setModel(config,'deep_sets');
export function createGNNModelElement(config:RelationalModelConfig):SpecializedModelElement<GraphRankingInput,CandidateScores>{
 check(config.identity.architecture==='gnn'&&config.identity.schema==='dm1-topology-dependency/v1'&&config.limits.workUnits>=524288);
 return new SpecializedModelElement<GraphRankingInput,CandidateScores>({...config,runtime:runtime(),load:bytes=>{
  const a=asset(bytes,config.identity.schema,'gnn'),c=obj(a.config),p=obj(a.params);check(c.objective==='expected-candidate-cost');
  const layers=[4,16].map((width,l)=>({w:mat(p['layers.'+l+'.weight'],8,width),b:vec(p['layers.'+l+'.bias'],8)})),head=mat(p['head.weight'],1,8)[0]!,bias=vec(p['head.bias'],1)[0]!;
  return {validateInput:graphValid,validateOutput:(v,x):v is CandidateScores=>scoresValid(v,x.nodes.filter(n=>n.candidate&&n.eligible).map(n=>n.id)),
   infer:v=>{const {nodes,edges}=v,by=new Map(nodes.map((n,i)=>[n.id,i])),adj=nodes.map(()=>[] as number[]);
    for(const [x,y] of edges){const i=by.get(x)!,j=by.get(y)!;adj[i]!.push(j);adj[j]!.push(i);}
    let X=nodes.map(n=>[n.signal,Number(n.candidate)]);
    for(const {w,b} of layers)X=X.map((x,i)=>{const neighbors=adj[i]!,mean=x.map((_,j)=>neighbors.length?neighbors.reduce((s,k)=>s+X[k]![j]!,0)/neighbors.length:0);const z=x.concat(mean);return w.map((r,j)=>Math.max(0,dot(r,z)+b[j]!));});
    const scores=nodes.flatMap((n,i)=>n.candidate&&n.eligible?[[n.id,dot(head,X[i]!)+bias] as const]:[]);
    return {kind:'prediction',value:Object.fromEntries(scores)};}};
 }});
}
