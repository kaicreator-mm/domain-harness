/** External, finite CPU trainer; accepts only the projected TRAIN rows and an admitted recipe. */
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const start=process.cpuUsage();
const sha=b=>createHash('sha256').update(b).digest('hex');
const q=JSON.parse(readFileSync(0,'utf8'));
const {recipe,rows,limits}=q;
assert(['logit-ridge','cart'].includes(recipe.algorithm));
assert(Array.isArray(recipe.features)&&recipe.features.length>=1&&recipe.features.length<=16);
assert(Array.isArray(rows)&&rows.length>=16&&rows.length<=5000);
assert(rows.every(r=>Array.isArray(r.x)&&r.x.length===recipe.features.length&&r.x.every(x=>Number.isFinite(x)&&Math.abs(x)<=32)&&Number.isFinite(r.y)&&r.y>=0&&r.y<=1));
assert(Number.isSafeInteger(limits.cpuMs)&&limits.cpuMs>0&&limits.cpuMs<=2000);
assert(Number.isSafeInteger(limits.memoryBytes)&&limits.memoryBytes>=64*1024*1024&&limits.memoryBytes<=256*1024*1024);
assert(Number.isSafeInteger(limits.artifactBytes)&&limits.artifactBytes>0&&limits.artifactBytes<=1048576);
const mean=a=>a.reduce((s,x)=>s+x,0)/a.length;
let params,parameterCount,training;
if(recipe.algorithm==='logit-ridge'){
 const n=recipe.features.length+1;
 assert(recipe.ridge===1e-6);
 const pairs=rows.map(r=>[[1,...r.x],Math.log(Math.max(1e-8,r.y)/Math.max(1e-8,1-r.y))]);
 const A=Array.from({length:n},(_,i)=>Array.from({length:n+1},(_,j)=>j===n?pairs.reduce((s,[x,y])=>s+x[i]*y,0):pairs.reduce((s,[x])=>s+x[i]*x[j],0)+(i===j?recipe.ridge:0)));
 for(let i=0;i<n;i++){let k=i;for(let j=i+1;j<n;j++)if(Math.abs(A[j][i])>Math.abs(A[k][i]))k=j;[A[i],A[k]]=[A[k],A[i]];const z=A[i][i];assert(Math.abs(z)>1e-12);for(let j=i;j<=n;j++)A[i][j]/=z;for(let j=0;j<n;j++)if(j!==i){const v=A[j][i];for(let l=i;l<=n;l++)A[j][l]-=v*A[i][l];}}
 const w=A.map(r=>r[n]);params={bias:w[0],coef:w.slice(1)};parameterCount=w.length;
 training={algorithm:'ridge least-squares on logit of simulator soft risk labels',trainMSE:mean(rows.map(r=>(1/(1+Math.exp(-(w[0]+r.x.reduce((s,x,i)=>s+x*w[i+1],0))))-r.y)**2))};
}else{
 assert(recipe.maxDepth===4&&recipe.minLeaf===4);
 const X=rows.map(r=>r.x.map(Math.fround)),Y=rows.map(r=>r.y),t={left:[],right:[],feature:[],threshold:[],value:[]};
 function walk(ix,d){
  const i=t.left.length,y=mean(ix.map(j=>Y[j]));
  for(const [k,v] of Object.entries({left:-1,right:-1,feature:-2,threshold:-2,value:y}))t[k].push(v);
  if(d>=recipe.maxDepth||ix.length<2*recipe.minLeaf)return i;
  const total=ix.reduce((s,j)=>s+Y[j],0),total2=ix.reduce((s,j)=>s+Y[j]*Y[j],0),base=total2-total*total/ix.length;
  let best=null;
  for(let k=0;k<recipe.features.length;k++){
   const ordered=[...ix].sort((a,b)=>X[a][k]-X[b][k]||a-b);let l=0,l2=0;
   for(let p=1;p<ordered.length;p++){const y=Y[ordered[p-1]];l+=y;l2+=y*y;if(p<recipe.minLeaf||ordered.length-p<recipe.minLeaf||X[ordered[p-1]][k]===X[ordered[p]][k])continue;
    const cost=l2-l*l/p+(total2-l2)-(total-l)**2/(ordered.length-p);
    if(best===null||cost<best.cost)best={cost,k,cut:(X[ordered[p-1]][k]+X[ordered[p]][k])/2,l:ordered.slice(0,p),r:ordered.slice(p)};
   }
  }
  if(!best||best.cost>=base-1e-12)return i;
  t.feature[i]=best.k;t.threshold[i]=best.cut;t.left[i]=walk(best.l,d+1);t.right[i]=walk(best.r,d+1);return i;
 }
 walk(rows.map((_,i)=>i),0);
 const predict=x=>{let i=0;while(t.left[i]!==-1)i=Math.fround(x[t.feature[i]])<=t.threshold[i]?t.left[i]:t.right[i];return t.value[i];};
 params={trees:[t]};parameterCount=t.left.length*5;training={algorithm:'deterministic CART regression on simulator soft risk labels',nodes:t.left.length,trainMSE:mean(rows.map(r=>(predict(r.x)-r.y)**2))};
}
const artifact=JSON.stringify({schema:'dm1-tabular-model/v1',config:{route:recipe.algorithm==='logit-ridge'?'linear':'tree',objective:'binary-outcome',features:recipe.features,seed:123},params})+'\n';
assert(Buffer.byteLength(artifact)<=limits.artifactBytes);
const cpu=process.cpuUsage(start),cpuMs=(cpu.user+cpu.system)/1000,rssBytes=process.resourceUsage().maxRSS*1024;
assert(cpuMs<=limits.cpuMs&&rssBytes<=limits.memoryBytes);
console.log(JSON.stringify({schema:'dh-external-fit/v1',status:'FIT_COMPLETE',artifact,artifactSha256:sha(artifact),parameterCount,training,rows:rows.length,usage:{cpuMs,rssBytes},runtime:process.version}));
