import { types } from 'node:util';
import { accepted, rejected } from './durable-contract.js';
import type { DurableReply, DurableStoreLimits, PendingWaitView, WaitEvent, WaitKind, WaitSpec } from './durable-contract.js';
import { canonicalDurableJson, durableDigest } from './durable-codec.js';
import type { SQLiteTransaction } from './standard-sqlite.js';

/** 持久等待行与已接受事件行的类型化投影；不是验证权限或执行权。 */
export interface WaitRow {
  readonly wait_id:string;readonly run_id:string;readonly scope_id:string;readonly occurrence_id:string;
  readonly source_id:string;readonly correlation:string;readonly decision_key:string;readonly expected_revision:number;
  readonly kind:string;readonly state:string;readonly source_pin:string;readonly codec_id:string;readonly codec_version:number;
  readonly prompt:Uint8Array;readonly publication_revision:number;readonly publication:string;
  readonly expected_control_revision:number;readonly due_at:number|null;readonly expires_at:number|null;
}
export interface WaitEventRow {
  readonly scope_id:string;readonly source_id:string;readonly event_id:string;readonly wait_id:string;readonly run_id:string;
  readonly payload_digest:string;readonly accepted_payload:Uint8Array;readonly source_revision:string;readonly source_evidence_ref:string;
  readonly input_revision:number;readonly handler_state:string;
}
interface CanonicalWaitSpec {
  readonly kind:WaitKind;readonly sourceId:string;readonly correlation:string;readonly decisionKey:string;
  readonly expiresAt?:number;readonly dueAt?:number;readonly inputCodecId:string;readonly prompt:string;
}

export const waitSelect='SELECT wait_id,run_id,scope_id,occurrence_id,source_id,correlation,decision_key,expected_revision,kind,state,source_pin,codec_id,codec_version,prompt,publication_revision,publication,expected_control_revision,due_at,expires_at FROM dh_wait';
export const waitEventSelect='SELECT scope_id,source_id,event_id,wait_id,run_id,payload_digest,accepted_payload,source_revision,source_evidence_ref,input_revision,handler_state FROM dh_events';
const kinds=new Set(['user','approval','child','external-job','time','dependency','readback']);
const key=(v:unknown,limit:number):v is string=>typeof v==='string'&&!!v.trim()&&!v.includes('\0')&&Buffer.byteLength(v)<=limit;
const nat=(v:unknown):v is number=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=0;

/** 等待身份由根、occurrence、correlation 与封印修订确定；同一逻辑等待只能有一个持久实例。 */
export function waitIdentity(runId:string,correlation:string,revision:number,limits:DurableStoreLimits):DurableReply<string> {
  if(!key(runId,limits.maxKeyBytes)||!key(correlation,limits.maxKeyBytes)||!nat(revision)) return rejected('INVALID_DEFINITION');
  const id=durableDigest(JSON.stringify(['dh-wait-v1',runId,runId,correlation,revision]));
  return key(id,limits.maxKeyBytes)?accepted(id):rejected('BOUND_EXCEEDED');
}

/** 发布前先把有界类型化的 WaitSpec 规范化；prompt 必须是无秘密的标准 JSON 投影。 */
export function canonicalWaitSpec(spec:WaitSpec,limits:DurableStoreLimits):DurableReply<CanonicalWaitSpec> {
  try{
    if(!spec||typeof spec!=='object'||types.isProxy(spec)) return rejected('INVALID_DEFINITION');
    const proto:unknown=Object.getPrototypeOf(spec);
    if(proto!==Object.prototype&&proto!==null) return rejected('INVALID_DEFINITION');
    if(!kinds.has(spec.kind)||!key(spec.sourceId,limits.maxKeyBytes)||!key(spec.correlation,limits.maxKeyBytes)||!key(spec.decisionKey,limits.maxKeyBytes)||!key(spec.inputCodecId,limits.maxKeyBytes)) return rejected('INVALID_DEFINITION');
    if(spec.expiresAt!==undefined&&!nat(spec.expiresAt)||spec.dueAt!==undefined&&!nat(spec.dueAt)) return rejected('INVALID_DEFINITION');
    if(spec.expiresAt!==undefined&&spec.dueAt!==undefined&&spec.dueAt>=spec.expiresAt) return rejected('INVALID_DEFINITION');
    const prompt=canonicalDurableJson(spec.prompt,limits,limits.maxRecordBytes);
    if(prompt.kind!=='accepted') return prompt;
    const base:CanonicalWaitSpec={kind:spec.kind,sourceId:spec.sourceId,correlation:spec.correlation,decisionKey:spec.decisionKey,inputCodecId:spec.inputCodecId,prompt:prompt.value};
    const value:CanonicalWaitSpec={...base,...(spec.expiresAt===undefined?{}:{expiresAt:spec.expiresAt}),...(spec.dueAt===undefined?{}:{dueAt:spec.dueAt})};
    return accepted(Object.freeze(value));
  }catch{return rejected('INVALID_DEFINITION');}
}

