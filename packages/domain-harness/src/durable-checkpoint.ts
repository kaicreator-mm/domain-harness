import { accepted, rejected } from './durable-contract.js';
import type { DurableReply, DurableStoreLimits } from './durable-contract.js';
import { canonicalDurableJson, decodeDurableValue, encodeDurableValue } from './durable-codec.js';
import type { BoundDefinition } from './durable-codec.js';
import type { SQLiteTransaction } from './standard-sqlite.js';

interface RootCheckpoint {
  readonly version:1;
  readonly kind:'initial'|'checkpoint';
  readonly rootId:string;
  readonly definitionKey:string;
  readonly requestDigest:string;
  readonly continuation:string;
  readonly stateJson:string;
  readonly occurrences:readonly [{readonly id:string;readonly revision:number}];
  readonly graphRevision:0;
  readonly obligations:readonly [];
}

function envelope(rootId:string,definitionKey:string,requestDigest:string,continuation:string,stateJson:string,revision:number):RootCheckpoint {
  return {version:1,kind:revision===0?'initial':'checkpoint',rootId,definitionKey,requestDigest,continuation,stateJson,
    occurrences:[{id:rootId,revision}],graphRevision:0,obligations:[]};
}

/** 根数据边界仅包含已注册的 continuation 和类型化状态；不是执行成功或已接受子节点。 */
export function encodeRootCheckpoint<I,M extends object,S,O,C extends string>(
  bound:BoundDefinition<I,M,S,O,C>,rootId:string,requestDigest:string,next:C,state:S,p:DurableStoreLimits,revision:number,
):DurableReply<Uint8Array> {
  if (!Number.isSafeInteger(revision)||revision<0) return rejected('BOUND_EXCEEDED');
  if (typeof next!=='string'||!next.trim()||next.includes('\0')||Buffer.byteLength(next)>p.maxKeyBytes||!bound.current()||!Object.hasOwn(bound.definition.continuations,next)) return rejected('PIN_MISMATCH');
  const encoded=encodeDurableValue(bound.definition.state,state,p,p.maxCheckpointBytes);
  if (encoded.kind!=='accepted') return encoded;
  if (decodeDurableValue(bound.definition.state,encoded.value,p,p.maxCheckpointBytes).kind!=='accepted') return rejected('CODEC_INVALID');
  const checkpoint=canonicalDurableJson(envelope(rootId,bound.key,requestDigest,next,encoded.value,revision),p,p.maxCheckpointBytes);
  if (checkpoint.kind!=='accepted') return checkpoint;
  return bound.current()?accepted(Buffer.from(checkpoint.value)):rejected('PIN_MISMATCH');
}

export function encodeInitialCheckpoint<I,M extends object,S,O,C extends string>(
  bound:BoundDefinition<I,M,S,O,C>,rootId:string,requestDigest:string,next:C,state:S,p:DurableStoreLimits,
):DurableReply<Uint8Array> {
  return encodeRootCheckpoint(bound,rootId,requestDigest,next,state,p,0);
}

export interface RootCheckpointState<S,C extends string> {readonly state:S;readonly next:C;readonly occurrenceRevision:number}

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
    if (!('occurrences' in parsed)||!Array.isArray(parsed.occurrences)||parsed.occurrences.length!==1) return rejected('CODEC_INVALID');
    const revision:unknown=(parsed.occurrences[0] as {revision?:unknown}|null)?.revision;
    if (typeof revision!=='number'||!Number.isSafeInteger(revision)||revision<0||revision>maximumRevision) return rejected('CODEC_INVALID');
    const expected=canonicalDurableJson(envelope(rootId,bound.key,requestDigest,next,parsed.stateJson,revision),p,p.maxCheckpointBytes);
    if (expected.kind!=='accepted') return expected;
    if (expected.value!==text) return rejected('CODEC_INVALID');
    const state=decodeDurableValue(bound.definition.state,parsed.stateJson,p,p.maxCheckpointBytes);
    if (state.kind!=='accepted') return state;
    return bound.current()?accepted(Object.freeze({state:state.value,next:next as C,occurrenceRevision:revision})):rejected('PIN_MISMATCH');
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
export function validateRootOccurrence(tx:SQLiteTransaction,rootId:string,definitionKey:string,requestDigest:string,p:DurableStoreLimits,revision:number):DurableReply<void> {
  const expected=initialRootOccurrence(rootId,definitionKey,requestDigest,p);
  if (expected.kind!=='accepted') return expected;
  const [root,id,parent,declaration,instance,pin,input,status,payload]=expected.value;
  // 在读取 BLOB 前以长度和精确标识过滤；第二条记录即拒绝，不扫描任意大小的闭包。
  const row=tx.get<{n:number}>('SELECT 1 AS n FROM dh_occurrences WHERE root_id=? AND occurrence_id=? AND parent_occurrence IS ? AND declaration_key=? AND instance_key=? AND pin_digest=? AND input_digest=? AND status=? AND length(payload)=? AND payload=? AND revision=?',
    [root,id,parent,declaration,instance,pin,input,status,payload.byteLength,payload,revision]);
  if (!row||tx.get<{n:number}>('SELECT 1 AS n FROM dh_occurrences WHERE root_id=? AND occurrence_id<>? LIMIT 1',[root,id])) return rejected('STORE_CORRUPT');
  return accepted(undefined);
}
