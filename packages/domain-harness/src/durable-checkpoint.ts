import { types } from 'node:util';
import { accepted, rejected, definitionPinDigest } from './durable-contract.js';
import type { DurableReply, DurableStoreLimits } from './durable-contract.js';
import { canonicalDurableJson, decodeDurableValue, encodeDurableValue, durableDigest, lookupOccurrenceDeclaration } from './durable-codec.js';
import type { BoundDefinition, DurableRebindManifest, OccurrenceDeclarationKind } from './durable-codec.js';
import type { SQLiteTransaction } from './standard-sqlite.js';

export interface OccurrenceRef {readonly id:string;readonly revision:number}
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
    occurrences:[{id:rootId,revision},...children],graphRevision:0,obligations:children.map(c=>c.id)};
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

/** 仅验证根自身的数据边界；子节点、动态编辑及运行证明尚不能通过这个受限路径。 */
export function decodeRootCheckpoint<I,M extends object,S,O,C extends string>(
  bound:BoundDefinition<I,M,S,O,C>,rootId:string,requestDigest:string,next:string,blob:Uint8Array,p:DurableStoreLimits,maximumRevision:number,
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
          !/^[0-9a-f]{64}$/.test(ref.id)||seen.has(ref.id)||ref.revision!==0) return rejected('CODEC_INVALID');
      seen.add(ref.id);children.push(Object.freeze({id:ref.id,revision:0}));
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


/** 根 occurrence 只引用根状态列，不复制 state，不构成已接受的业务结果。 */
export function initialRootOccurrence(rootId:string,definitionKey:string,requestDigest:string,p:DurableStoreLimits):
  DurableReply<readonly [string,string,null,string,string,string,string,'pending',Uint8Array,0]> {
  if (p.maxOccurrencesPerRun<1||[rootId,definitionKey,requestDigest,'root'].some(v=>!v.trim()||v.includes('\0')||Buffer.byteLength(v)>p.maxKeyBytes))
    return rejected('BOUND_EXCEEDED');
  const payload=canonicalDurableJson({version:1,kind:'root-checkpoint',rootId,definitionKey},p,p.maxRecordBytes);
  return payload.kind==='accepted'?accepted([rootId,rootId,null,'root',rootId,definitionKey,requestDigest,'pending',Buffer.from(payload.value),0]):payload;
}

