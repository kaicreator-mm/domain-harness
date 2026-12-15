import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {SpecializedModelElement} from '../inference.js';
import type {SpecializedModelIdentity,SpecializedModelLimits,SpecializedPrediction} from '../inference.js';

export type TabularArchitecture='linear'|'logistic'|'tree'|'rf'|'gbdt'|'mlp';
export type TabularModelConfig=Readonly<{identity:SpecializedModelIdentity;limits:SpecializedModelLimits;artifact:Uint8Array;featureWidth:number}>;
type Vector=readonly number[];
type Scalar=(x:Vector)=>number;
type Obj=Record<string,unknown>;
const sha=(b:Uint8Array)=>createHash('sha256').update(b).digest('hex');
const check=(b:unknown,m='TABULAR_ASSET'):void=>{if(!b)throw Error(m);};
const finite=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v);
function num(v:unknown):number{if(!finite(v))throw Error('TABULAR_NUMBER');return v;}
function integer(v:unknown,min:number,max:number):number{const n=num(v);check(Number.isSafeInteger(n)&&n>=min&&n<=max,'TABULAR_INTEGER');return n;}
function obj(v:unknown):Obj{check(v!==null&&typeof v==='object'&&!Array.isArray(v),'TABULAR_OBJECT');return v as Obj;}
function arr(v:unknown,min:number,max:number):unknown[]{check(Array.isArray(v)&&v.length>=min&&v.length<=max,'TABULAR_ARRAY');return v as unknown[];}
function vec(v:unknown,n:number):number[]{return arr(v,n,n).map(num);}
const dot=(w:Vector,x:Vector,b=0)=>w.reduce((s,v,i)=>s+v*x[i]!,b);
const sigmoid=(x:number)=>1/(1+Math.exp(-x));
const isVector=(x:unknown,n:number):x is Vector=>Array.isArray(x)&&x.length===n&&x.every(finite);
const runtime=()=>readFileSync(new URL(import.meta.url));
export function tabularRuntimeSha256():string{return sha(runtime());}
function nestedTree(value:unknown,width:number,depth=0):Scalar{
  check(depth<=8,'TABULAR_DEPTH');const t=obj(value);
  if(Object.hasOwn(t,'value')){check(Object.keys(t).length===1);const y=num(t.value);return ()=>y;}
  const k=integer(t.k,0,width-1),cut=num(t.cut),l=nestedTree(t.l,width,depth+1),r=nestedTree(t.r,width,depth+1);
  return x=>x[k]!<=cut?l(x):r(x);
}
function arrayTree(v:unknown,width:number,prob:boolean):Scalar{
  const t=obj(v),left=arr(t.left,1,31),n=left.length,right=arr(t.right,n,n),feat=arr(t.feature,n,n),threshold=vec(t.threshold,n),values=vec(t.value,n);
  if(prob)check(values.every(y=>y>=0&&y<=1));
  const seen=new Set<number>();
  function walk(i:number,d:number):Scalar{
    check(d<=4&&!seen.has(i)&&i>=0&&i<n,'TABULAR_TREE');seen.add(i);
    if(left[i]===-1&&right[i]===-1)return ()=>values[i]!;
    const k=integer(feat[i],0,width-1),l=walk(integer(left[i],0,n-1),d+1),r=walk(integer(right[i],0,n-1),d+1);
    return x=>Math.fround(x[k]!)<=threshold[i]!?l(x):r(x);
  }
  const f=walk(0,0);check(seen.size===n);return f;
}
function boostTree(v:unknown,width:number):Scalar{
  const t=arr(v,1,29).map(obj),seen=new Set<number>();
  function walk(i:number):Scalar{
    check(!seen.has(i)&&i>=0&&i<t.length,'TABULAR_BOOST_TREE');seen.add(i);
    const n=t[i]!,y=num(n.value),cut=num(n.num_threshold);
    if(integer(n.is_leaf,0,1)===1)return ()=>y;
    const k=integer(n.feature_idx,0,width-1),l=walk(integer(n.left,0,t.length-1)),r=walk(integer(n.right,0,t.length-1));
    return x=>x[k]!<=cut?l(x):r(x);
  }
  const f=walk(0);check(seen.size===t.length);return f;
}
function compile(a:Obj,arch:TabularArchitecture,width:number,schema:string):{score:Scalar;probability:boolean;work:number}{
  let score:Scalar,probability=false,work:number;
  if(schema==='dm1-tabular-model/v1'||schema==='dm1-tabular-extended/v1'){
    check(a.schema===schema);const c=obj(a.config),p=obj(a.params);
    check(c.objective==='binary-outcome'||c.objective==='cost-regression');
    probability=c.objective==='binary-outcome';
    const features=arr(c.features,width,width);check(features.every(x=>typeof x==='string'&&x.length>0)&&new Set(features).size===width);
    check(c.route===arch||(arch==='logistic'&&c.route==='linear'&&probability));
    if(schema==='dm1-tabular-model/v1'){
      if(c.route==='linear'){const w=vec(p.coef,width),b=num(p.bias);score=x=>{const z=dot(w,x,b);return probability?sigmoid(z):z;};work=width*2+8;}
      else{check(arch==='tree'||arch==='rf');const n=arch==='rf'?16:1,ts=arr(p.trees,n,n).map(t=>arrayTree(t,width,probability));score=x=>ts.reduce((s,t)=>s+t(x),0)/ts.length;work=n*32;}
    }else{
      if(arch==='gbdt'){const b=num(p.base),ts=arr(p.trees,1,24).map(t=>boostTree(t,width));score=x=>{let z=b;for(const t of ts)z+=t(x);return probability?sigmoid(z):z;};work=ts.length*64+8;}
      else{check(arch==='mlp');const weights=arr(p.weights,2,2),biases=arr(p.biases,2,2);
        const w0=arr(weights[0],width,width).map(v=>vec(v,12)),w1=arr(weights[1],12,12).map(v=>vec(v,1)),b0=vec(biases[0],12),b1=vec(biases[1],1);
        score=x=>{const z=b0.map((b,j)=>Math.max(0,x.reduce((s,v,k)=>s+v*w0[k]![j]!,b)));const y=z.reduce((s,v,k)=>s+v*w1[k]![0]!,b1[0]!);return probability?sigmoid(y):y;};work=width*24+64;}
    }
  }else if(schema==='dm1-r5-data-model/v1'){
    check(a.schema===schema);const m=obj(a.model);probability=m.type==='logistic';
    check(m.type===arch||(m.type==='boost'&&arch==='gbdt'));
    if(m.type==='linear'||m.type==='logistic'){const w=vec(m.w,width+1);score=x=>{const y=dot(w,[1,...x]);return probability?sigmoid(y):y;};work=2*width+8;}
    else if(m.type==='boost'){const b=num(m.bias),rate=num(m.rate),ts=arr(m.trees,1,64).map(t=>nestedTree(t,width));score=x=>b+rate*ts.reduce((s,t)=>s+t(x),0);work=ts.length*32+8;}
    else{check(m.type==='mlp');const w=arr(m.W,1,64).map(v=>vec(v,width+1)),u=vec(m.u,w.length+1);score=x=>dot(u,[1,...w.map(v=>Math.tanh(dot(v,[1,...x])))]);work=w.length*(2*width+8)+16;}
  }else if(schema==='r4-hdw/v1'){
    check(width===28&&a.D===width);const h=integer(a.H,0,64),w=vec(a.w,h?h*width+2*h+1:width);check((h===0&&arch==='linear')||(h>0&&arch==='mlp'));
    score=h?x=>{const z=Array.from({length:h},(_,i)=>Math.tanh(dot(w.slice(i*width,(i+1)*width),x)+w[h*width+i]!));return dot(w.slice(h*width+h,h*width+2*h),z)+w.at(-1)!;}:x=>dot(w,x);work=h?h*(4*width+16):width*2+8;
  }else throw Error('TABULAR_SCHEMA');
  return {score,probability,work};
}
/** Scalar operator. Legacy action projection, rescaling and native optimizer stay in role/domain composition. */
function scalar(config:TabularModelConfig,allowed:readonly TabularArchitecture[]):SpecializedModelElement<Vector,number>{
  const width=integer(config.featureWidth,1,config.identity.schema==='dm1-r5-data-model/v1'?128:64),arch=config.identity.architecture as TabularArchitecture;
  check(allowed.includes(arch),'TABULAR_ARCHITECTURE');
  return new SpecializedModelElement<Vector,number>({...config,runtime:runtime(),load:artifact=>{
    check(artifact.byteLength<=1048576,'TABULAR_ARTIFACT_SIZE');const a=obj(JSON.parse(Buffer.from(artifact).toString('utf8')));const m=compile(a,arch,width,config.identity.schema);
    check(config.limits.workUnits>=m.work+width*4,'TABULAR_WORK_LIMIT');
    return {validateInput:(x):x is Vector=>isVector(x,width),validateOutput:(x):x is number=>finite(x)&&(!m.probability||x>=0&&x<=1),infer:x=>({kind:'prediction',value:m.score(x)})};
  }});
}
export const createLinearModelElement=(config:TabularModelConfig)=>scalar(config,['linear','logistic']);
export const createDecisionTreeModelElement=(config:TabularModelConfig)=>scalar(config,['tree']);
export const createRandomForestModelElement=(config:TabularModelConfig)=>scalar(config,['rf']);
export const createGBDTModelElement=(config:TabularModelConfig)=>scalar(config,['gbdt']);
export const createMLPModelElement=(config:TabularModelConfig)=>scalar(config,['mlp']);
export interface CartPolicyInput {readonly features:Vector;readonly offered:readonly string[]}
export function createCartPolicyModelElement(config:TabularModelConfig):SpecializedModelElement<CartPolicyInput,string>{
  check(config.identity.architecture==='tree'&&config.identity.schema==='dm1-b-exposed-duration-cap-tree/v1'&&config.featureWidth===3);
  return new SpecializedModelElement<CartPolicyInput,string>({...config,runtime:runtime(),load:artifact=>{
    check(artifact.byteLength<=1048576);const a=obj(JSON.parse(Buffer.from(artifact).toString('utf8')));check(a.schema===config.identity.schema);
    const labels=arr(a.labels,1,64);check(labels.every(v=>typeof v==='string'&&v.length>0)&&new Set(labels).size===labels.length);
    const features=arr(a.features,3,3);check(features.every(v=>typeof v==='string')&&new Set(features).size===3);
    function walk(v:unknown,d:number): (x:Vector)=>string{
      check(d<=8);const t=obj(v);if(Object.hasOwn(t,'leaf')){check(typeof t.leaf==='string'&&labels.includes(t.leaf));const leaf=t.leaf as string;return ()=>leaf;}
      check(d<8);const k=integer(t.feature,0,2),cut=num(t.threshold),l=walk(t.left,d+1),r=walk(t.right,d+1);return x=>x[k]!<=cut?l(x):r(x);
    }
    const f=walk(a.tree,0);check(config.limits.workUnits>=256);
    return {validateInput:(v):v is CartPolicyInput=>{if(!v||typeof v!=='object')return false;const x=v as CartPolicyInput;return isVector(x.features,3)&&Array.isArray(x.offered)&&x.offered.length<=64&&x.offered.every(id=>typeof id==='string'&&labels.includes(id))&&new Set(x.offered).size===x.offered.length;},
      validateOutput:(v,x):v is string=>typeof v==='string'&&x.offered.includes(v),
      infer:(x):SpecializedPrediction<string>=>{const y=f(x.features);return x.offered.includes(y)?{kind:'prediction',value:y}:{kind:'abstain'};}};
  }});
}
