import { types } from 'node:util';
import { accepted, rejected, definitionPinDigest } from './durable-contract.js';
import type { DurableReply, DurableStoreLimits, RunPhase, PersistentSlot } from './durable-contract.js';
import { canonicalDurableJson, decodeDurableValue, encodeDurableValue, durableDigest, lookupOccurrenceDeclaration, lookupPersistentSlot } from './durable-codec.js';
import type { BoundDefinition, DurableRebindManifest, OccurrenceDeclarationKind } from './durable-codec.js';
import type { SQLiteTransaction } from './standard-sqlite.js';
import type { WorkflowKnowledgeFrame } from './workflow-managed-contract.js';
import type { SlotSource, WorkflowSlot } from './workflow-slots.js';
import { capabilityData } from './workflow-capabilities.js';
import { candidate, nodeProposal, proposal } from './workflow-region-proposal.js';
import type { WorkflowNodeProposal, WorkflowRegionProposal } from './workflow-region-contract.js';

export interface OccurrenceRef {readonly id:string;readonly revision:number;readonly projectionDigest?:string}
interface RootCheckpoint {
  readonly version:1;
  readonly kind:'initial'|'checkpoint';
  readonly rootId:string;
  readonly definitionKey:string;
  readonly requestDigest:string;
  readonly continuation:string;
  readonly stateJson:string;
  readonly occurrences:readonly OccurrenceRef[];
  readonly graphRevision:0;
  readonly obligations:readonly string[];
}

function envelope(rootId:string,definitionKey:string,requestDigest:string,continuation:string,stateJson:string,revision:number,children:readonly OccurrenceRef[]):RootCheckpoint {
  return {version:1,kind:revision===0?'initial':'checkpoint',rootId,definitionKey,requestDigest,continuation,stateJson,
    occurrences:[{id:rootId,revision},...children],graphRevision:0,obligations:children.filter(c=>c.revision===0).map(c=>c.id)};
}

/** 根数据边界仅包含已注册的 continuation 和类型化状态；不是执行成功或已接受子节点。 */
export function encodeRootCheckpoint<I,M extends object,S,O,C extends string>(
  bound:BoundDefinition<I,M,S,O,C>,rootId:string,requestDigest:string,next:C,state:S,p:DurableStoreLimits,revision:number,children:readonly OccurrenceRef[]=[],
):DurableReply<Uint8Array> {
  if (!Number.isSafeInteger(revision)||revision<0) return rejected('BOUND_EXCEEDED');
  if (typeof next!=='string'||!next.trim()||next.includes('\0')||Buffer.byteLength(next)>p.maxKeyBytes||!bound.current()||!Object.hasOwn(bound.definition.continuations,next)) return rejected('PIN_MISMATCH');
  const encoded=encodeDurableValue(bound.definition.state,state,p,p.maxCheckpointBytes);
  if (encoded.kind!=='accepted') return encoded;
  if (decodeDurableValue(bound.definition.state,encoded.value,p,p.maxCheckpointBytes).kind!=='accepted') return rejected('CODEC_INVALID');
  const checkpoint=canonicalDurableJson(envelope(rootId,bound.key,requestDigest,next,encoded.value,revision,children),p,p.maxCheckpointBytes);
  if (checkpoint.kind!=='accepted') return checkpoint;
  return bound.current()?accepted(Buffer.from(checkpoint.value)):rejected('PIN_MISMATCH');
}

export function encodeInitialCheckpoint<I,M extends object,S,O,C extends string>(
  bound:BoundDefinition<I,M,S,O,C>,rootId:string,requestDigest:string,next:C,state:S,p:DurableStoreLimits,
):DurableReply<Uint8Array> {
  return encodeRootCheckpoint(bound,rootId,requestDigest,next,state,p,0);
}

export interface RootCheckpointState<S,C extends string> {readonly state:S;readonly next:C;readonly occurrenceRevision:number;readonly children:readonly OccurrenceRef[]}

/** 已接受投影只能由数据校验专用入口解析；正常所有权与执行路径暂时只接受 pending。 */
function decodeRootCheckpointData<I,M extends object,S,O,C extends string>(
  bound:BoundDefinition<I,M,S,O,C>,rootId:string,requestDigest:string,next:string,blob:Uint8Array,p:DurableStoreLimits,maximumRevision:number,projectionOnly:boolean,
):DurableReply<RootCheckpointState<S,C>> {
  if (typeof next!=='string'||!next.trim()||next.includes('\0')||Buffer.byteLength(next)>p.maxKeyBytes||!bound.current()||!Object.hasOwn(bound.definition.continuations,next)) return rejected('PIN_MISMATCH');
  if (!(blob instanceof Uint8Array)||blob.byteLength>p.maxCheckpointBytes) return rejected('BOUND_EXCEEDED');
  try {
    const text=Buffer.from(blob).toString('utf8');
    if (!Buffer.from(text).equals(Buffer.from(blob))) return rejected('CODEC_INVALID');
    const parsed:unknown=JSON.parse(text);
    if (!parsed||typeof parsed!=='object'||Array.isArray(parsed)||!('stateJson' in parsed)||typeof parsed.stateJson!=='string') return rejected('CODEC_INVALID');
    if (!('occurrences' in parsed)||!Array.isArray(parsed.occurrences)||parsed.occurrences.length<1||parsed.occurrences.length>p.maxOccurrencesPerRun) return rejected('CODEC_INVALID');
    const revision:unknown=(parsed.occurrences[0] as {revision?:unknown}|null)?.revision;
    if (typeof revision!=='number'||!Number.isSafeInteger(revision)||revision<0||revision>maximumRevision) return rejected('CODEC_INVALID');
    const children:OccurrenceRef[]=[],seen=new Set([rootId]);
    for (const ref of (parsed.occurrences as unknown[]).slice(1)) {
      if (!ref||typeof ref!=='object'||!('id' in ref)||!('revision' in ref)||typeof ref.id!=='string'||
          !/^[0-9a-f]{64}$/.test(ref.id)||seen.has(ref.id)||(ref.revision!==0&&(!projectionOnly||ref.revision!==1))) return rejected('CODEC_INVALID');
      const digest='projectionDigest' in ref?ref.projectionDigest:undefined;
      if(digest!==undefined&&(typeof digest!=='string'||! /^[0-9a-f]{64}$/.test(digest))) return rejected('CODEC_INVALID');
      seen.add(ref.id);children.push(Object.freeze({id:ref.id,revision:ref.revision,...(digest===undefined?{}:{projectionDigest:digest})}));
    }
    if (revision===0&&children.length) return rejected('CODEC_INVALID');
    const expected=canonicalDurableJson(envelope(rootId,bound.key,requestDigest,next,parsed.stateJson,revision,children),p,p.maxCheckpointBytes);
    if (expected.kind!=='accepted') return expected;
    if (expected.value!==text) return rejected('CODEC_INVALID');
    const state=decodeDurableValue(bound.definition.state,parsed.stateJson,p,p.maxCheckpointBytes);
    if (state.kind!=='accepted') return state;
    return bound.current()?accepted(Object.freeze({state:state.value,next:next as C,occurrenceRevision:revision,children:Object.freeze(children)})):rejected('PIN_MISMATCH');
  } catch {return rejected('CODEC_INVALID');}
}


