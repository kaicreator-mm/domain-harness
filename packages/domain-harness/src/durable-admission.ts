import { accepted, rejected, decodePolicy, intersectDurableLimits } from './durable-contract.js';
import type { DurableReply, DurableStoreLimits, OwnerIncarnation, TrustedTime, DurableWorkflowDefinition } from './durable-contract.js';
import { canonicalDurableJson, encodeDurableValue } from './durable-codec.js';
import type { RunRow } from './durable-run.js';

const isInteger=(n:unknown):n is number=>typeof n==='number'&&Number.isSafeInteger(n)&&n>=0;
const isKey=(v:unknown,limit:number):v is string=>typeof v==='string'&&!!v.trim()&&!v.includes('\0')&&Buffer.byteLength(v)<=limit;

export function ownerEncoding(owner:OwnerIncarnation,limits:DurableStoreLimits):DurableReply<string> {
  return canonicalDurableJson(owner,limits,limits.maxRecordBytes);
}
export function readOwner(encoded:string,limits:DurableStoreLimits):DurableReply<OwnerIncarnation> {
  try {
    if (Buffer.byteLength(encoded)>limits.maxRecordBytes) return rejected('BOUND_EXCEEDED');
    const v=JSON.parse(encoded) as Partial<OwnerIncarnation>;
    if (!v||typeof v!=='object'||Object.keys(v).length!==4||!isKey(v.id,limits.maxKeyBytes)||
        !isKey(v.hostId,limits.maxKeyBytes)||!isKey(v.incarnationNonce,limits.maxKeyBytes)||
        !isInteger(v.processId)||v.processId<1) return rejected('STORE_CORRUPT');
    const owner=Object.freeze({id:v.id,hostId:v.hostId,processId:v.processId,incarnationNonce:v.incarnationNonce});
    const canonical=ownerEncoding(owner,limits);
    return canonical.kind==='accepted'&&canonical.value===encoded?accepted(owner):rejected('STORE_CORRUPT');
  } catch {return rejected('STORE_CORRUPT');}
}

/** 仅核对原始时钟源与截止时间。实际 active/settlement 计费仍由后续原生账本接入。 */
export function validateRunClock(row:RunRow,time:TrustedTime,limits:DurableStoreLimits):DurableReply<void> {
  if (!isInteger(row.last_trusted_ms)||time.wallMs<row.last_trusted_ms) return {kind:'unknown',code:'CLOCK_UNPROVEN'};
  if (row.deadline_ms!==null&&(!isInteger(row.deadline_ms)||time.wallMs>=row.deadline_ms)) return rejected('DEADLINE_EXPIRED');
  try {
    if (Buffer.byteLength(row.budget_json)>limits.maxCheckpointBytes) return rejected('BOUND_EXCEEDED');
    const budget=JSON.parse(row.budget_json) as {clockSource?:unknown;requestDigest?:unknown};
    if (budget?.clockSource!==time.sourceId||budget.requestDigest!==row.input_digest) return {kind:'unknown',code:'CLOCK_UNPROVEN'};
    return accepted(undefined);
  } catch {return rejected('STORE_CORRUPT');}
}

/** T01 尚无已执行的持久扣账；根初始账本必须和实际已绑定的 native 描述一致。
 * T03 接入实际累计扣账后须使用相应的持久账本格式和剩余额度校验，不得重建初始余额。
 */
export function validateInitialNativeLedger(row:RunRow,native:Readonly<Record<string,unknown>>,limits:DurableStoreLimits):DurableReply<void> {
  try {
    const budget=JSON.parse(row.budget_json) as {native?:unknown;clockSource?:unknown;remaining?:unknown;requestDigest?:unknown};
    const model=native.model as {maxCalls?:number;maxRetries?:number}|undefined;
    if (row.root_id!==row.run_id || row.parent_id!==null) return rejected('STORE_CORRUPT');
    const expected=canonicalDurableJson({rootId:row.root_id,native,clockSource:budget.clockSource,requestDigest:row.input_digest,remaining:{
      calls:native.maxCalls,steps:native.maxSteps,work:native.maxWork,events:native.maxEvents,activeScopes:native.maxActiveScopes,
      activeMs:native.maxActiveMs,modelCalls:model?.maxCalls??0,modelRetries:model?.maxRetries??0}},limits,limits.maxCheckpointBytes);
    if (expected.kind!=='accepted') return expected;
    if (expected.value!==row.budget_json) return rejected('PIN_MISMATCH');
    return accepted(undefined);
  } catch {return rejected('STORE_CORRUPT');}
}

import { WorkflowResourceLedger, frameScanWork } from './workflow-resource-control.js';
import type { ResourceCharge } from './workflow-resource-control.js';
import type { SQLiteTransaction } from './standard-sqlite.js';
import { logicalBytes } from './durable-storage-budget.js';
import { managedRegionEntryCharge, managedChildEntryCharge, fixedNodeCharge, managedActorEntryCharge, managedRegionOperationCharge } from './workflow-managed-runtime.js';
import { lookupOccurrenceDeclaration, durableDigest, bindDurableDefinition } from './durable-codec.js';
import type { DurableRebindManifest } from './durable-codec.js';
import type { FixedNodeChargeSpec, RegionOperationChargeSpec } from './workflow-managed-runtime.js';
import { decodeRootCheckpoint } from './durable-checkpoint.js';
import type { OccurrenceData } from './durable-checkpoint.js';
import { prepareRunIdentity } from './durable-run.js';
import { durableDefinitionTable } from './durable-schema.js';
import type { BoundDefinition } from './durable-codec.js';

