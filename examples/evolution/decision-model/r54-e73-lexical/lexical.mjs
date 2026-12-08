// E73 proposal-only lexical comparator, no host or generation authority.
import assert from 'node:assert/strict';
import {bind,project} from '../r52-dm2-compact/compact.mjs';
const key=x=>JSON.stringify([x.action,x.focus,[...x.requestIds].sort()]);
const clean=s=>s.normalize('NFKC').toLowerCase();
function features(s){
 const q=Array.from(clean(s).replace(/[^\p{L}\p{N}]+/gu,''));
 const f=new Set(clean(s).match(/[a-z0-9]+/g)?.map(x=>'w:'+x)??[]);
 for(const n of [2,3])for(let i=0;i+n<=q.length;i++)f.add('c'+n+':'+q.slice(i,i+n).join(''));
 return f;
}
function dot(a,b){let x=0;for(const [k,v] of a)x+=v*(b.get(k)??0);return x}
function unit(a){const n=Math.sqrt(dot(a,a));return new Map([...a].map(([k,v])=>[k,n?v/n:0]))}
function add(a,b,s=1){for(const [k,v] of b)a.set(k,(a.get(k)??0)+v*s)}
export function fitLexical(rows){
 const ps=rows.filter(r=>r.stage==='PROPOSE'),groups=new Map();
 for(const r of ps){const p=r.prompt,g=JSON.stringify([p.language,p.requestIds]);if(!groups.has(g))groups.set(g,[]);groups.get(g).push(r)}
 const models=new Map();
 for(const [g,rs] of groups){
  const df=new Map(),docs=rs.map(r=>features(r.prompt.question));
  for(const d of docs)for(const f of d)df.set(f,(df.get(f)??0)+1);
  const encode=s=>unit(new Map([...features(s)].filter(f=>df.has(f)).map(f=>[f,Math.log((1+rs.length)/(1+df.get(f)))+1])));
  const byClass=new Map();
  for(const r of rs){const k=key(r.completion);if(!byClass.has(k))byClass.set(k,{proposal:r.completion,families:new Map()});const c=byClass.get(k);if(!c.families.has(r.family))c.families.set(r.family,[]);c.families.get(r.family).push(encode(r.prompt.question))}
  const classes=[...byClass.entries()].map(([k,c])=>{const sum=new Map();for(const vs of c.families.values()){const avg=new Map();for(const v of vs)add(avg,v,1/vs.length);add(sum,unit(avg))}return {k,proposal:c.proposal,centroid:unit(sum)}});
  models.set(g,{encode,classes});
 }
 return task=>{
  const p=project(task),g=models.get(JSON.stringify([p.language,p.requestIds]));
  if(!g)return {ranked:[],reason:'UNKNOWN_GROUP'};
  const v=g.encode(p.question);
  return {ranked:g.classes.map(c=>({key:c.k,proposal:structuredClone(c.proposal),score:dot(v,c.centroid)})).sort((a,b)=>b.score-a.score||a.key.localeCompare(b.key))};
 }
}
export function decide(task,ranking,margin){
 assert(Number.isFinite(margin)&&margin>=0&&margin<=1,'MARGIN');
 const [a,b]=ranking.ranked;
 const fallback={action:'ASK',focus:'clarifyCriterion',requestIds:[]};
 if(!a||a.score<=0||a.score-(b?.score??0)<margin||(b&&Math.abs(a.score-b.score)<1e-12))return {status:'ABSTAIN',proposal:fallback,score:a?.score??0};
 bind(task,a.proposal);return {status:'RULE_MATCH',proposal:a.proposal,score:a.score,margin:a.score-(b?.score??0)};
}
export const exact=(a,b)=>key(a)===key(b);
