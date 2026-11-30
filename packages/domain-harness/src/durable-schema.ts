import type { SQLiteTransaction } from './standard-sqlite.js';

export const DURABLE_SCHEMA_VERSION = 1;

/** 统一运行表与共享辅助结构，仅由受信客户端存储初始化；不含业务资源表。 */
const statements = Object.freeze([
  `CREATE TABLE dh_meta (
 singleton INTEGER PRIMARY KEY CHECK(singleton=1),
 store_id TEXT NOT NULL, namespace TEXT NOT NULL, manifest_digest TEXT NOT NULL, schema_version INTEGER NOT NULL CHECK(schema_version>=1),
 generation INTEGER NOT NULL CHECK(generation>=0),
 memory_validity_generation INTEGER NOT NULL DEFAULT 0 CHECK(memory_validity_generation>=0),
 logical_payload_bytes INTEGER NOT NULL DEFAULT 0 CHECK(logical_payload_bytes>=0),
 subject_count INTEGER NOT NULL DEFAULT 0 CHECK(subject_count>=0),
 policy_revision INTEGER NOT NULL CHECK(policy_revision>=0), policy_digest TEXT NOT NULL, policy_json TEXT NOT NULL
) STRICT`,
  `CREATE TABLE dh_definitions (
 def_key TEXT PRIMARY KEY, pin_digest TEXT NOT NULL UNIQUE,
 package_id TEXT NOT NULL, package_digest TEXT NOT NULL, definition_id TEXT NOT NULL,
 definition_version TEXT NOT NULL, schema_version INTEGER NOT NULL, codec_manifest TEXT NOT NULL,
 physical_name TEXT NOT NULL UNIQUE, pin_json TEXT NOT NULL
) STRICT`,
  `CREATE TABLE dh_runs (
 run_id TEXT PRIMARY KEY, scope_id TEXT NOT NULL, root_id TEXT NOT NULL, parent_id TEXT,
 def_key TEXT NOT NULL REFERENCES dh_definitions(def_key),
 request_key TEXT NOT NULL, input_digest TEXT NOT NULL,
 revision INTEGER NOT NULL DEFAULT 0 CHECK(revision>=0),
 control_revision INTEGER NOT NULL DEFAULT 0 CHECK(control_revision>=0),
 epoch INTEGER NOT NULL DEFAULT 0 CHECK(epoch>=0),
 owner_incarnation TEXT,
 phase TEXT NOT NULL CHECK(phase IN ('CREATED','RUNNING','WAITING','PAUSED','RECOVERING','UNKNOWN','SUCCEEDED','FAILED','REJECTED','CANCELLED','TIMED_OUT')),
 stop_intent TEXT NOT NULL DEFAULT 'none' CHECK(stop_intent IN ('none','pause','cancel','timeout')),
 deadline_ms INTEGER, last_trusted_ms INTEGER NOT NULL,
 budget_json TEXT NOT NULL,
 initial_policy_revision INTEGER NOT NULL CHECK(initial_policy_revision>=0), initial_policy_digest TEXT NOT NULL, initial_policy_json TEXT NOT NULL,
 outcome_json TEXT,
 result_revision INTEGER CHECK(result_revision IS NULL OR result_revision>=0),
 delivery TEXT NOT NULL DEFAULT 'pending' CHECK(delivery IN ('pending','acknowledged','unavailable')),
 UNIQUE(scope_id,request_key), UNIQUE(run_id,scope_id,def_key), UNIQUE(run_id,scope_id),
 FOREIGN KEY(root_id,scope_id) REFERENCES dh_runs(run_id,scope_id),
 FOREIGN KEY(parent_id,scope_id) REFERENCES dh_runs(run_id,scope_id),
 CHECK(delivery<>'acknowledged' OR result_revision IS NOT NULL),
 CHECK((parent_id IS NULL AND root_id=run_id) OR (parent_id IS NOT NULL AND root_id<>run_id AND parent_id<>run_id))
) STRICT`,
  `CREATE INDEX dh_runs_by_scope ON dh_runs(scope_id,run_id)`,
  `CREATE INDEX dh_runs_by_parent ON dh_runs(scope_id,parent_id,run_id)`,
  `CREATE TABLE dh_memory (
 memory_id TEXT PRIMARY KEY, scope_kind TEXT NOT NULL CHECK(scope_kind IN ('step','workflow','task','session','user','app')),
 scope_id TEXT NOT NULL, field_key TEXT NOT NULL, domain_id TEXT NOT NULL, domain_pin TEXT NOT NULL, codec_id TEXT NOT NULL, codec_version INTEGER NOT NULL CHECK(codec_version>=1), revision INTEGER NOT NULL CHECK(revision>=0),
 status TEXT NOT NULL CHECK(status IN ('confirmed','observed','derived','inferred','invalidated','revoked')),
 value BLOB,
 source_json TEXT NOT NULL,
 valid_until INTEGER, retention_until INTEGER NOT NULL,
 UNIQUE(memory_id,scope_kind,scope_id,field_key,domain_id,domain_pin,codec_id,codec_version),
 CHECK((status IN ('invalidated','revoked') AND value IS NULL) OR (status NOT IN ('invalidated','revoked') AND value IS NOT NULL))
) STRICT`,
  `CREATE INDEX dh_memory_lookup ON dh_memory(domain_id,domain_pin,scope_kind,scope_id,field_key,codec_id,codec_version,memory_id)`,
  `CREATE TABLE dh_wait (
 wait_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, scope_id TEXT NOT NULL,
 occurrence_id TEXT NOT NULL, source_id TEXT NOT NULL, correlation TEXT NOT NULL, decision_key TEXT NOT NULL,
 expected_revision INTEGER NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('user','approval','child','external-job','time','dependency','readback')),
 state TEXT NOT NULL CHECK(state IN ('pending','consumed','closed')),
 source_pin TEXT NOT NULL, codec_id TEXT NOT NULL, codec_version INTEGER NOT NULL,
 prompt BLOB NOT NULL,
 publication_revision INTEGER NOT NULL CHECK(publication_revision>=0),
 publication TEXT NOT NULL CHECK(publication IN ('pending','acknowledged')),
 expected_control_revision INTEGER NOT NULL CHECK(expected_control_revision>=0),
 due_at INTEGER, expires_at INTEGER,
 UNIQUE(run_id,occurrence_id,correlation), UNIQUE(wait_id,run_id,scope_id,source_id),
 FOREIGN KEY(run_id,scope_id) REFERENCES dh_runs(run_id,scope_id)
) STRICT`,
  `CREATE INDEX dh_wait_due ON dh_wait(scope_id,state,due_at,wait_id)`,
  `CREATE TABLE dh_events (
 scope_id TEXT NOT NULL, source_id TEXT NOT NULL, event_id TEXT NOT NULL,
 wait_id TEXT NOT NULL, run_id TEXT NOT NULL, payload_digest TEXT NOT NULL,
 accepted_payload BLOB NOT NULL,
 source_revision TEXT NOT NULL, source_evidence_ref TEXT NOT NULL,
 input_revision INTEGER NOT NULL CHECK(input_revision>=0),
 handler_state TEXT NOT NULL CHECK(handler_state IN ('pending','incorporated')),
 PRIMARY KEY(scope_id,source_id,event_id), UNIQUE(wait_id),
 FOREIGN KEY(wait_id,run_id,scope_id,source_id) REFERENCES dh_wait(wait_id,run_id,scope_id,source_id)
) STRICT`,
  `CREATE TABLE dh_operation (
 operation_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, scope_id TEXT NOT NULL, occurrence_id TEXT NOT NULL,
 provider_id TEXT NOT NULL, resource_namespace TEXT NOT NULL, conflict_key TEXT NOT NULL, operation_slot TEXT NOT NULL, input_digest TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('reserved','uncertain','observed','settled')),
 fence_active INTEGER NOT NULL CHECK(fence_active IN (0,1)),
 adapter_id TEXT NOT NULL, adapter_pin TEXT NOT NULL, descriptor_codec TEXT NOT NULL,
 descriptor BLOB NOT NULL,
 descriptor_digest TEXT NOT NULL, observation_revision INTEGER NOT NULL DEFAULT 0,
 observation_count INTEGER NOT NULL DEFAULT 0 CHECK(observation_count>=0),
 observed_output BLOB,
 observation_kind TEXT NOT NULL DEFAULT 'unknown' CHECK(observation_kind IN ('unknown','committed','authoritative-no-effect','definitively-never-committed')),
 receipt_ref TEXT, delivery TEXT NOT NULL CHECK(delivery IN ('pending','acknowledged','unavailable')),
 UNIQUE(run_id,occurrence_id,operation_slot),
 FOREIGN KEY(run_id,scope_id) REFERENCES dh_runs(run_id,scope_id),
 CHECK(fence_active=1 OR (state='settled' AND delivery='acknowledged'))
) STRICT`,
  `CREATE UNIQUE INDEX dh_operation_conflict ON dh_operation(resource_namespace,provider_id,conflict_key) WHERE fence_active=1`,
  `CREATE TABLE dh_artifact (
 artifact_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, scope_id TEXT NOT NULL, occurrence_id TEXT NOT NULL,
 resource_kind TEXT NOT NULL, resource_version TEXT NOT NULL, digest TEXT, reference BLOB NOT NULL,
 FOREIGN KEY(run_id,scope_id) REFERENCES dh_runs(run_id,scope_id)
) STRICT`,
  `CREATE TABLE dh_restore_manifest (
 singleton INTEGER PRIMARY KEY CHECK(singleton=1),
 stage_id TEXT NOT NULL UNIQUE, source_store_id TEXT NOT NULL,
 source_generation INTEGER NOT NULL CHECK(source_generation>=0),
 snapshot_digest TEXT NOT NULL, destination_store_id TEXT NOT NULL,
 destination_generation INTEGER NOT NULL CHECK(destination_generation>=0),
 namespace TEXT NOT NULL, pin_manifest_digest TEXT NOT NULL,
 source_policy_revision INTEGER NOT NULL CHECK(source_policy_revision>=0), source_policy_digest TEXT NOT NULL,
 destination_policy_revision INTEGER NOT NULL CHECK(destination_policy_revision>=0), destination_policy_digest TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('STAGED','RECONCILING','ADMITTED_PARTIAL','ADMITTED')),
 revision INTEGER NOT NULL CHECK(revision>=0)
) STRICT`,
  `CREATE TABLE dh_restore_subject (
 stage_id TEXT NOT NULL REFERENCES dh_restore_manifest(stage_id),
 subject_key TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('run','memory','artifact','operation','wait')),
 subject_digest TEXT NOT NULL, pin_digest TEXT NOT NULL, dependency_digest TEXT NOT NULL,
 source_policy_digest TEXT NOT NULL, destination_policy_digest TEXT NOT NULL,
 attempt_revision INTEGER NOT NULL CHECK(attempt_revision>=0),
 status TEXT NOT NULL CHECK(status IN ('UNPROVEN','PENDING','CURRENT','QUARANTINED')),
 evidence_source TEXT, evidence_revision TEXT, evidence_digest TEXT,
 PRIMARY KEY(stage_id,subject_key),
 CHECK((status='CURRENT' AND evidence_source IS NOT NULL AND evidence_revision IS NOT NULL AND evidence_digest IS NOT NULL) OR
 (status<>'CURRENT' AND evidence_source IS NULL AND evidence_revision IS NULL AND evidence_digest IS NULL))
) STRICT`,
  `CREATE INDEX dh_restore_subject_status ON dh_restore_subject(stage_id,status,subject_key)`,
  `CREATE TABLE dh_restore_dependency (
 stage_id TEXT NOT NULL, subject_key TEXT NOT NULL, required_key TEXT NOT NULL,
 PRIMARY KEY(stage_id,subject_key,required_key),
 FOREIGN KEY(stage_id,subject_key) REFERENCES dh_restore_subject(stage_id,subject_key),
 FOREIGN KEY(stage_id,required_key) REFERENCES dh_restore_subject(stage_id,subject_key),
 CHECK(subject_key<>required_key)
) STRICT`,
  `CREATE TABLE dh_memory_locator (
 locator_key TEXT PRIMARY KEY, scope_kind TEXT NOT NULL, scope_id TEXT NOT NULL, field_key TEXT NOT NULL,
 domain_id TEXT NOT NULL, domain_pin TEXT NOT NULL, codec_id TEXT NOT NULL, codec_version INTEGER NOT NULL CHECK(codec_version>=1),
 kind TEXT NOT NULL CHECK(kind IN ('local','shared')), local_run_id TEXT, local_run_scope TEXT, local_def_key TEXT, local_record_id TEXT,
 shared_id TEXT UNIQUE, revision INTEGER NOT NULL CHECK(revision>=0),
 validity_generation INTEGER NOT NULL CHECK(validity_generation>=0), status TEXT NOT NULL CHECK(status IN ('current','invalidated','revoked')),
 FOREIGN KEY(local_run_id,local_run_scope,local_def_key) REFERENCES dh_runs(run_id,scope_id,def_key),
 FOREIGN KEY(shared_id,scope_kind,scope_id,field_key,domain_id,domain_pin,codec_id,codec_version) REFERENCES dh_memory(memory_id,scope_kind,scope_id,field_key,domain_id,domain_pin,codec_id,codec_version),
 UNIQUE(local_run_id,local_def_key,domain_id,domain_pin,field_key,local_record_id),
 CHECK((kind='local' AND local_run_id IS NOT NULL AND local_run_scope IS NOT NULL AND local_def_key IS NOT NULL AND local_record_id IS NOT NULL AND shared_id IS NULL) OR
 (kind='shared' AND shared_id IS NOT NULL AND local_run_id IS NULL AND local_run_scope IS NULL AND local_def_key IS NULL AND local_record_id IS NULL))
) STRICT`,
  `CREATE INDEX dh_memory_locator_scope ON dh_memory_locator(domain_id,domain_pin,scope_kind,scope_id,field_key,codec_id,codec_version,locator_key)`,
  `CREATE TABLE dh_memory_dependency (
 dependent_key TEXT NOT NULL REFERENCES dh_memory_locator(locator_key),
 source_key TEXT NOT NULL REFERENCES dh_memory_locator(locator_key),
 source_revision INTEGER NOT NULL, source_generation INTEGER NOT NULL,
 PRIMARY KEY(dependent_key,source_key), CHECK(dependent_key<>source_key)
) STRICT`,
  `CREATE INDEX dh_memory_dependency_source ON dh_memory_dependency(source_key,dependent_key)`,
  `CREATE TABLE dh_occurrences (
 root_id TEXT NOT NULL REFERENCES dh_runs(run_id), occurrence_id TEXT NOT NULL,
 parent_occurrence TEXT, declaration_key TEXT NOT NULL, instance_key TEXT NOT NULL,
 pin_digest TEXT NOT NULL, input_digest TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('pending','accepted','unknown','rejected','skipped')),
 payload BLOB NOT NULL, revision INTEGER NOT NULL CHECK(revision>=0),
 PRIMARY KEY(root_id,occurrence_id), FOREIGN KEY(root_id,parent_occurrence) REFERENCES dh_occurrences(root_id,occurrence_id)
) STRICT`,
  `CREATE UNIQUE INDEX dh_occurrence_child ON dh_occurrences(root_id,COALESCE(parent_occurrence,''),declaration_key,instance_key)`,
  `CREATE TABLE dh_local_budget (
 root_id TEXT NOT NULL REFERENCES dh_runs(run_id), occurrence_id TEXT NOT NULL, parent_occurrence TEXT,
 remaining_work INTEGER NOT NULL CHECK(remaining_work>=0),
 PRIMARY KEY(root_id,occurrence_id), FOREIGN KEY(root_id,parent_occurrence) REFERENCES dh_local_budget(root_id,occurrence_id),
 FOREIGN KEY(root_id,occurrence_id) REFERENCES dh_occurrences(root_id,occurrence_id)
) STRICT`,
  `CREATE TABLE dh_reservation (
 root_id TEXT NOT NULL REFERENCES dh_runs(run_id), admission_id TEXT NOT NULL, occurrence_id TEXT NOT NULL,
 epoch INTEGER NOT NULL, owner_incarnation TEXT NOT NULL, charge_json TEXT NOT NULL,
 active_reserved_ms INTEGER NOT NULL CHECK(active_reserved_ms>=0),
 model_profile_pin TEXT, model_protocol TEXT CHECK(model_protocol IN ('openai-chat','anthropic-messages')),
 model_body_digest TEXT, model_dependency_stamp TEXT,
 model_policy_digest TEXT, model_dispatch_state TEXT CHECK(model_dispatch_state IN ('possibly-dispatched','observed','unknown')),
 state TEXT NOT NULL CHECK(state IN ('open','settled','spent')),
 CHECK((model_dispatch_state IS NULL AND model_profile_pin IS NULL AND model_protocol IS NULL AND model_body_digest IS NULL AND model_dependency_stamp IS NULL AND model_policy_digest IS NULL)
 OR (model_dispatch_state IS NOT NULL AND model_profile_pin IS NOT NULL AND model_protocol IS NOT NULL AND model_body_digest IS NOT NULL AND model_dependency_stamp IS NOT NULL AND model_policy_digest IS NOT NULL)),
 PRIMARY KEY(root_id,admission_id), FOREIGN KEY(root_id,occurrence_id) REFERENCES dh_occurrences(root_id,occurrence_id)
) STRICT`,
]);

