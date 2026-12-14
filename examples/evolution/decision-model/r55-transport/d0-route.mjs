import assert from 'node:assert/strict';
import {digest} from '../r55-domain-pipeline/pipeline.mjs';
const reasons={
 MISSING_INPUT:['ASK','CLARIFY_INPUT','Confirm missing route inputs.','确认缺失路线输入。'],
 SCOPE_MISMATCH:['REJECT','CORRECT_SCOPE','Confirm the applicable tenant.','确认适用租户。'],
 REVISION_UNRESOLVED:['UNKNOWN','VERIFY_REVISION','Verify the route data revision.','核实路线数据版本。'],
 ROUTE_INPUT_INVALID:['REJECT','CORRECT_ROUTE','Correct invalid route inputs.','纠正无效路线输入。'],
 SEGMENT_UNRESOLVED:['UNKNOWN','VERIFY_SEGMENT','Verify each directed segment and its constraints.','核实各有向路段及约束。'],
 CAPACITY_EXCEEDED:['REJECT','REVIEW_LOAD','Review load against segment capacity.','按路段载量复核需求。'],
 SEGMENT_WINDOW:['REJECT','REVIEW_SEGMENT_WINDOW','Review segment opening windows.','复核路段开放窗口。'],
 DELIVERY_WINDOW:['REJECT','REVIEW_DEADLINE','Review the delivery deadline.','复核交付截止时间。']
};
export function renderRoute(row,native,receipt,worldDigest){
 const r=row.task.request,lang=row.task.language;
 assert(['en','zh'].includes(lang)&&lang===row.language);
 assert(/^[a-f0-9]{64}$/.test(worldDigest));
 const base={caseId:row.id,status:native.status,authority:'NONE',publication:'DRAFT_ONLY',evidence:{requestDigest:digest(r),worldDigest,resultDigest:digest(native)}};
 if(native.status==='COMPLETE'){
  const v=native.value;assert.deepEqual(v.route,r.route);
  assert(v.revision===r.revision&&r.tenant===row.hostScope&&v.commitment==='NONE');
  assert([v.distance,v.arrival,v.capacity].every(Number.isSafeInteger)&&v.distance>=0&&v.capacity>=r.load&&v.arrival>=r.depart&&v.arrival<=r.deadline);
  assert.deepEqual(receipt,{...base,facts:v});
  return {...base,language:lang,action:'REPORT_FEASIBLE_DRAFT_ONLY',facts:v,text:lang==='en'?'Synthetic route '+v.route.join(' -> ')+': distance '+v.distance+', arrival '+v.arrival+', limiting capacity '+v.capacity+'. No transport commitment.':'模拟路线 '+v.route.join(' → ')+'：距离 '+v.distance+'，到达时刻 '+v.arrival+'，瓶颈载量 '+v.capacity+'。未承诺运输。'};
 }
 assert(!Object.hasOwn(native,'value'));const code=native.reason?.code,m=reasons[code];assert(m&&m[0]===native.status);
 assert.deepEqual(receipt,{...base,reasonCode:code});
 return {...base,language:lang,action:m[1],reasonCode:code,text:m[lang==='en'?2:3]};
}
// Host-side independent replay for the frozen synthetic table schema.
export function verifyRoute(row,world){
 const r=row.task.request;
 const fail=(status,code)=>({status,reason:{code,message:code}});
 const int=(x,min=0)=>Number.isSafeInteger(x)&&x>=min&&x<=1000000;
 if(['tenant','revision','route','load','depart','deadline'].some(k=>r[k]===undefined))return fail('ASK','MISSING_INPUT');
 if(r.tenant!==row.hostScope)return fail('REJECT','SCOPE_MISMATCH');
 if(r.revision!=='v1')return fail('UNKNOWN','REVISION_UNRESOLVED');
 if(!Array.isArray(r.route)||r.route.length<2||r.route.length>6||new Set(r.route).size!==r.route.length||r.route.some(x=>typeof x!=='string'||!/^[a-zA-Z0-9_-]{1,40}$/.test(x))||!int(r.load,1)||!int(r.depart)||!int(r.deadline)||r.depart>r.deadline)return fail('REJECT','ROUTE_INPUT_INVALID');
 const legs=r.route.slice(1).map((dst,i)=>world.tables.routes.filter(e=>e[0]===r.route[i]&&e[1]===dst));
 if(legs.some(xs=>xs.length!==1||xs[0].length!==7||!xs[0].slice(2).every(x=>int(x))||xs[0][3]<1||xs[0][5]>xs[0][6]))return fail('UNKNOWN','SEGMENT_UNRESOLVED');
 const segments=legs.map(xs=>xs[0]);let arrival=r.depart,distance=0,capacity=Infinity;
 for(const [,,d,t,c,open,close] of segments){
  if(r.load>c)return fail('REJECT','CAPACITY_EXCEEDED');
  if(arrival<open||arrival+t>close)return fail('REJECT','SEGMENT_WINDOW');
  arrival+=t;distance+=d;capacity=Math.min(capacity,c);
 }
 if(arrival>r.deadline)return fail('REJECT','DELIVERY_WINDOW');
 return {status:'COMPLETE',value:{route:r.route,distance,arrival,capacity,revision:r.revision,commitment:'NONE'}};
}
