// DM1 only. Dependency-free, data-only model assets; research implementation outside SDK.
// Projection uses numeric state and action attributes; opaque IDs only for binding.
const KINDS=["device-risk","inventory-quantity","relation-candidate","evidence-choice"];
const one=(a,ls)=>ls.map(x=>+(x===a));
const mean=a=>a.reduce((s,x)=>s+x,0)/a.length;
function legal(kind,v){
 if(v.terminal)return [];
 if(kind==="device-risk")return v.unsafe?(v.available?["INSPECT"]:["ASK"]):["MONITOR",...(v.available?["INSPECT"]:[]),"ASK"];
 if(kind==="inventory-quantity")return [...v.quantities.filter(q=>Number.isInteger(q)&&q>=0&&q*v.unit<=v.budget).map(q=>"Q"+q),"ASK"];
 if(kind==="relation-candidate")return [...v.candidates.filter(c=>c.eligible).map(c=>c.id),"ASK"];
 if(kind==="evidence-choice")return ["READ_A","READ_B"].filter(a=>v.available[a]&&!(a in v.observations)&&v.costs[a]<=v.remaining).concat(["CHOOSE_0","CHOOSE_1","ASK"]);
 throw Error("kind");
}
function base(kind,v){
 if(kind==="device-risk")return [v.temperature/4,v.vibration/4,v.age/3,v.load/3,+v.available,+v.unsafe];
 if(kind==="inventory-quantity")return [v.stock/12,v.unit/5,v.budget/30,v.recent/12,v.trend/2,...one(v.category,[0,1,2,3])];
 if(kind==="relation-candidate")return one(v.requestType,[0,1,2,3]);
 if(kind==="evidence-choice")return [v.signal,v.remaining/2,...["READ_A","READ_B"].flatMap(a=>[+v.available[a],v.costs[a]/2,+(a in v.observations),a in v.observations?v.observations[a]:0])];
 throw Error("kind");
}
function features(kind,v,a,pooled=false){
 if(!legal(kind,v).includes(a))throw Error("ineligible");
 const x=base(kind,v);
 if(kind==="device-risk")return [...x,...one(a,["MONITOR","INSPECT","ASK"]),...x.flatMap(z=>one(a,["MONITOR","INSPECT","ASK"]).map(o=>o*z))];
 if(kind==="inventory-quantity"){const q=a==="ASK"?0:Number(a.slice(1));return [...x,+(a==="ASK"),q/8,q*v.unit/40,(v.stock+q-v.recent-v.trend)/20,...x.map(z=>z*q/8)]}
 if(kind==="relation-candidate"){const c=v.candidates.find(c=>c.id===a),r=c?c.relation.map(z=>z/4):[0,0,0],cs=v.candidates.filter(c=>c.eligible),pool=cs.length?[...Array.from({length:3},(_,i)=>mean(cs.map(z=>z.relation[i]/4))),...Array.from({length:3},(_,i)=>Math.max(...cs.map(z=>z.relation[i]/4))),cs.length/6]:Array(7).fill(0);return [...x,...r,+(a==="ASK"),+(!!c&&c.relation[2]===v.requestType),...(pooled?pool:[])]}
 if(kind==="evidence-choice"){const z=one(a,["READ_A","READ_B","CHOOSE_0","CHOOSE_1","ASK"]);return [...x,...z,...x.flatMap(t=>z.map(o=>o*t))]}
 throw Error("kind");
}
function rng(seed){let x=seed>>>0;return ()=>{x=(x+0x6D2B79F5)|0;let t=x;t=Math.imul(t^(t>>>15),t|1);t^=t+Math.imul(t^(t>>>7),t|61);return ((t^(t>>>14))>>>0)/4294967296}}
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
function fitLinear(X,y,{logistic=false,epochs=240,rate=.09,ridge=.002}={}){
 const p=X[0].length,w=Array(p+1).fill(0);for(let t=0;t<epochs;t++){const g=Array(p+1).fill(0);for(let i=0;i<X.length;i++){const z=[1,...X[i]],raw=dot(w,z),e=(logistic?1/(1+Math.exp(-raw)):raw)-y[i];for(let k=0;k<g.length;k++)g[k]+=e*z[k]}for(let k=0;k<w.length;k++)w[k]-=rate*(g[k]/X.length+(k?ridge*w[k]:0))}
 return {type:logistic?"logistic":"linear",w};
}
function treeFit(X,y,ix,depth){const value=mean(ix.map(i=>y[i]));if(depth===0||ix.length<12)return {value};let best=null;for(let k=0;k<X[0].length;k++){const sorted=ix.slice().sort((a,b)=>X[a][k]-X[b][k]);let left=0,left2=0,total=ix.reduce((s,i)=>s+y[i],0),total2=ix.reduce((s,i)=>s+y[i]**2,0);for(let n=1;n<sorted.length;n++){const v=y[sorted[n-1]];left+=v;left2+=v*v;if(n<5||sorted.length-n<5||X[sorted[n-1]][k]===X[sorted[n]][k])continue;const right=total-left,score=left2-left*left/n+(total2-left2)-right*right/(sorted.length-n);if(!best||score<best.score)best={k,cut:(X[sorted[n-1]][k]+X[sorted[n]][k])/2,score,l:sorted.slice(0,n),r:sorted.slice(n)}}}
 if(!best)return {value};return {k:best.k,cut:best.cut,l:treeFit(X,y,best.l,depth-1),r:treeFit(X,y,best.r,depth-1)}
}
function treePredict(t,x){return "value" in t?t.value:treePredict(x[t.k]<=t.cut?t.l:t.r,x)}
function fitBoost(X,y,{rounds=24,depth=3,rate=.15}={}){const bias=mean(y),pred=y.map(()=>bias),trees=[],idx=y.map((_,i)=>i);for(let t=0;t<rounds;t++){const tr=treeFit(X,y.map((v,i)=>v-pred[i]),idx,depth);trees.push(tr);for(let i=0;i<y.length;i++)pred[i]+=rate*treePredict(tr,X[i])}return {type:"boost",bias,rate,trees}}
function fitMLP(X,y,{epochs=100,h=12,seed=42,rate=.025}={}){const R=rng(seed),p=X[0].length,W=Array.from({length:h},()=>Array.from({length:p+1},()=> (R()-.5)*.25)),u=Array.from({length:h+1},()=> (R()-.5)*.25);
 for(let t=0;t<epochs;t++){const idx=X.map((_,i)=>i);for(let k=idx.length-1;k>0;k--){const q=Math.floor(R()*(k+1));[idx[k],idx[q]]=[idx[q],idx[k]]}for(const i of idx){const x=[1,...X[i]],z=W.map(w=>Math.tanh(dot(w,x))),a=[1,...z],e=Math.max(-5,Math.min(5,dot(u,a)-y[i])),du=u.slice();for(let k=0;k<u.length;k++)u[k]-=rate*e*a[k];for(let k=0;k<h;k++){const g=e*du[k+1]*(1-z[k]*z[k]);for(let m=0;m<x.length;m++)W[k][m]-=rate*g*x[m]}}}
 return {type:"mlp",W,u};
}
function predict(m,x){if(m.type==="linear"||m.type==="logistic"){const z=dot(m.w,[1,...x]);return m.type==="logistic"?1/(1+Math.exp(-z)):z}if(m.type==="boost")return m.bias+m.rate*m.trees.reduce((s,t)=>s+treePredict(t,x),0);if(m.type==="mlp")return dot(m.u,[1,...m.W.map(w=>Math.tanh(dot(w,[1,...x])))]);throw Error("model")}
function fitCost(kind,rows,type,pooled=false){const X=[],y=[],scale=kind==="inventory-quantity"?40:8;for(const row of rows){const mask=legal(kind,row.visible);if(mask.slice().sort().join("|")!==row.legal.slice().sort().join("|"))throw Error("mask mismatch");for(const a of mask){const val=row.expectedLoss[a];if(!Number.isFinite(val))throw Error("missing loss");X.push(features(kind,row.visible,a,pooled));y.push(val/scale)}}if(!X.length)throw Error("no rows");const model=type==="linear"?fitLinear(X,y):type==="boost"?fitBoost(X,y):type==="mlp"?fitMLP(X,y):null;if(!model)throw Error("type");return {schema:"dm1-r5-data-model/v1",kind,route:"cost-"+type+(pooled?"-pooled":""),pooled,scale,model,trainStates:rows.length,trainActions:X.length}}
function fitRisk(rows){return {schema:"dm1-r5-data-model/v1",kind:"device-risk",route:"logistic-risk",model:fitLinear(rows.map(r=>base("device-risk",r.visible)),rows.map(r=>+r.observedOutcome.failure),{logistic:true}),trainStates:rows.length}}
function fitInventory(rows,type){const X=rows.map(r=>base("inventory-quantity",r.visible)),y=rows.map(r=>r.observedOutcome.demand/20),model=type==="linear"?fitLinear(X,y):fitBoost(X,y),residuals=y.map((z,i)=>20*(z-predict(model,X[i])));return {schema:"dm1-r5-data-model/v1",kind:"inventory-quantity",route:"demand-"+type+"-native-optimizer",model,residuals,trainStates:rows.length}}
function costs(asset,v){const mask=legal(asset.kind,v);if(!mask.length)throw Error("terminal");if(mask.length===1)return {[mask[0]]:0};
 if(asset.route==="logistic-risk"){const p=predict(asset.model,base(asset.kind,v));return Object.fromEntries(mask.map(a=>[a,a==="ASK"?3:a==="INSPECT"?2:8*p]))}
 if(asset.route.startsWith("demand-")){const p=20*predict(asset.model,base(asset.kind,v));return Object.fromEntries(mask.map(a=>{if(a==="ASK")return [a,8];const q=Number(a.slice(1));return [a,mean(asset.residuals.map(e=>{const d=Math.max(0,p+e);return v.unit*q+3*Math.max(d-v.stock-q,0)+Math.max(v.stock+q-d,0)}))]}))}
 return Object.fromEntries(mask.map(a=>[a,asset.scale*predict(asset.model,features(asset.kind,v,a,asset.pooled))]))
}
function choose(asset,v){const c=costs(asset,v);const a=Object.keys(c).sort((a,b)=>c[a]-c[b]||(a<b?-1:a>b?1:0))[0];if(!Number.isFinite(c[a])||!legal(asset.kind,v).includes(a))throw Error("invalid proposal");return {action:a,origin:legal(asset.kind,v).length===1?"NATIVE_FORCED":"MODEL",scores:c}}
function routes(kind,policy,outcome){const a=[fitCost(kind,policy,"linear"),fitCost(kind,policy,"boost"),fitCost(kind,policy,"mlp")];if(kind==="device-risk")a.push(fitRisk(outcome));if(kind==="inventory-quantity")a.push(fitInventory(outcome,"linear"),fitInventory(outcome,"boost"));if(kind==="relation-candidate")a.push(fitCost(kind,policy,"mlp",true));return a}
function fixture(){const rows={},outcome={},R=rng(717);for(const k of KINDS){rows[k]=[];outcome[k]=[];for(let i=0;i<32;i++){const n=(m)=>Math.floor(R()*m);let v,h;if(k==="device-risk"){v={temperature:n(5),vibration:n(5),age:n(4),load:n(4),unsafe:false,available:true};h={failure:v.temperature>=3}}else if(k==="inventory-quantity"){v={stock:n(7),unit:1+n(3),budget:30,recent:n(12),trend:n(5)-2,category:n(4),quantities:[0,2,4,6,8]};h={demand:v.recent+3}}else if(k==="relation-candidate"){v={requestType:n(4),candidates:Array.from({length:2+n(4)},(_,c)=>({id:"fixture-"+i+"-"+c,eligible:true,relation:[n(5),n(5),n(5)]}))};h={}}else{v={signal:n(2),remaining:2,available:{READ_A:true,READ_B:true},costs:{READ_A:1,READ_B:2},observations:i%2?{READ_A:n(2)}:{}};if(i%2)v.remaining=1;h={}}const l=legal(k,v),cost={};for(const a of l){if(k==="device-risk")cost[a]=a==="ASK"?3:a==="INSPECT"?2:8*+h.failure;else if(k==="inventory-quantity"){const q=a==="ASK"?0:Number(a.slice(1));cost[a]=a==="ASK"?8:v.unit*q+3*Math.max(h.demand-v.stock-q,0)+Math.max(v.stock+q-h.demand,0)}else if(k==="relation-candidate")cost[a]=a==="ASK"?2:6-v.candidates.find(c=>c.id===a).relation[0];else cost[a]=a==="ASK"?3:a.startsWith("READ")?1:Number(a.slice(-1))===(v.observations.READ_A??v.signal)?0:8}rows[k].push({visible:v,legal:l,expectedLoss:cost});outcome[k].push({visible:v,observedOutcome:h})}}return {rows,outcome}}
function smoke(){const {rows,outcome}=fixture(),checks={},results=[];for(const kind of KINDS){const start=Date.now(),as=routes(kind,rows[kind],outcome[kind]);for(const asset of as){const serialized=JSON.stringify(asset),reloaded=JSON.parse(serialized),t=Date.now();let correct=0,finite=true,legalAll=true,parity=true,permutation=true;for(const r of rows[kind]){const p=choose(asset,r.visible),p2=choose(reloaded,r.visible);correct+=+(r.expectedLoss[p.action]===Math.min(...Object.values(r.expectedLoss)));finite&&=Object.values(p.scores).every(Number.isFinite);legalAll&&=r.legal.includes(p.action);parity&&=JSON.stringify(p)===JSON.stringify(p2);if(kind==="relation-candidate"){const reverse={...r.visible,candidates:r.visible.candidates.slice().reverse()},a=choose(reloaded,reverse);permutation&&=p.action===a.action}}const key=kind+"/"+asset.route;checks[key+"/finite"]=finite;checks[key+"/legal"]=legalAll;checks[key+"/reload"]=parity;checks[key+"/permutation"]=permutation;results.push({kind,route:asset.route,fixtureRows:rows[kind].length,trainActions:asset.trainActions??null,artifactJsonBytes:serialized.length,inference32ElapsedMs:Date.now()-t,fixtureOptimalCount:correct})}checks[kind+"/forcedNative"]=kind!=="device-risk"||choose(as[0],{temperature:4,vibration:4,age:1,load:1,unsafe:true,available:true}).action==="INSPECT";results.push({kind,totalFixtureFitElapsedMs:Date.now()-start})}
 checks.noOpaqueFeature=JSON.stringify(features("relation-candidate",{requestType:1,candidates:[{id:"one",eligible:true,relation:[1,2,3]}]},"one",true))===JSON.stringify(features("relation-candidate",{requestType:1,candidates:[{id:"renamed",eligible:true,relation:[1,2,3]}]},"renamed",true));
 checks.changedObservationFeature=JSON.stringify(features("evidence-choice",{signal:0,remaining:1,available:{READ_A:true,READ_B:true},costs:{READ_A:1,READ_B:1},observations:{READ_A:0}},"CHOOSE_0"))!==JSON.stringify(features("evidence-choice",{signal:0,remaining:1,available:{READ_A:true,READ_B:true},costs:{READ_A:1,READ_B:1},observations:{READ_A:1}},"CHOOSE_0"));
 return {checks,results}}

export {KINDS,legal,base,features,fitCost,fitRisk,fitInventory,predict,costs,choose,routes,fixture,smoke};