export function decodeRootCheckpoint<I,M extends object,S,O,C extends string>(
  bound:BoundDefinition<I,M,S,O,C>,rootId:string,requestDigest:string,next:string,blob:Uint8Array,p:DurableStoreLimits,maximumRevision:number,
):DurableReply<RootCheckpointState<S,C>> {
  return decodeRootCheckpointData(bound,rootId,requestDigest,next,blob,p,maximumRevision,false);
}

/** 数据格式验证专用：成功解析不等于恢复执行许可或已完成业务证明。 */
export function decodeRootCheckpointProjection<I,M extends object,S,O,C extends string>(
  bound:BoundDefinition<I,M,S,O,C>,rootId:string,requestDigest:string,next:string,blob:Uint8Array,p:DurableStoreLimits,maximumRevision:number,
):DurableReply<RootCheckpointState<S,C>> {
  return decodeRootCheckpointData(bound,rootId,requestDigest,next,blob,p,maximumRevision,true);
}

/** 根 occurrence 只引用根状态列，不复制 state，不构成已接受的业务结果。 */
export function initialRootOccurrence(rootId:string,definitionKey:string,requestDigest:string,p:DurableStoreLimits):
  DurableReply<readonly [string,string,null,string,string,string,string,'pending',Uint8Array,0]> {
  if (p.maxOccurrencesPerRun<1||[rootId,definitionKey,requestDigest,'root'].some(v=>!v.trim()||v.includes('\0')||Buffer.byteLength(v)>p.maxKeyBytes))
    return rejected('BOUND_EXCEEDED');
  const payload=canonicalDurableJson({version:1,kind:'root-checkpoint',rootId,definitionKey},p,p.maxRecordBytes);
  return payload.kind==='accepted'?accepted([rootId,rootId,null,'root',rootId,definitionKey,requestDigest,'pending',Buffer.from(payload.value),0]):payload;
}

/** 根数据边界严格为唯一根 occurrence。未来执行节点的闭包必须独立验证，不能借此获得通过。 */
export function validateRootOccurrence(tx:SQLiteTransaction,rootId:string,definitionKey:string,requestDigest:string,p:DurableStoreLimits,revision:number,onlyRoot=true,terminal=false):DurableReply<void> {
  const expected=initialRootOccurrence(rootId,definitionKey,requestDigest,p);
  if (expected.kind!=='accepted') return expected;
  const [root,id,parent,declaration,instance,pin,input,status,payload]=expected.value;
  // 在读取 BLOB 前以长度和精确标识过滤；第二条记录即拒绝，不扫描任意大小的闭包。
  const row=tx.get<{n:number}>('SELECT 1 AS n FROM dh_occurrences WHERE root_id=? AND occurrence_id=? AND parent_occurrence IS ? AND declaration_key=? AND instance_key=? AND pin_digest=? AND input_digest=? AND status=? AND length(payload)=? AND payload=? AND revision=?',
    [root,id,parent,declaration,instance,pin,input,terminal?'accepted':status,payload.byteLength,payload,revision]);
  if (!row||(onlyRoot&&tx.get<{n:number}>('SELECT 1 AS n FROM dh_occurrences WHERE root_id=? AND occurrence_id<>? LIMIT 1',[root,id]))) return rejected('STORE_CORRUPT');
  return accepted(undefined);
}


export interface PendingOccurrenceRequest {
  readonly parentId:string;readonly kind:OccurrenceDeclarationKind;readonly declaration:object;
  readonly instanceKey:string;readonly input:unknown;readonly stage?:string;
}
interface PendingOccurrencePayload {
  readonly version:1;readonly kind:OccurrenceDeclarationKind;readonly key:string;readonly inputJson:string;readonly stage?:string;
}
interface OccurrenceDataBase {
  readonly id:string;readonly parentId:string;readonly kind:OccurrenceDeclarationKind;readonly declarationKey:string;
  readonly instanceKey:string;readonly input:unknown;readonly stage?:string;readonly manifest?:DurableRebindManifest;readonly depth:number;readonly encodedBytes:number;readonly inputDigest:string;readonly pinDigest:string;
}
export interface PendingOccurrence extends OccurrenceDataBase {readonly status:'pending';readonly regionProjection?:string}
export interface AcceptedOccurrenceProjection extends OccurrenceDataBase {readonly status:'accepted';readonly output:unknown;readonly regionProjection?:string}
export type OccurrenceData=PendingOccurrence|AcceptedOccurrenceProjection;
interface AcceptedOutputPayload {
  readonly rootId:string;readonly occurrenceId:string;readonly pinDigest:string;readonly inputDigest:string;readonly outputJson:string;
}
type OccurrenceInsert=readonly [string,string,string,string,string,string,string,'pending',Uint8Array,0];
const keyBound=(s:unknown,p:DurableStoreLimits):s is string=>typeof s==='string'&&!!s.trim()&&!s.includes('\0')&&Buffer.byteLength(s)<=p.maxKeyBytes;
const occurrenceId=(root:string,parent:string,kind:OccurrenceDeclarationKind,key:string,instance:string):string=>
  durableDigest(JSON.stringify(['dh-occurrence-v1',root,parent,kind,key,instance]));
const kinds=new Set(['child','actor','region']);

function pendingPayload(kind:OccurrenceDeclarationKind,key:string,inputJson:string,stage?:string):PendingOccurrencePayload {
  return {version:1,kind,key,inputJson,...(stage===undefined?{}:{stage})};
}
function stageCheck(declaration:ReturnType<typeof lookupOccurrenceDeclaration> & {kind:'accepted'},kind:OccurrenceDeclarationKind,
  stage:unknown,input:unknown,p:DurableStoreLimits):DurableReply<void> {
  if (kind!=='actor') return stage===undefined?accepted(undefined):rejected('INVALID_DEFINITION');
  if (!keyBound(stage,p)||!declaration.value.stages?.includes(stage)||!declaration.value.validateStage) return rejected('PIN_MISMATCH');
  try {
    const checked=declaration.value.validateStage.call(declaration.value.original,stage,input);
    if (types.isPromise(checked)) {void Promise.prototype.then.call(checked,undefined,()=>undefined);return rejected('INVALID_DEFINITION');}
    return checked.kind==='accepted'?accepted(undefined):checked.kind==='unknown'?{kind:'unknown',code:'PROVIDER_UNKNOWN'}:rejected('INVALID_DEFINITION');
  } catch {return rejected('INVALID_DEFINITION');}
}