interface StoredReservation {
  readonly admission_id:string;readonly occurrence_id:string;readonly epoch:number;readonly owner_incarnation:string;
  readonly charge_json:string;readonly active_reserved_ms:number;readonly state:'open'|'spent'|'settled';
  readonly model_profile_pin:string|null;readonly model_protocol:string|null;readonly model_body_digest:string|null;
  readonly model_dependency_stamp:string|null;readonly model_policy_digest:string|null;
  readonly model_dispatch_state:'possibly-dispatched'|'observed'|'unknown'|null;
}
/** 仅实际持久模型发送门禁生成；保存摘要，不存提示词或凭据。 */
export interface ModelAttemptSeal {
  readonly profilePin:string;readonly protocol:'openai-chat'|'anthropic-messages';readonly bodyDigest:string;
  readonly dependencyStamp:string;readonly policyDigest:string;
}
const sha=(value:unknown):value is string=>typeof value==='string'&&/^[0-9a-f]{64}$/.test(value);
function validModelSeal(s:ModelAttemptSeal):boolean {
  return !!s&&Object.keys(s).length===5&&sha(s.profilePin)&&sha(s.bodyDigest)&&sha(s.dependencyStamp)&&sha(s.policyDigest)&&
    (s.protocol==='openai-chat'||s.protocol==='anthropic-messages');
}
function validModelRow(item:StoredReservation):boolean {
  if(item.model_dispatch_state===null)return [item.model_profile_pin,item.model_protocol,item.model_body_digest,item.model_dependency_stamp,item.model_policy_digest].every(v=>v===null);
  return ['possibly-dispatched','observed','unknown'].includes(item.model_dispatch_state)&&item.admission_id.startsWith('model:')&&
    item.state==='spent'&&item.active_reserved_ms===0&&sha(item.model_profile_pin)&&sha(item.model_body_digest)&&sha(item.model_dependency_stamp)&&sha(item.model_policy_digest)&&
    (item.model_protocol==='openai-chat'||item.model_protocol==='anthropic-messages');
}
export interface SafeCheckpointSeal {readonly digest:string;readonly revision:number;readonly occurrenceRevision:number}
export interface OperationRecoverySeal {
  readonly operationId:string;readonly descriptorDigest:string;readonly digest:string;readonly continuation:string;
  readonly resume:string;readonly slot:string;readonly revision:number;readonly occurrenceRevision:number;
}
interface RootReservation extends StoredReservation {readonly charge:ResourceCharge;readonly checkpoint?:SafeCheckpointSeal;readonly result?:SafeCheckpointSeal;readonly recovery?:OperationRecoverySeal}
function validRecoverySeal(value:unknown,row:RunRow,p:DurableStoreLimits,tx:SQLiteTransaction):value is OperationRecoverySeal {
  if(!value||typeof value!=='object')return false;
  const x=value as Partial<OperationRecoverySeal>;
  return Object.keys(x).length===8&&[x.operationId,x.descriptorDigest,x.digest].every(v=>typeof v==='string'&&/^[0-9a-f]{64}$/.test(v))&&
    [x.continuation,x.resume,x.slot].every(v=>isKey(v,p.maxKeyBytes))&&x.continuation!==x.resume&&isInteger(x.revision)&&x.revision>0&&x.revision<=row.revision&&
    isInteger(x.occurrenceRevision)&&x.occurrenceRevision<=x.revision&&
    !!tx.get<{n:number}>('SELECT 1 AS n FROM dh_operation WHERE operation_id=? AND run_id=? AND scope_id=? AND occurrence_id=? AND operation_slot=? AND descriptor_digest=?',
      [x.operationId!,row.run_id,row.scope_id,row.run_id,x.slot!,x.descriptorDigest!]);
}
function validSeal(seal:unknown):seal is SafeCheckpointSeal {
  if(!seal||typeof seal!=='object') return false;
  const v=seal as Partial<SafeCheckpointSeal>;
  return Object.keys(v).length===3&&typeof v.digest==='string'&&/^[0-9a-f]{64}$/.test(v.digest)&&
    isInteger(v.revision)&&v.revision>0&&isInteger(v.occurrenceRevision)&&v.occurrenceRevision>0&&v.occurrenceRevision<=v.revision;
}
interface RegionBudget {readonly id:string;readonly maxWork:number;readonly charge:ResourceCharge;readonly frameCost:number;readonly live:boolean;readonly pinDigest:string;readonly inputDigest:string;readonly projection:string;readonly resultDigest?:string}
type ChildDefinition=BoundDefinition<unknown,Record<string,unknown>,unknown,unknown,string>;
export interface ChildBudget {
  readonly id:string;readonly pinDigest:string;readonly inputDigest:string;readonly maxWork:number;readonly frameCost:number;
  readonly charge:ResourceCharge;readonly checkpointDigest:string;readonly bound:ChildDefinition;readonly state:unknown;readonly next:string;
  readonly row:RunRow;readonly native:Readonly<Record<string,unknown>>;readonly resultDigest?:string;
  /** 前任 owner 已被 Host 证明停止、尚未在新 epoch 重入的待接续子实例。 */
  readonly interrupted:boolean;
  /** 待接续子实例自上次封印以来没有 SDK 治理的副作用（本地 Memory、外部操作），可从物化状态重放。 */
  readonly replaySafe:boolean;
}
/** 首次直接子作用域只从真实物化记录重建；不从未落盘的调用输入签发额度。 */
function readChildBudget(tx:SQLiteTransaction,root:RunRow,native:Readonly<Record<string,unknown>>,p:DurableStoreLimits,
  manifest:DurableRebindManifest,node:OccurrenceData,policyRevision:number,parent?:ChildBudget):ChildBudget|undefined {
  const declaration=lookupOccurrenceDeclaration(parent?.bound.definition.manifest??manifest,'child',node.declarationKey,p);
  if(declaration.kind!=='accepted'||!declaration.value.childDefinition) return undefined;
  const def=declaration.value.childDefinition as DurableWorkflowDefinition<unknown,Record<string,unknown>,unknown,unknown,string>;
  const row=tx.get<RunRow>('SELECT run_id,scope_id,root_id,parent_id,def_key,request_key,input_digest,revision,control_revision,epoch,owner_incarnation,phase,stop_intent,deadline_ms,last_trusted_ms,budget_json,initial_policy_revision,initial_policy_digest,initial_policy_json,delivery FROM dh_runs WHERE run_id=? AND length(budget_json)<=? AND length(initial_policy_json)<=?',[node.id,p.maxCheckpointBytes,8192]);
  // 子行 revision 记录真实 child-entry 次数：每次重入加一，接受结果再加一；不按固定数值推断。
  const entries=tx.get<{n:number}>('SELECT count(*) AS n FROM dh_reservation WHERE root_id=? AND occurrence_id=? AND admission_id LIKE ?',[root.run_id,node.id,'child-entry:%'])?.n;
  if(!row||entries===undefined||row.scope_id!==root.scope_id||row.root_id!==root.run_id||row.parent_id!==node.parentId||row.def_key!==node.pinDigest||
    row.request_key!=='child:'+node.id||row.control_revision!==0||row.stop_intent!=='none'||row.delivery!=='pending'||
    row.initial_policy_revision!==policyRevision||(parent?.row??root).deadline_ms!==null&&(row.deadline_ms===null||row.deadline_ms>(parent?.row??root).deadline_ms!)||
    !(node.status==='accepted'?row.phase==='SUCCEEDED'&&entries>=1&&row.revision===entries+1&&row.epoch>=1&&row.epoch<=root.epoch&&row.owner_incarnation!==null:
      entries===0?row.phase==='CREATED'&&row.revision===0&&row.epoch===0&&row.owner_incarnation===null:
      row.phase==='RUNNING'&&row.revision===entries&&row.epoch>=1&&row.epoch<=root.epoch&&row.owner_incarnation!==null)) return undefined;
  const original=decodePolicy(row.initial_policy_json,row.initial_policy_digest,'run');
  if(original.kind!=='accepted') return undefined;
  const registered=bindDurableDefinition(def,manifest,p);
  if(registered.kind!=='accepted'||registered.value.key!==node.pinDigest) return undefined;
  const effective=intersectDurableLimits(original.value,registered.value.limits);
  if(effective.kind!=='accepted') return undefined;
  const bound={...registered.value,limits:effective.value};
  const identity=prepareRunIdentity(bound,node.input,undefined,{revision:policyRevision,digest:row.initial_policy_digest,limits:effective.value});
  if(identity.kind!=='accepted'||identity.value.inputDigest!==row.input_digest||identity.value.policyJson!==row.initial_policy_json||durableDigest(identity.value.inputJson)!==node.inputDigest) return undefined;
  const n=identity.value.native;
  // 先接纳可完全由根原生时钟、调用和事件预算约束的直接子定义；更窄独立维度留待祖先链扩展。
  for(const key of ['maxCalls','maxSteps','maxEvents','maxActiveScopes','maxActiveMs','maxSettlementMs','maxNoProgress']) if(Number(n[key])<Number(native[key])) return undefined;
  if(n.maxWallMs!==undefined&&(native.maxWallMs===undefined||Number(n.maxWallMs)<Number(native.maxWallMs))||n.model!==undefined) return undefined;
  const local=tx.get<{continuation:string;checkpoint:Uint8Array;memory_revision:number}>('SELECT continuation,checkpoint,memory_revision FROM '+durableDefinitionTable(bound.key)+' WHERE run_id=? AND scope_id=? AND def_key=? AND revision=? AND (revision>=1 OR (memory_revision=0 AND local_memory=?)) AND length(local_memory)<=? AND length(checkpoint)<=? AND length(continuation)<=?',
    [node.id,root.scope_id,bound.key,row.revision,Buffer.from('{}'),effective.value.maxLocalMemoryBytes,effective.value.maxCheckpointBytes,effective.value.maxKeyBytes]);
  if(!local) return undefined;
  const decoded=decodeRootCheckpoint(bound,node.id,row.input_digest,local.continuation,local.checkpoint,effective.value,0);
  if(decoded.kind!=='accepted') return undefined;
  const checkpointDigest=durableDigest(Buffer.from(local.checkpoint).toString('utf8'));
  const clock=JSON.parse(root.budget_json) as {clockSource?:unknown};
  const budget=canonicalDurableJson({kind:'pending-child',rootId:root.run_id,parentId:node.parentId,occurrenceId:node.id,
    requestDigest:row.input_digest,clockSource:clock.clockSource,checkpointDigest,deadline:row.deadline_ms},effective.value,effective.value.maxCheckpointBytes);
  if(budget.kind!=='accepted'||budget.value!==row.budget_json) return undefined;
  // 未封印的本地 Memory 或外部操作使待接续子实例不可重放；已接受结果不受此限制。
  const replaySafe=node.status==='pending'&&local.memory_revision===0&&
    !tx.get<{n:number}>('SELECT 1 AS n FROM dh_operation WHERE occurrence_id=? LIMIT 1',[node.id]);
  let resultDigest:string|undefined;
  if(node.status==='accepted'){
    const encoded=encodeDurableValue(def.output,node.output,effective.value,effective.value.maxRecordBytes);
    if(encoded.kind!=='accepted')return undefined;
    const outcome=encodeChildResult(root.run_id,node.id,row.def_key,row.input_digest,encoded.value,effective.value);
    if(outcome.kind!=='accepted'||!tx.get<{n:number}>('SELECT 1 AS n FROM dh_runs WHERE run_id=? AND result_revision=? AND outcome_json=?',[node.id,row.revision,outcome.value]))return undefined;
    resultDigest=durableDigest(outcome.value);
  }else if(!tx.get<{n:number}>('SELECT 1 AS n FROM dh_runs WHERE run_id=? AND outcome_json IS NULL AND result_revision IS NULL',[node.id]))return undefined;
  const parentFrame=parent?.frameCost??frameScanWork(Number(native.knowledgeMaxItems)),maxItems=Number(n.knowledgeMaxItems);
  return {id:node.id,pinDigest:node.pinDigest,inputDigest:node.inputDigest,checkpointDigest,maxWork:Number(n.maxWork),frameCost:parentFrame+frameScanWork(maxItems),
    charge:managedChildEntryCharge(parentFrame,maxItems,Number(native.maxEvents)),bound,state:decoded.value.state,next:decoded.value.next,row,native:n,
    interrupted:node.status==='pending'&&row.phase==='RUNNING'&&row.epoch<root.epoch,replaySafe,...(resultDigest?{resultDigest}:{})};
}
/** 子结果保留原始根、子身份和类型化输出，不赋予独立根结果权限。 */
export function encodeChildResult(rootId:string,childId:string,definitionKey:string,requestDigest:string,outputJson:string,p:DurableStoreLimits):DurableReply<string> {
  return canonicalDurableJson({version:1,rootId,childId,definitionKey,requestDigest,status:'COMPLETE',outputJson},p,p.maxRecordBytes);
}
function childIdentity(child:ChildBudget) {
  return {id:child.id,pinDigest:child.pinDigest,inputDigest:child.inputDigest,checkpointDigest:child.checkpointDigest,requestDigest:child.row.input_digest,
    maxWork:child.maxWork,frameCost:child.frameCost,charge:child.charge};
}
interface ActorBudget {readonly id:string;readonly pinDigest:string;readonly inputDigest:string;readonly stage:string;readonly charge:ResourceCharge;readonly resultDigest?:string}
interface LocalDebit {readonly id:string;readonly prior:number|undefined;readonly remaining:number;readonly parent?:string;readonly ancestors?:readonly LocalDebit[]}
/** 精确父链；已登记子预算不能独立于其根和祖先使用。 */
function childChain(children:ReadonlyMap<string,ChildBudget>,root:string,id:string):ChildBudget[]|undefined {
  const chain:ChildBudget[]=[],seen=new Set<string>();
  while(id!==root){const c=children.get(id);if(!c||seen.has(id)||!c.row.parent_id)return undefined;seen.add(id);chain.push(c);id=c.row.parent_id;}
  return chain;
}
export function hasOpenChildChain(ledger:RootLedger,root:string,parent:string):boolean {
  const chain=childChain(ledger.children,root,parent);if(!chain)return false;
  const opens=ledger.history.filter(x=>x.state==='open');
  return opens.length===chain.length+1&&opens.some(x=>x.occurrence_id===root&&x.admission_id.startsWith('root:'))&&chain.every(c=>c.row.phase==='RUNNING'&&opens.some(x=>x.occurrence_id===c.id&&x.admission_id.startsWith('child-entry:')));
}
interface RootLedger {
  readonly clockSource:string;readonly charge:ResourceCharge;readonly chargeJson:string;
  readonly remaining:Readonly<ReturnType<WorkflowResourceLedger['remaining']>&{activeMs:number}>;
  readonly history:readonly RootReservation[];readonly regions:ReadonlyMap<string,RegionBudget>;readonly locals:ReadonlyMap<string,number>;readonly actors:ReadonlyMap<string,ActorBudget>;readonly children:ReadonlyMap<string,ChildBudget>;
}
const initialLedger=(native:Readonly<Record<string,unknown>>)=>new WorkflowResourceLedger(Number(native.maxCalls),Number(native.maxSteps),{
  maxWork:Number(native.maxWork),maxEvents:Number(native.maxEvents),maxActiveScopes:Number(native.maxActiveScopes),
  ...(native.model===undefined?{}:{model:native.model as {maxCalls:number;maxRetries:number;maxOutputTokens:number}})});

function budgetJson(row:RunRow,native:Readonly<Record<string,unknown>>,clockSource:string,remaining:RootLedger['remaining'],p:DurableStoreLimits):DurableReply<string> {
  return canonicalDurableJson({rootId:row.root_id,native,clockSource,requestDigest:row.input_digest,remaining},p,p.maxCheckpointBytes);
}

