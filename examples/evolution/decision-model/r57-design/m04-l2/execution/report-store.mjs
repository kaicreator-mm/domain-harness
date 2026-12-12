// M04-L2 simulated native tool call: isolated synthetic SQLite report store.
// Mirrors the production interface shape, @kaicreator/domain-harness
// SQLiteDatabaseElement.select(sql, parameters, limit) on node:sqlite
// (packages/domain-harness/src/standard-sqlite.ts), including its LIMIT
// guard and read-only connection mode. Returns the actual report text only —
// never gold/hidden reference fields.
import { DatabaseSync } from 'node:sqlite';
import { createHash } from 'node:crypto';
import { mkdtempSync, rmSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import assert from 'node:assert/strict';

export const TENANT = 'r57-m04l2-dev';
export const REVISION = 1;

export class ReportStoreError extends Error {
  constructor(code, message) { super(`${code}: ${message}`); this.code = code; }
}

export function buildReportStore(records, { dir = tmpdir() } = {}) {
  assert.ok(Array.isArray(records) && records.length > 0, 'records must be a non-empty array');
  const work = mkdtempSync(join(dir, 'r57-m04l2-store-'));
  const path = join(work, 'reports.sqlite');
  const db = new DatabaseSync(path);
  db.exec(`CREATE TABLE reports (
    tenant TEXT NOT NULL, revision INTEGER NOT NULL, record TEXT NOT NULL,
    type INTEGER NOT NULL, report TEXT NOT NULL,
    PRIMARY KEY (tenant, revision, record, type))`);
  const insert = db.prepare('INSERT INTO reports VALUES (?, ?, ?, ?, ?)');
  const seen = new Set();
  for (const r of records) {
    const key = `${r.recordKey}\u0000${r.kind}`;
    assert.ok(!seen.has(key), `duplicate record ${r.recordKey}/${r.kind}`);
    seen.add(key);
    insert.run(TENANT, REVISION, r.recordKey, r.kind, r.report);
  }
  db.close();
  return { path, work, rows: seen.size };
}

export function destroyReportStore(store) { rmSync(store.work, { recursive: true, force: true }); }

export function fileSha256(path) {
  return createHash('sha256').update(readFileSync(path)).digest('hex');
}

// Faithful subset of SQLiteDatabaseElement.select: parameterized scalars,
// explicit limit, LIMIT thrown when the cap is reached, no multi-statement text.
export function selectWithLimit(db, sql, parameters, limit) {
  if (typeof sql !== 'string' || sql.length === 0 || sql.includes(';') || sql.includes('\u0000')) {
    throw new ReportStoreError('INVALID_INPUT', 'statement');
  }
  if (!Number.isSafeInteger(limit) || limit < 0) throw new ReportStoreError('INVALID_INPUT', 'select');
  const values = [...parameters];
  for (const v of values) {
    if (typeof v === 'string' && v.includes('\u0000')) throw new ReportStoreError('INVALID_INPUT', 'statement');
  }
  const rows = db.prepare(sql).all(...values);
  const capped = [];
  for (const row of rows) {
    capped.push(row);
    if (capped.length >= limit) throw new ReportStoreError('LIMIT', 'select');
  }
  return capped;
}

// Read-only selector over the isolated store. Actual returned report only:
// the result object carries exactly {found, report} and nothing else.
export function openReportSelector(store, { tenant = TENANT, revision = REVISION } = {}) {
  const db = new DatabaseSync(store.path, { readOnly: true });
  let callCount = 0;
  const selectReport = ({ record, type }) => {
    if (typeof record !== 'string' || record.length === 0) throw new ReportStoreError('INVALID_INPUT', 'record');
    if (!Number.isSafeInteger(type) || type <= 0) throw new ReportStoreError('INVALID_INPUT', 'type');
    callCount += 1;
    const rows = selectWithLimit(
      db,
      'SELECT report FROM reports WHERE tenant = ? AND revision = ? AND record = ? AND type = ?',
      [tenant, revision, record, type], 2);
    return rows.length === 1
      ? { found: true, report: rows[0].report }
      : { found: false, report: null };
  };
  return {
    selectReport,
    stats: { get calls() { return callCount; } },
    close: () => db.close(),
  };
}