/** 根数据边界严格为唯一根 occurrence。未来执行节点的闭包必须独立验证，不能借此获得通过。 */
export function validateRootOccurrence(tx:SQLiteTransaction,rootId:string,definitionKey:string,requestDigest:string,p:DurableStoreLimits,revision:number,onlyRoot=true):DurableReply<void> {
  const expected=initialRootOccurrence(rootId,definitionKey,requestDigest,p);
  if (expected.kind!=='accepted') return expected;
  const [root,id,parent,declaration,instance,pin,input,status,payload]=expected.value;
  // 在读取 BLOB 前以长度和精确标识过滤；第二条记录即拒绝，不扫描任意大小的闭包。
  const row=tx.get<{n:number}>('SELECT 1 AS n FROM dh_occurrences WHERE root_id=? AND occurrence_id=? AND parent_occurrence IS ? AND declaration_key=? AND instance_key=? AND pin_digest=? AND input_digest=? AND status=? AND length(payload)=? AND payload=? AND revision=?',
    [root,id,parent,declaration,instance,pin,input,status,payload.byteLength,payload,revision]);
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
export interface PendingOccurrence {
  readonly id:string;readonly parentId:string;readonly kind:OccurrenceDeclarationKind;readonly declarationKey:string;
  readonly instanceKey:string;readonly input:unknown;readonly stage?:string;readonly manifest?:DurableRebindManifest;readonly depth:number;readonly encodedBytes:number;readonly inputDigest:string;readonly pinDigest:string;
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

/** 只接受未执行的声明输入，不从持久数据签发 accepted 输出或运行证明。 */
export function validatePendingClosure(tx:SQLiteTransaction,root:string,definitionKey:string,requestDigest:string,
  manifest:DurableRebindManifest,revision:number,children:readonly OccurrenceRef[],p:DurableStoreLimits,maxDepth:number):DurableReply<readonly PendingOccurrence[]> {
  const rootCheck=validateRootOccurrence(tx,root,definitionKey,requestDigest,p,revision,false);
  if (rootCheck.kind!=='accepted') return rootCheck;
  if (children.length+1>p.maxOccurrencesPerRun) return rejected('BOUND_EXCEEDED');
  const count=tx.get<{n:number}>('SELECT count(*) AS n FROM (SELECT 1 FROM dh_occurrences WHERE root_id=? LIMIT ?)',[root,children.length+2])?.n;
  if (count!==children.length+1) return rejected('STORE_CORRUPT');
  const result:PendingOccurrence[]=[],parents=new Map<string,{manifest:DurableRebindManifest;depth:number}>([[root,{manifest,depth:0}]]);
  let bytes=0;
  for (const ref of children) {
    const row=tx.get<{parent_occurrence:string;declaration_key:string;instance_key:string;pin_digest:string;input_digest:string;payload:Uint8Array}>(
      "SELECT parent_occurrence,declaration_key,instance_key,pin_digest,input_digest,payload FROM dh_occurrences WHERE root_id=? AND occurrence_id=? AND revision=? AND status='pending' AND length(payload)<=? AND length(CAST(parent_occurrence AS BLOB))<=? AND length(CAST(declaration_key AS BLOB))<=? AND length(CAST(instance_key AS BLOB))<=? AND length(pin_digest)=64 AND length(input_digest)=64",
      [root,ref.id,ref.revision,p.maxRecordBytes,p.maxKeyBytes,p.maxKeyBytes,p.maxKeyBytes]);
    if (!row||!keyBound(row.instance_key,p)||!(row.payload instanceof Uint8Array)) return rejected('STORE_CORRUPT');
    bytes+=row.payload.byteLength;
    if (bytes>p.maxCheckpointBytes) return rejected('BOUND_EXCEEDED');
    const parent=parents.get(row.parent_occurrence);
    if (!parent||parent.depth+1>Math.min(maxDepth,p.maxDepth)) return rejected('STORE_CORRUPT');
    try {
      const text=Buffer.from(row.payload).toString('utf8');
      if (!Buffer.from(text).equals(Buffer.from(row.payload))) return rejected('CODEC_INVALID');
      const payload=JSON.parse(text) as Partial<PendingOccurrencePayload>|null;
      if (!payload||!payload.kind||!kinds.has(payload.kind)||!keyBound(payload.key,p)||typeof payload.inputJson!=='string') return rejected('CODEC_INVALID');
      const canonical=canonicalDurableJson(pendingPayload(payload.kind,payload.key,payload.inputJson,payload.stage),p,p.maxRecordBytes);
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
      const item=Object.freeze({id:ref.id,parentId:row.parent_occurrence,kind:payload.kind,declarationKey:payload.key,
        instanceKey:row.instance_key,input:again.value,depth:parent.depth+1,encodedBytes:row.payload.byteLength,inputDigest:row.input_digest,pinDigest:row.pin_digest,
        ...(payload.stage===undefined?{}:{stage:payload.stage}),...(declaration.value.childManifest?{manifest:declaration.value.childManifest}:{})});
      result.push(item);
      if (item.manifest) parents.set(ref.id,{manifest:item.manifest,depth:item.depth});
    } catch {return rejected('CODEC_INVALID');}
  }
  return accepted(Object.freeze(result));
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
    const pending:PendingOccurrence=Object.freeze({id,parentId:request.parentId,kind,declarationKey:key,instanceKey:request.instanceKey,
      input:detached.value,depth:parent.depth+1,encodedBytes:payloadBytes.byteLength,inputDigest,pinDigest:pin.value,...(request.stage===undefined?{}:{stage:request.stage}),
      ...(declaration.value.childManifest?{manifest:declaration.value.childManifest}:{})});
    return accepted(Object.freeze({row,pending}));
  } catch {return rejected('INVALID_DEFINITION');}
}