/** 按实际声明和有限预约历史复算根与局部余额；尚不允许未接线的深层作用域或模型预约。 */
export function readRootAdmissionLedger(tx:SQLiteTransaction,row:RunRow,native:Readonly<Record<string,unknown>>,p:DurableStoreLimits,
  manifest:DurableRebindManifest,closure:readonly OccurrenceData[],policyRevision:number):DurableReply<RootLedger> {
  try {
    if(row.root_id!==row.run_id||row.parent_id!==null) return rejected('STORE_CORRUPT');
    const initial=decodePolicy(row.initial_policy_json,row.initial_policy_digest,'run');
    if(initial.kind!=='accepted') return initial;
    // 历史预约可能在更严格的有效策略下签发；不能按新策略重新解释其已扣账时间。
    const historicalSlice=Math.min(initial.value.activeSliceMs,1000);
    if(row.initial_policy_revision>policyRevision) return rejected('REVISION_CONFLICT');
    const persisted=JSON.parse(row.budget_json) as {clockSource?:unknown};
    if(!isKey(persisted.clockSource,p.maxKeyBytes)) return rejected('STORE_CORRUPT');
    const charge=native.rootCharge as ResourceCharge;
    const chargeJson=canonicalDurableJson(charge,p,p.maxRecordBytes);
    if(chargeJson.kind!=='accepted') return chargeJson;
    const acceptedDigest=(node:OccurrenceData):string|undefined=>{
      if(node.status!=='accepted')return undefined;
      const d=lookupOccurrenceDeclaration(manifest,node.kind,node.declarationKey,p);
      if(d.kind!=='accepted')throw Error('DH_DURABLE_RESULT');
      const encoded=encodeDurableValue(d.value.output,node.output,p,p.maxRecordBytes);
      if(encoded.kind!=='accepted')throw Error('DH_DURABLE_RESULT');
      return durableDigest(encoded.value);
    };
    const regions=new Map<string,RegionBudget>();
    for(const node of closure) {
      if(node.kind!=='region'||node.parentId!==row.run_id) continue;
      if(node.status==='accepted'&&node.regionProjection===undefined)return rejected('STORE_CORRUPT');
      const declaration=lookupOccurrenceDeclaration(manifest,'region',node.declarationKey,p);
      if(declaration.kind!=='accepted') return declaration;
      const d=declaration.value.regionDefinition;
      if(!d||!isInteger(d.limits.maxWork)||d.limits.maxWork>2**31-1) return rejected('INVALID_DEFINITION');
      const frameCost=frameScanWork(Number(native.knowledgeMaxItems))+frameScanWork(d.knowledge.maxItems);
      regions.set(node.id,{id:node.id,maxWork:d.limits.maxWork,charge:managedRegionEntryCharge(frameScanWork(Number(native.knowledgeMaxItems)),d.knowledge.maxItems),frameCost,
        live:d.replay==='pure-read-only'&&d.capabilities.every(c=>c.kind==='function')&&d.clarify===undefined,
        pinDigest:node.pinDigest,inputDigest:node.inputDigest,projection:durableDigest(node.regionProjection??''),...(node.status==='accepted'?{resultDigest:acceptedDigest(node)!}:{})});
    }
    const actors=new Map<string,ActorBudget>();
    for(const n of closure) if(n.kind==='actor'&&n.parentId===row.run_id&&n.stage!==undefined){
      actors.set(n.id,{id:n.id,pinDigest:n.pinDigest,inputDigest:n.inputDigest,stage:n.stage,
        charge:managedActorEntryCharge(frameScanWork(Number(native.knowledgeMaxItems)),1),...(n.status==='accepted'?{resultDigest:acceptedDigest(n)!}:{})});
    }
    const children=new Map<string,ChildBudget>();
    for(const node of closure) if(node.kind==='child'){
      const parent=children.get(node.parentId);
      const child=node.parentId===row.run_id||parent?readChildBudget(tx,row,native,p,manifest,node,policyRevision,parent):undefined;
      if(child) children.set(node.id,child);
      else if(node.status==='accepted') return rejected('STORE_CORRUPT');
    }
    if(closure.some(n=>n.status==='accepted'&&!(children.has(n.id)||actors.has(n.id)||regions.has(n.id))))return rejected('STORE_CORRUPT');
    const cap=Math.min(p.maxOperationsPerRun,p.maxStageSubjects);
    const count=tx.get<{n:number}>('SELECT count(*) AS n FROM (SELECT 1 FROM dh_reservation WHERE root_id=? LIMIT ?)',[row.run_id,cap+1])!.n;
    if(count>cap) return rejected('BOUND_EXCEEDED');
    const records:{item:StoredReservation;order:number;region?:RegionBudget;call?:ResourceCharge;node?:ResourceCharge;actor?:ActorBudget;liveRegion?:RegionBudget;regionOp?:ResourceCharge;regionNode?:ResourceCharge;child?:ChildBudget;childCall?:ResourceCharge}[]=[];
    let cursor='';
    for(let i=0;i<count;i++){
      const item=tx.get<StoredReservation>("SELECT admission_id,occurrence_id,epoch,owner_incarnation,charge_json,active_reserved_ms,state,model_profile_pin,model_protocol,model_body_digest,model_dependency_stamp,model_policy_digest,model_dispatch_state FROM dh_reservation WHERE root_id=? AND admission_id>? AND length(CAST(admission_id AS BLOB))<=? AND length(CAST(occurrence_id AS BLOB))<=? AND length(CAST(owner_incarnation AS BLOB))<=? AND length(CAST(charge_json AS BLOB))<=? AND (model_profile_pin IS NULL OR length(model_profile_pin)=64) AND (model_body_digest IS NULL OR length(model_body_digest)=64) AND (model_dependency_stamp IS NULL OR length(model_dependency_stamp)=64) AND (model_policy_digest IS NULL OR length(model_policy_digest)=64) ORDER BY admission_id LIMIT 1",
        [row.run_id,cursor,p.maxKeyBytes,p.maxKeyBytes,p.maxRecordBytes,p.maxRecordBytes]);
      if(!item||!isInteger(item.epoch)||item.epoch<1||item.epoch>row.epoch||!validModelRow(item)||item.admission_id.startsWith('model:')!==(item.model_dispatch_state!==null)) return rejected('STORE_CORRUPT');
      cursor=item.admission_id;
      if(item.admission_id==='root:'+item.epoch&&item.occurrence_id===row.run_id) records.push({item,order:0});
      else if(item.admission_id.startsWith('child-entry:')||item.admission_id.startsWith('child-call:')){
        const match=/^(child-entry|child-call):([1-9][0-9]*):([1-9][0-9]*)$/.exec(item.admission_id),order=Number(match?.[3]);
        const child=children.get(item.occurrence_id);
        // 已被证明停止的前任 entry/call 停留在旧 epoch；重入准入另行要求可重放，这里只核对身份一致性。
        const incumbent=!!child&&child.row.epoch===item.epoch&&child.row.owner_incarnation===item.owner_incarnation;
        const former=!!child&&item.state==='spent'&&item.epoch<child.row.epoch;
        if(!child||!incumbent&&!former||!match||Number(match[2])!==item.epoch||!isInteger(order)||order>row.revision||item.active_reserved_ms!==0||
          !['RUNNING','SUCCEEDED'].includes(child.row.phase)) return rejected('STORE_CORRUPT');
        if(match[1]==='child-entry'){
          // 前任中断入场按入场时的身份（无结果摘要）校验；带结果实例的当前入场必须已结算。
          if(!former&&child.resultDigest&&item.state!=='settled')return rejected('STORE_CORRUPT');
          const exact=canonicalDurableJson(former?childIdentity(child):{...childIdentity(child),...(child.resultDigest?{resultDigest:child.resultDigest}:{})},p,p.maxRecordBytes);
          if(exact.kind!=='accepted'||exact.value!==item.charge_json||!['open','settled','spent'].includes(item.state)) return rejected('STORE_CORRUPT');
          records.push({item,order,child});
        }else{
          const call=JSON.parse(item.charge_json) as ResourceCharge;
          if(!validScopedCall(call,child.frameCost)||item.state!=='spent') return rejected('STORE_CORRUPT');
          const exact=canonicalDurableJson(call,p,p.maxRecordBytes);
          if(exact.kind!=='accepted'||exact.value!==item.charge_json) return rejected('STORE_CORRUPT');
          records.push({item,order,childCall:call});
        }
      }
      else if(item.admission_id.startsWith('region-live:')||item.admission_id.startsWith('region-op:')||item.admission_id.startsWith('region-node:')){
        const match=/^(region-live|region-op|region-node):([1-9][0-9]*):([1-9][0-9]*)$/.exec(item.admission_id),order=Number(match?.[3]);
        const region=regions.get(item.occurrence_id);
        if(!region?.live||!match||Number(match[2])!==item.epoch||!isInteger(order)||order>row.revision||item.active_reserved_ms!==0) return rejected('STORE_CORRUPT');
        if(match[1]==='region-live'){
          // 更早 epoch 的 spent 入场是被证明停止的前任中断：入场时的投影摘要不能从已接受的最终投影恢复，
          // 只核对稳定身份与 charge；当前带结果入场必须已结算且投影摘要一致。
          const former=item.state==='spent'&&item.epoch<row.epoch;
          if(!former&&region.resultDigest&&item.state!=='settled')return rejected('STORE_CORRUPT');
          const exact=canonicalDurableJson(former?{id:region.id,pinDigest:region.pinDigest,inputDigest:region.inputDigest,charge:region.charge}:{...regionIdentity(region),...(region.resultDigest?{resultDigest:region.resultDigest}:{})},p,p.maxRecordBytes);
          if(exact.kind!=='accepted'||!['open','settled','spent'].includes(item.state)) return rejected('STORE_CORRUPT');
          if(former){
            let stored:Record<string,unknown>;
            try{stored=JSON.parse(item.charge_json) as Record<string,unknown>;}catch{return rejected('STORE_CORRUPT');}
            if(typeof stored.projection!=='string'||! /^[0-9a-f]{64}$/.test(stored.projection)) return rejected('STORE_CORRUPT');
            delete stored.projection;
            const rest=canonicalDurableJson(stored,p,p.maxRecordBytes);
            if(rest.kind!=='accepted'||rest.value!==exact.value) return rejected('STORE_CORRUPT');
          }else if(exact.value!==item.charge_json) return rejected('STORE_CORRUPT');
          records.push({item,order,liveRegion:region});
        }else if(match[1]==='region-node'){
          const data=JSON.parse(item.charge_json) as {spec:FixedNodeChargeSpec};
          const exact=regionNodeData(region,data.spec,native,p);
          if(exact.kind!=='accepted'||exact.value.json!==item.charge_json||!['open','settled','spent'].includes(item.state))return rejected('STORE_CORRUPT');
          records.push({item,order,regionNode:exact.value.charge});
        }else{
          const data=JSON.parse(item.charge_json) as {spec:RegionOperationChargeSpec};
          const exact=regionOperationData(region,data.spec,p);
          if(exact.kind!=='accepted'||exact.value.json!==item.charge_json||item.state!=='spent') return rejected('STORE_CORRUPT');
          records.push({item,order,regionOp:exact.value.charge});
        }
      }
      else if(item.admission_id.startsWith('actor:')){
        const match=/^actor:([1-9][0-9]*):([1-9][0-9]*)$/.exec(item.admission_id),order=Number(match?.[2]);
        const actor=actors.get(item.occurrence_id);
        if(!actor||!match||Number(match[1])!==item.epoch||!isInteger(order)||order>row.revision||
           item.active_reserved_ms!==0||!['open','settled','spent'].includes(item.state)) return rejected('STORE_CORRUPT');
        // 更早 epoch 的 spent 阶段入场是被证明停止的前任中断；其 charge 不含结果摘要，也不要求 settled。
        const former=item.state==='spent'&&item.epoch<row.epoch;
        if(!former&&actor.resultDigest&&item.state!=='settled')return rejected('STORE_CORRUPT');
        const exact=canonicalDurableJson(former?{id:actor.id,pinDigest:actor.pinDigest,inputDigest:actor.inputDigest,stage:actor.stage,charge:actor.charge}:actor,p,p.maxRecordBytes);
        if(exact.kind!=='accepted'||exact.value!==item.charge_json) return rejected('STORE_CORRUPT');
        records.push({item,order,actor});
      }
      else if(item.admission_id.startsWith('node:')){
        const match=/^node:([1-9][0-9]*):([1-9][0-9]*)$/.exec(item.admission_id),order=Number(match?.[2]);
        if(!match||Number(match[1])!==item.epoch||!isInteger(order)||order>row.revision||item.occurrence_id!==row.run_id||
           item.active_reserved_ms!==0||!['open','settled','spent'].includes(item.state)) return rejected('STORE_CORRUPT');
        const data=JSON.parse(item.charge_json) as {spec:FixedNodeChargeSpec;charge:ResourceCharge};
        const checked=nodeChargeData(data.spec,native,p);
        if(checked.kind!=='accepted'||checked.value.json!==item.charge_json) return rejected('STORE_CORRUPT');
        records.push({item,order,node:checked.value.charge});
      }
      else if(item.admission_id.startsWith('call:')||item.admission_id.startsWith('model:')){
        const match=/^(call|model):([1-9][0-9]*):([1-9][0-9]*)$/.exec(item.admission_id),order=Number(match?.[3]);
        if(!match||Number(match[2])!==item.epoch||!isInteger(order)||order>row.revision||item.occurrence_id!==row.run_id||
          item.state!=='spent'||item.active_reserved_ms!==0) return rejected('STORE_CORRUPT');
        const call=JSON.parse(item.charge_json) as ResourceCharge;
        if(!(match[1]==='model'?validRootModelCharge(call,native):validRootCall(call,native))) return rejected('STORE_CORRUPT');
        const canonical=canonicalDurableJson(call,p,p.maxRecordBytes);
        if(canonical.kind!=='accepted'||canonical.value!==item.charge_json) return rejected('STORE_CORRUPT');
        records.push({item,order,call});
      } else {
        const match=/^region:([1-9][0-9]*):([1-9][0-9]*)$/.exec(item.admission_id);
        const region=regions.get(item.occurrence_id),order=Number(match?.[2]);
        if(!region||!match||Number(match[1])!==item.epoch||!isInteger(order)||order>row.revision) return rejected('STORE_CORRUPT');
        records.push({item,order,region});
      }
    }
    records.sort((a,b)=>a.item.epoch-b.item.epoch||a.order-b.order);
    const history:RootReservation[]=[],locals=new Map<string,number>(),seen=new Set<string>();
    const ledger=initialLedger(native);
    let activeMs=Number(native.maxActiveMs),lastEpoch=0,lastOrder=-1,priorOpen=false,epochOwner='',rootInEpoch=false,regionInEpoch=false,nodeOpen=false,rootState:StoredReservation['state']|undefined;
    const actorAdmissions=new Set<string>(),regionAdmissions=new Set<string>();
    let currentRegion:string|undefined;
    const childAdmissions=new Set<string>();
    // 每个 occurrence 最近一次入场预约；重入只允许在前任入场已被证明停止（spent）且位于更早 epoch 时发生。
    const childEntries=new Map<string,StoredReservation>(),actorEntries=new Map<string,StoredReservation>(),regionEntries=new Map<string,StoredReservation>();
    for(const {item,order,region,call,node,actor,liveRegion,regionOp,regionNode,child,childCall} of records){
      if(item.epoch!==lastEpoch){lastEpoch=item.epoch;lastOrder=-1;seen.clear();epochOwner=item.owner_incarnation;rootInEpoch=false;regionInEpoch=false;nodeOpen=false;rootState=undefined;currentRegion=undefined;}
      if(item.owner_incarnation!==epochOwner) return rejected('STORE_CORRUPT');
      if(childCall){
        const chain=childChain(children,row.run_id,item.occurrence_id);
        if(!chain||chain.some(c=>!childAdmissions.has(c.id)||!locals.has(c.id))||order<=lastOrder||!rootInEpoch||regionInEpoch||
          readOwner(item.owner_incarnation,p).kind!=='accepted'||item.epoch===row.epoch&&item.owner_incarnation!==row.owner_incarnation) return rejected('STORE_CORRUPT');
        let quota:ReturnType<WorkflowResourceLedger['local']>|undefined;
        for(const c of [...chain].reverse())quota=ledger.local(locals.get(c.id)!,quota);
        const owner={},reserved=ledger.reserve(owner,childCall,quota);
        if(!reserved.ok)return rejected('STORE_CORRUPT');
        reserved.ticket.close(owner);
        for(const c of chain)locals.set(c.id,locals.get(c.id)!-(childCall.work??0));
        history.push({...item,charge:childCall});lastOrder=order;continue;
      }
      if(child){
        const chain=childChain(children,row.run_id,child.id),priorEntry=childEntries.get(child.id);
        if(!chain||chain.slice(1).some(c=>!childAdmissions.has(c.id)||!locals.has(c.id))||chain.length>=Number(native.maxActiveScopes))return rejected('STORE_CORRUPT');
        // 同一子实例只在前任入场已被证明停止且位于更早 epoch 时重入（可重放性在准入时已核对）；局部余额沿用，不重新授予初始额度。
        if(priorEntry?priorEntry.state!=='spent'||priorEntry.epoch>=item.epoch:
          childAdmissions.has(child.id)||locals.has(child.id))return rejected('STORE_CORRUPT');
        childAdmissions.add(child.id);childEntries.set(child.id,item);
      }
      if(regionOp||regionNode){
        const debit=regionOp??regionNode!;
        if(currentRegion!==item.occurrence_id||order<=lastOrder||!rootInEpoch||regionInEpoch||
          readOwner(item.owner_incarnation,p).kind!=='accepted'||item.epoch===row.epoch&&item.owner_incarnation!==row.owner_incarnation) return rejected('STORE_CORRUPT');
        const localBefore=locals.get(item.occurrence_id);
        if(localBefore===undefined) return rejected('STORE_CORRUPT');
        const owner={},reserved=ledger.reserve(owner,debit,ledger.local(localBefore));
        if(!reserved.ok) return rejected('STORE_CORRUPT');
        if(item.state!=='open')reserved.ticket.close(owner);
        locals.set(item.occurrence_id,localBefore-(debit.work??0));
        history.push({...item,charge:debit});lastOrder=order;continue;
      }
      currentRegion=undefined;
      if(liveRegion){
        const priorEntry=regionEntries.get(liveRegion.id);
        // 纯函数 Region 可在前任入场已停止后从持久初始投影重入；局部余额沿用。
        if(priorEntry?priorEntry.state!=='spent'||priorEntry.epoch>=item.epoch:regionAdmissions.has(liveRegion.id)||locals.has(liveRegion.id)) return rejected('STORE_CORRUPT');
        regionEntries.set(liveRegion.id,item);regionAdmissions.add(liveRegion.id);
        currentRegion=liveRegion.id;
      }
      if(actor){
        const priorEntry=actorEntries.get(actor.id);
        // 登记阶段在前任入场已停止后重入同一 occurrence；活动中的重复调度仍被拒绝。
        if(priorEntry?priorEntry.state!=='spent'||priorEntry.epoch>=item.epoch:actorAdmissions.has(actor.id)) return rejected('STORE_CORRUPT');
        actorEntries.set(actor.id,item);actorAdmissions.add(actor.id);
      }
      const nestedCharge=node??actor?.charge??liveRegion?.charge??child?.charge;
      if(nestedCharge){
        if(!rootInEpoch||regionInEpoch||nodeOpen&&!child||order<=lastOrder||Number(native.maxActiveScopes)<2||
           readOwner(item.owner_incarnation,p).kind!=='accepted'||item.epoch===row.epoch&&item.owner_incarnation!==row.owner_incarnation||
           item.state==='open'&&(item.epoch!==row.epoch||rootState!=='open')||item.state==='spent'&&(item.epoch===row.epoch||rootState!=='spent')) return rejected('STORE_CORRUPT');
        const chain=child?childChain(children,row.run_id,child.id):undefined;
        let quota:ReturnType<WorkflowResourceLedger['local']>|undefined;
        if(chain)for(const c of [...chain].reverse())quota=ledger.local(c.id===child?.id?locals.get(c.id)??c.maxWork:locals.get(c.id)!,quota);
        const owner={},reserved=ledger.reserve(owner,nestedCharge,liveRegion?ledger.local(locals.get(liveRegion.id)??liveRegion.maxWork):quota);
        if(!reserved.ok) return rejected('STORE_CORRUPT');
        if(liveRegion) locals.set(liveRegion.id,(locals.get(liveRegion.id)??liveRegion.maxWork)-(nestedCharge.work??0));
        if(chain)for(const c of chain)locals.set(c.id,(c.id===child?.id?locals.get(c.id)??c.maxWork:locals.get(c.id)!)-(nestedCharge.work??0));
        if(item.state==='open') nodeOpen=true;
        else reserved.ticket.close(owner);
        history.push({...item,charge:nestedCharge});lastOrder=order;continue;
      }
      if(call){
        if(!rootInEpoch||regionInEpoch||nodeOpen||order<=lastOrder||readOwner(item.owner_incarnation,p).kind!=='accepted'||
          item.epoch===row.epoch&&item.owner_incarnation!==row.owner_incarnation) return rejected('STORE_CORRUPT');
        const owner={},reserved=ledger.reserve(owner,call);
        if(!reserved.ok) return rejected('STORE_CORRUPT');
        reserved.ticket.close(owner);
        history.push({...item,charge:call});lastOrder=order;continue;
      }
      if(priorOpen||order<=lastOrder||(lastOrder<0&&order!==0)||seen.has(item.occurrence_id)) return rejected('STORE_CORRUPT');
      if(order===0){rootInEpoch=true;rootState=item.state;}
      if(region) regionInEpoch=true;
      lastOrder=order;seen.add(item.occurrence_id);
      const actualCharge=region?.charge??charge;
      const encoded=canonicalDurableJson(actualCharge,p,p.maxRecordBytes);
      if(encoded.kind!=='accepted') return encoded;
      if(readOwner(item.owner_incarnation,p).kind!=='accepted'||!['open','spent','settled'].includes(item.state)||
        (item.state==='open'&&item.epoch!==row.epoch)||(item.state==='spent'&&item.epoch===row.epoch)||
        item.epoch===row.epoch&&item.owner_incarnation!==row.owner_incarnation||
        !isInteger(item.active_reserved_ms)||item.active_reserved_ms>Math.min(activeMs,historicalSlice)||item.active_reserved_ms<1||
        row.initial_policy_revision===policyRevision&&item.active_reserved_ms!==Math.min(activeMs,historicalSlice)) return rejected('STORE_CORRUPT');
      const owner={},localBefore=region?(locals.get(region.id)??region.maxWork):undefined;
      const local=localBefore===undefined?undefined:ledger.local(localBefore);
      const reserved=ledger.reserve(owner,actualCharge,local);
      if(!reserved.ok) return rejected('STORE_CORRUPT');
      if(region&&localBefore!==undefined) locals.set(region.id,localBefore-(actualCharge.work??0));
      let checkpoint:SafeCheckpointSeal|undefined,result:SafeCheckpointSeal|undefined,recovery:OperationRecoverySeal|undefined;
      if(item.state==='settled'){
        const settlement=JSON.parse(item.charge_json) as {charge?:unknown;activeReservedMs?:unknown;consumedMs?:unknown;checkpoint?:unknown;result?:unknown;recovery?:unknown};
        if(settlement.activeReservedMs!==item.active_reserved_ms||!isInteger(settlement.consumedMs)||settlement.consumedMs<1||settlement.consumedMs>activeMs) return rejected('STORE_CORRUPT');
        if(settlement.checkpoint!==undefined){
          if(region||!validSeal(settlement.checkpoint)||settlement.checkpoint.revision>row.revision) return rejected('STORE_CORRUPT');
          checkpoint=settlement.checkpoint;
        }
        if(settlement.result!==undefined){
          if(region||checkpoint||!validSeal(settlement.result)||item.epoch!==row.epoch||settlement.result.revision!==row.revision||!['SUCCEEDED','REJECTED','FAILED'].includes(row.phase)) return rejected('STORE_CORRUPT');
          result=settlement.result;
        }
        if(settlement.recovery!==undefined){
          if(region||checkpoint||result||!validRecoverySeal(settlement.recovery,row,p,tx))return rejected('STORE_CORRUPT');
          recovery=settlement.recovery;
        }
        const exact=canonicalDurableJson({charge:actualCharge,activeReservedMs:item.active_reserved_ms,consumedMs:settlement.consumedMs,...(checkpoint?{checkpoint}:{}),...(result?{result}:{}),...(recovery?{recovery}:{})},p,p.maxRecordBytes);
        if(exact.kind!=='accepted'||exact.value!==item.charge_json) return rejected('STORE_CORRUPT');
        activeMs-=settlement.consumedMs;
      } else {
        if(item.charge_json!==encoded.value){
          const data=JSON.parse(item.charge_json) as {recovery?:unknown};
          if(region||!validRecoverySeal(data.recovery,row,p,tx))return rejected('STORE_CORRUPT');
          recovery=data.recovery;
          const exact=canonicalDurableJson({charge:actualCharge,recovery},p,p.maxRecordBytes);
          if(exact.kind!=='accepted'||exact.value!==item.charge_json)return rejected('STORE_CORRUPT');
        }
        activeMs-=item.active_reserved_ms;
      }
      if(item.state!=='open') reserved.ticket.close(owner);
      else priorOpen=true;
      history.push({...item,charge:actualCharge,...(checkpoint?{checkpoint}:{}),...(result?{result}:{}),...(recovery?{recovery}:{})});
    }
    if([...children.values()].some(c=>c.resultDigest&&!childAdmissions.has(c.id))||[...actors.values()].some(c=>c.resultDigest&&!actorAdmissions.has(c.id))||[...regions.values()].some(c=>c.resultDigest&&!regionAdmissions.has(c.id)))return rejected('STORE_CORRUPT');
    const localCount=tx.get<{n:number}>('SELECT count(*) AS n FROM (SELECT 1 FROM dh_local_budget WHERE root_id=? LIMIT ?)',[row.run_id,locals.size+1])?.n;
    if(localCount!==locals.size) return rejected('STORE_CORRUPT');
    for(const [id,remaining] of locals){
      if(!tx.get<{n:number}>('SELECT 1 AS n FROM dh_local_budget WHERE root_id=? AND occurrence_id=? AND parent_occurrence IS ? AND remaining_work=?',[row.run_id,id,children.get(id)?.row.parent_id===row.run_id?null:children.get(id)?.row.parent_id??null,remaining])) return rejected('STORE_CORRUPT');
    }
    const remaining=Object.freeze({...ledger.remaining(),activeMs});
    const exact=budgetJson(row,native,persisted.clockSource,remaining,p);
    if(exact.kind!=='accepted') return exact;
    if(exact.value!==row.budget_json) return rejected('PIN_MISMATCH');
    return accepted({clockSource:persisted.clockSource,charge,chargeJson:chargeJson.value,remaining,history:Object.freeze(history),regions,locals,actors,children});
  } catch {return rejected('STORE_CORRUPT');}
}

