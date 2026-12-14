import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const check=(x,m)=>{if(!x)throw Error(m)};
const keys=(o,k)=>o&&typeof o==='object'&&Object.keys(o).sort().join('|')===k.slice().sort().join('|');
const sigmoid=x=>1/(1+Math.exp(-x));
export function loadModel(path,digest){
 const b=readFileSync(path);
 check(b.length<=1048576&&/^[a-f0-9]{64}$/.test(digest)&&createHash('sha256').update(b).digest('hex')===digest,'artifact identity');
 const a=JSON.parse(b),c=a.config,p=a.params;
 check(keys(a,['schema','config','params'])&&a.schema==='dm1-tabular-extended/v1'&&keys(c,['route','objective','features','seed'])&&['gbdt','mlp'].includes(c.route)&&['binary-outcome','cost-regression'].includes(c.objective)&&c.seed===123,'recipe');
 const f=['temperature','vibration','load','age',...(c.objective==='cost-regression'?['action_MONITOR','action_INSPECT','action_ASK']:[])];
 check(JSON.stringify(c.features)===JSON.stringify(f),'feature identity');
 if(c.route==='gbdt'){
  check(keys(p,['base','trees'])&&finite(p.base)&&Array.isArray(p.trees)&&p.trees.length>=1&&p.trees.length<=24,'boost shape');
  for(const t of p.trees){
   check(Array.isArray(t)&&t.length>0&&t.length<=29,'tree size');
   const seen=new Set();
   function walk(i){
    check(Number.isInteger(i)&&i>=0&&i<t.length&&!seen.has(i),'tree topology');seen.add(i);
    const n=t[i];check(keys(n,['feature_idx','left','right','is_leaf','num_threshold','value'])&&finite(n.value)&&finite(n.num_threshold)&&[0,1].includes(n.is_leaf),'node');
    if(!n.is_leaf){check(Number.isInteger(n.feature_idx)&&n.feature_idx>=0&&n.feature_idx<f.length,'feature');walk(n.left);walk(n.right)}
   }
   walk(0);check(seen.size===t.length,'unreachable');
  }
 }else{
  check(keys(p,['weights','biases'])&&Array.isArray(p.weights)&&Array.isArray(p.biases)&&p.weights.length===2&&p.biases.length===2,'mlp shape');
  const dims=[f.length,12,1];
  for(let i=0;i<2;i++)check(Array.isArray(p.weights[i])&&p.weights[i].length===dims[i]&&p.weights[i].every(r=>Array.isArray(r)&&r.length===dims[i+1]&&r.every(finite))&&Array.isArray(p.biases[i])&&p.biases[i].length===dims[i+1]&&p.biases[i].every(finite),'mlp dimensions');
 }
 return a;
}
export function predict(a,x){
 check(Array.isArray(x)&&x.length===a.config.features.length&&x.every(finite),'projection');
 let y;
 if(a.config.route==='gbdt'){
  y=a.params.base;
  for(const t of a.params.trees){let i=0;while(!t[i].is_leaf){const n=t[i];i=x[n.feature_idx]<=n.num_threshold?n.left:n.right}y+=t[i].value}
 }else{
  let z=x;
  for(let i=0;i<2;i++)z=a.params.biases[i].map((b,j)=>{const v=z.reduce((s,x,k)=>s+x*a.params.weights[i][k][j],b);return i===0?Math.max(0,v):v});
  y=z[0];
 }
 if(a.config.objective==='binary-outcome')y=sigmoid(y);
 check(finite(y),'prediction');return y;
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const [p,d,q]=process.argv.slice(2);const a=loadModel(p,d);console.log(JSON.stringify(JSON.parse(readFileSync(q,'utf8')).map(x=>predict(a,x))));
}
