import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const check=(x,m)=>{if(!x)throw Error(m)};
const keys=(o,k)=>o&&typeof o==='object'&&Object.keys(o).sort().join('|')===k.slice().sort().join('|');
const fields=['quality','load','capacity'];
export function project(v){
 check(v&&Array.isArray(v.candidates)&&v.candidates.length>=1&&v.candidates.length<=64,'state');
 const ids=new Set();
 return {candidates:v.candidates.map(c=>{
  check(typeof c.id==='string'&&c.id.length>0&&c.id!=='ASK'&&!ids.has(c.id)&&typeof c.eligible==='boolean','binding');ids.add(c.id);
  const x={id:c.id,eligible:c.eligible};for(const k of fields){check(finite(c[k])&&c[k]>=0&&c[k]<=1,'feature');x[k]=c[k]}return x;
 })};
}
export function loadModel(path,digest){
 const b=readFileSync(path);check(b.length<=1048576&&/^[a-f0-9]{64}$/.test(digest)&&createHash('sha256').update(b).digest('hex')===digest,'artifact identity');
 const a=JSON.parse(b),c=a.config,p=a.params;
 check(keys(a,['schema','config','params'])&&a.schema==='dm1-set-ranking/v1'&&keys(c,['route','objective','seed','recipeDigest'])&&c.seed===123&&/^[a-f0-9]{64}$/.test(c.recipeDigest),'schema');
 check((c.route==='mlp'&&c.objective==='pointwise-expected-cost')||(c.route==='deep_sets'&&['pointwise-expected-cost','pairwise-ranking'].includes(c.objective)),'recipe');
 const dims=c.route==='mlp'?[[3,12],[12,1]]:[[3,8],[11,8],[8,1]];
 check(Array.isArray(p)&&p.length===2*dims.length,'layers');
 dims.forEach(([i,o],k)=>{check(Array.isArray(p[2*k])&&p[2*k].length===i&&p[2*k].every(r=>Array.isArray(r)&&r.length===o&&r.every(finite))&&Array.isArray(p[2*k+1])&&p[2*k+1].length===o&&p[2*k+1].every(finite),'dimensions')});
 return a;
}
const dense=(x,w,b,relu)=>b.map((z,j)=>{const v=x.reduce((s,x,i)=>s+x*w[i][j],z);return relu?Math.max(0,v):v});
export function predict(a,visible){
 const c=project(visible).candidates.filter(x=>x.eligible);if(!c.length)return {};
 const x=c.map(z=>fields.map(k=>z[k]));const p=a.params;let s;
 if(a.config.route==='mlp')s=x.map(z=>dense(dense(z,p[0],p[1],true),p[2],p[3],false)[0]);
 else{const h=x.map(z=>dense(z,p[0],p[1],true));const pool=h[0].map((_,j)=>h.reduce((sum,z)=>sum+z[j],0)/h.length);
 s=x.map(z=>dense(dense(z.concat(pool),p[2],p[3],true),p[4],p[5],false)[0])}
 check(s.every(finite),'nonfinite score');return Object.fromEntries(c.map((z,i)=>[z.id,s[i]]));
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const [p,d,q]=process.argv.slice(2);const a=loadModel(p,d);console.log(JSON.stringify(JSON.parse(readFileSync(q,'utf8')).map(x=>predict(a,x))));
}