/** 同一个原生扣账算法同时检查根与已声明局部额度；仅签发持久数据收据。 */
export function prepareRootAdmission(row:RunRow,native:Readonly<Record<string,unknown>>,ledger:RootLedger,p:DurableStoreLimits,regionId?:string):DurableReply<Readonly<{
  budget:string;fields:readonly [string,string,string,number,string,string,number,'open'|'spent'];bytes:number;local?:LocalDebit
}>> {
  if(!row.owner_incarnation||row.epoch<1||ledger.history.some(x=>x.state==='open')) return rejected('REVISION_CONFLICT');
  const region=regionId===undefined?undefined:ledger.regions.get(regionId);
  if(regionId!==undefined&&!region) return rejected('PIN_MISMATCH');
  const occurrence=region?.id??row.run_id;
  if(ledger.history.some(x=>x.epoch===row.epoch&&x.occurrence_id===occurrence&&!x.admission_id.startsWith('call:')&&!x.admission_id.startsWith('node:'))) return rejected('REVISION_CONFLICT');
  if(region&&!ledger.history.some(x=>x.epoch===row.epoch&&x.occurrence_id===row.run_id&&x.state==='settled')) return rejected('CONTROL_STOPPED');
  const r=ledger.remaining;
  if(r.activeMs<1) return rejected('BUDGET_EXHAUSTED');
  const next=new WorkflowResourceLedger(r.calls,r.steps,{maxWork:r.work,maxEvents:r.events,maxActiveScopes:r.activeScopes,
    ...(native.model===undefined?{}:{model:{maxCalls:r.modelCalls,maxRetries:r.modelRetries,maxOutputTokens:Number((native.model as {maxOutputTokens:number}).maxOutputTokens)}})});
  const actualCharge=region?.charge??ledger.charge;
  const encoded=canonicalDurableJson(actualCharge,p,p.maxRecordBytes);
  if(encoded.kind!=='accepted') return encoded;
  const prior=region?ledger.locals.get(region.id):undefined,localBefore=region?(prior??region.maxWork):undefined;
  const quota=localBefore===undefined?undefined:next.local(localBefore);
  if(!next.reserve({},actualCharge,quota).ok) return rejected('BUDGET_EXHAUSTED');
  const slice=Math.min(r.activeMs,p.activeSliceMs,1000);
  const budget=budgetJson(row,native,ledger.clockSource,{...next.remaining(),activeMs:r.activeMs-slice},p);
  if(budget.kind!=='accepted') return budget;
  const id=region?'region:'+row.epoch+':'+(row.revision+1):'root:'+row.epoch;
  if(!isKey(id,p.maxKeyBytes)) return rejected('BOUND_EXCEEDED');
  const fields=[row.run_id,id,occurrence,row.epoch,row.owner_incarnation,encoded.value,slice,'open'] as const;
  const local=region&&localBefore!==undefined?{id:region.id,prior,remaining:localBefore-(actualCharge.work??0)}:undefined;
  const localBytes=local?(local.prior===undefined?logicalBytes([row.run_id,local.id,null,local.remaining]):logicalBytes([local.remaining])-logicalBytes([local.prior])):0;
  return accepted({budget:budget.value,fields,bytes:logicalBytes(fields)+Buffer.byteLength(budget.value)-Buffer.byteLength(row.budget_json)+localBytes,...(local?{local}:{})});
}