/** 结构化投影不能签发运行时证明；正常恢复在预算及 native 接线之前只走 pending-only。 */
function validateOccurrenceData(tx:SQLiteTransaction,root:string,definitionKey:string,requestDigest:string,
  manifest:DurableRebindManifest,revision:number,children:readonly OccurrenceRef[],p:DurableStoreLimits,maxDepth:number,
  projectionOnly:boolean,terminal=false):DurableReply<readonly OccurrenceData[]> {
  const rootCheck=validateRootOccurrence(tx,root,definitionKey,requestDigest,p,revision,false,terminal);
  if (rootCheck.kind!=='accepted') return rootCheck;
  if (children.length+1>p.maxOccurrencesPerRun) return rejected('BOUND_EXCEEDED');
  const count=tx.get<{n:number}>('SELECT count(*) AS n FROM (SELECT 1 FROM dh_occurrences WHERE root_id=? LIMIT ?)',[root,children.length+2])?.n;
  if (count!==children.length+1) return rejected('STORE_CORRUPT');
  const result:OccurrenceData[]=[],parents=new Map<string,{manifest:DurableRebindManifest;depth:number}>([[root,{manifest,depth:0}]]);
  let bytes=0;
  const seen=new Set([root]);
  for (const ref of children) {
    if (seen.has(ref.id)||!keyBound(ref.id,p)||(ref.revision!==0&&(!projectionOnly||ref.revision!==1))) return rejected('STORE_CORRUPT');
    seen.add(ref.id);
    const status=ref.revision===0?'pending':'accepted';
    const row=tx.get<{parent_occurrence:string;declaration_key:string;instance_key:string;pin_digest:string;input_digest:string;payload:Uint8Array}>(
      "SELECT parent_occurrence,declaration_key,instance_key,pin_digest,input_digest,payload FROM dh_occurrences WHERE root_id=? AND occurrence_id=? AND revision=? AND status=? AND length(payload)<=? AND length(CAST(parent_occurrence AS BLOB))<=? AND length(CAST(declaration_key AS BLOB))<=? AND length(CAST(instance_key AS BLOB))<=? AND length(pin_digest)=64 AND length(input_digest)=64",
      [root,ref.id,ref.revision,status,p.maxRecordBytes,p.maxKeyBytes,p.maxKeyBytes,p.maxKeyBytes]);
    if (!row||!keyBound(row.instance_key,p)||!(row.payload instanceof Uint8Array)) return rejected('STORE_CORRUPT');
    bytes+=row.payload.byteLength;
    if (bytes>p.maxCheckpointBytes) return rejected('BOUND_EXCEEDED');
    const parent=parents.get(row.parent_occurrence);
    if (!parent||parent.depth+1>Math.min(maxDepth,p.maxDepth)) return rejected('STORE_CORRUPT');
    try {
      const text=Buffer.from(row.payload).toString('utf8');
      if (!Buffer.from(text).equals(Buffer.from(row.payload))) return rejected('CODEC_INVALID');
      const payload=JSON.parse(text) as (Partial<PendingOccurrencePayload>&{result?:Partial<AcceptedOutputPayload>;regionProjection?:unknown})|null;
      if (!payload||!payload.kind||!kinds.has(payload.kind)||!keyBound(payload.key,p)||typeof payload.inputJson!=='string') return rejected('CODEC_INVALID');
      const base=pendingPayload(payload.kind,payload.key,payload.inputJson,payload.stage);
      let resultPayload:AcceptedOutputPayload|undefined;
      if (status==='accepted') {
        if (!payload.result||typeof payload.result.outputJson!=='string') return rejected('CODEC_INVALID');
        resultPayload={rootId:root,occurrenceId:ref.id,pinDigest:row.pin_digest,inputDigest:row.input_digest,outputJson:payload.result.outputJson};
      }
      const projection=payload.regionProjection;
      if(projection!==undefined&&(payload.kind!=='region'||typeof projection!=='string'||durableDigest(projection)!==ref.projectionDigest)||
         projection===undefined&&ref.projectionDigest!==undefined) return rejected('STORE_CORRUPT');
      const canonical=canonicalDurableJson(resultPayload?{...base,...(projection===undefined?{}:{regionProjection:projection}),result:resultPayload}:projection===undefined?base:{...base,regionProjection:projection},p,p.maxRecordBytes);
      if (canonical.kind!=='accepted'||canonical.value!==text||row.declaration_key!==JSON.stringify([payload.kind,payload.key])||
          occurrenceId(root,row.parent_occurrence,payload.kind,payload.key,row.instance_key)!==ref.id||
          durableDigest(payload.inputJson)!==row.input_digest) return rejected('STORE_CORRUPT');
      const declaration=lookupOccurrenceDeclaration(parent.manifest,payload.kind,payload.key,p);
      if (declaration.kind!=='accepted') return declaration;
      const pin=definitionPinDigest(declaration.value.pin,p.maxKeyBytes);
      if (pin.kind!=='accepted'||pin.value!==row.pin_digest) return rejected('PIN_MISMATCH');
      const decoded=decodeDurableValue(declaration.value.input,payload.inputJson,p,p.maxRecordBytes);
      if (decoded.kind!=='accepted') return decoded;
      const stage=stageCheck(declaration,payload.kind,payload.stage,decoded.value,p);
      if (stage.kind!=='accepted') return stage;
      // 阶段检查只能验证输入，不可通过可变对象偷偷改写已保存的投影。
      const again=decodeDurableValue(declaration.value.input,payload.inputJson,p,p.maxRecordBytes);
      if (again.kind!=='accepted') return again;
      const common={id:ref.id,parentId:row.parent_occurrence,kind:payload.kind,declarationKey:payload.key,
        instanceKey:row.instance_key,input:again.value,depth:parent.depth+1,encodedBytes:row.payload.byteLength,inputDigest:row.input_digest,pinDigest:row.pin_digest,
        ...(payload.stage===undefined?{}:{stage:payload.stage}),...(declaration.value.childManifest?{manifest:declaration.value.childManifest}:{})};
      let item:OccurrenceData;
      if (resultPayload) {
        const output=decodeDurableValue(declaration.value.output,resultPayload.outputJson,p,p.maxRecordBytes);
        if (output.kind!=='accepted') return output;
        item=Object.freeze({...common,status:'accepted',output:output.value,...(typeof projection==='string'?{regionProjection:projection}:{})});
      } else {
        const pending:PendingOccurrence=Object.freeze({...common,status:'pending',...(typeof projection==='string'?{regionProjection:projection}:{})});
        if(typeof projection==='string') {
          const validated=validateInitialRegionData(root,parent.manifest,pending,JSON.parse(projection),p);
          if(validated.kind!=='accepted') return validated;
          if(validated.value!==projection) return rejected('STORE_CORRUPT');
        }
        item=pending;
      }
      result.push(item);
      if (item.manifest) parents.set(ref.id,{manifest:item.manifest,depth:item.depth});
    } catch {return rejected('CODEC_INVALID');}
  }
  // 已完成的父节点不能掩盖仍未完成的后代；线性反向传播，禁止递归爆栈。
  const unresolved=new Set<string>();
  for (let i=result.length-1;i>=0;i--) {
    const item=result[i]!;
    if (item.status==='accepted'&&unresolved.has(item.id)) return rejected('STORE_CORRUPT');
    if (item.status==='pending'||unresolved.has(item.id)) unresolved.add(item.parentId);
  }
  return accepted(Object.freeze(result));
}

export function validatePendingClosure(tx:SQLiteTransaction,root:string,definitionKey:string,requestDigest:string,
  manifest:DurableRebindManifest,revision:number,children:readonly OccurrenceRef[],p:DurableStoreLimits,maxDepth:number):DurableReply<readonly PendingOccurrence[]> {
  const result=validateOccurrenceData(tx,root,definitionKey,requestDigest,manifest,revision,children,p,maxDepth,false);
  if (result.kind!=='accepted') return result;
  const pending=result.value.filter((v):v is PendingOccurrence=>v.status==='pending');
  return pending.length===result.value.length?accepted(Object.freeze(pending)):rejected('STORE_CORRUPT');
}

/** 只用于数据投影的严格读取；调用方仍须另外证明 native 完成及当前权限。 */
export function validateCheckpointProjection(tx:SQLiteTransaction,root:string,definitionKey:string,requestDigest:string,
  manifest:DurableRebindManifest,revision:number,children:readonly OccurrenceRef[],p:DurableStoreLimits,maxDepth:number,terminal=false):DurableReply<readonly OccurrenceData[]> {
  return validateOccurrenceData(tx,root,definitionKey,requestDigest,manifest,revision,children,p,maxDepth,true,terminal);
}

