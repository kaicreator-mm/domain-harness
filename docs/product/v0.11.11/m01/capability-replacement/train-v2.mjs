// External-to-SDK tiny technical training, alternative read order; no protected data.
import {writeFileSync} from 'node:fs';
function trainPolicy(){
 const labels=["direct-within","direct-exceeds","read-a","read-b","abstain"];
 const feature=s=>[s.base+(s.a??0)+(s.b??0)-s.cap,+(s.a!==null),+(s.b!==null)];
 // Teacher used solely in external training and exposed development evaluation, never inference.
 const teacher=s=>s.base+(s.a??0)+(s.b??0)>s.cap?1:s.a!==null&&s.b!==null?0:s.b===null?3:2;
 const train=[],dev=[];let families={train:0,dev:0};
 for(const cap of [7,10,14,18])for(let a=1;a<=12;a++)for(let b=1;b<=12;b++){
  const part=(a*31+b*17+cap*13)%5===0?"dev":"train";families[part]++;
  for(const [ka,kb] of [[false,false],[true,false],[false,true],[true,true]]){
   const s={base:4,cap,a:ka?a:null,b:kb?b:null};(part==="train"?train:dev).push({x:feature(s),y:teacher(s)});
  }
 }
 function impurity(rows){const count=Array(labels.length).fill(0);for(const r of rows)count[r.y]++;return 1-count.reduce((n,c)=>n+(c/rows.length)**2,0)}
 function fit(rows,depth=0){
  const counts=Array(labels.length).fill(0);for(const r of rows)counts[r.y]++;
  const bestClass=counts.indexOf(Math.max(...counts));
  if(counts[bestClass]===rows.length||depth>=6)return {leaf:labels[bestClass]};
  let best=null;for(let f=0;f<3;f++){
   const vals=[...new Set(rows.map(r=>r.x[f]))].sort((a,b)=>a-b);
   for(let i=0;i+1<vals.length;i++){const threshold=(vals[i]+vals[i+1])/2,l=rows.filter(r=>r.x[f]<=threshold),r=rows.filter(r=>r.x[f]>threshold);
    const loss=(l.length*impurity(l)+r.length*impurity(r))/rows.length;
    if(!best||loss<best.loss-1e-12)best={f,threshold,l,r,loss};
   }
  }
  if(!best)return {leaf:labels[bestClass]};
  return {feature:best.f,threshold:best.threshold,left:fit(best.l,depth+1),right:fit(best.r,depth+1)};
 }
 const tree=fit(train);const predict=x=>{let t=tree;while(!t.leaf)t=x[t.feature]<=t.threshold?t.left:t.right;return labels.indexOf(t.leaf)};
 const measure=rows=>({count:rows.length,correct:rows.reduce((n,r)=>n+(predict(r.x)===r.y),0)});
 return {artifact:{schema:"dm1-b-exposed-duration-cap-tree/v1",features:["observed_duration_sum_minus_cap","a_observed","b_observed"],labels,tree},receipt:{status:"ACTUAL_EXTERNAL_TINY_TREE_TRAINING_EXPOSED_TECHNICAL_ONLY",families,train:measure(train),dev:measure(dev),training:"CART Gini supervised fit; B-first legal acquisition preference in teacher",source:"M01 exposed six-task Workshop fixture: four known 1-slot tasks; two unresolved repair durations 1..12; supplemental bounded technical duration-cap classification target, not schedule/business quality. Whole family split by (a,b,cap) formula; projected identical states can overlap due hidden values, not independent evaluation.",abstain:"untrained class; explicit contract fixture only, no learned abstain claim",oracle:"NOT_ACCESSED",qualification:false}};
}
const result=trainPolicy();writeFileSync('policy-v2.json',JSON.stringify(result.artifact,null,2)+'\n');writeFileSync('training-v2-receipt.json',JSON.stringify(result.receipt,null,2)+'\n');console.log(JSON.stringify(result.receipt));