/** 仅在 Host 证明前任已停止后关闭其占位；累计调用、工作与活动时间不退款。 */
export function prepareRootRecovery(row:RunRow,native:Readonly<Record<string,unknown>>,ledger:RootLedger,p:DurableStoreLimits):DurableReply<Readonly<{
  budget:string;open:readonly RootReservation[];bytes:number
}>> {
  const open=ledger.history.filter(x=>x.state==='open');
  if(!open.length) return accepted({budget:row.budget_json,open,bytes:0});
  const scopes=ledger.remaining.activeScopes+open.reduce((n,x)=>n+(x.charge.activeScopes??0),0);
  if(scopes>Number(native.maxActiveScopes)) return rejected('STORE_CORRUPT');
  const budget=budgetJson(row,native,ledger.clockSource,{...ledger.remaining,activeScopes:scopes},p);
  if(budget.kind!=='accepted') return budget;
  return accepted({budget:budget.value,open,bytes:Buffer.byteLength(budget.value)-Buffer.byteLength(row.budget_json)+open.length*(Buffer.byteLength('spent')-Buffer.byteLength('open'))});
}


/** 同一存活连接的实际单调时间结算；调用者不能提供退款值或时间戳。 */
export function prepareRootSettlement(row:RunRow,native:Readonly<Record<string,unknown>>,ledger:RootLedger,elapsed:number,p:DurableStoreLimits,checkpoint?:SafeCheckpointSeal,result?:SafeCheckpointSeal):DurableReply<Readonly<{
  budget:string;open:RootReservation;chargeJson:string;bytes:number
}>> {
  const opens=ledger.history.filter(x=>x.state==='open'),open=opens[0];
  if(opens.length!==1||!open||(open.admission_id.startsWith('node:')||open.admission_id.startsWith('actor:')||open.admission_id.startsWith('region-live:')||open.admission_id.startsWith('child-entry:'))||!isInteger(elapsed)||elapsed<1) return rejected('REVISION_CONFLICT');
  const available=ledger.remaining.activeMs+open.active_reserved_ms;
  const consumedMs=Math.min(available,elapsed);
  const scopes=ledger.remaining.activeScopes+(open.charge.activeScopes??0);
  if(scopes>Number(native.maxActiveScopes)) return rejected('STORE_CORRUPT');
  const budget=budgetJson(row,native,ledger.clockSource,{...ledger.remaining,activeScopes:scopes,activeMs:available-consumedMs},p);
  if(budget.kind!=='accepted') return budget;
  if(checkpoint&&(!validSeal(checkpoint)||open.admission_id!=='root:'+row.epoch||checkpoint.revision!==row.revision+1)) return rejected('REVISION_CONFLICT');
  if(result&&(checkpoint||!validSeal(result)||open.admission_id!=='root:'+row.epoch||result.revision!==row.revision+1)) return rejected('REVISION_CONFLICT');
  const chargeJson=canonicalDurableJson({charge:open.charge,activeReservedMs:open.active_reserved_ms,consumedMs,...(checkpoint?{checkpoint}:{}),...(result?{result}:{}),...(!checkpoint&&!result&&open.recovery?{recovery:open.recovery}:{})},p,p.maxRecordBytes);
  if(chargeJson.kind!=='accepted') return chargeJson;
  return accepted({budget:budget.value,open,chargeJson:chargeJson.value,bytes:Buffer.byteLength(budget.value)-Buffer.byteLength(row.budget_json)+
    Buffer.byteLength(chargeJson.value)-Buffer.byteLength(open.charge_json)+Buffer.byteLength('settled')-Buffer.byteLength('open')});
}