/** 编码候选输出，不执行 SQL、不改变义务、不签发 accepted proof。 */
export function encodeOccurrenceOutputProjection(root:string,manifest:DurableRebindManifest,nodes:readonly OccurrenceData[],
  id:string,output:unknown,p:DurableStoreLimits,allowRegion=false,finalRegionProjection?:string):DurableReply<Uint8Array> {
  try {
    if (nodes.length+1>p.maxOccurrencesPerRun) return rejected('BOUND_EXCEEDED');
    const node=nodes.find(n=>n.id===id);
    if (!node||node.status!=='pending'||!allowRegion&&node.regionProjection!==undefined) return rejected('REVISION_CONFLICT');
    const parent=node.parentId===root?{manifest}:nodes.find(n=>n.id===node.parentId);
    if (!parent?.manifest) return rejected('PIN_MISMATCH');
    const declaration=lookupOccurrenceDeclaration(parent.manifest,node.kind,node.declarationKey,p);
    if (declaration.kind!=='accepted') return declaration;
    const pin=definitionPinDigest(declaration.value.pin,p.maxKeyBytes);
    if (pin.kind!=='accepted'||pin.value!==node.pinDigest||occurrenceId(root,node.parentId,node.kind,node.declarationKey,node.instanceKey)!==id) return rejected('PIN_MISMATCH');
    const input=encodeDurableValue(declaration.value.input,node.input,p,p.maxRecordBytes);
    if (input.kind!=='accepted'||durableDigest(input.value)!==node.inputDigest) return rejected('CODEC_INVALID');
    const decoded=decodeDurableValue(declaration.value.input,input.value,p,p.maxRecordBytes);
    if (decoded.kind!=='accepted') return decoded;
    const checked=stageCheck(declaration,node.kind,node.stage,decoded.value,p);
    if (checked.kind!=='accepted') return checked;
    // 父候选不能在任一直接子节点尚未接受时产生；闭包校验还检查全部后代。
    if (nodes.some(n=>n.parentId===id&&n.status!=='accepted')) return rejected('CONTROL_STOPPED');
    const value=encodeDurableValue(declaration.value.output,output,p,p.maxRecordBytes);
    if (value.kind!=='accepted') return value;
    if (decodeDurableValue(declaration.value.output,value.value,p,p.maxRecordBytes).kind!=='accepted') return rejected('CODEC_INVALID');
    const result:AcceptedOutputPayload={rootId:root,occurrenceId:id,pinDigest:pin.value,inputDigest:node.inputDigest,outputJson:value.value};
    const projection=finalRegionProjection??node.regionProjection;
    const encoded=canonicalDurableJson({...pendingPayload(node.kind,node.declarationKey,input.value,node.stage),...(projection===undefined?{}:{regionProjection:projection}),result},p,p.maxRecordBytes);
    if (encoded.kind!=='accepted') return encoded;
    const blob=Buffer.from(encoded.value);
    if (nodes.reduce((sum,n)=>sum+n.encodedBytes,0)-node.encodedBytes+blob.byteLength>p.maxCheckpointBytes) return rejected('BOUND_EXCEEDED');
    return accepted(blob);
  } catch {return rejected('CODEC_INVALID');}
}

export function preparePendingOccurrence(root:string,manifest:DurableRebindManifest,existing:readonly PendingOccurrence[],
  request:PendingOccurrenceRequest,p:DurableStoreLimits,maxDepth:number):DurableReply<Readonly<{row?:OccurrenceInsert;pending:PendingOccurrence}>> {
  try {
    if (!request||!kinds.has(request.kind)||!keyBound(request.parentId,p)||!keyBound(request.instanceKey,p)||
        !request.declaration||!('key' in request.declaration)||!keyBound(request.declaration.key,p)) return rejected('INVALID_DEFINITION');
    const parent=request.parentId===root?{manifest,depth:0}:existing.find(v=>v.id===request.parentId);
    if (!parent?.manifest||parent.depth+1>Math.min(maxDepth,p.maxDepth)) return rejected('BOUND_EXCEEDED');
    const key=request.declaration.key,kind=request.kind,declaration=lookupOccurrenceDeclaration(parent.manifest,kind,key,p);
    if (declaration.kind!=='accepted') return declaration;
    if (declaration.value.original!==request.declaration) return rejected('PIN_MISMATCH');
    const declarationKey=JSON.stringify([kind,key]);
    if (!keyBound(declarationKey,p)) return rejected('BOUND_EXCEEDED');
    const id=occurrenceId(root,request.parentId,kind,key,request.instanceKey);
    if (!keyBound(id,p)) return rejected('BOUND_EXCEEDED');
    const pin=definitionPinDigest(declaration.value.pin,p.maxKeyBytes);
    if (pin.kind!=='accepted') return pin;
    const encoded=encodeDurableValue(declaration.value.input,request.input,p,p.maxRecordBytes);
    if (encoded.kind!=='accepted') return encoded;
    const input=decodeDurableValue(declaration.value.input,encoded.value,p,p.maxRecordBytes);
    if (input.kind!=='accepted') return input;
    const checked=stageCheck(declaration,kind,request.stage,input.value,p);
    if (checked.kind!=='accepted') return checked;
    const inputDigest=durableDigest(encoded.value),prior=existing.find(v=>v.id===id);
    if (prior) {
      if (prior.pinDigest!==pin.value||prior.inputDigest!==inputDigest||prior.stage!==request.stage) return rejected('REVISION_CONFLICT');
      return accepted(Object.freeze({pending:prior}));
    }
    if (existing.length+2>p.maxOccurrencesPerRun) return rejected('BOUND_EXCEEDED');
    const payload=canonicalDurableJson(pendingPayload(kind,key,encoded.value,request.stage),p,p.maxRecordBytes);
    if (payload.kind!=='accepted') return payload;
    const payloadBytes=Buffer.from(payload.value);
    if (existing.reduce((sum,v)=>sum+v.encodedBytes,0)+payloadBytes.byteLength>p.maxCheckpointBytes) return rejected('BOUND_EXCEEDED');
    const detached=decodeDurableValue(declaration.value.input,encoded.value,p,p.maxRecordBytes);
    if (detached.kind!=='accepted') return detached;
    const row:OccurrenceInsert=[root,id,request.parentId,declarationKey,request.instanceKey,pin.value,inputDigest,'pending',payloadBytes,0];
    const pending:PendingOccurrence=Object.freeze({status:'pending',id,parentId:request.parentId,kind,declarationKey:key,instanceKey:request.instanceKey,
      input:detached.value,depth:parent.depth+1,encodedBytes:payloadBytes.byteLength,inputDigest,pinDigest:pin.value,...(request.stage===undefined?{}:{stage:request.stage}),
      ...(declaration.value.childManifest?{manifest:declaration.value.childManifest}:{})});
    return accepted(Object.freeze({row,pending}));
  } catch {return rejected('INVALID_DEFINITION');}
}


export type TerminalResultProjection<O>=Readonly<{status:'COMPLETE';value:O}>|
  Readonly<{status:'REJECT'|'FAILED';reason:Readonly<{code:string;message:string}>}>;
interface ResultIdentity {readonly rootId:string;readonly definitionKey:string;readonly requestDigest:string;
  readonly resultRevision:number;readonly checkpointDigest:string;readonly phase:RunPhase}
