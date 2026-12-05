export interface DependencyTask {readonly id:string;readonly after:readonly string[];readonly duration:number}
export interface DependencyPlan {readonly order:readonly string[];readonly layers:readonly (readonly string[])[];readonly earliest:Readonly<Record<string,number>>;readonly criticalPath:readonly string[];readonly makespan:number}
/** 有限 DAG 的稳定拓扑层与关键路径；仅依赖约束，不声称资源互斥排程。 */
export function planDependencies(tasks:readonly DependencyTask[],maxTasks=4096,maxEdges=65536):DependencyPlan{
  if(!Number.isSafeInteger(maxTasks)||maxTasks<1||maxTasks>10000||!Number.isSafeInteger(maxEdges)||maxEdges<0||maxEdges>100000||!tasks.length||tasks.length>maxTasks)throw Error('DEPENDENCY_LIMIT');
  const byId=new Map<string,DependencyTask>(),degree=new Map<string,number>(),next=new Map<string,string[]>();let edges=0;
  for(const t of tasks){
    if(typeof t.id!=='string'||!t.id||t.id.length>1024||byId.has(t.id)||!Number.isSafeInteger(t.duration)||t.duration<1)throw Error('DEPENDENCY_TASK');
    byId.set(t.id,t);next.set(t.id,[]);
  }
  for(const t of tasks){
    edges+=t.after.length;if(edges>maxEdges)throw Error('DEPENDENCY_LIMIT');
    if(new Set(t.after).size!==t.after.length||t.after.some(a=>!byId.has(a)||a===t.id))throw Error('DEPENDENCY_EDGE');
    degree.set(t.id,t.after.length);for(const a of t.after)next.get(a)!.push(t.id);
  }
  const order:string[]=[],layers:string[][]=[],earliest=new Map<string,number>(),finish=new Map<string,number>(),parent=new Map<string,string>();
  let ready=tasks.filter(t=>!degree.get(t.id)).map(t=>t.id).sort();
  let end:string|undefined,makespan=0;
  while(ready.length){
    layers.push(ready);const following:string[]=[];
    for(const id of ready){
      const t=byId.get(id)!;let start=0,prev:string|undefined;
      for(const a of t.after){const f=finish.get(a)!;if(f>start||f===start&&(prev===undefined||a<prev)){start=f;prev=a;}}
      const stop=start+t.duration;if(!Number.isSafeInteger(stop))throw Error('DEPENDENCY_LIMIT');
      earliest.set(id,start);finish.set(id,stop);if(prev!==undefined)parent.set(id,prev);order.push(id);
      if(stop>makespan||stop===makespan&&(end===undefined||id<end)){makespan=stop;end=id;}
      for(const n of next.get(id)!){const d=degree.get(n)!-1;degree.set(n,d);if(!d)following.push(n);}
    }
    ready=following.sort();
  }
  if(order.length!==tasks.length)throw Error('DEPENDENCY_CYCLE');
  const criticalPath:string[]=[];for(let cursor=end;cursor!==undefined;cursor=parent.get(cursor))criticalPath.push(cursor);
  return {order,layers,earliest:Object.fromEntries(earliest),criticalPath:criticalPath.reverse(),makespan};
}