/** 根内原生调用沿用已预留的活动时间，只追加不可退还的累计资源。 */
function validScopedCall(c:ResourceCharge,frameCost:number):boolean {
  return !!c&&Object.keys(c).length===3&&isInteger(c.calls)&&c.calls>0&&c.steps===c.calls&&
    isInteger(c.work)&&c.work>=4*c.calls*frameCost;
}
function validRootCall(c:ResourceCharge,native:Readonly<Record<string,unknown>>):boolean {return validScopedCall(c,frameScanWork(Number(native.knowledgeMaxItems)));}
/** 与 managedModelCall 相同的单次预算形状；当前仅允许原生根模型调用。 */
function validRootModelCharge(c:ResourceCharge,native:Readonly<Record<string,unknown>>):boolean {
  const m=native.model as {maxOutputTokens?:number}|undefined;
  return !!m&&!!c&&Object.keys(c).length===7&&c.calls===1&&c.steps===1&&c.modelCalls===1&&
    (c.modelRetries===0||c.modelRetries===1)&&isInteger(c.outputTokens)&&c.outputTokens>0&&c.outputTokens<=Number(m.maxOutputTokens)&&
    c.events===2&&isInteger(c.work)&&c.work>=3+4*8192+8*frameScanWork(Number(native.knowledgeMaxItems));
}
type RootDebit=Readonly<{budget:string;fields:readonly [string,string,string,number,string,string,number,'spent'];bytes:number;local?:never}>;
export function prepareRootCall(row:RunRow,native:Readonly<Record<string,unknown>>,ledger:RootLedger,p:DurableStoreLimits,charge:ResourceCharge):DurableReply<RootDebit> {
  return validRootCall(charge,native)?prepareRootDebit(row,native,ledger,p,charge,'call'):rejected('CONTROL_STOPPED');
}
export function prepareRootModelAttempt(row:RunRow,native:Readonly<Record<string,unknown>>,ledger:RootLedger,p:DurableStoreLimits,
  charge:ResourceCharge,seal:ModelAttemptSeal):DurableReply<RootDebit&Readonly<{modelFields:readonly [string,string,string,string,string,'possibly-dispatched']}>> {
  if(!validRootModelCharge(charge,native)||!validModelSeal(seal)||ledger.history.some(x=>x.model_dispatch_state!==null&&x.model_dispatch_state!=='observed'))return rejected('CONTROL_STOPPED');
  const debit=prepareRootDebit(row,native,ledger,p,charge,'model');
  if(debit.kind!=='accepted')return debit;
  const modelFields=[seal.profilePin,seal.protocol,seal.bodyDigest,seal.dependencyStamp,seal.policyDigest,'possibly-dispatched'] as const;
  return accepted({...debit.value,modelFields,bytes:debit.value.bytes+logicalBytes(modelFields)});
}
function prepareRootDebit(row:RunRow,native:Readonly<Record<string,unknown>>,ledger:RootLedger,p:DurableStoreLimits,charge:ResourceCharge,kind:'call'|'model'):DurableReply<RootDebit> {
  if(!row.owner_incarnation||ledger.history.some(x=>x.state==='open'&&(x.admission_id.startsWith('node:')||x.admission_id.startsWith('actor:')||x.admission_id.startsWith('region-live:')||x.admission_id.startsWith('child-entry:')))||!ledger.history.some(x=>x.admission_id==='root:'+row.epoch&&x.state==='open'))
    return rejected('CONTROL_STOPPED');
  const r=ledger.remaining;
  const next=new WorkflowResourceLedger(r.calls,r.steps,{maxWork:r.work,maxEvents:r.events,maxActiveScopes:r.activeScopes,
    ...(native.model===undefined?{}:{model:{maxCalls:r.modelCalls,maxRetries:r.modelRetries,maxOutputTokens:Number((native.model as {maxOutputTokens:number}).maxOutputTokens)}})});
  if(!next.reserve({},charge).ok) return rejected('BUDGET_EXHAUSTED');
  const encoded=canonicalDurableJson(charge,p,p.maxRecordBytes);
  if(encoded.kind!=='accepted') return encoded;
  const budget=budgetJson(row,native,ledger.clockSource,{...next.remaining(),activeMs:r.activeMs},p);
  if(budget.kind!=='accepted') return budget;
  const id=kind+':'+row.epoch+':'+(row.revision+1);
  if(!isKey(id,p.maxKeyBytes)) return rejected('BOUND_EXCEEDED');
  const fields=[row.run_id,id,row.run_id,row.epoch,row.owner_incarnation,encoded.value,0,'spent'] as const;
  return accepted({budget:budget.value,fields,bytes:logicalBytes(fields)+Buffer.byteLength(budget.value)-Buffer.byteLength(row.budget_json)});
}


/** 固定节点预付公式及来源参数，数据记录不代表节点业务结果。 */
function nodeChargeData(spec:FixedNodeChargeSpec,native:Readonly<Record<string,unknown>>,p:DurableStoreLimits):DurableReply<{charge:ResourceCharge;json:string}> {
  if(!spec||!isKey(spec.nodeId,Math.min(128,p.maxKeyBytes))||!isInteger(spec.maxItems)||spec.maxItems>4096||
    typeof spec.knowledge!=='boolean'||typeof spec.cleanup!=='boolean'||typeof spec.context!=='boolean') return rejected('INVALID_DEFINITION');
  const safe={nodeId:spec.nodeId,maxItems:spec.maxItems,knowledge:spec.knowledge,cleanup:spec.cleanup,context:spec.context};
  const charge=fixedNodeCharge(safe,frameScanWork(Number(native.knowledgeMaxItems)),Math.floor(Number(native.maxEvents)/4));
  const json=canonicalDurableJson({spec:safe,charge},p,p.maxRecordBytes);
  return json.kind==='accepted'?accepted({charge,json:json.value}):json;
}

export function prepareRootNode(row:RunRow,native:Readonly<Record<string,unknown>>,ledger:RootLedger,p:DurableStoreLimits,spec:FixedNodeChargeSpec,actual:ResourceCharge):DurableReply<Readonly<{
  budget:string;fields:readonly [string,string,string,number,string,string,number,'open'];bytes:number;local?:never
}>> {
  if(!row.owner_incarnation||ledger.history.filter(x=>x.state==='open').length!==1||
     !ledger.history.some(x=>x.admission_id==='root:'+row.epoch&&x.state==='open')) return rejected('CONTROL_STOPPED');
  const data=nodeChargeData(spec,native,p);
  if(data.kind!=='accepted') return data;
  const keys=['calls','steps','work','events','activeScopes','terminalReads','modelCalls','modelRetries','outputTokens'] as const;
  if(keys.some(k=>(actual[k]??0)!==(data.value.charge[k]??0))) return rejected('PIN_MISMATCH');
  const r=ledger.remaining;
  const next=new WorkflowResourceLedger(r.calls,r.steps,{maxWork:r.work,maxEvents:r.events,maxActiveScopes:r.activeScopes,
    ...(native.model===undefined?{}:{model:{maxCalls:r.modelCalls,maxRetries:r.modelRetries,maxOutputTokens:Number((native.model as {maxOutputTokens:number}).maxOutputTokens)}})});
  if(!next.reserve({},data.value.charge).ok) return rejected('BUDGET_EXHAUSTED');
  const budget=budgetJson(row,native,ledger.clockSource,{...next.remaining(),activeMs:r.activeMs},p);
  if(budget.kind!=='accepted') return budget;
  const id='node:'+row.epoch+':'+(row.revision+1);
  if(!isKey(id,p.maxKeyBytes)) return rejected('BOUND_EXCEEDED');
  const fields=[row.run_id,id,row.run_id,row.epoch,row.owner_incarnation,data.value.json,0,'open'] as const;
  return accepted({budget:budget.value,fields,bytes:logicalBytes(fields)+Buffer.byteLength(budget.value)-Buffer.byteLength(row.budget_json)});
}
export function prepareNodeSettlement(row:RunRow,native:Readonly<Record<string,unknown>>,ledger:RootLedger,id:string,p:DurableStoreLimits,childResultDigest?:string,regionProjectionDigest?:string):DurableReply<Readonly<{
  budget:string;open:RootReservation;chargeJson:string;bytes:number
}>> {
  const open=ledger.history.find(x=>x.admission_id===id&&x.state==='open'&&(id.startsWith('node:')||id.startsWith('actor:')||id.startsWith('region-live:')||id.startsWith('region-node:')||id.startsWith('child-entry:')));
  if(!open||!ledger.history.some(x=>x.admission_id==='root:'+row.epoch&&x.state==='open')||id.startsWith('region-live:')&&ledger.history.filter(x=>x.state==='open').length!==2||id.startsWith('region-node:')&&ledger.history.filter(x=>x.state==='open').length!==3||id.startsWith('child-entry:')&&!hasOpenChildChain(ledger,row.run_id,open.occurrence_id)) return rejected('REVISION_CONFLICT');
  const scopes=ledger.remaining.activeScopes+(open.charge.activeScopes??0);
  if(scopes>Number(native.maxActiveScopes)) return rejected('STORE_CORRUPT');
  const budget=budgetJson(row,native,ledger.clockSource,{...ledger.remaining,activeScopes:scopes},p);
  if(budget.kind!=='accepted') return budget;
  const child=childResultDigest?ledger.children.get(open.occurrence_id):undefined;
  const actor=childResultDigest&&id.startsWith('actor:')?ledger.actors.get(open.occurrence_id):undefined;
  const region=childResultDigest&&id.startsWith('region-live:')?ledger.regions.get(open.occurrence_id):undefined;
  if(childResultDigest&&!(id.startsWith('child-entry:')&&child?.row.phase==='RUNNING'||actor||region))return rejected('CONTROL_STOPPED');
  const encoded=child&&id.startsWith('child-entry:')?canonicalDurableJson({...childIdentity(child),resultDigest:childResultDigest},p,p.maxRecordBytes):actor?canonicalDurableJson({...actor,resultDigest:childResultDigest},p,p.maxRecordBytes):region?canonicalDurableJson({...regionIdentity(region),...(regionProjectionDigest?{projection:regionProjectionDigest}:{}),resultDigest:childResultDigest},p,p.maxRecordBytes):accepted(open.charge_json);
  if(encoded.kind!=='accepted')return encoded;
  return accepted({budget:budget.value,open,chargeJson:encoded.value,bytes:Buffer.byteLength(budget.value)-Buffer.byteLength(row.budget_json)+Buffer.byteLength(encoded.value)-Buffer.byteLength(open.charge_json)+Buffer.byteLength('settled')-Buffer.byteLength('open')});
}


