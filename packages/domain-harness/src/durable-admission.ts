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

import { WorkflowResourceLedger } from './workflow-resource-control.js';
import type { ResourceCharge } from './workflow-resource-control.js';
import type { SQLiteTransaction } from './standard-sqlite.js';
import { logicalBytes } from './durable-storage-budget.js';

interface RootReservation {
  readonly admission_id:string;readonly occurrence_id:string;readonly epoch:number;readonly owner_incarnation:string;
  readonly charge_json:string;readonly active_reserved_ms:number;readonly state:'open'|'spent'|'settled';
}
interface RootLedger {
  readonly clockSource:string;readonly charge:ResourceCharge;readonly chargeJson:string;
  readonly remaining:Readonly<ReturnType<WorkflowResourceLedger['remaining']>&{activeMs:number}>;
  readonly history:readonly RootReservation[];
}
const initialLedger=(native:Readonly<Record<string,unknown>>)=>new WorkflowResourceLedger(Number(native.maxCalls),Number(native.maxSteps),{
  maxWork:Number(native.maxWork),maxEvents:Number(native.maxEvents),maxActiveScopes:Number(native.maxActiveScopes),
  ...(native.model===undefined?{}:{model:native.model as {maxCalls:number;maxRetries:number;maxOutputTokens:number}})});

function budgetJson(row:RunRow,native:Readonly<Record<string,unknown>>,clockSource:string,remaining:RootLedger['remaining'],p:DurableStoreLimits):DurableReply<string> {
  return canonicalDurableJson({rootId:row.root_id,native,clockSource,requestDigest:row.input_digest,remaining},p,p.maxCheckpointBytes);
}

/** 当前根入口的有限历史复算；不接受未接线的子预约、模型预约或局部额度。 */
export function readRootAdmissionLedger(tx:SQLiteTransaction,row:RunRow,native:Readonly<Record<string,unknown>>,p:DurableStoreLimits):DurableReply<RootLedger> {
  try {
    if(row.root_id!==row.run_id||row.parent_id!==null) return rejected('STORE_CORRUPT');
    const persisted=JSON.parse(row.budget_json) as {clockSource?:unknown};
    if(!isKey(persisted.clockSource,p.maxKeyBytes)) return rejected('STORE_CORRUPT');
    const charge=native.rootCharge as ResourceCharge;
    const chargeJson=canonicalDurableJson(charge,p,p.maxRecordBytes);
    if(chargeJson.kind!=='accepted') return chargeJson;
    const cap=Math.min(p.maxOperationsPerRun,p.maxStageSubjects);
    if(tx.get<{n:number}>('SELECT count(*) AS n FROM (SELECT 1 FROM dh_reservation WHERE root_id=? LIMIT ?)',[row.run_id,cap+1])!.n>cap) return rejected('BOUND_EXCEEDED');
    if(tx.get<{n:number}>('SELECT 1 AS n FROM dh_local_budget WHERE root_id=? LIMIT 1',[row.run_id])) return rejected('STORE_CORRUPT');
    const history:RootReservation[]=[];
    // 每个 epoch 最多一条根入口预约，使用主键精确读取，不接受遗漏或未知种类。
    const count=tx.get<{n:number}>('SELECT count(*) AS n FROM dh_reservation WHERE root_id=?',[row.run_id])!.n;
    const ledger=initialLedger(native);
    let activeMs=Number(native.maxActiveMs);
    if(row.epoch>cap+1) return rejected('BOUND_EXCEEDED');
    for(let epoch=1;epoch<=row.epoch;epoch++){
      const id='root:'+epoch;
      const item=tx.get<RootReservation>("SELECT admission_id,occurrence_id,epoch,owner_incarnation,charge_json,active_reserved_ms,state FROM dh_reservation WHERE root_id=? AND admission_id=? AND length(CAST(owner_incarnation AS BLOB))<=? AND length(CAST(charge_json AS BLOB))<=? AND model_dispatch_state IS NULL",
        [row.run_id,id,p.maxRecordBytes,p.maxRecordBytes]);
      if(!item) continue;
      if(item.occurrence_id!==row.run_id||item.epoch!==epoch||readOwner(item.owner_incarnation,p).kind!=='accepted'||
         !['open','spent','settled'].includes(item.state)||(item.state==='open'&&epoch!==row.epoch)||(item.state==='spent'&&epoch===row.epoch)||epoch===row.epoch&&item.owner_incarnation!==row.owner_incarnation||
         item.active_reserved_ms!==Math.min(activeMs,1000)||item.active_reserved_ms<1) return rejected('STORE_CORRUPT');
      const owner={},reserved=ledger.reserve(owner,charge);
      if(!reserved.ok) return rejected('STORE_CORRUPT');
      if(item.state==='settled'){
        const settlement=JSON.parse(item.charge_json) as {charge?:unknown;consumedMs?:unknown};
        if(!isInteger(settlement.consumedMs)||settlement.consumedMs<1||settlement.consumedMs>activeMs) return rejected('STORE_CORRUPT');
        const exact=canonicalDurableJson({charge,consumedMs:settlement.consumedMs},p,p.maxRecordBytes);
        if(exact.kind!=='accepted'||exact.value!==item.charge_json) return rejected('STORE_CORRUPT');
        activeMs-=settlement.consumedMs;
      } else {
        if(item.charge_json!==chargeJson.value) return rejected('STORE_CORRUPT');
        activeMs-=item.active_reserved_ms;
      }
      if(item.state!=='open') reserved.ticket.close(owner);
      history.push(item);
    }
    if(history.length!==count) return rejected('STORE_CORRUPT');
    const remaining=Object.freeze({...ledger.remaining(),activeMs});
    const exact=budgetJson(row,native,persisted.clockSource,remaining,p);
    if(exact.kind!=='accepted') return exact;
    if(exact.value!==row.budget_json) return rejected('PIN_MISMATCH');
    return accepted({clockSource:persisted.clockSource,charge,chargeJson:chargeJson.value,remaining,history:Object.freeze(history)});
  } catch {return rejected('STORE_CORRUPT');}
}

