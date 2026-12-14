import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
const finite=x=>typeof x==='number'&&Number.isFinite(x),check=(x,m)=>{if(!x)throw Error(m)};
const keys=(o,k)=>o&&typeof o==='object'&&Object.keys(o).sort().join('|')===k.slice().sort().join('|');
const shape=(a,d)=>d.length?Array.isArray(a)&&a.length===d[0]&&a.every(x=>shape(x,d.slice(1))):finite(a);
export function project(v){
 check(v&&Array.isArray(v.nodes)&&v.nodes.length>=1&&v.nodes.length<=128&&Array.isArray(v.edges)&&v.edges.length<=8128,'graph shape');
 const by=new Map();
 const nodes=v.nodes.map((n,i)=>{check(typeof n.id==='string'&&n.id.length>0&&n.id!=='ASK'&&!by.has(n.id)&&typeof n.candidate==='boolean'&&typeof n.eligible==='boolean'&&finite(n.signal)&&n.signal>=0&&n.signal<=1,'node');by.set(n.id,i);return {id:n.id,signal:n.signal,candidate:n.candidate,eligible:n.eligible}});
 const seen=new Set(),edges=v.edges.map(e=>{check(Array.isArray(e)&&e.length===2&&by.has(e[0])&&by.has(e[1])&&e[0]!==e[1],'edge');const k=[by.get(e[0]),by.get(e[1])].sort((a,b)=>a-b).join(':');check(!seen.has(k),'duplicate edge');seen.add(k);return e.slice()});
 return {nodes,edges};
}
export function loadModel(path,digest){
 const b=readFileSync(path);check(b.length<=1048576&&/^[a-f0-9]{64}$/.test(digest)&&createHash('sha256').update(b).digest('hex')===digest,'artifact identity');
 const a=JSON.parse(b),c=a.config,p=a.params;
 check(keys(a,['schema','config','params'])&&a.schema==='dm1-topology-dependency/v1'&&keys(c,['route','objective','seed','recipeDigest'])&&c.route==='gnn'&&c.objective==='expected-candidate-cost'&&c.seed===123&&/^[a-f0-9]{64}$/.test(c.recipeDigest),'recipe');
 const dims={'layers.0.weight':[8,4],'layers.0.bias':[8],'layers.1.weight':[8,16],'layers.1.bias':[8],'head.weight':[1,8],'head.bias':[1]};
 check(keys(p,Object.keys(dims))&&Object.entries(dims).every(([k,d])=>shape(p[k],d)),'params');return a;
}
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
export function predict(a,v){
 const {nodes,edges}=project(v),by=new Map(nodes.map((n,i)=>[n.id,i])),adj=nodes.map(()=>[]);
 for(const [x,y] of edges){const i=by.get(x),j=by.get(y);adj[i].push(j);adj[j].push(i)}
 let X=nodes.map(n=>[n.signal,Number(n.candidate)]);const p=a.params;
 for(let l=0;l<2;l++){
  const w=p['layers.'+l+'.weight'],b=p['layers.'+l+'.bias'];
  X=X.map((x,i)=>{const mean=x.map((_,j)=>adj[i].length?adj[i].reduce((s,k)=>s+X[k][j],0)/adj[i].length:0);const z=x.concat(mean);return w.map((r,j)=>Math.max(0,dot(r,z)+b[j]))});
 }
 const scores=nodes.flatMap((n,i)=>n.candidate&&n.eligible?[[n.id,dot(p['head.weight'][0],X[i])+p['head.bias'][0]]]:[]);
 check(scores.every(([,s])=>finite(s)),'score');return Object.fromEntries(scores);
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const [p,d,q]=process.argv.slice(2);const a=loadModel(p,d);console.log(JSON.stringify(JSON.parse(readFileSync(q,'utf8')).map(v=>predict(a,v))));
}