/** 登记 Actor 阶段在同一 epoch 只可首次调度；前任 owner 已被证明停止的阶段可按同一 occurrence 重入，活动中的重复调度不得重放。 */
export function prepareActorEntry(row:RunRow,native:Readonly<Record<string,unknown>>,ledger:RootLedger,p:DurableStoreLimits,id:string,actual:ResourceCharge):DurableReply<Readonly<{
  budget:string;fields:readonly [string,string,string,number,string,string,number,'open'];bytes:number;local?:never
}>> {
  const actor=ledger.actors.get(id),prior=ledger.history.filter(x=>x.occurrence_id===id);
  if(!actor||!row.owner_incarnation||prior.some(x=>!x.admission_id.startsWith('actor:')||x.state!=='spent'||x.epoch>=row.epoch)||
     ledger.history.filter(x=>x.state==='open').length!==1||!ledger.history.some(x=>x.admission_id==='root:'+row.epoch&&x.state==='open')) return rejected('CONTROL_STOPPED');
  const keys=['calls','steps','work','events','activeScopes','terminalReads','modelCalls','modelRetries','outputTokens'] as const;
  if(keys.some(k=>(actual[k]??0)!==(actor.charge[k]??0))) return rejected('PIN_MISMATCH');
  const r=ledger.remaining;
  const next=new WorkflowResourceLedger(r.calls,r.steps,{maxWork:r.work,maxEvents:r.events,maxActiveScopes:r.activeScopes,
    ...(native.model===undefined?{}:{model:{maxCalls:r.modelCalls,maxRetries:r.modelRetries,maxOutputTokens:Number((native.model as {maxOutputTokens:number}).maxOutputTokens)}})});
  if(!next.reserve({},actor.charge).ok) return rejected('BUDGET_EXHAUSTED');
  const budget=budgetJson(row,native,ledger.clockSource,{...next.remaining(),activeMs:r.activeMs},p);
  if(budget.kind!=='accepted') return budget;
  const encoded=canonicalDurableJson(actor,p,p.maxRecordBytes);
  if(encoded.kind!=='accepted') return encoded;
  const admissionId='actor:'+row.epoch+':'+(row.revision+1);
  if(!isKey(admissionId,p.maxKeyBytes)) return rejected('BOUND_EXCEEDED');
  const fields=[row.run_id,admissionId,id,row.epoch,row.owner_incarnation,encoded.value,0,'open'] as const;
  return accepted({budget:budget.value,fields,bytes:logicalBytes(fields)+Buffer.byteLength(budget.value)-Buffer.byteLength(row.budget_json)});
}


function regionIdentity(region:RegionBudget){
  return {id:region.id,pinDigest:region.pinDigest,inputDigest:region.inputDigest,projection:region.projection,charge:region.charge};
}
function regionNodeData(region:RegionBudget,spec:FixedNodeChargeSpec,native:Readonly<Record<string,unknown>>,p:DurableStoreLimits):DurableReply<{charge:ResourceCharge;json:string}> {
  if(!spec||!isKey(spec.nodeId,128)||!isInteger(spec.maxItems)||spec.maxItems>4096||typeof spec.knowledge!=='boolean'||typeof spec.cleanup!=='boolean'||typeof spec.context!=='boolean'||
    !spec.binding||!isInteger(spec.binding.maxBindings)||spec.binding.maxBindings>2048||!isInteger(spec.binding.predecessorWork)||!isInteger(spec.binding.proofWork)||!isKey(spec.binding.instanceId,p.maxKeyBytes)||!isInteger(spec.binding.attempt)||spec.binding.attempt<1||!isInteger(spec.binding.planRevision))return rejected('INVALID_DEFINITION');
  const safe={nodeId:spec.nodeId,maxItems:spec.maxItems,knowledge:spec.knowledge,cleanup:spec.cleanup,context:spec.context,binding:{maxBindings:spec.binding.maxBindings,predecessorWork:spec.binding.predecessorWork,proofWork:spec.binding.proofWork,instanceId:spec.binding.instanceId,attempt:spec.binding.attempt,planRevision:spec.binding.planRevision}};
  const charge=fixedNodeCharge(safe,region.frameCost,Math.floor(Number(native.maxEvents)/4));
  const json=canonicalDurableJson({id:region.id,spec:safe,charge},p,p.maxRecordBytes);
  return json.kind==='accepted'?accepted({charge,json:json.value}):json;
}
function regionOperationData(region:RegionBudget,spec:RegionOperationChargeSpec,p:DurableStoreLimits):DurableReply<{charge:ResourceCharge;json:string}> {
  try{
    const safe={units:spec.units,calls:spec.calls,extraChecks:spec.extraChecks,events:spec.events};
    const charge=managedRegionOperationCharge(safe,region.frameCost);
    const json=canonicalDurableJson({id:region.id,spec:safe,charge},p,p.maxRecordBytes);
    return json.kind==='accepted'?accepted({charge,json:json.value}):json;
  }catch{return rejected('INVALID_DEFINITION');}
}

/** 已登记的纯函数 Region 使用原生作用域及局部额度；前任入场已停止的 Region 从持久初始投影重入，局部余额沿用。 */
export function prepareLiveRegion(row:RunRow,native:Readonly<Record<string,unknown>>,ledger:RootLedger,p:DurableStoreLimits,id:string,actual:ResourceCharge,spec?:RegionOperationChargeSpec,nodeSpec?:FixedNodeChargeSpec):DurableReply<Readonly<{
  budget:string;fields:readonly [string,string,string,number,string,string,number,'open'|'spent'];bytes:number;local:LocalDebit
}>> {
  const region=ledger.regions.get(id),opens=ledger.history.filter(x=>x.state==='open');
  if(!region?.live||!row.owner_incarnation||!opens.some(x=>x.admission_id==='root:'+row.epoch)) return rejected('CONTROL_STOPPED');
  const prior=ledger.locals.get(id),former=ledger.history.filter(x=>x.occurrence_id===id);
  const reentry=former.length>0&&former.some(x=>x.admission_id.startsWith('region-live:'))&&former.every(x=>x.epoch<row.epoch&&
    (x.admission_id.startsWith('region-live:')&&x.state==='spent'||x.admission_id.startsWith('region-op:')&&x.state==='spent'||
     x.admission_id.startsWith('region-node:')&&['settled','spent'].includes(x.state)));
  if(spec||nodeSpec?(opens.length!==2||!opens.some(x=>x.occurrence_id===id&&x.admission_id.startsWith('region-live:'))||prior===undefined):
    (opens.length!==1||(reentry?prior===undefined:prior!==undefined||former.length>0))) return rejected('CONTROL_STOPPED');
  const data=nodeSpec?regionNodeData(region,nodeSpec,native,p):spec?regionOperationData(region,spec,p):undefined;
  if(data&&data.kind!=='accepted') return data;
  const charge=data?.value.charge??region.charge;
  const keys=['calls','steps','work','events','activeScopes','terminalReads','modelCalls','modelRetries','outputTokens'] as const;
  if(keys.some(k=>(actual[k]??0)!==(charge[k]??0))) return rejected('PIN_MISMATCH');
  const r=ledger.remaining;
  const next=new WorkflowResourceLedger(r.calls,r.steps,{maxWork:r.work,maxEvents:r.events,maxActiveScopes:r.activeScopes,
    ...(native.model===undefined?{}:{model:{maxCalls:r.modelCalls,maxRetries:r.modelRetries,maxOutputTokens:Number((native.model as {maxOutputTokens:number}).maxOutputTokens)}})});
  const before=prior??region.maxWork;
  if(!next.reserve({},charge,next.local(before)).ok) return rejected('BUDGET_EXHAUSTED');
  const budget=budgetJson(row,native,ledger.clockSource,{...next.remaining(),activeMs:r.activeMs},p);
  if(budget.kind!=='accepted') return budget;
  const encoded=data?accepted(data.value.json):canonicalDurableJson(regionIdentity(region),p,p.maxRecordBytes);
  if(encoded.kind!=='accepted') return encoded;
  const admissionId=(nodeSpec?'region-node:':spec?'region-op:':'region-live:')+row.epoch+':'+(row.revision+1);
  if(!isKey(admissionId,p.maxKeyBytes)) return rejected('BOUND_EXCEEDED');
  const fields=[row.run_id,admissionId,id,row.epoch,row.owner_incarnation,encoded.value,0,spec?'spent':'open'] as const;
  const local={id,prior,remaining:before-(charge.work??0)};
  const localBytes=prior===undefined?logicalBytes([row.run_id,id,null,local.remaining]):logicalBytes([local.remaining])-logicalBytes([prior]);
  return accepted({budget:budget.value,fields,local,bytes:logicalBytes(fields)+Buffer.byteLength(budget.value)-Buffer.byteLength(row.budget_json)+localBytes});
}