function resultIdentity(identity:ResultIdentity,p:DurableStoreLimits):boolean {
  return keyBound(identity.rootId,p)&&/^[0-9a-f]{64}$/.test(identity.definitionKey)&&
    /^[0-9a-f]{64}$/.test(identity.requestDigest)&&/^[0-9a-f]{64}$/.test(identity.checkpointDigest)&&
    Number.isSafeInteger(identity.resultRevision)&&identity.resultRevision>0;
}
function terminalEnvelope(identity:ResultIdentity,result:unknown):unknown {
  return {version:1,rootId:identity.rootId,definitionKey:identity.definitionKey,requestDigest:identity.requestDigest,
    resultRevision:identity.resultRevision,checkpointDigest:identity.checkpointDigest,phase:identity.phase,result};
}

/** 终态数据编码不产生终态、不写入结果列；只有实际 managed completion 可以接纳该候选。 */
export function encodeTerminalResultProjection<I,M extends object,S,O,C extends string>(bound:BoundDefinition<I,M,S,O,C>,
  identity:ResultIdentity,outcome:TerminalResultProjection<O>,checkpoint:Uint8Array,continuation:string,runRevision:number,p:DurableStoreLimits):DurableReply<string> {
  try {
    if (!bound.current()||bound.key!==identity.definitionKey||!resultIdentity(identity,p)) return rejected('PIN_MISMATCH');
    if (!(checkpoint instanceof Uint8Array)||checkpoint.byteLength>p.maxCheckpointBytes||
        !Number.isSafeInteger(runRevision)||identity.resultRevision>runRevision||
        durableDigest(Buffer.from(checkpoint).toString('utf8'))!==identity.checkpointDigest) return rejected('STORE_CORRUPT');
    const boundary=decodeRootCheckpointProjection(bound,identity.rootId,identity.requestDigest,continuation,checkpoint,p,runRevision);
    if (boundary.kind!=='accepted') return boundary;
    let result:unknown;
    if (outcome.status==='COMPLETE') {
      if (identity.phase!=='SUCCEEDED'||boundary.value.children.some(ref=>ref.revision===0)) return rejected('CONTROL_STOPPED');
      const value=encodeDurableValue(bound.definition.output,outcome.value,p,p.maxRecordBytes);
      if (value.kind!=='accepted') return value;
      if (decodeDurableValue(bound.definition.output,value.value,p,p.maxRecordBytes).kind!=='accepted') return rejected('CODEC_INVALID');
      result={status:'COMPLETE',outputJson:value.value};
    } else {
      if (outcome.status!=='REJECT'&&outcome.status!=='FAILED') return rejected('INVALID_DEFINITION');
      if (identity.phase!==(outcome.status==='REJECT'?'REJECTED':'FAILED')) return rejected('CONTROL_STOPPED');
      if (!keyBound(outcome.reason.code,p)||typeof outcome.reason.message!=='string'||!outcome.reason.message.trim()||
          Buffer.byteLength(outcome.reason.message)>p.maxRecordBytes) return rejected('CODEC_INVALID');
      result={status:outcome.status,reason:{code:outcome.reason.code,message:outcome.reason.message}};
    }
    const encoded=canonicalDurableJson(terminalEnvelope(identity,result),p,p.maxRecordBytes);
    return bound.current()?encoded:rejected('PIN_MISMATCH');
  } catch {return rejected('CODEC_INVALID');}
}

export function decodeTerminalResultProjection<I,M extends object,S,O,C extends string>(bound:BoundDefinition<I,M,S,O,C>,
  identity:ResultIdentity,text:string,checkpoint:Uint8Array,continuation:string,runRevision:number,p:DurableStoreLimits):DurableReply<TerminalResultProjection<O>> {
  if (typeof text!=='string'||Buffer.byteLength(text)>p.maxRecordBytes) return rejected('BOUND_EXCEEDED');
  try {
    if (!bound.current()||bound.key!==identity.definitionKey||!resultIdentity(identity,p)) return rejected('PIN_MISMATCH');
    const parsed=JSON.parse(text) as {result?:{status?:unknown;outputJson?:unknown;reason?:{code?:unknown;message?:unknown}}}|null;
    const result=parsed?.result;
    let outcome:TerminalResultProjection<O>;
    if (result?.status==='COMPLETE'&&typeof result.outputJson==='string') {
      const value=decodeDurableValue(bound.definition.output,result.outputJson,p,p.maxRecordBytes);
      if (value.kind!=='accepted') return value;
      outcome=Object.freeze({status:'COMPLETE',value:value.value});
    } else if ((result?.status==='REJECT'||result?.status==='FAILED')&&typeof result.reason?.code==='string'&&typeof result.reason.message==='string') {
      outcome=Object.freeze({status:result.status,reason:Object.freeze({code:result.reason.code,message:result.reason.message})});
    } else return rejected('CODEC_INVALID');
    const check=encodeTerminalResultProjection(bound,identity,outcome,checkpoint,continuation,runRevision,p);
    if (check.kind!=='accepted') return check;
    return check.value===text?accepted(outcome):rejected('CODEC_INVALID');
  } catch {return rejected('CODEC_INVALID');}
}


interface SlotIdentity {readonly rootId:string;readonly occurrenceId:string;readonly name:string;readonly declarationKey:string}
interface SlotData {readonly value:unknown;readonly sources:readonly SlotSource[]}
function slotGuard(slot:WorkflowSlot<unknown>,value:unknown):boolean {
  try {
    const result:unknown=slot.accepts(value);
    if (types.isPromise(result)) {void Promise.prototype.then.call(result,undefined,()=>undefined);return false;}
    return result===true;
  } catch {return false;}
}
function slotSourceData(sources:readonly SlotSource[],frame:WorkflowKnowledgeFrame,p:DurableStoreLimits):DurableReply<readonly SlotSource[]> {
  try {
    if (!Array.isArray(sources)||sources.length>p.maxDependencyVertices||!keyBound(frame.context.scope,p)||
        !Number.isSafeInteger(frame.epoch)||frame.epoch<0||frame.context.revisions.size>p.maxDependencyVertices) return rejected('BOUND_EXCEEDED');
    const snapshot=canonicalDurableJson(sources,p,p.maxRecordBytes);
    if (snapshot.kind!=='accepted') return snapshot;
    const copy=JSON.parse(snapshot.value) as SlotSource[];
    const out:SlotSource[]=[],seen=new Set<string>();
    for(const s of copy) {
      if (!s||!keyBound(s.id,p)||!keyBound(s.revision,p)||s.scope!==frame.context.scope||seen.has(s.id)) return rejected('CODEC_INVALID');
      if (frame.context.revisions.get(s.id)!==s.revision) return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
      if(s.validity!==undefined) {
        if (!s.validity||!Number.isSafeInteger(s.validity.from)||!Number.isSafeInteger(s.validity.until)||s.validity.from>=s.validity.until) return rejected('CODEC_INVALID');
        if (frame.context.asOf===undefined||!Number.isSafeInteger(frame.context.asOf)||frame.context.asOf<s.validity.from||frame.context.asOf>=s.validity.until)
          return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
      }
      seen.add(s.id);
      out.push(Object.freeze({id:s.id,scope:s.scope,revision:s.revision,...(s.validity===undefined?{}:{validity:Object.freeze({from:s.validity.from,until:s.validity.until})})}));
    }
    const exact=canonicalDurableJson(out,p,p.maxRecordBytes);
    return exact.kind==='accepted'&&exact.value===snapshot.value?accepted(Object.freeze(out)):rejected('CODEC_INVALID');
  } catch {return rejected('CODEC_INVALID');}
}
function slotIdentityValid(identity:SlotIdentity,p:DurableStoreLimits):boolean {
  return [identity.rootId,identity.occurrenceId,identity.name,identity.declarationKey].every(v=>keyBound(v,p));
}