/** 根预约使用同一 native 账本扣账算法；返回持久变更，不签发运行时票据。 */
export function prepareRootAdmission(row:RunRow,native:Readonly<Record<string,unknown>>,ledger:RootLedger,p:DurableStoreLimits):DurableReply<Readonly<{
  budget:string;fields:readonly [string,string,string,number,string,string,number,'open'];bytes:number
}>> {
  if(!row.owner_incarnation||row.epoch<1||ledger.history.some(x=>x.epoch===row.epoch)) return rejected('REVISION_CONFLICT');
  const r=ledger.remaining;
  if(r.activeMs<1) return rejected('BUDGET_EXHAUSTED');
  const next=new WorkflowResourceLedger(r.calls,r.steps,{maxWork:r.work,maxEvents:r.events,maxActiveScopes:r.activeScopes,
    ...(native.model===undefined?{}:{model:{maxCalls:r.modelCalls,maxRetries:r.modelRetries,maxOutputTokens:Number((native.model as {maxOutputTokens:number}).maxOutputTokens)}})});
  if(!next.reserve({},ledger.charge).ok) return rejected('BUDGET_EXHAUSTED');
  const slice=Math.min(r.activeMs,1000);
  const budget=budgetJson(row,native,ledger.clockSource,{...next.remaining(),activeMs:r.activeMs-slice},p);
  if(budget.kind!=='accepted') return budget;
  const fields=[row.run_id,'root:'+row.epoch,row.run_id,row.epoch,row.owner_incarnation,ledger.chargeJson,slice,'open'] as const;
  return accepted({budget:budget.value,fields,bytes:logicalBytes(fields)+Buffer.byteLength(budget.value)-Buffer.byteLength(row.budget_json)});
}

/** 仅在 Host 证明前任已停止后关闭其占位；累计调用、工作与活动时间不退款。 */
export function prepareRootRecovery(row:RunRow,native:Readonly<Record<string,unknown>>,ledger:RootLedger,p:DurableStoreLimits):DurableReply<Readonly<{
  budget:string;open?:RootReservation;bytes:number
}>> {
  const open=ledger.history.find(x=>x.state==='open');
  if(!open) return accepted({budget:row.budget_json,bytes:0});
  const scopes=ledger.remaining.activeScopes+(ledger.charge.activeScopes??0);
  if(scopes>Number(native.maxActiveScopes)) return rejected('STORE_CORRUPT');
  const budget=budgetJson(row,native,ledger.clockSource,{...ledger.remaining,activeScopes:scopes},p);
  if(budget.kind!=='accepted') return budget;
  return accepted({budget:budget.value,open,bytes:Buffer.byteLength(budget.value)-Buffer.byteLength(row.budget_json)+Buffer.byteLength('spent')-Buffer.byteLength('open')});
}


/** 同一存活连接的实际单调时间结算；调用者不能提供退款值或时间戳。 */
export function prepareRootSettlement(row:RunRow,native:Readonly<Record<string,unknown>>,ledger:RootLedger,elapsed:number,p:DurableStoreLimits):DurableReply<Readonly<{
  budget:string;open:RootReservation;chargeJson:string;bytes:number
}>> {
  const open=ledger.history.find(x=>x.state==='open');
  if(!open||!isInteger(elapsed)||elapsed<1) return rejected('REVISION_CONFLICT');
  const available=ledger.remaining.activeMs+open.active_reserved_ms;
  const consumedMs=Math.min(available,elapsed);
  const scopes=ledger.remaining.activeScopes+(ledger.charge.activeScopes??0);
  if(scopes>Number(native.maxActiveScopes)) return rejected('STORE_CORRUPT');
  const budget=budgetJson(row,native,ledger.clockSource,{...ledger.remaining,activeScopes:scopes,activeMs:available-consumedMs},p);
  if(budget.kind!=='accepted') return budget;
  const chargeJson=canonicalDurableJson({charge:ledger.charge,consumedMs},p,p.maxRecordBytes);
  if(chargeJson.kind!=='accepted') return chargeJson;
  return accepted({budget:budget.value,open,chargeJson:chargeJson.value,bytes:Buffer.byteLength(budget.value)-Buffer.byteLength(row.budget_json)+
    Buffer.byteLength(chargeJson.value)-Buffer.byteLength(open.charge_json)+Buffer.byteLength('settled')-Buffer.byteLength('open')});
}