/** 直接子作用域入口和内部调用共享根累计余额；子局部工作不扩大根额度。 */
export function prepareLiveChild(row:RunRow,native:Readonly<Record<string,unknown>>,ledger:RootLedger,p:DurableStoreLimits,id:string,actual:ResourceCharge,call:boolean):DurableReply<Readonly<{
  budget:string;fields:readonly [string,string,string,number,string,string,number,'open'|'spent'];bytes:number;local:LocalDebit
}>> {
  const child=ledger.children.get(id),prior=ledger.locals.get(id);
  if(!child||!row.owner_incarnation||!child.row.parent_id||!hasOpenChildChain(ledger,row.run_id,call?id:child.row.parent_id)) return rejected('CONTROL_STOPPED');
  // 前任 owner 已被 Host 证明停止的待接续子实例从同一物化状态重入；其他已调度子实例不得重放。
  const reentry=!call&&child.interrupted&&child.replaySafe&&child.row.epoch<row.epoch;
  if(call?(child.row.phase!=='RUNNING'||prior===undefined):reentry?prior===undefined:(child.row.phase!=='CREATED'||prior!==undefined||ledger.history.some(x=>x.occurrence_id===id)))return rejected('CONTROL_STOPPED');
  const chain=childChain(ledger.children,row.run_id,id);if(!chain||chain.slice(1).some(c=>!ledger.locals.has(c.id)))return rejected('STORE_CORRUPT');
  const keys=['calls','steps','work','events','activeScopes','terminalReads','modelCalls','modelRetries','outputTokens'] as const;
  const charge=call?{calls:actual.calls,steps:actual.steps,work:actual.work??0}:child.charge;
  if(call&&!validScopedCall(charge,child.frameCost)||keys.some(k=>(actual[k]??0)!==(charge[k]??0))) return rejected('PIN_MISMATCH');
  const r=ledger.remaining,next=new WorkflowResourceLedger(r.calls,r.steps,{maxWork:r.work,maxEvents:r.events,maxActiveScopes:r.activeScopes,
    ...(native.model===undefined?{}:{model:{maxCalls:r.modelCalls,maxRetries:r.modelRetries,maxOutputTokens:Number((native.model as {maxOutputTokens:number}).maxOutputTokens)}})});
  const before=prior??child.maxWork;
  let quota:ReturnType<WorkflowResourceLedger['local']>|undefined;
  for(const c of [...chain].reverse())quota=next.local(c.id===id?before:ledger.locals.get(c.id)!,quota);
  if(!next.reserve({},charge,quota).ok) return rejected('BUDGET_EXHAUSTED');
  const budget=budgetJson(row,native,ledger.clockSource,{...next.remaining(),activeMs:r.activeMs},p);
  if(budget.kind!=='accepted') return budget;
  const encoded=canonicalDurableJson(call?charge:childIdentity(child),p,p.maxRecordBytes);
  if(encoded.kind!=='accepted') return encoded;
  const admissionId=(call?'child-call:':'child-entry:')+row.epoch+':'+(row.revision+1);
  if(!isKey(admissionId,p.maxKeyBytes)) return rejected('BOUND_EXCEEDED');
  const fields=[row.run_id,admissionId,id,row.epoch,row.owner_incarnation,encoded.value,0,call?'spent':'open'] as const;
  const debits=chain.map(c=>{const prior=ledger.locals.get(c.id),parent=c.row.parent_id===row.run_id?undefined:c.row.parent_id??undefined;return {id:c.id,prior,remaining:(prior??c.maxWork)-(charge.work??0),...(parent?{parent}:{})};});
  const local:LocalDebit={...debits[0]!,ancestors:debits.slice(1)};
  const localBytes=debits.reduce((sum,d)=>sum+(d.prior===undefined?logicalBytes([row.run_id,d.id,d.parent??null,d.remaining]):logicalBytes([d.remaining])-logicalBytes([d.prior])),0);
  return accepted({budget:budget.value,fields,local,bytes:logicalBytes(fields)+Buffer.byteLength(budget.value)-Buffer.byteLength(row.budget_json)+localBytes});
}

/** 非根入场已经完整完成：调用已 spent，或 occurrence 已带结果结算。 */
export function settledAdmission(ledger:RootLedger,item:RootReservation):boolean {
  return item.admission_id.startsWith('call:')&&item.state==='spent'||item.admission_id.startsWith('model:')&&item.state==='spent'&&item.model_dispatch_state==='observed'||
    !!ledger.actors.get(item.occurrence_id)?.resultDigest&&item.admission_id.startsWith('actor:')&&item.state==='settled'||
    !!ledger.regions.get(item.occurrence_id)?.resultDigest&&(item.admission_id.startsWith('region-live:')&&item.state==='settled'||item.admission_id.startsWith('region-op:')&&item.state==='spent'||item.admission_id.startsWith('region-node:')&&item.state==='settled')||
    !!ledger.children.get(item.occurrence_id)?.resultDigest&&(item.admission_id.startsWith('child-entry:')&&item.state==='settled'||item.admission_id.startsWith('child-call:')&&item.state==='spent');
}

/**
 * 无封印的已停止 epoch 中，唯一在途且可安全重入的 occurrence。
 * 规则：最大 order 的预约属于 X；X 的入场已 spent；X 仍为 pending 且可重放（子实例无未封印 Memory/操作；
 * Actor/纯函数 Region 由构造保证），或已被更晚 epoch 的重入接受；其余 occurrence 的预约都必须已完成。
 * 嵌套在途后代不满足此规则，仍不可跨越。
 */
export function interruptedOccurrences(ledger:RootLedger,epoch:number,waitContinuation=false):readonly string[]|undefined {
  if(!isInteger(epoch)||epoch<1) return undefined;
  const items=ledger.history.filter(x=>x.epoch===epoch&&x.admission_id!=='root:'+epoch);
  // 等待续接中断（T04a，R38 P1-03）：Run 已有消费等待，epoch 内只有已 spent 的调用、没有在途 occurrence，
  // 则 continuation 可从已封印的等待检查点按同一已接受输入重放；重放安全性前提（根无本地 Memory、效果只经操作槽）由调用方核对。
  if(waitContinuation&&items.every(x=>x.admission_id.startsWith('call:')&&x.state==='spent')) return Object.freeze(['wait']);
  if(!items.length||items.some(x=>x.model_dispatch_state!==null)) return undefined;
  const order=(id:string):number=>Number(id.split(':')[2]);
  const last=Math.max(...items.map(x=>order(x.admission_id)));
  const tail=items.filter(x=>order(x.admission_id)===last);
  if(tail.length!==1) return undefined;
  const id=tail[0]!.occurrence_id;
  const entry=items.find(x=>x.occurrence_id===id&&(x.admission_id.startsWith('child-entry:')||x.admission_id.startsWith('actor:')||x.admission_id.startsWith('region-live:')));
  if(!entry||entry.state!=='spent') return undefined;
  const later=ledger.history.some(x=>x.occurrence_id===id&&x.epoch>epoch);
  const child=ledger.children.get(id),actor=ledger.actors.get(id),region=ledger.regions.get(id);
  const replaySafe=child?child.replaySafe&&child.row.phase==='RUNNING'||!!child.resultDigest&&later:
    actor?!actor.resultDigest||later:region?.live===true&&(!region.resultDigest||later);
  if(!replaySafe) return undefined;
  for(const item of items) if(item.occurrence_id!==id&&!settledAdmission(ledger,item)) return undefined;
  return Object.freeze([id]);
}

/** 既往 epoch 必须有安全检查点、显式原始操作恢复证明，或唯一可重入的中断 occurrence；其他中断仍不可跨越。 */
export function matchesSafeHistory(ledger:RootLedger,epoch:number,waitContinuation=false):boolean {
  if(!isInteger(epoch)||epoch<0||epoch>ledger.history.length) return false;
  let count=0,lastRevision=0,lastOccurrence=0;
  const seals=new Map<number,SafeCheckpointSeal>(),recoveries=new Set<number>(),interrupted=new Set<number>();
  for(const item of ledger.history){
    if(item.epoch>epoch) continue;
    if(item.admission_id==='root:'+item.epoch){
      const seal=item.checkpoint??item.recovery;
      const recovering=!!item.recovery&&!item.checkpoint;
      if(item.epoch!==count+1) return false;
      if(seal){
        if(seal.revision<=lastRevision||
          (recovering?(!['spent','settled'].includes(item.state)||seal.occurrenceRevision<lastOccurrence):(item.state!=='settled'||seal.occurrenceRevision<=lastOccurrence)))return false;
        lastRevision=seal.revision;lastOccurrence=seal.occurrenceRevision;seals.set(item.epoch,seal);if(recovering)recoveries.add(item.epoch);
      }else{
        // 无封印的 spent epoch 只有在其唯一在途 occurrence 可安全重入时才可跨越。
        if(item.state!=='spent'||interruptedOccurrences(ledger,item.epoch,waitContinuation)===undefined) return false;
        for(const x of ledger.history) if(x.epoch===item.epoch) lastRevision=Math.max(lastRevision,Number(x.admission_id.split(':')[2]));
        interrupted.add(item.epoch);
      }
      count++;
    }else{
      if(interrupted.has(item.epoch)) continue;
      const seal=seals.get(item.epoch),order=Number(item.admission_id.split(':')[2]);
      // 恢复 epoch 中原始操作自身的读回调用发生在封印之后：已 spent 的 call 不受 order 限制；
      // 其他入场（含操作之前已带结果的子闭包）与普通 epoch 一样须在封印前已完成。
      const afterSeal=recoveries.has(item.epoch)?!(item.admission_id.startsWith('call:')&&item.state==='spent')&&order>=seal!.revision:order>=seal!.revision;
      if(!settledAdmission(ledger,item)||!seal||afterSeal) return false;
    }
  }
  return count===epoch;
}

/** 仅由真实已结算根预约证明安全检查点；普通结算、未确认执行和数据预置均不授权继续。 */
export function matchesSafeCheckpoint(ledger:RootLedger,epoch:number,revision:number,occurrenceRevision:number,blob:Uint8Array):boolean {
  if(!matchesSafeHistory(ledger,epoch)||ledger.history.some(x=>x.state==='open'||x.epoch>epoch)) return false;
  const root=ledger.history.find(x=>x.admission_id==='root:'+epoch&&x.state==='settled');
  const seal=root?.checkpoint;
  return !!seal&&seal.revision===revision&&seal.occurrenceRevision===occurrenceRevision&&
    seal.digest===durableDigest(Buffer.from(blob).toString('utf8'));
}