/** 持久 prompt 回放为 WaitSpec；非规范 JSON 或未知字段视为损坏。 */
export function pendingWaitView(row:WaitRow,limits:DurableStoreLimits):DurableReply<PendingWaitView> {
  try{
    if(!key(row.wait_id,limits.maxKeyBytes)||!key(row.run_id,limits.maxKeyBytes)||!key(row.source_id,limits.maxKeyBytes)||
      !key(row.correlation,limits.maxKeyBytes)||!key(row.decision_key,limits.maxKeyBytes)||!kinds.has(row.kind)||
      !['pending','consumed','closed'].includes(row.state)||!['pending','acknowledged'].includes(row.publication)||
      !nat(row.expected_revision)||!nat(row.publication_revision)||!nat(row.expected_control_revision)||!nat(row.codec_version)) return rejected('STORE_CORRUPT');
    const text=Buffer.from(row.prompt).toString('utf8');
    if(!Buffer.from(text).equals(Buffer.from(row.prompt))) return rejected('STORE_CORRUPT');
    const parsed:unknown=JSON.parse(text);
    if(!parsed||typeof parsed!=='object'||Array.isArray(parsed)) return rejected('STORE_CORRUPT');
    const p=parsed as Partial<CanonicalWaitSpec>;
    if(p.kind!==row.kind||p.sourceId!==row.source_id||p.correlation!==row.correlation||p.decisionKey!==row.decision_key||!key(p.inputCodecId,limits.maxKeyBytes)||typeof p.prompt!=='string') return rejected('STORE_CORRUPT');
    const inner=canonicalDurableJson(JSON.parse(p.prompt) as unknown,limits,limits.maxRecordBytes);
    if(inner.kind!=='accepted'||inner.value!==p.prompt) return rejected('STORE_CORRUPT');
    const promptJson=JSON.parse(p.prompt) as unknown;
    const spec:WaitSpec={kind:row.kind,sourceId:row.source_id,correlation:row.correlation,decisionKey:row.decision_key,inputCodecId:p.inputCodecId,prompt:promptJson as WaitSpec['prompt'],
      ...(row.expires_at===null?{}:{expiresAt:row.expires_at}),...(row.due_at===null?{}:{dueAt:row.due_at})};
    const checked=canonicalWaitSpec(spec,limits);
    if(checked.kind!=='accepted') return checked;
    return accepted(Object.freeze({runId:row.run_id,waitId:row.wait_id,spec,expectedRevision:row.expected_revision,publicationRevision:row.publication_revision,
      expectedControlRevision:row.expected_control_revision,phase:row.state==='pending'?'pending' as const:'consumed' as const,publication:row.publication as 'pending'|'acknowledged'}));
  }catch{return rejected('STORE_CORRUPT');}
}

/** 事件身份与输入摘要：同一事件重复投递只能得到同一摘要，冲突摘要在消费前被拒绝。 */
export function waitEventDigest(event:WaitEvent,limits:DurableStoreLimits):DurableReply<string> {
  try{
    if(!event||typeof event!=='object'||types.isProxy(event)||!key(event.waitId,limits.maxKeyBytes)||!key(event.eventId,limits.maxKeyBytes)||
      !key(event.correlation,limits.maxKeyBytes)||!key(event.sourceId,limits.maxKeyBytes)||!key(event.decisionKey,limits.maxKeyBytes)||
      !nat(event.expectedRevision)||!nat(event.expectedControlRevision)) return rejected('WAIT_MISMATCH');
    const payload=canonicalDurableJson(event.payload,limits,limits.maxRecordBytes);
    if(payload.kind!=='accepted') return payload;
    const encoded=canonicalDurableJson({eventId:event.eventId,waitId:event.waitId,expectedRevision:event.expectedRevision,correlation:event.correlation,
      sourceId:event.sourceId,decisionKey:event.decisionKey,expectedControlRevision:event.expectedControlRevision,payloadJson:payload.value},limits,limits.maxRecordBytes);
    return encoded.kind==='accepted'?accepted(durableDigest(encoded.value)):encoded;
  }catch{return rejected('WAIT_MISMATCH');}
}