/** Slot 数据不携带 WeakMap 租约或证据权威；当前 frame 仅用于逐来源数据一致性检查。 */
export function encodeSlotProjection(manifest:DurableRebindManifest,identity:SlotIdentity,declared:PersistentSlot<unknown>,
  value:unknown,sources:readonly SlotSource[],frame:WorkflowKnowledgeFrame,p:DurableStoreLimits):DurableReply<string> {
  try {
    if (!slotIdentityValid(identity,p)) return rejected('INVALID_DEFINITION');
    const actual=lookupPersistentSlot(manifest,identity.declarationKey,p);
    if(actual.kind!=='accepted') return actual;
    if(actual.value!==declared||!slotGuard(actual.value.slot,value)) return rejected('PIN_MISMATCH');
    const encoded=encodeDurableValue(actual.value.codec,value,p,p.maxRecordBytes);
    if(encoded.kind!=='accepted') return encoded;
    const decoded=decodeDurableValue(actual.value.codec,encoded.value,p,p.maxRecordBytes);
    if(decoded.kind!=='accepted'||!slotGuard(actual.value.slot,decoded.value)) return rejected('CODEC_INVALID');
    const provenance=slotSourceData(sources,frame,p);
    if(provenance.kind!=='accepted') return provenance;
    const data={version:1,rootId:identity.rootId,occurrenceId:identity.occurrenceId,name:identity.name,declarationKey:identity.declarationKey,
      slotId:actual.value.slot.id,codecId:actual.value.codec.id,codecVersion:actual.value.codec.version,
      factRevision:frame.epoch,scope:frame.context.scope,valueJson:encoded.value,sources:provenance.value};
    const checked=lookupPersistentSlot(manifest,identity.declarationKey,p);
    if(checked.kind!=='accepted'||checked.value!==actual.value) return rejected('PIN_MISMATCH');
    return canonicalDurableJson(data,p,p.maxRecordBytes);
  } catch {return rejected('CODEC_INVALID');}
}
export function decodeSlotProjection(manifest:DurableRebindManifest,identity:SlotIdentity,expectedToken:WorkflowSlot<unknown>,
  text:string,frame:WorkflowKnowledgeFrame,p:DurableStoreLimits):DurableReply<SlotData> {
  if(typeof text!=='string'||Buffer.byteLength(text)>p.maxRecordBytes) return rejected('BOUND_EXCEEDED');
  try {
    const actual=lookupPersistentSlot(manifest,identity.declarationKey,p);
    if(actual.kind!=='accepted') return actual;
    if(actual.value.slot!==expectedToken) return rejected('PIN_MISMATCH');
    const data=JSON.parse(text) as {valueJson?:unknown;sources?:SlotSource[];factRevision?:unknown;scope?:unknown}|null;
    if(!data||typeof data.valueJson!=='string'||!Array.isArray(data.sources)) return rejected('CODEC_INVALID');
    if(data.factRevision!==frame.epoch||data.scope!==frame.context.scope) return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
    const value=decodeDurableValue(actual.value.codec,data.valueJson,p,p.maxRecordBytes);
    if(value.kind!=='accepted') return value;
    const sources=slotSourceData(data.sources,frame,p);
    if(sources.kind!=='accepted') return sources;
    const exact=encodeSlotProjection(manifest,identity,actual.value,value.value,sources.value,frame,p);
    if(exact.kind!=='accepted') return exact;
    if(exact.value!==text) return rejected('CODEC_INVALID');
    const detached=decodeDurableValue(actual.value.codec,data.valueJson,p,p.maxRecordBytes);
    if(detached.kind!=='accepted') return detached;
    return slotGuard(actual.value.slot,detached.value)?accepted(Object.freeze({value:detached.value,sources:sources.value})):rejected('CODEC_INVALID');
  } catch {return rejected('CODEC_INVALID');}
}

type RegionNodeState='pending'|'accepted'|'stale'|'skipped'|'removed';
interface RegionNodeProjection {
  readonly id:string;readonly section:number;readonly required:boolean;readonly state:RegionNodeState;readonly attempt:number;
  readonly node:WorkflowNodeProposal;
  readonly obligation?:Readonly<{epoch:number;scope:string;evidenceKeys:readonly string[];sources:readonly SlotSource[]}>;
}
interface RegionSlotProjection {readonly nodeId:string|null;readonly name:string;readonly declarationKey:string;readonly data:string}
interface RegionEditProjection {readonly afterRevision:number;readonly proposal:WorkflowRegionProposal}
interface RegionProjection {
  readonly version:1;readonly rootId:string;readonly occurrenceId:string;readonly pinDigest:string;readonly scopeId:string;
  readonly planRevision:number;readonly factRevision:number;readonly feedbackRevision:number;readonly observationSequence:number;
  readonly nodes:readonly RegionNodeProjection[];readonly slots:readonly RegionSlotProjection[];
  readonly edits:readonly RegionEditProjection[];readonly obligations:readonly string[];
}
const nat=(n:unknown):n is number=>typeof n==='number'&&Number.isSafeInteger(n)&&n>=0;
const regionStates=new Set(['pending','accepted','stale','skipped','removed']);
const isArray=(value:unknown):boolean=>Array.isArray(value);

/**
 * 结构化 Region 数据投影：复用实际声明、native 提案解析器和真实 Slot token。
 * 不回放 edit，不构造 Region/SlotEntry/ObligationProof，也不接纳当前业务结果。
 * T03b 必须把这些数据与真实已接纳编辑和当前领域证明重绑。
 */
