import { accepted, rejected } from './durable-contract.js';
import type { DurableReply, DurableStoreLimits, OwnerIncarnation, TrustedTime } from './durable-contract.js';
import { canonicalDurableJson } from './durable-codec.js';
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
