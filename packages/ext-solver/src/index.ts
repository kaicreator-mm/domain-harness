import type { StandardWorkflowOutcome } from '@kaicreator/domain-harness';

/** 通用离散资源任务；不包含领域订单、工序或业务权限。 */
export interface ResourceTask {
  readonly id:string;
  readonly machine:string;
  readonly duration:number;
  readonly after:readonly string[];
}
export interface ResourceScheduleInput {
  readonly tasks:readonly ResourceTask[];
  readonly horizon:number;
  readonly closed:Readonly<Record<string,readonly number[]>>;
}
export interface ResourceScheduleLimits {
  readonly maxNodes:number;
  readonly timeoutMs:number;
}
export interface ResourceSchedule {
  readonly starts:Record<string,number>;
  readonly makespan:number;
  readonly solver:string;
}
const unknown=(code:string):StandardWorkflowOutcome<never>=>({status:'UNKNOWN',reason:{code,message:code}});
const validPositive=(n:number)=>Number.isSafeInteger(n)&&n>0;

/** 小规模精确资源调度：按拓扑约束搜索可行时间，逐步收紧完成时限。
 * 资源互斥和关闭时段为通用约束；业务必须独立验证领域规则与结果。
 * 达到搜索预算返回 UNKNOWN，不把当前可行解冒充最优。
 */
export function solveResourceSchedule(input:ResourceScheduleInput,limits:ResourceScheduleLimits):StandardWorkflowOutcome<ResourceSchedule>{
  const {tasks,horizon,closed}=input;
  if(!validPositive(limits.maxNodes)||!validPositive(limits.timeoutMs)||
    !validPositive(horizon)||horizon>4096||!tasks.length||tasks.length>64)return unknown('SCHEDULE_LIMIT');
  const byId=new Map(tasks.map(t=>[t.id,t]));
  if(byId.size!==tasks.length||tasks.some(t=>!t.id||!t.machine||!validPositive(t.duration)||
    !Array.isArray(t.after)||t.after.some(a=>!byId.has(a))))return unknown('SCHEDULE_INVALID');
  const occupied=new Map<string,Uint8Array>();
  for(const t of tasks)if(!occupied.has(t.machine))occupied.set(t.machine,new Uint8Array(horizon));
  for(const [machine,slots] of Object.entries(closed)){
    const row=occupied.get(machine);
    if(!Array.isArray(slots)||slots.some(k=>!Number.isSafeInteger(k)||k<0||k>=horizon))return unknown('SCHEDULE_INVALID');
    if(row)for(const k of slots)row[k]=1;
  }
  const sorted:ResourceTask[]=[];
  const ready=new Set<string>();
  while(sorted.length<tasks.length){
    const next=tasks.find(t=>!ready.has(t.id)&&t.after.every(a=>ready.has(a)));
    if(!next)return unknown('SCHEDULE_CYCLE');
    ready.add(next.id);sorted.push(next);
  }
  const finishById=new Map<string,number>();
  const starts=new Map<string,number>();
  let nodes=0;
  const deadline=performance.now()+limits.timeoutMs;
  let exhausted=false;
  function charge():boolean{
    if(++nodes>limits.maxNodes||performance.now()>=deadline){exhausted=true;return false;}
    return true;
  }
  function feasible(index:number,end:number):boolean{
    if(!charge())return false;
    if(index===sorted.length)return true;
    const task=sorted[index]!;
    const earliest=Math.max(0,...task.after.map(a=>finishById.get(a)!));
    const row=occupied.get(task.machine)!;
    for(let start=earliest;start+task.duration<=end;start++){
      if(!charge())return false;
      const finish=start+task.duration;
      let free=true;
      for(let k=start;k<finish;k++)if(row[k]){free=false;break;}
      if(!free)continue;
      row.fill(1,start,finish);starts.set(task.id,start);finishById.set(task.id,finish);
      if(feasible(index+1,end))return true;
      row.fill(0,start,finish);starts.delete(task.id);finishById.delete(task.id);
      if(exhausted)return false;
    }
    return false;
  }
  // 可行性随允许的完成时限单调，二分查找最小可行时限。
  let low=Math.max(...tasks.map(t=>t.duration)),high=horizon;
  if(low>high)return {status:'REJECT',reason:{code:'NO_FEASIBLE_PLAN',message:'NO_FEASIBLE_PLAN'}};
  let best:ResourceSchedule|undefined;
  while(low<=high){
    const end=Math.floor((low+high)/2);
    if(feasible(0,end)){
      const makespan=Math.max(...finishById.values());
      best={starts:Object.fromEntries(starts),makespan,solver:'native-bounded-schedule-v1'};
      for(const task of sorted){
        const start=starts.get(task.id)!;
        occupied.get(task.machine)!.fill(0,start,start+task.duration);
      }
      starts.clear();finishById.clear();high=makespan-1;
    }else{
      if(exhausted)return unknown('SCHEDULE_SEARCH_LIMIT');
      low=end+1;
    }
  }
  return best?{status:'COMPLETE',value:best}:{status:'REJECT',reason:{code:'NO_FEASIBLE_PLAN',message:'NO_FEASIBLE_PLAN'}};
}
export {planDependencies} from './dependencies.js';
export type {DependencyTask,DependencyPlan} from './dependencies.js';
export {solveAssignment} from './assignment.js';
export type {AssignmentOption,AssignmentTask,AssignmentLimits,AssignmentResult} from './assignment.js';