export function validateRegionProjection(root:string,parentManifest:DurableRebindManifest,occurrence:PendingOccurrence,
  input:unknown,frame:WorkflowKnowledgeFrame,p:DurableStoreLimits):DurableReply<string> {
  try {
    if(occurrence.kind!=='region'||!keyBound(root,p)||!keyBound(occurrence.id,p)) return rejected('INVALID_DEFINITION');
    const declaration=lookupOccurrenceDeclaration(parentManifest,'region',occurrence.declarationKey,p);
    if(declaration.kind!=='accepted') return declaration;
    const d=declaration.value.regionDefinition;
    const pin=definitionPinDigest(declaration.value.pin,p.maxKeyBytes);
    if(!d||pin.kind!=='accepted'||pin.value!==occurrence.pinDigest||
       occurrenceId(root,occurrence.parentId,'region',occurrence.declarationKey,occurrence.instanceKey)!==occurrence.id) return rejected('PIN_MISMATCH');
    const occurrenceInput=encodeDurableValue(declaration.value.input,occurrence.input,p,p.maxRecordBytes);
    if(occurrenceInput.kind!=='accepted'||durableDigest(occurrenceInput.value)!==occurrence.inputDigest) return rejected('CODEC_INVALID');
    const l=d.limits;
    if(!nat(l.maxJsonDepth)||l.maxJsonDepth>32||!nat(l.maxJsonItems)||l.maxJsonItems<1||l.maxJsonItems>8192||
       !nat(l.maxNodes)||l.maxNodes>256||!nat(l.maxBindings)||l.maxBindings>2048||
       !nat(l.maxEdits)||l.maxEdits>128||!nat(l.maxCandidateBytes)||l.maxCandidateBytes<1||l.maxCandidateBytes>1048576||
       !nat(l.maxProjectionBytes)||l.maxProjectionBytes<1||l.maxProjectionBytes>1048576) return rejected('BOUND_EXCEEDED');
    const maxBytes=Math.min(p.maxCheckpointBytes,l.maxProjectionBytes);
    const encoded=canonicalDurableJson(input,p,maxBytes);
    if(encoded.kind!=='accepted') return encoded;
    const v=JSON.parse(encoded.value) as Partial<RegionProjection>|null;
    if(!v||!keyBound(v.scopeId,p)||!nat(v.planRevision)||!nat(v.factRevision)||!nat(v.feedbackRevision)||!nat(v.observationSequence)||
       v.nodes===undefined||!isArray(v.nodes)||v.slots===undefined||!isArray(v.slots)||v.edits===undefined||!isArray(v.edits)||v.obligations===undefined||!isArray(v.obligations)) return rejected('CODEC_INVALID');
    if(v.factRevision!==frame.epoch) return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
    if(v.nodes.length>Math.min(p.maxOccurrencesPerRun,d.limits.maxNodes)||v.slots.length>d.limits.maxBindings||
       v.edits.length>Math.min(p.maxOccurrencesPerRun,p.maxJsonItems)||d.layout.length>d.limits.maxNodes) return rejected('BOUND_EXCEEDED');
    const caps=new Map(d.capabilities.map(c=>[c.id,c]));
    if(caps.size!==d.capabilities.length||caps.size>d.limits.maxNodes) return rejected('INVALID_DEFINITION');
    const nodes:RegionNodeProjection[]=[],prior=new Map<string,RegionNodeProjection>(),anchors=new Set<number>(),obligations:string[]=[];
    let lastSection=-1,bindings=0,visible=Object.keys(d.contextSlots).length;
    for(const n of v.nodes) {
      if(!n||!keyBound(n.id,p)||prior.has(n.id)||!nat(n.section)||n.section<lastSection||n.section>=d.layout.length||
         typeof n.required!=='boolean'||!regionStates.has(n.state)||!nat(n.attempt)||(n.state==='accepted'&&n.attempt===0)) return rejected('STORE_CORRUPT');
      lastSection=n.section;
      const part=d.layout[n.section]!,parsed=nodeProposal(candidate(n.node,d.limits),d.limits),cap=caps.get(parsed.capability);
      const actual=cap&&capabilityData(cap);
      if(!actual||(parsed.initial!==undefined&&cap?.kind!=='region')) return rejected('PIN_MISMATCH');
      if(part.kind==='anchor') {
        if(!n.required||anchors.has(n.section)||n.state==='removed'||n.state==='skipped'||
           parsed.capability!==part.node.capability||parsed.alias!==part.node.alias) return rejected('STORE_CORRUPT');
        anchors.add(n.section);
      } else if(n.required) return rejected('STORE_CORRUPT');
      let obligation:RegionNodeProjection['obligation'];
      if(n.state==='accepted') {
        const o=n.obligation;
        if(!o||o.epoch!==frame.epoch||o.scope!==frame.context.scope||!isArray(o.evidenceKeys)||
           o.evidenceKeys.length>p.maxDependencyVertices||new Set(o.evidenceKeys).size!==o.evidenceKeys.length||
           o.evidenceKeys.some((k:unknown)=>!keyBound(k,p))) return rejected('STORE_CORRUPT');
        const sources=slotSourceData(o.sources,frame,p);
        if(sources.kind!=='accepted') return sources;
        obligation={epoch:o.epoch,scope:o.scope,evidenceKeys:Object.freeze([...o.evidenceKeys]),sources:sources.value};
      } else if(n.obligation!==undefined) return rejected('STORE_CORRUPT');
      const row:RegionNodeProjection={id:n.id,section:n.section,required:n.required,state:n.state,attempt:n.attempt,node:parsed,...(obligation?{obligation}:{})};
      if(n.state!=='removed'&&n.state!=='skipped') {
        const names=Object.keys(parsed.input);
        bindings+=names.length;visible+=Object.keys(actual.outputs).length;
        if(names.length!==Object.keys(actual.inputs).length||bindings>d.limits.maxBindings||visible>d.limits.maxBindings) return rejected('BOUND_EXCEEDED');
        for(const name of names) {
          const token=Object.hasOwn(actual.inputs,name)?actual.inputs[name]:undefined,ref=parsed.input[name]!;
          if(!token) return rejected('PIN_MISMATCH');
          if(ref.kind==='literal') {if(!slotGuard(token,ref.value)) return rejected('CODEC_INVALID');}
          else if(ref.kind==='context') {if(!Object.hasOwn(d.contextSlots,ref.slot)||d.contextSlots[ref.slot]!==token) return rejected('PIN_MISMATCH');}
          else {
            const source=prior.get(ref.node),sourceCap=source&&caps.get(source.node.capability),sourceData=sourceCap&&capabilityData(sourceCap);
            if(!source||!sourceData||source.state==='removed'||source.state==='skipped'||!Object.hasOwn(sourceData.outputs,ref.slot)||sourceData.outputs[ref.slot]!==token||
               (n.state==='accepted'&&source.state!=='accepted')) return rejected('STORE_CORRUPT');
          }
        }
      }
      if(n.required&&n.state!=='accepted') obligations.push(n.id);
      if(n.state==='accepted'&&obligations.length) return rejected('STORE_CORRUPT');
      nodes.push(row);prior.set(n.id,row);
    }
    if(d.layout.some((part,i)=>part.kind==='anchor'&&!anchors.has(i))) return rejected('STORE_CORRUPT');
    const slots:RegionSlotProjection[]=[],slotKeys=new Set<string>();
    for(const item of v.slots) {
      if(!item||!keyBound(item.name,p)||!keyBound(item.declarationKey,p)||typeof item.data!=='string') return rejected('CODEC_INVALID');
      let token:WorkflowSlot<unknown>|undefined;
      if(item.nodeId===null) token=Object.hasOwn(d.contextSlots,item.name)?d.contextSlots[item.name]:undefined;
      else {
        const node=prior.get(item.nodeId),cap=node&&caps.get(node.node.capability),data=cap&&capabilityData(cap);
        if(node?.state!=='accepted'||!data) return rejected('STORE_CORRUPT');
        token=Object.hasOwn(data.outputs,item.name)?data.outputs[item.name]:undefined;
      }
      const key=JSON.stringify([item.nodeId,item.name]);
      if(!token||slotKeys.has(key)) return rejected('PIN_MISMATCH');
      const value=decodeSlotProjection(parentManifest,{rootId:root,occurrenceId:occurrence.id,name:key,declarationKey:item.declarationKey},token,item.data,frame,p);
      if(value.kind!=='accepted') return value;
      slotKeys.add(key);slots.push({nodeId:item.nodeId,name:item.name,declarationKey:item.declarationKey,data:item.data});
    }
    for(const n of nodes) {
      if(n.state==='accepted') {
        const cap=caps.get(n.node.capability)!,data=capabilityData(cap)!;
        if(Object.keys(data.outputs).some(name=>!slotKeys.has(JSON.stringify([n.id,name])))) return rejected('STORE_CORRUPT');
      }
      if(n.state==='pending'||n.state==='stale'||n.state==='accepted') for(const ref of Object.values(n.node.input)) {
        if(ref.kind==='context'&&!slotKeys.has(JSON.stringify([null,ref.slot]))) return rejected('STORE_CORRUPT');
      }
    }
    const edits:RegionEditProjection[]=[];let lastRevision=0,lastFact=0;
    for(const e of v.edits) {
      if(!e||!nat(e.afterRevision)) return rejected('CODEC_INVALID');
      const parsed=proposal(e.proposal,d.limits);
      if(parsed.runId!==root||parsed.regionId!==v.scopeId||parsed.planRevision<lastRevision||e.afterRevision!==parsed.planRevision+1||
         e.afterRevision>v.planRevision||parsed.factRevision<lastFact||parsed.factRevision>v.factRevision||!parsed.edits.length) return rejected('STORE_CORRUPT');
      for(const edit of parsed.edits) {
        if((edit.kind==='insert'||edit.kind==='reuse')&&!d.layout.some(part=>part.kind==='gap'&&part.id===edit.gap&&
            (edit.kind==='insert'?caps.has(edit.node.capability):part.templates.some(t=>t.alias===edit.template)))) return rejected('PIN_MISMATCH');
      }
      lastRevision=e.afterRevision;lastFact=parsed.factRevision;edits.push({afterRevision:e.afterRevision,proposal:parsed});
    }
    const expected:RegionProjection={version:1,rootId:root,occurrenceId:occurrence.id,pinDigest:occurrence.pinDigest,scopeId:v.scopeId,
      planRevision:v.planRevision,factRevision:v.factRevision,feedbackRevision:v.feedbackRevision,observationSequence:v.observationSequence,
      nodes,slots,edits,obligations};
    const exact=canonicalDurableJson(expected,p,maxBytes);
    const recheck=lookupOccurrenceDeclaration(parentManifest,'region',occurrence.declarationKey,p);
    return exact.kind==='accepted'&&exact.value===encoded.value&&recheck.kind==='accepted'&&recheck.value.original===declaration.value.original?
      exact:rejected('STORE_CORRUPT');
  } catch {return rejected('CODEC_INVALID');}
}