/**
 * 可继续执行的等待闭包：本 Run 的每个等待都已消费，且各自恰有一个已接受事件。
 * 返回仍待并入（handler_state=pending）的事件；任何未消费等待或缺失事件都拒绝继续。
 */
export function waitClosure(tx:SQLiteTransaction,runId:string,scope:string,limits:DurableStoreLimits):DurableReply<Readonly<{events:readonly WaitEventRow[];count:number}>> {
  const cap=limits.maxWaitsPerRun;
  const count=tx.get<{n:number}>('SELECT count(*) AS n FROM (SELECT 1 FROM dh_wait WHERE run_id=? LIMIT ?)',[runId,cap+1])?.n;
  if(count===undefined) return rejected('STORE_CORRUPT');
  if(count>cap) return rejected('BOUND_EXCEEDED');
  if(count===0) return accepted(Object.freeze({events:Object.freeze([]),count:0}));
  const pending=tx.get<{n:number}>('SELECT 1 AS n FROM dh_wait WHERE run_id=? AND state<>\'consumed\' LIMIT 1',[runId]);
  if(pending) return rejected('CONTROL_STOPPED');
  const orphan=tx.get<{n:number}>('SELECT 1 AS n FROM dh_wait w WHERE w.run_id=? AND NOT EXISTS(SELECT 1 FROM dh_events e WHERE e.wait_id=w.wait_id AND e.run_id=w.run_id AND e.scope_id=w.scope_id AND e.source_id=w.source_id) LIMIT 1',[runId]);
  if(orphan) return rejected('STORE_CORRUPT');
  const events:WaitEventRow[]=[];
  let cursor='';
  for(let i=0;i<count;i++){
    // 键集分页读取每个等待唯一的已接受事件；不扫描任意大小的事件表。
    const row=tx.get<WaitEventRow>(waitEventSelect+' WHERE run_id=? AND scope_id=? AND wait_id>? ORDER BY wait_id LIMIT 1',[runId,scope,cursor]);
    if(!row||!key(row.wait_id,limits.maxKeyBytes)||!key(row.event_id,limits.maxKeyBytes)||!key(row.source_id,limits.maxKeyBytes)||!key(row.source_revision,limits.maxKeyBytes)||
      !key(row.source_evidence_ref,limits.maxKeyBytes)||!/^[0-9a-f]{64}$/.test(row.payload_digest)||!nat(row.input_revision)||
      !['pending','incorporated'].includes(row.handler_state)||!(row.accepted_payload instanceof Uint8Array)) return rejected('STORE_CORRUPT');
    const wait=tx.get<WaitRow>(waitSelect+' WHERE wait_id=? AND run_id=? AND scope_id=? AND source_id=?',[row.wait_id,runId,scope,row.source_id]);
    if(!wait||wait.state!=='consumed'||wait.expected_revision!==wait.publication_revision||row.input_revision!==wait.expected_revision+1)return rejected('STORE_CORRUPT');
    const identity=waitIdentity(runId,wait.correlation,wait.expected_revision,limits);
    if(identity.kind!=='accepted'||identity.value!==wait.wait_id)return rejected('STORE_CORRUPT');
    cursor=row.wait_id;events.push(row);
  }
  if(events.filter(e=>e.handler_state==='pending').length>1)return rejected('STORE_CORRUPT');
  return accepted(Object.freeze({events:Object.freeze(events),count}));
}

/** 已接受载荷的规范化编码：来源 codec 编码后再解码核验，不信任 verify 返回的可变对象。 */
export function acceptedWaitPayload<P>(codec:{encode(value:P):unknown;decode(encoded:unknown):DurableReply<P>},value:P,limits:DurableStoreLimits):DurableReply<Uint8Array> {
  try{
    const encoded=codec.encode(value);
    const canonical=canonicalDurableJson(encoded,limits,limits.maxRecordBytes);
    if(canonical.kind!=='accepted') return canonical;
    const decoded=codec.decode(JSON.parse(canonical.value) as unknown);
    if(decoded.kind!=='accepted') return rejected('CODEC_INVALID');
    const again=canonicalDurableJson(codec.encode(decoded.value),limits,limits.maxRecordBytes);
    if(again.kind!=='accepted'||again.value!==canonical.value) return rejected('CODEC_INVALID');
    return accepted(Buffer.from(canonical.value));
  }catch{return rejected('CODEC_INVALID');}
}

// 仅已验证的单一待并入输入可以把当前消费修订关联回不可变的原等待封印。
export function waitCheckpointRevision(events:readonly WaitEventRow[],revision:number):number {
  return events.some(e=>e.handler_state==='pending'&&e.input_revision===revision)?revision-1:revision;
}