/** 不接受业务或 LLM 提供的 SQL；全部固定语句在同一短事务内执行。 */
export function installDurableSchema(tx: SQLiteTransaction): void {
  for (const statement of statements) tx.run(statement,[]);
}

/** 定义表的名称只由规范身份的 SHA256 生成，不插入用户字符串。 */
export function durableDefinitionTable(key: string): string {
  if (!/^[0-9a-f]{64}$/.test(key)) throw Error('DH_DURABLE_INVALID_DEFINITION');
  return 'dh_wf_'+key;
}

export function durableDefinitionSql(key: string): string {
  const name=durableDefinitionTable(key);
  return `CREATE TABLE ${name} (
    run_id TEXT PRIMARY KEY, scope_id TEXT NOT NULL, def_key TEXT NOT NULL CHECK(def_key='${key}'),
    revision INTEGER NOT NULL CHECK(revision>=0), memory_revision INTEGER NOT NULL CHECK(memory_revision>=0),
    continuation TEXT NOT NULL, checkpoint BLOB NOT NULL, local_memory BLOB NOT NULL,
    FOREIGN KEY(run_id,scope_id,def_key) REFERENCES dh_runs(run_id,scope_id,def_key)
  ) STRICT`;
}

/** 只允许在可信定义注册事务中创建该定义的唯一表。 */
export function installDurableDefinition(tx: SQLiteTransaction,key: string): string {
  const name=durableDefinitionTable(key);
  tx.run(durableDefinitionSql(key),[]);
  return name;
}


