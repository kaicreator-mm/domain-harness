import { accepted, rejected } from './durable-contract.js';
import type { DurableReply, DurableStoreLimits } from './durable-contract.js';
import { canonicalDurableJson, decodeDurableValue, encodeDurableValue } from './durable-codec.js';
import type { BoundDefinition } from './durable-codec.js';
import type { SQLiteTransaction } from './standard-sqlite.js';

interface InitialCheckpoint {
  readonly version:1;
  readonly kind:'initial';
  readonly rootId:string;
  readonly definitionKey:string;
  readonly requestDigest:string;
  readonly continuation:string;
  readonly stateJson:string;
  readonly occurrences:readonly [{readonly id:string;readonly revision:0}];
  readonly graphRevision:0;
  readonly obligations:readonly [];
}

function envelope(rootId:string,definitionKey:string,requestDigest:string,continuation:string,stateJson:string):InitialCheckpoint {
  return {version:1,kind:'initial',rootId,definitionKey,requestDigest,continuation,stateJson,
    occurrences:[{id:rootId,revision:0}],graphRevision:0,obligations:[]};
}

/** 初始安全边界仅包含已注册的 continuation 和类型化状态；不是执行成功或已接受子节点。 */
export function encodeInitialCheckpoint<I,M extends object,S,O,C extends string>(
  bound:BoundDefinition<I,M,S,O,C>,rootId:string,requestDigest:string,next:C,state:S,p:DurableStoreLimits,
):DurableReply<Uint8Array> {
  if (!bound.current()||!Object.hasOwn(bound.definition.continuations,next)) return rejected('PIN_MISMATCH');
  const encoded=encodeDurableValue(bound.definition.state,state,p,p.maxCheckpointBytes);
  if (encoded.kind!=='accepted') return encoded;
  if (decodeDurableValue(bound.definition.state,encoded.value,p,p.maxCheckpointBytes).kind!=='accepted') return rejected('CODEC_INVALID');
  const checkpoint=canonicalDurableJson(envelope(rootId,bound.key,requestDigest,next,encoded.value),p,p.maxCheckpointBytes);
  if (checkpoint.kind!=='accepted') return checkpoint;
  return bound.current()?accepted(Buffer.from(checkpoint.value)):rejected('PIN_MISMATCH');
}

/** 未执行的初始边界必须与实际根身份、定义 pin、请求、列中 continuation 及 Codec 完全一致。 */
export function decodeInitialCheckpoint<I,M extends object,S,O,C extends string>(
  bound:BoundDefinition<I,M,S,O,C>,rootId:string,requestDigest:string,next:string,blob:Uint8Array,p:DurableStoreLimits,
):DurableReply<S> {
  if (!bound.current()||!Object.hasOwn(bound.definition.continuations,next)) return rejected('PIN_MISMATCH');
  if (!(blob instanceof Uint8Array)||blob.byteLength>p.maxCheckpointBytes) return rejected('BOUND_EXCEEDED');
  try {
    const text=Buffer.from(blob).toString('utf8');
    if (!Buffer.from(text).equals(Buffer.from(blob))) return rejected('CODEC_INVALID');
    const parsed:unknown=JSON.parse(text);
    if (!parsed||typeof parsed!=='object'||Array.isArray(parsed)||!('stateJson' in parsed)||typeof parsed.stateJson!=='string') return rejected('CODEC_INVALID');
    const expected=canonicalDurableJson(envelope(rootId,bound.key,requestDigest,next,parsed.stateJson),p,p.maxCheckpointBytes);
    if (expected.kind!=='accepted') return expected;
    if (expected.value!==text) return rejected('CODEC_INVALID');
    const state=decodeDurableValue(bound.definition.state,parsed.stateJson,p,p.maxCheckpointBytes);
    if (state.kind!=='accepted') return state;
    return bound.current()?state:rejected('PIN_MISMATCH');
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

/** 初始闭包严格为唯一根 occurrence。未来执行节点的闭包必须独立验证，不能借此获得通过。 */
export function validateInitialRootOccurrence(tx:SQLiteTransaction,rootId:string,definitionKey:string,requestDigest:string,p:DurableStoreLimits):DurableReply<void> {
  const expected=initialRootOccurrence(rootId,definitionKey,requestDigest,p);
  if (expected.kind!=='accepted') return expected;
  const [root,id,parent,declaration,instance,pin,input,status,payload,revision]=expected.value;
  // 在读取 BLOB 前以长度和精确标识过滤；第二条记录即拒绝，不扫描任意大小的闭包。
  const row=tx.get<{n:number}>('SELECT 1 AS n FROM dh_occurrences WHERE root_id=? AND occurrence_id=? AND parent_occurrence IS ? AND declaration_key=? AND instance_key=? AND pin_digest=? AND input_digest=? AND status=? AND length(payload)=? AND payload=? AND revision=?',
    [root,id,parent,declaration,instance,pin,input,status,payload.byteLength,payload,revision]);
  if (!row||tx.get<{n:number}>('SELECT 1 AS n FROM dh_occurrences WHERE root_id=? AND occurrence_id<>? LIMIT 1',[root,id])) return rejected('STORE_CORRUPT');
  return accepted(undefined);
}
