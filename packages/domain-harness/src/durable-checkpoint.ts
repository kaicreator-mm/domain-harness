import { accepted, rejected } from './durable-contract.js';
import type { DurableReply, DurableStoreLimits } from './durable-contract.js';
import { canonicalDurableJson, decodeDurableValue, encodeDurableValue } from './durable-codec.js';
import type { BoundDefinition } from './durable-codec.js';

interface InitialCheckpoint {
  readonly version:1;
  readonly kind:'initial';
  readonly rootId:string;
  readonly definitionKey:string;
  readonly requestDigest:string;
  readonly continuation:string;
  readonly stateJson:string;
  readonly occurrences:readonly [];
  readonly graphRevision:0;
  readonly obligations:readonly [];
}

function envelope(rootId:string,definitionKey:string,requestDigest:string,continuation:string,stateJson:string):InitialCheckpoint {
  return {version:1,kind:'initial',rootId,definitionKey,requestDigest,continuation,stateJson,
    occurrences:[],graphRevision:0,obligations:[]};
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
