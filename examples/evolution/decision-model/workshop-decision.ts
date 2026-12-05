import {StandardWorkflowSession,TypedDecisionElement} from '@kaicreator/domain-harness';
import type {StandardWorkflowOutcome,TypedDecisionRequest,TypedDecisionResult} from '@kaicreator/domain-harness';
import {decideWithStructuredContext} from '../../native-domain-app/combined/decision-context.js';
import type {StructuredDecisionContext} from '../../native-domain-app/combined/decision-context.js';
import {WorkshopElement,validateTasks} from '../../qualification/workshop/plan.js';
import type {Task,Policy,Plan,SolverElement} from '../../qualification/workshop/plan.js';

type Goal='current'|'what-if';
type Confirmed=Readonly<{goal:Goal;scenario?:string}>;
type Facts=Readonly<{tasks:readonly Task[];current?:Policy;scenarios:readonly Policy[]}>;
export type WorkshopDecisionInput=Confirmed|string;
type Prior=Readonly<{role:'user'|'assistant';text:string}>;
const stop=(status:'ASK'|'UNKNOWN'|'REJECT',code:string):StandardWorkflowOutcome<never>=>({status,reason:{code,message:code}});
type Observation=Readonly<{runId:string;scopeId:string;request:TypedDecisionRequest;outcome:StandardWorkflowOutcome<TypedDecisionResult>;label:'UNLABELED';source?:'structured-user'}>;
/** Existing native Workshop remains authority; model suggests a goal only.
 * Caller owns authenticated user confirmation and current snapshot, never supplies
 * model output itself as the confirmation. No effect or calendar modification.
 */
export function runWorkshopDecision(input:WorkshopDecisionInput,facts:Facts,solver:Pick<SolverElement,'solve'>,options:Readonly<{
 decision?:TypedDecisionElement;prior?:Prior;structuredGoal?:StructuredDecisionContext;assetRef:string;current:()=>boolean;
 confirm:(suggestion:Goal)=>Promise<Confirmed|undefined>;
 observe?:(value:Observation)=>void;
}>):Promise<StandardWorkflowOutcome<Plan>>{
 const snapshot=structuredClone(facts);
 return new StandardWorkflowSession({maxCalls:10,maxSteps:20,maxDepth:2},{current:options.current,knowledge:{current:()=>({epoch:1,context:{scope:"workshop",revisions:new Map()}}),equal:Object.is,maxItems:0},limits:{maxWork:20000000,maxEvents:200,maxActiveScopes:8,maxActiveMs:10000,maxSettlementMs:500,maxNoProgress:10},executionFlow:{maxRecords:100}}).run(async root=>{
  if(!snapshot.current||!options.current())return stop('UNKNOWN','WORKSHOP_CURRENT_UNPROVEN');
  const valid=validateTasks(snapshot.tasks,snapshot.current);if(valid.status!=='COMPLETE')return valid;
  if(snapshot.scenarios.length>16||new Set(snapshot.scenarios.map(p=>p.revision)).size!==snapshot.scenarios.length)return stop('REJECT','WORKSHOP_SCENARIOS_INVALID');
  if(typeof input!=='string'&&options.structuredGoal)return stop('REJECT','WORKSHOP_STRUCTURED_GOAL_CONFLICT');
  let selected:Confirmed;
  if(typeof input!=='string')selected=input;
  else {
   const native=/^排程 (current|what-if)(?: ([a-zA-Z0-9_.:-]+))?$/u.exec(input);
   if(native&&!options.structuredGoal)selected={goal:native[1] as Goal,...(native[2]?{scenario:native[2]}:{})};
   else{
    if((!options.decision&&!options.structuredGoal)||!input.trim()||Buffer.byteLength(input)>1024)return stop('ASK','WORKSHOP_GOAL_UNRESOLVED');
    if(options.prior&&(!['user','assistant'].includes(options.prior.role)||!options.prior.text.trim()||Buffer.byteLength(options.prior.text)>1024))return stop('REJECT','WORKSHOP_CONTEXT_INVALID');
    const eligible=snapshot.scenarios.filter(p=>validateTasks(snapshot.tasks,p).status==='COMPLETE');
    if(!eligible.length)return stop('ASK','WORKSHOP_NO_ELIGIBLE_CONTRAST');
    const request:TypedDecisionRequest={decisionId:'workshop.schedule-goal',revision:'1',goal:'Choose current-calendar planning or hypothetical-calendar planning. Do not select a scenario or authorize effects.',factsRef:snapshot.current.revision,planRef:'workshop-goal',assetRefs:[options.assetRef],
     context:{utterance:input,task:'Read-only Workshop scheduling; user confirms goal and hypothetical calendar.',currentPolicy:{revision:snapshot.current.revision,horizon:snapshot.current.horizon,closed:snapshot.current.closed},scenarioOptions:eligible.map(p=>({revision:p.revision,horizon:p.horizon,closed:p.closed})),...(options.prior?{visiblePriorTurn:options.prior}:{})},
     candidates:[{id:'current',definition:'Plan using the currently authorized workshop calendar.'},{id:'what-if',definition:'Compare or plan using a hypothetical calendar, selected by the user.'}]};
    const decision=await decideWithStructuredContext(root,request,options.current,options.decision,options.structuredGoal);
    options.observe?.(structuredClone({runId:root.runId,scopeId:root.scopeId,request,outcome:decision,label:'UNLABELED',...(options.structuredGoal?{source:'structured-user' as const}:{})}));
    if(decision.status!=='COMPLETE')return decision;
    if(decision.value.kind!=='choice'||!['current','what-if'].includes(decision.value.candidateId))return stop('ASK','WORKSHOP_GOAL_UNRESOLVED');
    const confirmed=await root.invoke(()=>options.confirm((decision.value as {candidateId:Goal}).candidateId));
    if(confirmed.status!=='COMPLETE')return confirmed;
    if(!confirmed.value)return stop('ASK','WORKSHOP_GOAL_CONFIRMATION_REQUIRED');
    selected=confirmed.value;
   }
  }
  if(!options.current())return stop('UNKNOWN','WORKSHOP_CURRENT_UNPROVEN');
  if(selected.goal!=='current'&&selected.goal!=='what-if'||selected.goal==='current'&&selected.scenario!==undefined)return stop('REJECT','WORKSHOP_GOAL_INVALID');
  if(selected.goal==='what-if'&&!selected.scenario)return stop('ASK','WORKSHOP_SCENARIO_CONFIRMATION_REQUIRED');
  const policy=selected.goal==='current'?snapshot.current:snapshot.scenarios.find(p=>p.revision===selected.scenario);
  if(!policy)return stop('REJECT','WORKSHOP_SCENARIO_INVALID');
  const verified=await new WorkshopElement(solver,policy).runIn(root,snapshot.tasks);
  if(!options.current())return stop('UNKNOWN','WORKSHOP_CURRENT_UNPROVEN');
  return verified;
 },{goal:"read-only workshop planning",requiredKnowledge:[],terminalReads:0,validate:()=>options.current()?{status:"COMPLETE",value:undefined}:stop("UNKNOWN","WORKSHOP_CURRENT_UNPROVEN")});
}
