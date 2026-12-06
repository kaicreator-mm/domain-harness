import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const check=(x,m)=>{if(!x)throw Error(m)};
const keys=(o,k)=>o&&typeof o==='object'&&Object.keys(o).sort().join('|')===k.slice().sort().join('|');
const sig=x=>1/(1+Math.exp(-x));
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const shape=(a,d)=>d.length?Array.isArray(a)&&a.length===d[0]&&a.every(x=>shape(x,d.slice(1))):finite(a);
export function project(v){
 check(v&&Array.isArray(v.history),'history');
 const n=v.length??v.history.length;check(Number.isInteger(n)&&n>=1&&n<=v.history.length&&v.history.length<=64,'length');
 return {history:v.history.slice(0,n).map(x=>{check(finite(x.signal)&&finite(x.load)&&x.signal>=0&&x.signal<=1&&x.load>=0&&x.load<=1,'feature');return {signal:x.signal,load:x.load}}),length:n};
}
export function loadModel(path,digest){
 const b=readFileSync(path);check(b.length<=1048576&&/^[a-f0-9]{64}$/.test(digest)&&createHash('sha256').update(b).digest('hex')===digest,'artifact identity');
 const a=JSON.parse(b),c=a.config,p=a.params;
 check(keys(a,['schema','config','params'])&&a.schema==='dm1-temporal-risk/v1'&&keys(c,['route','objective','seed','recipeDigest'])&&['gru','tcn'].includes(c.route)&&c.objective==='binary-outcome'&&c.seed===123&&/^[a-f0-9]{64}$/.test(c.recipeDigest),'recipe');
 const dims={'head.weight':[1,8],'head.bias':[1]};
 if(c.route==='gru')Object.assign(dims,{'gru.weight_ih_l0':[24,2],'gru.weight_hh_l0':[24,8],'gru.bias_ih_l0':[24],'gru.bias_hh_l0':[24]});
 else for(let l=0;l<3;l++){dims['conv.'+l+'.weight']=[8,l?8:2,3];dims['conv.'+l+'.bias']=[8]}
 check(keys(p,Object.keys(dims))&&Object.entries(dims).every(([k,d])=>shape(p[k],d)),'params');return a;
}
export function predict(a,v){
 let X=project(v).history.map(x=>[x.signal,x.load]),h;const p=a.params;
 if(a.config.route==='gru'){
  h=Array(8).fill(0);
  for(const x of X){
   const i=p['gru.weight_ih_l0'].map((w,j)=>dot(w,x)+p['gru.bias_ih_l0'][j]);
   const g=p['gru.weight_hh_l0'].map((w,j)=>dot(w,h)+p['gru.bias_hh_l0'][j]);
   h=h.map((old,j)=>{const r=sig(i[j]+g[j]),z=sig(i[j+8]+g[j+8]),n=Math.tanh(i[j+16]+r*g[j+16]);return (1-z)*n+z*old});
  }
 }else{
  for(let l=0;l<3;l++){const w=p['conv.'+l+'.weight'],b=p['conv.'+l+'.bias'],d=2**l;
   X=X.map((_,t)=>w.map((o,j)=>Math.max(0,o.reduce((s,k,i)=>s+k.reduce((q,z,r)=>{const u=t-(2-r)*d;return q+(u>=0?z*X[u][i]:0)},0),b[j]))));
  }h=X.at(-1);
 }
 const y=sig(dot(p['head.weight'][0],h)+p['head.bias'][0]);check(finite(y),'prediction');return y;
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const [p,d,q]=process.argv.slice(2);const a=loadModel(p,d);console.log(JSON.stringify(JSON.parse(readFileSync(q,'utf8')).map(v=>predict(a,v))));
}
