import type {StandardWorkflowOutcome} from '@kaicreator/domain-harness';
export interface AssignmentOption {readonly resource:string;readonly cost:number}
export interface AssignmentTask {readonly id:string;readonly options:readonly AssignmentOption[]}
export interface AssignmentLimits {readonly maxTransitions:number;readonly timeoutMs:number}
export interface AssignmentResult {readonly assignments:Readonly<Record<string,string>>;readonly cost:number}
/** 小型一对一最低成本分配。成本为非负安全整数；未列出的边禁止。
 * 预算耗尽为 UNKNOWN；不声称部分分配或当前最优是完整最优。
 */
export function solveAssignment(tasks:readonly AssignmentTask[],limits:AssignmentLimits):StandardWorkflowOutcome<AssignmentResult>{
  const unknown=(code:string):StandardWorkflowOutcome<never>=>({status:'UNKNOWN',reason:{code,message:code}});
  if(!tasks.length||tasks.length>16||!Number.isSafeInteger(limits.maxTransitions)||limits.maxTransitions<1||limits.maxTransitions>10000000||!Number.isSafeInteger(limits.timeoutMs)||limits.timeoutMs<1||limits.timeoutMs>120000)return unknown('ASSIGNMENT_LIMIT');
  const ids=new Set<string>(),resources=new Set<string>();
  for(const task of tasks){
    if(typeof task.id!=='string'||!task.id||task.id.length>1024||ids.has(task.id)||task.options.length>16)return unknown('ASSIGNMENT_INVALID');
    ids.add(task.id);const options=new Set<string>();
    for(const o of task.options){
      if(typeof o.resource!=='string'||!o.resource||o.resource.length>1024||options.has(o.resource)||!Number.isSafeInteger(o.cost)||o.cost<0||o.cost>Math.floor(Number.MAX_SAFE_INTEGER/16))return unknown('ASSIGNMENT_INVALID');
      options.add(o.resource);resources.add(o.resource);
    }
  }
  if(resources.size>16)return unknown('ASSIGNMENT_LIMIT');
  const index=new Map([...resources].sort().map((r,i)=>[r,i]));
  type State={cost:number;chosen:readonly string[]};
  let states=new Map<number,State>([[0,{cost:0,chosen:[]}]]),transitions=0;
  const deadline=performance.now()+limits.timeoutMs;
  for(const task of tasks){
    const next=new Map<number,State>();
    const options=[...task.options].sort((a,b)=>a.resource<b.resource?-1:a.resource>b.resource?1:0);
    for(const [mask,state] of states)for(const o of options){
      if(++transitions>limits.maxTransitions||performance.now()>=deadline)return unknown('ASSIGNMENT_SEARCH_LIMIT');
      const bit=1<<index.get(o.resource)!;if(mask&bit)continue;
      const key=mask|bit,cost=state.cost+o.cost,prior=next.get(key);
      if(!prior||cost<prior.cost)next.set(key,{cost,chosen:[...state.chosen,o.resource]});
    }
    states=next;if(!states.size)return {status:'REJECT',reason:{code:'NO_FEASIBLE_ASSIGNMENT',message:'NO_FEASIBLE_ASSIGNMENT'}};
  }
  let best:State|undefined;
  for(const s of states.values())if(!best||s.cost<best.cost)best=s;
  if(!best)return unknown('ASSIGNMENT_INTERNAL');
  return {status:'COMPLETE',value:{assignments:Object.fromEntries(tasks.map((t,i)=>[t.id,best!.chosen[i]!])),cost:best.cost}};
}