/** 准入前草案仅允许精确声明的初始布局，不签发编辑、尝试或完成权限。 */
function validateInitialRegionData(root:string,manifest:DurableRebindManifest,node:PendingOccurrence,input:unknown,p:DurableStoreLimits):DurableReply<string> {
  try {
    const actual=lookupOccurrenceDeclaration(manifest,'region',node.declarationKey,p);
    if(actual.kind!=='accepted') return actual;
    const d=actual.value.regionDefinition;
    if(!d||d.current()!==true) return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
    const observed=d.knowledge.current();
    if(!observed||observed.context.revisions.size>p.maxDependencyVertices) return rejected('BOUND_EXCEEDED');
    // Codec 与守卫回调前复制事实快照，避免复用可变 Map 掩盖变化。
    const frame:WorkflowKnowledgeFrame={epoch:observed.epoch,context:{scope:observed.context.scope,
      revisions:new Map(observed.context.revisions),...(observed.context.asOf===undefined?{}:{asOf:observed.context.asOf})}};
    const checked=validateRegionProjection(root,manifest,node,input,frame,p);
    if(checked.kind!=='accepted') return checked;
    const v=JSON.parse(checked.value) as RegionProjection;
    if(v.scopeId!==node.id||v.planRevision!==0||v.feedbackRevision!==0||v.observationSequence!==0||v.edits.length||
       v.nodes.some(n=>n.state!=='pending'||n.attempt!==0||n.obligation!==undefined)||v.slots.some(s=>s.nodeId!==null)) return rejected('CONTROL_STOPPED');
    const aliases=new Map<string,string>();
    let index=0;
    for(const [section,part] of d.layout.entries()) {
      const declarations=part.kind==='anchor'?[part.node]:part.seed.map(name=>part.templates.find(t=>t.alias===name));
      for(const declared of declarations) {
        const n=v.nodes[index++];
        if(!declared||!n||n.section!==section||n.required!==(part.kind==='anchor')||aliases.has(declared.alias)) return rejected('STORE_CORRUPT');
        const bindings=Object.fromEntries(Object.entries(declared.input).map(([key,ref])=>[key,ref.kind==='result'?{...ref,node:aliases.get(ref.node)}:ref]));
        const expected=canonicalDurableJson({...declared,input:bindings},p,p.maxRecordBytes);
        const observed=canonicalDurableJson(n.node,p,p.maxRecordBytes);
        if(expected.kind!=='accepted'||observed.kind!=='accepted'||expected.value!==observed.value) return rejected('PIN_MISMATCH');
        aliases.set(declared.alias,n.id);
      }
    }
    if(index!==v.nodes.length) return rejected('STORE_CORRUPT');
    const current=d.knowledge.current();
    if(d.current()!==true||current.epoch!==frame.epoch||current.context.scope!==frame.context.scope||
       current.context.asOf!==frame.context.asOf||current.context.revisions.size!==frame.context.revisions.size||
       current.context.revisions.size>p.maxDependencyVertices) return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
    for(const [id,revision] of frame.context.revisions) if(current.context.revisions.get(id)!==revision) return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
    return checked;
  } catch {return rejected('CODEC_INVALID');}
}

export function prepareInitialRegionProjection(root:string,manifest:DurableRebindManifest,nodes:readonly PendingOccurrence[],
  id:string,input:unknown,p:DurableStoreLimits):DurableReply<Readonly<{row:Uint8Array;old:Uint8Array;pending:PendingOccurrence;ref:OccurrenceRef}>> {
  try {
    const node=nodes.find(n=>n.id===id);
    if(!node||node.kind!=='region') return rejected('PIN_MISMATCH');
    const parent=node.parentId===root?{manifest}:nodes.find(n=>n.id===node.parentId);
    if(!parent?.manifest) return rejected('PIN_MISMATCH');
    const actual=lookupOccurrenceDeclaration(parent.manifest,'region',node.declarationKey,p);
    if(actual.kind!=='accepted') return actual;
    const value=encodeDurableValue(actual.value.input,node.input,p,p.maxRecordBytes);
    if(value.kind!=='accepted'||durableDigest(value.value)!==node.inputDigest) return rejected('CODEC_INVALID');
    const base=pendingPayload('region',node.declarationKey,value.value);
    const prior=canonicalDurableJson(node.regionProjection===undefined?base:{...base,regionProjection:node.regionProjection},p,p.maxRecordBytes);
    if(prior.kind!=='accepted') return prior;
    const projected=validateInitialRegionData(root,parent.manifest,node,input,p);
    if(projected.kind!=='accepted') return projected;
    const payload=canonicalDurableJson({...base,regionProjection:projected.value},p,p.maxRecordBytes);
    if(payload.kind!=='accepted') return payload;
    const row=Buffer.from(payload.value),old=Buffer.from(prior.value);
    if(old.byteLength!==node.encodedBytes||nodes.reduce((sum,n)=>sum+n.encodedBytes,0)-old.byteLength+row.byteLength>p.maxCheckpointBytes) return rejected('BOUND_EXCEEDED');
    return accepted(Object.freeze({row,old,pending:Object.freeze({...node,regionProjection:projected.value,encodedBytes:row.byteLength}),
      ref:Object.freeze({id,revision:0,projectionDigest:durableDigest(projected.value)})}));
  } catch {return rejected('CODEC_INVALID');}
}