/**
 * 已有定义的结构验证上限与可调新增配额无关。
 * 每个已注册定义拥有独立 SQLite 表的根页，且逻辑载荷至少包括
 * 64 字节 def_key 与 70 字节 physical_name。取实际页数与已计量载荷
 * 给出的较小上界，不使用默认配额或当前业务配额作为重开门槛。
 */
export function durableStructuralDefinitionBound(pageCount:number,logicalPayloadBytes:number):number {
  if (!Number.isSafeInteger(pageCount)||pageCount<0||
      !Number.isSafeInteger(logicalPayloadBytes)||logicalPayloadBytes<0) throw Error('DH_DURABLE_INVALID_SCHEMA_BOUND');
  return Math.min(pageCount,Math.floor(logicalPayloadBytes/134),0x7fffffff);
}

/** 严格验证现有 schema，逐行推进且不累计动态定义 Map；每步检查维护时限。 */
export function verifyDurableSchema(tx: SQLiteTransaction, maxDefinitions:number, checkTime:()=>void=()=>{}): boolean {
  if (!Number.isSafeInteger(maxDefinitions) || maxDefinitions<0 || maxDefinitions>0x7fffffff) return false;
  const matches=(name:string,type:string,sql:string):boolean=>{
    checkTime();
    // 比较在 SQLite 内完成；不将未知大小的 schema SQL 返回 JS。
    const row=tx.get<{n:number}>('SELECT 1 AS n FROM sqlite_schema WHERE name=? AND type=? AND sql=?',[name,type,sql]);
    return row?.n===1;
  };
  for (const sql of statements) {
    const m=/^CREATE (TABLE|(?:UNIQUE )?INDEX) ([a-z_]+) /u.exec(sql);
    if (!m?.[1] || !m[2] || !matches(m[2],m[1]==='TABLE'?'table':'index',sql)) return false;
  }
  let previous:string|undefined;
  let n=0;
  for (;;) {
    checkTime();
    // 首次无下界，不能跳过非法的空键；定长字段在 SQL 中检查，避免返回任意长字段。
    const projection="SELECT CASE WHEN length(CAST(def_key AS BLOB))=64 AND length(CAST(physical_name AS BLOB))=70 THEN def_key ELSE NULL END AS def_key, CASE WHEN length(CAST(physical_name AS BLOB))=70 THEN physical_name ELSE NULL END AS physical_name FROM dh_definitions";
    const row: {def_key:string|null;physical_name:string|null}|undefined=previous===undefined
      ?tx.get(projection+' ORDER BY def_key LIMIT 1',[])
      :tx.get(projection+' WHERE def_key>? ORDER BY def_key LIMIT 1',[previous]);
    if (!row) break;
    if (n>=maxDefinitions || typeof row.def_key!=='string'||!/^[0-9a-f]{64}$/.test(row.def_key) ||
        row.physical_name!==durableDefinitionTable(row.def_key)) return false;
    if (!matches(row.physical_name,'table',durableDefinitionSql(row.def_key))) return false;
    previous=row.def_key;
    n++;
  }
  checkTime();
  const expected=statements.length+n;
  const actual=tx.get<{n:number}>("SELECT count(*) AS n FROM (SELECT 1 FROM sqlite_schema WHERE sql IS NOT NULL LIMIT ?)",[expected+1])?.n;
  checkTime();
  return actual===expected;
}
