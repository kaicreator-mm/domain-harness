// TS reference scenarios for B05 (standard-sqlite.ts, Issue #1963).
//
// Every scenario `run(api, args, ctx)` returns a plain, JSON/TV-representable projection.
// Raw driver/Error values, SQLiteDatabaseElement instances and functions are never returned
// directly: errors go through `projErr` (which checks own enumerable keys, optional field
// presence, trusted-looking fields and sanitized `cause`) and return values through `projVal`
// (`undefined` becomes `{"$undef": true}`).
//
// Temporary database files live in a fresh OS temp directory per case, referenced in inputs by
// `{"$tmp": "<relative name>"}` placeholders so absolute paths never enter records. Every handle
// (SDK or raw driver) is closed in `finally`, and the directory is removed (on Windows an unclosed
// handle makes removal fail, so cleanup itself is a leak check).

import { mkdtempSync, readFileSync, writeFileSync, rmSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, basename } from 'node:path';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';
import { encode } from '../../../validation/oracle/ts/tagged.mjs';

const sdkRootRaw = process.env.DH_B05_SDK_ROOT;
if (!sdkRootRaw) throw new Error('DH_B05_SDK_ROOT env is required to locate the fixed TS build');
const sdkRoot = sdkRootRaw.replace(/^\/([a-zA-Z])\/(.*)$/u, '$1:/$2');
const pkgDir = join(sdkRoot, 'packages', 'domain-harness');
const requireFromSdk = createRequire(pathToFileURL(join(pkgDir, 'package.json')).href);
const { DatabaseSync } = requireFromSdk('@photostructure/sqlite');

const DURABLE_APP_ID = 0x44484c31;

// ---------------------------------------------------------------- projections

function isPlainObj(v) {
  if (v === null || typeof v !== 'object') return false;
  const proto = Object.getPrototypeOf(v);
  return proto === Object.prototype || proto === null;
}

function projVal(v) {
  if (v === undefined) return { $undef: true };
  if (v === null) return null;
  const t = typeof v;
  if (t === 'number' || t === 'string' || t === 'boolean') return v;
  if (t === 'bigint') return `bigint:${v.toString()}`;
  if (v instanceof Uint8Array) return v;
  if (Array.isArray(v)) return v.map(projVal);
  if (t === 'object' && isPlainObj(v)) {
    const out = {};
    for (const k of Object.keys(v)) out[k] = projVal(v[k]);
    return out;
  }
  if (t === 'function') return { $function: true };
  return { $otherType: t };
}

function hasOwn(o, k) {
  return Object.prototype.hasOwnProperty.call(o, k);
}

function projErr(e, ErrClass) {
  if (e === null || (typeof e !== 'object' && typeof e !== 'function')) {
    return { kind: 'primitive', value: projVal(e) };
  }
  const isSqlite = e instanceof ErrClass;
  if (isSqlite) {
    const out = {
      kind: 'sqlite-error',
      name: e.name,
      message: e.message,
      ownKeysNoName: Object.keys(e).filter(k => k !== 'name'),
      code: projVal(e.code),
      stage: projVal(e.stage),
      primaryCode: projVal(e.primaryCode),
      rollbackCode: projVal(e.rollbackCode),
      hasPrimaryOwn: hasOwn(e, 'primaryCode'),
      hasRollbackOwn: hasOwn(e, 'rollbackCode'),
    };
    const c = e.cause;
    out.cause = (c === undefined || c === null) ? null : {
      isSqlite: c instanceof ErrClass,
      name: c instanceof ErrClass ? c.name : (c && c.__biz === true ? c.name : null),
      message: c instanceof ErrClass ? c.message : (c && c.__biz === true ? c.message : null),
      code: c instanceof ErrClass ? projVal(c.code) : null,
      stage: c instanceof ErrClass ? projVal(c.stage) : null,
      innerCauseUndef: c.cause === undefined,
    };
    return out;
  }
  if (e && e.__biz === true) {
    return {
      kind: 'business-error',
      name: e.name,
      message: e.message,
      bizTag: e.bizTag,
      ownKeysNoName: Object.keys(e).filter(k => k !== 'name'),
      isSqlite: false,
    };
  }
  return {
    kind: 'native-error',
    isSqlite: false,
    isTypeError: e instanceof TypeError,
    // Engine-specific native messages (V8 vs CPython) are not compared verbatim.
    isErrorName: e.name === 'Error' || e.name === 'TypeError' || e.name === 'RangeError' ? e.name : 'other',
  };
}

function makeAttempt(ErrClass, dir, secrets) {
  return function attempt(fn) {
    try {
      return { ok: true, value: projVal(fn()) };
    } catch (e) {
      const out = { ok: false, err: projErr(e, ErrClass) };
      if (e instanceof ErrClass) {
        const needles = [basename(dir), ...secrets].filter(s => typeof s === 'string' && s.length > 0);
        const views = {
          str: String(e),
          message: String(e.message),
          stack: String(e.stack ?? ''),
          cause: e.cause === undefined || e.cause === null ? '' : `${String(e.cause)} ${String(e.cause.stack ?? '')}`,
        };
        out.leaks = Object.keys(views).filter(v => needles.some(n => views[v].includes(n)));
      } else {
        out.leaks = null;
      }
      return out;
    }
  };
}

class BizError extends Error {
  constructor(message, tag) {
    super(message);
    Object.defineProperty(this, '__biz', { value: true, enumerable: false });
    Object.defineProperty(this, 'bizTag', { value: tag, enumerable: false, writable: true });
  }
}

// ---------------------------------------------------------------- handle tracking & setup

function tracker() {
  const handles = [];
  return {
    track(h) { handles.push(h); return h; },
    closeAll() {
      for (let i = handles.length - 1; i >= 0; i -= 1) {
        try { handles[i].close(); } catch { /* best-effort teardown */ }
      }
    },
  };
}

function openDb(api, path, options, trk) {
  const db = options === undefined
    ? new api.SQLiteDatabaseElement(path)
    : new api.SQLiteDatabaseElement(path, options);
  trk.track(db);
  return db;
}

function openRaw(path, opts, trk) {
  const raw = opts ? new DatabaseSync(path, opts) : new DatabaseSync(path);
  trk.track(raw);
  return raw;
}

function initResource(db) {
  db.transaction(tx => {
    tx.run('CREATE TABLE resource (id INTEGER PRIMARY KEY, version INTEGER NOT NULL, label TEXT UNIQUE)', []);
    tx.run('INSERT INTO resource VALUES (?, ?, ?)', [1, 0, 'original']);
  });
}

function resourceSnapshot(db) {
  return {
    version: db.select('SELECT version FROM resource WHERE id=?', [1], 1).map(r => r.version),
    rows: db.select('SELECT id FROM resource ORDER BY id', [], 10).map(r => r.id),
  };
}

function withDir(fn) {
  const dir = mkdtempSync(join(tmpdir(), 'dh-b05-case-'));
  try {
    return fn(dir);
  } finally {
    rmSync(dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 20 });
  }
}

// Run a single statement on a freshly initialized DB and report outcome + DB intactness.
function runStatementProbe(api, modePath, sql, params, limit, secrets = []) {
  return withDir(dir => {
    const trk = tracker();
    const ErrClass = api.SQLiteDatabaseError;
    try {
      const db = openDb(api, ':memory:', undefined, trk);
      initResource(db);
      const attempt = makeAttempt(ErrClass, dir, secrets);
      const runOne = () => {
        if (modePath === 'select') return db.select(sql, params, limit);
        if (modePath === 'tx.run') return db.transaction(tx => tx.run(sql, params));
        if (modePath === 'tx.get') return db.transaction(tx => tx.get(sql, params));
        if (modePath === 'get') return db.transaction(tx => tx.get(sql, params));
        throw new Error(`unknown modePath ${modePath}`);
      };
      const result = attempt(runOne);
      let after = null;
      if (modePath === 'select' || sql === '-- only comment' || sql === '/* only */' || true) {
        after = attempt(() => {
          const snap = resourceSnapshot(db);
          // Also verify authorizer mode returned to idle and explicit tx works.
          const txOk = db.transaction(tx => tx.run('UPDATE resource SET label=label WHERE id=?', [1]).changes);
          return { snap, txChanges: txOk };
        });
      }
      db.close();
      return { result, after };
    } finally {
      trk.closeAll();
    }
  });
}

// ---------------------------------------------------------------- control fault injection (test-only temp copy)

let faultModulePromise = null;

async function loadFaultModule() {
  if (!faultModulePromise) {
    faultModulePromise = (async () => {
      const distDir = join(pkgDir, 'dist');
      const original = readFileSync(join(distDir, 'standard-sqlite.js'), 'utf8');
      const marker = 'this.#db.exec(sql)';
      if (original.split(marker).length - 1 !== 1) throw new Error('CONTROL_SITE_COUNT');
      const sqliteEsmUrl = pathToFileURL(requireFromSdk.resolve('@photostructure/sqlite/package.json')).href
        .replace(/\/package\.json$/u, '/dist/index.mjs');
      const durableUrl = pathToFileURL(join(distDir, 'durable-contract.js')).href;
      const body = original
        .replace("from '@photostructure/sqlite'", `from '${sqliteEsmUrl}'`)
        .replace("from './durable-contract.js'", `from '${durableUrl}'`)
        .replace(marker, 'runSqliteControl(this.#db, sql)');
      const instrumented = [
        '// TEST-ONLY instrumented copy in OS temp dir; generated per recording process.',
        'const sqliteControlHooks = { runner: null };',
        'function runSqliteControl(db, sql) {',
        '    const runner = sqliteControlHooks.runner;',
        '    if (runner)',
        '        return runner(db, sql);',
        '    db.exec(sql);',
        '}',
        'export { sqliteControlHooks };',
        '',
      ].join('\n');
      const folder = mkdtempSync(join(tmpdir(), 'dh-b05-instr-'));
      const file = join(folder, 'standard-sqlite.mjs');
      writeFileSync(file, body + instrumented, 'utf8');
      const cleanup = () => {
        try { rmSync(folder, { recursive: true, force: true }); } catch { /* ignore */ }
      };
      process.once('exit', cleanup);
      const mod = await import(pathToFileURL(file).href);
      return { mod, folder };
    })();
  }
  return faultModulePromise;
}

async function runFaultScenario(spec, args, ctx) {
  // Route fault scenarios through the test-only temp module so control hooks live outside shipped code.
  const { mod, folder } = await loadFaultModule();
  const api = {
    SQLiteDatabaseElement: mod.SQLiteDatabaseElement,
    SQLiteDatabaseError: mod.SQLiteDatabaseError,
    sqliteControlHooks: mod.sqliteControlHooks,
  };
  try {
    return FAULT_RUNNERS[spec](api, args, ctx);
  } finally {
    api.sqliteControlHooks.runner = null;
    if (existsSync(folder)) { /* keep folder until process exit so parallel-free sequential cases reuse module */ }
  }
}

// ---------------------------------------------------------------- regular runners

const RUNNERS = {
  'ctor-open'(api, args, ctx) {
    const [pathSpec, options] = args;
    return withDir(dir => {
      const trk = tracker();
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, []);
      try {
        const path = pathSpec && typeof pathSpec === 'object' && '$tmp' in pathSpec
          ? join(dir, pathSpec.$tmp) : pathSpec;
        let db = null;
        const opened = attempt(() => {
          db = openDb(api, path, options, trk);
          return 'opened';
        });
        if (!opened.ok) return { open: opened };
        const probe = attempt(() => db.select('SELECT 1 AS v', [], 1));
        const closedOnce = attempt(() => { db.close(); return db.close(); });
        const afterCloseSelect = attempt(() => db.select('SELECT 1', [], 1));
        const afterCloseTx = attempt(() => db.transaction(tx => 1));
        const afterCloseClose = attempt(() => db.close());
        return { open: opened, probe, closedOnce, afterCloseSelect, afterCloseTx, afterCloseClose };
      } finally {
        trk.closeAll();
      }
    });
  },

  'open-special'(api, args, ctx) {
    const [variant] = args;
    return withDir(dir => {
      const trk = tracker();
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, ['SECRET_PATH_TOKEN']);
      const file = join(dir, 'special.sqlite');
      const out = {};
      try {
        if (variant === 'missing-dir') {
          return attempt(() => openDb(api, join(dir, 'missing-subdir', 'secret.sqlite'), undefined, trk));
        }
        if (variant === 'ro-missing') {
          return attempt(() => openDb(api, join(dir, 'missing.sqlite'), { readOnly: true }, trk));
        }
        if (variant === 'garbage-file') {
          writeFileSync(file, 'THIS IS NOT A SQLITE DATABASE FILE - SECRET_PATH_TOKEN 0123456789abcdef'.repeat(8), 'utf8');
          return attempt(() => openDb(api, file, undefined, trk));
        }
        // Prepare existing non-durable file with resource table.
        const seed = openDb(api, file, undefined, trk);
        initResource(seed);
        if (variant === 'ro-existing') {
          seed.close();
          const ro = openDb(api, file, { readOnly: true }, trk);
          out.select = attempt(() => ro.select('SELECT version FROM resource WHERE id=1', [], 1));
          out.txUpdate = attempt(() => ro.transaction(tx => tx.run('UPDATE resource SET version=99 WHERE id=1', [])));
          out.txBeginOnly = attempt(() => ro.transaction(tx => tx.get('SELECT version FROM resource WHERE id=1', [])));
          out.selectUpdate = attempt(() => ro.select('UPDATE resource SET version=99 WHERE id=1 RETURNING version', [], 1));
          out.snap = attempt(() => resourceSnapshot(ro));
          ro.close();
          return out;
        }
        if (variant === 'nul-path') {
          return attempt(() => openDb(api, 'nonexistent\0name.sqlite', undefined, trk));
        }
        throw new Error(`unknown open-special variant ${variant}`);
      } finally {
        trk.closeAll();
      }
    });
  },

  scalar(api, args, ctx) {
    const [val] = args;
    return withDir(dir => {
      const trk = tracker();
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, []);
      try {
        const db = openDb(api, ':memory:', undefined, trk);
        const qValType = attempt(() => db.select('SELECT ? AS v, typeof(?) AS t', [val, val], 2));
        const qTypeOnly = attempt(() => db.select('SELECT typeof(?) AS t', [val], 2));
        // Create untyped table (BLOB affinity: no conversion) and check parameter equality.
        const untyped = attempt(() => {
          db.transaction(tx => tx.run('CREATE TABLE untyped (x)', []));
          const runRes = db.transaction(tx => tx.run('INSERT INTO untyped VALUES (?)', [val]));
          const rows = db.select('SELECT x, typeof(x) AS t FROM untyped', [], 2);
          const byParam = db.select('SELECT x FROM untyped WHERE x = ?', [val], 2);
          return { runRes, rows, byParamCount: byParam.length };
        });
        db.close();
        return { qValType, qTypeOnly, untyped };
      } finally {
        trk.closeAll();
      }
    });
  },

  'literal-select'(api, args, ctx) {
    const [sql, params = [], limit = 10] = args;
    return withDir(dir => {
      const trk = tracker();
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, []);
      try {
        const db = openDb(api, ':memory:', undefined, trk);
        const result = attempt(() => db.select(sql, params, limit));
        const txGet = attempt(() => db.transaction(tx => tx.get(sql, params)));
        db.close();
        return { result, txGet };
      } finally {
        trk.closeAll();
      }
    });
  },

  'select-limit'(api, args, ctx) {
    const [limit] = args;
    return runStatementProbe(api, 'select', 'SELECT id FROM resource ORDER BY id', [], limit);
  },

  'statement-guard'(api, args, ctx) {
    const [modePath, sql, params, limit = 5] = args;
    return runStatementProbe(api, modePath, sql, params, limit);
  },

  authorizer(api, args, ctx) {
    const [modePath, sql] = args;
    return runStatementProbe(api, modePath, sql, [], 10);
  },

  'param-read-once'(api, args, ctx) {
    return withDir(dir => {
      const trk = tracker();
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, []);
      try {
        const db = openDb(api, ':memory:', undefined, trk);
        let reads = 0;
        const changing = [];
        Object.defineProperty(changing, 0, {
          get() { reads += 1; return reads === 1 ? 'first' : 'a\0b'; },
        });
        const result = attempt(() => db.select('SELECT ? AS v', changing, 1));
        db.close();
        return { result, reads };
      } finally {
        trk.closeAll();
      }
    });
  },

  'fk-default'(api, args, ctx) {
    return withDir(dir => {
      const trk = tracker();
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, []);
      try {
        const db = openDb(api, ':memory:', undefined, trk);
        const create = attempt(() => db.transaction(tx => {
          tx.run('CREATE TABLE parent (id INTEGER PRIMARY KEY)', []);
          tx.run('CREATE TABLE child (pid INTEGER NOT NULL REFERENCES parent(id), v TEXT UNIQUE)', []);
          return 'created';
        }));
        const insertParent = attempt(() => db.transaction(tx => tx.run('INSERT INTO parent VALUES (?)', [1])).changes);
        const validChild = attempt(() => db.transaction(tx => tx.run('INSERT INTO child VALUES (?, ?)', [1, 'a'])).changes);
        const orphan = attempt(() => db.transaction(tx => tx.run('INSERT INTO child VALUES (?, ?)', [999, 'b'])).changes);
        const uniqueDup = attempt(() => db.transaction(tx => tx.run("INSERT INTO child VALUES (1, 'a')", [])).changes);
        const notNull = attempt(() => db.transaction(tx => tx.run('INSERT INTO child (pid, v) VALUES (NULL, ?)', ['c'])).changes);
        // Explicit foreign_keys pragma is rejected in statements, allowed internally only in control.
        const pragmaFk = attempt(() => db.select('PRAGMA foreign_keys', [], 1));
        db.close();
        return { create, insertParent, validChild, orphan, uniqueDup, notNull, pragmaFk };
      } finally {
        trk.closeAll();
      }
    });
  },

  'tx-value-returns'(api, args, ctx) {
    const [val] = args;
    return withDir(dir => {
      const trk = tracker();
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, []);
      try {
        const db = openDb(api, ':memory:', undefined, trk);
        const result = attempt(() => db.transaction(() => val));
        db.close();
        return result;
      } finally {
        trk.closeAll();
      }
    });
  },

  'tx-run-get-shapes'(api, args, ctx) {
    return withDir(dir => {
      const trk = tracker();
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, []);
      try {
        const db = openDb(api, ':memory:', undefined, trk);
        const out = {};
        out.seq = attempt(() => {
          return db.transaction(tx => {
            const steps = [];
            steps.push({ k: 'create', r: tx.run('CREATE TABLE t (id INTEGER PRIMARY KEY, v INTEGER)', []) });
            steps.push({ k: 'ins1', r: tx.run('INSERT INTO t (v) VALUES (?)', [10]) });
            steps.push({ k: 'create2AfterInsert', r: tx.run('CREATE TABLE t2 (id INTEGER)', []) });
            steps.push({ k: 'insMany', r: tx.run('INSERT INTO t (v) VALUES (?), (?), (?)', [20, 30, 40]) });
            steps.push({ k: 'updNone', r: tx.run('UPDATE t SET v=? WHERE id=?', [99, 999]) });
            steps.push({ k: 'updAll', r: tx.run('UPDATE t SET v=v+1 WHERE v >= ?', [10]) });
            steps.push({ k: 'insertIgnore', r: tx.run('INSERT OR IGNORE INTO t (id, v) VALUES (?, ?)', [1, 777]) });
            steps.push({ k: 'runReturning', r: tx.run('INSERT INTO t (v) VALUES (?) RETURNING id', [50]) });
            steps.push({ k: 'runSelect', r: tx.run('SELECT * FROM t', []) });
            steps.push({ k: 'getOne', r: tx.get('SELECT v FROM t WHERE id=?', [1]) });
            steps.push({ k: 'getMissing', r: tx.get('SELECT v FROM t WHERE id=?', [999]) });
            steps.push({ k: 'getFirstOfMany', r: tx.get('SELECT id FROM t ORDER BY id', []) });
            return steps.map(s => ({ k: s.k, r: projVal(s.r) }));
          });
        });
        // tx.get with RETURNING large integer or multiple rows inside read mode is AUTH denied for INSERT; SELECT multi-row works:
        out.txGetNullRow = attempt(() => db.transaction(tx => tx.get('SELECT NULL AS a, 1 AS b WHERE 0', [])));
        db.close();
        return out;
      } finally {
        trk.closeAll();
      }
    });
  },

  'tx-active-stale'(api, args, ctx) {
    return withDir(dir => {
      const trk = tracker();
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, []);
      try {
        const db = openDb(api, ':memory:', undefined, trk);
        initResource(db);
        const inside = [];
        const stale = db.transaction(tx => {
          inside.push(tx.active);
          return tx;
        });
        const afterCommitActive = stale.active;
        const staleRunAfterCommit = attempt(() => stale.run('UPDATE resource SET version=99 WHERE id=1', []));
        const staleGetAfterCommit = attempt(() => stale.get('SELECT 1 AS v', []));

        const orig2 = new BizError('identity rollback', 'RB2');
        let stale2 = null;
        let same2 = false;
        let rbErrProj = null;
        try {
          db.transaction(tx => { stale2 = tx; tx.run('UPDATE resource SET version=7 WHERE id=1', []); throw orig2; });
        } catch (e) { same2 = e === orig2; rbErrProj = projErr(e, api.SQLiteDatabaseError); }
        const stale2ActiveAfterRollback = stale2.active;
        const stale2RunAfterRollback = attempt(() => stale2.get('SELECT version FROM resource WHERE id=1', []));
        const afterRollbackVersion = db.select('SELECT version FROM resource WHERE id=?', [1], 1)[0].version;

        db.close();
        const staleActiveAfterClose = stale.active;
        const staleRunAfterClose = attempt(() => stale.run('UPDATE resource SET version=1', []));
        return {
          inside, afterCommitActive, staleRunAfterCommit, staleGetAfterCommit,
          rbSameIdentity: same2, rbErrProj, stale2ActiveAfterRollback, stale2RunAfterRollback,
          afterRollbackVersion, staleActiveAfterClose, staleRunAfterClose,
        };
      } finally {
        trk.closeAll();
      }
    });
  },

  'tx-business-throw'(api, args, ctx) {
    const [kind] = args;
    return withDir(dir => {
      const trk = tracker();
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, ['SECRET_BIZ_TOKEN']);
      try {
        const db = openDb(api, ':memory:', undefined, trk);
        initResource(db);
        const secretMsg = 'business secret at SECRET_BIZ_TOKEN in UPDATE resource';
        let orig = null;
        let expectedInner = null;
        const work = tx => {
          tx.run('UPDATE resource SET version=42 WHERE id=1', []);
          if (kind === 'plain-error') {
            orig = new BizError(secretMsg, 'PLAIN_BIZ');
            throw orig;
          }
          if (kind === 'public-sqlite-error') {
            orig = new api.SQLiteDatabaseError('CONSTRAINT', 'business-stage', { primaryCode: 'BUSY' });
            throw orig;
          }
          // mutated-sdk-error: catch a real SDK error, mutate its public fields, rethrow that same object.
          let inner = null;
          try {
            tx.run("INSERT INTO resource VALUES (1, 1, 'other')", []); // UNIQUE violation on id=1
          } catch (e) {
            inner = e;
          }
          expectedInner = inner;
          inner.code = 'MUTATED_CODE';
          inner.stage = 'MUTATED_STAGE';
          inner.message = 'MUTATED_MESSAGE';
          throw inner;
        };
        let caught = null;
        let didThrow = false;
        let returned;
        try { returned = db.transaction(work); } catch (e) { didThrow = true; caught = e; }
        const outcome = didThrow ? attempt(() => { throw caught; }) : { ok: true, value: projVal(returned) };
        const sameIdentity = kind === 'mutated-sdk-error' ? (didThrow && caught === expectedInner) : (didThrow && caught === orig);
        const after = attempt(() => resourceSnapshot(db));
        const usableAfter = attempt(() => db.transaction(tx => tx.run('UPDATE resource SET version=version+1 WHERE id=?', [1]).changes));
        db.close();
        return { outcome, sameIdentity, after, usableAfter };
      } finally {
        trk.closeAll();
      }
    });
  },

  'tx-public-error-passthrough-getter'(api, args, ctx) {
    return withDir(dir => {
      const trk = tracker();
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, ['SECRET_PASSTHROUGH_SQL']);
      try {
        const db = openDb(api, ':memory:', undefined, trk);
        initResource(db);
        const own = new api.SQLiteDatabaseError('SQL', 'SECRET_PASSTHROUGH_SQL stage');
        const hostile = [];
        Object.defineProperty(hostile, 0, { get() { throw own; } });
        let caught = null;
        try {
          db.transaction(tx => { tx.run('UPDATE resource SET version=? WHERE id=1', hostile); return 1; });
        } catch (e) { caught = e; }
        db.close();
        return { same: caught === own, proj: projErr(caught, api.SQLiteDatabaseError) };
      } finally {
        trk.closeAll();
      }
    });
  },

  'tx-async-rejections'(api, args, ctx) {
    const [variant] = args;
    return withDir(dir => {
      const trk = tracker();
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, []);
      try {
        const db = openDb(api, ':memory:', undefined, trk);
        initResource(db);
        let entered = 0;
        let thenRead = 0;
        let work;
        if (variant === 'not-function-null') work = null;
        else if (variant === 'not-function-num') work = 42;
        else if (variant === 'not-function-obj') work = {};
        else if (variant === 'async-fn') work = async tx => { entered += 1; tx.run('UPDATE resource SET version=99 WHERE id=1', []); return 1; };
        else if (variant === 'promise-resolve') work = tx => { tx.run('UPDATE resource SET version=3 WHERE id=1', []); return Promise.resolve(123); };
        else if (variant === 'promise-reject') work = tx => { tx.run('UPDATE resource SET version=4 WHERE id=1', []); return Promise.reject(new BizError('rejected async', 'PRJ')); };
        else if (variant === 'then-getter-throws') {
          work = tx => {
            tx.run('UPDATE resource SET version=5 WHERE id=1', []);
            return { get then() { thenRead += 1; throw new Error('must not read then'); } };
          };
        } else if (variant === 'then-nonfn-prop') work = tx => { tx.run('UPDATE resource SET version=6 WHERE id=1', []); return { then: 123 }; };
        else if (variant === 'proxy-empty') {
          work = tx => { tx.run('UPDATE resource SET version=8 WHERE id=1', []); return new Proxy({}, {}); };
        } else if (variant === 'plain-object') work = tx => { tx.run('UPDATE resource SET version=7 WHERE id=1', []); return { ok: true, n: 7 }; };
        else if (variant === 'array-return') work = tx => { tx.run('UPDATE resource SET version=9 WHERE id=1', []); return [1, 'two', null]; };
        else throw new Error(`unknown async variant ${variant}`);
        const outcome = attempt(() => db.transaction(work));
        const after = attempt(() => resourceSnapshot(db));
        // Drain microtasks so a handled rejected Promise has settled cleanly; verify host survives.
        db.close();
        return { outcome, entered, thenRead, after };
      } finally {
        trk.closeAll();
      }
    });
  },

  'tx-reentrant-calls'(api, args, ctx) {
    return withDir(dir => {
      const trk = tracker();
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, []);
      try {
        const db = openDb(api, ':memory:', undefined, trk);
        initResource(db);
        const recorded = [];
        const txResult = attempt(() => db.transaction(tx => {
          recorded.push('txActive:' + String(tx.active));
          const r1 = attempt(() => db.select('SELECT 1', [], 1));
          const r2 = attempt(() => db.transaction(() => 0));
          const r3 = attempt(() => db.close());
          for (const r of [r1, r2, r3]) recorded.push(r.ok ? 'ALLOWED' : `${r.err.code}:${r.err.stage}`);
          const wr = tx.run('UPDATE resource SET version=version+1 WHERE id=?', [1]);
          recorded.push(`txRun:${wr.changes}`);
          recorded.push('txActiveEnd:' + String(tx.active));
          return 'committed';
        }));
        const snapAfter = attempt(() => resourceSnapshot(db));
        const closeFromIdle = attempt(() => db.close());
        db.close();
        return { txResult, recorded, snapAfter, closeFromIdle };
      } finally {
        trk.closeAll();
      }
    });
  },

  'tx-reentrant-param-getter'(api, args, ctx) {
    return withDir(dir => {
      const trk = tracker();
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, []);
      try {
        const db = openDb(api, ':memory:', undefined, trk);
        initResource(db);
        const recorded = [];
        const hostile = (reenter) => {
          const parameters = [];
          Object.defineProperty(parameters, 0, {
            get() {
              try { reenter(); recorded.push('ALLOWED'); } catch (error) {
                recorded.push(error instanceof api.SQLiteDatabaseError ? `${error.code}:${error.stage}` : 'OTHER');
              }
              return 1;
            },
          });
          return parameters;
        };
        const txOutcome = attempt(() => db.transaction(tx => {
          const g1 = tx.get('SELECT version FROM resource WHERE id=?', hostile(() => tx.run('UPDATE resource SET version=99 WHERE id=1', [])));
          const r2 = tx.run('UPDATE resource SET version=1 WHERE id=?', hostile(() => tx.get('SELECT version FROM resource WHERE id=?', [1])));
          const g3 = tx.get('SELECT version FROM resource WHERE id=?', hostile(() => db.select('SELECT 1', [], 1)));
          return { g1, r2, g3 };
        }));
        const outerSelect1 = attempt(() => db.select('SELECT id FROM resource WHERE id=?', hostile(() => db.transaction(tx => tx.run('DELETE FROM resource', []))), 1));
        const outerSelect2 = attempt(() => db.select('SELECT id FROM resource WHERE id=?', hostile(() => db.select('SELECT 1', [], 1)), 1));
        const outerSelect3 = attempt(() => db.select('SELECT id FROM resource WHERE id=?', hostile(() => db.close()), 1));
        const snap = attempt(() => resourceSnapshot(db));
        db.close();
        return { txOutcome, recorded, outerSelects: [outerSelect1, outerSelect2, outerSelect3], snap };
      } finally {
        trk.closeAll();
      }
    });
  },

  'tx-implicit-rollback'(api, args, ctx) {
    return withDir(dir => {
      const trk = tracker();
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, []);
      try {
        const db = openDb(api, ':memory:', undefined, trk);
        initResource(db);
        const innerCaught = [];
        let staleTx = null;
        const txOutcome = attempt(() => db.transaction(tx => {
          staleTx = tx;
          tx.run('UPDATE resource SET version=1 WHERE id=1', []);
          try {
            tx.run("INSERT OR ROLLBACK INTO resource VALUES (1, 0, 'duplicate')", []);
            innerCaught.push('unexpected-success');
          } catch (e) {
            innerCaught.push({ code: e.code, stage: e.stage, message: e.message, isSqlite: e instanceof api.SQLiteDatabaseError });
          }
          const activeAfter = tx.active;
          const staleRun = attempt(() => tx.run('UPDATE resource SET version=99 WHERE id=1', []));
          innerCaught.push({ activeAfter, staleRun });
          return 'callback-returned-normally';
        }));
        const snap = attempt(() => resourceSnapshot(db));
        const stillUsable = attempt(() => db.transaction(tx => tx.run('UPDATE resource SET version=11 WHERE id=1', []).changes));
        const snapAfter2 = attempt(() => resourceSnapshot(db));
        db.close();
        return { txOutcome, innerCaught, staleActiveAtEnd: staleTx.active, snap, stillUsable, snapAfter2 };
      } finally {
        trk.closeAll();
      }
    });
  },

  'tx-implicit-rollback-uncaught'(api, args, ctx) {
    return withDir(dir => {
      const trk = tracker();
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, []);
      try {
        const db = openDb(api, ':memory:', undefined, trk);
        initResource(db);
        let captured = null;
        const txOutcome = attempt(() => db.transaction(tx => {
          tx.run('UPDATE resource SET version=1 WHERE id=1', []);
          tx.run("INSERT OR ROLLBACK INTO resource VALUES (1, 0, 'duplicate')", []);
          return 'unreachable';
        }));
        // Re-run to capture raw caught object identity and stage:
        let caught = null;
        try {
          db.transaction(tx => {
            tx.run('UPDATE resource SET version=1 WHERE id=1', []);
            try { tx.run("INSERT OR ROLLBACK INTO resource VALUES (1, 0, 'duplicate')", []); }
            catch (e) { captured = e; throw e; }
          });
        } catch (e) { caught = e; }
        const snap = attempt(() => resourceSnapshot(db));
        db.close();
        return { txOutcome, sameObject: captured !== null && caught === captured, err: projErr(caught, api.SQLiteDatabaseError), snap };
      } finally {
        trk.closeAll();
      }
    });
  },

  'locks-cas'(api, args, ctx) {
    return withDir(dir => {
      const trk = tracker();
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, []);
      const file = join(dir, 'cas.sqlite');
      try {
        const first = openDb(api, file, { busyTimeoutMs: 0 }, trk);
        const second = openDb(api, file, { busyTimeoutMs: 0 }, trk);
        initResource(first);
        const sql = 'UPDATE resource SET version=version+1 WHERE id=? AND version=?';
        const innerBusy = [];
        const firstChanges = first.transaction(tx => {
          const r = tx.run(sql, [1, 0]);
          innerBusy.push(attempt(() => second.transaction(other => other.run(sql, [1, 0]))));
          innerBusy.push(attempt(() => second.select('SELECT version FROM resource WHERE id=1', [], 1)));
          return r.changes;
        });
        const secondChanges = second.transaction(tx => tx.run(sql, [1, 0]).changes);
        const vSecond = versionOf(second);
        first.close();
        second.close();
        // After closing both, reopen with non-zero busy timeout and confirm committed data only.
        const reopened = openDb(api, file, { busyTimeoutMs: 20 }, trk);
        const vReopened = versionOf(reopened);
        reopened.close();
        return { firstChanges, innerBusy, secondChanges, vSecond, vReopened };
      } finally {
        trk.closeAll();
      }
    });
  },

  'locks-commit-busy-reader'(api, args, ctx) {
    return withDir(dir => {
      const trk = tracker();
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, []);
      const file = join(dir, 'commit.sqlite');
      try {
        const db = openDb(api, file, { busyTimeoutMs: 0 }, trk);
        initResource(db);
        const reader = openRaw(file, undefined, trk);
        reader.exec('BEGIN');
        reader.prepare('SELECT version FROM resource').get();
        const blocked = attempt(() => db.transaction(tx => tx.run('UPDATE resource SET version=1 WHERE id=1', [])));
        const versionWhileBlocked = versionOf(db);
        const canSelectAfterSelfRollback = attempt(() => db.select('SELECT version FROM resource WHERE id=1', [], 1));
        reader.exec('ROLLBACK');
        reader.close();
        const afterReaderRelease = attempt(() => db.transaction(tx => tx.run('UPDATE resource SET version=1 WHERE id=1', []).changes));
        const versionAfter = versionOf(db);
        db.close();
        return { blocked, versionWhileBlocked, canSelectAfterSelfRollback, afterReaderRelease, versionAfter };
      } finally {
        trk.closeAll();
      }
    });
  },

  'locks-begin-busy-timeout'(api, args, ctx) {
    const [busyTimeoutMs] = args;
    return withDir(dir => {
      const trk = tracker();
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, []);
      const file = join(dir, 'bt.sqlite');
      try {
        const holder = openDb(api, file, undefined, trk);
        initResource(holder);
        const waiter = openDb(api, file, { busyTimeoutMs }, trk);
        let waitResult;
        const holderOut = holder.transaction(tx => {
          tx.run('UPDATE resource SET version=1 WHERE id=1', []);
          waitResult = attempt(() => waiter.transaction(tx2 => tx2.run('UPDATE resource SET version=2 WHERE id=1', [])));
          return 'held';
        });
        const afterHolderCommit = attempt(() => waiter.transaction(tx2 => tx2.run('UPDATE resource SET version=2 WHERE id=1', []).changes));
        const v = versionOf(waiter);
        holder.close();
        waiter.close();
        return { holderOut, waitResult, afterHolderCommit, v };
      } finally {
        trk.closeAll();
      }
    });
  },

  'durable-lifecycle'(api, args, ctx) {
    const [variant] = args;
    const dc = api.durableContract;
    return withDir(dir => {
      const trk = tracker();
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, []);
      const file = join(dir, 'durable.sqlite');
      const out = {};
      try {
        if (variant === 'create-and-reopen-file') {
          const db1 = openDb(api, file, dc.durableConnectionOptions('create-new', 50), trk);
          const rawCheck = openRaw(file, undefined, trk);
          out.pragmas1 = readPragmas(rawCheck);
          rawCheck.close();
          out.geometryInTx = attempt(() => db1.transaction(tx => {
            tx.run('CREATE TABLE t (v INTEGER)', []);
            tx.run('INSERT INTO t VALUES (1)', []);
            return dc.durableSQLiteGeometry(db1);
          }).then ? 'promise' : 'non-promise');
          out.geometryValues = attempt(() => {
            const g = db1.transaction(() => dc.durableSQLiteGeometry(db1));
            return { keys: Object.keys(g).sort(), pageSizePositive: Number.isSafeInteger(g.pageSize) && g.pageSize > 0, pageCountPositive: Number.isSafeInteger(g.pageCount) && g.pageCount >= 1 };
          });
          out.lengthOutside = attempt(() => dc.durableSQLiteLength(db1));
          out.lengthInside = attempt(() => db1.transaction(() => dc.durableSQLiteLength(db1)));
          out.busyInside = attempt(() => db1.transaction(() => dc.setDurableBusyTimeout(db1, 40)));
          out.geometryOutside = attempt(() => dc.durableSQLiteGeometry(db1));
          out.setBusy = attempt(() => { dc.setDurableBusyTimeout(db1, 123); return 'busy-set'; });
          out.dupRegister = attempt(() => dc.registerDurableConnection(db1, { length: () => 1, busy: () => {}, geometry: () => ({ pageSize: 1, pageCount: 1 }) }));
          db1.close();
          out.lengthAfterClose = attempt(() => dc.durableSQLiteLength(db1));
          out.geometryAfterClose = attempt(() => dc.durableSQLiteGeometry(db1));
          out.busyAfterClose = attempt(() => { dc.setDurableBusyTimeout(db1, 10); return 'ok'; });

          // Normal open blocked by persistent guard.
          out.normalOpenOnDurable = attempt(() => openDb(api, file, undefined, trk));
          out.normalRoOpenOnDurable = attempt(() => openDb(api, file, { readOnly: true }, trk));

          // Reopen known durable.
          const db2 = openDb(api, file, dc.durableConnectionOptions('open-known', 30), trk);
          out.reopenedSelect = attempt(() => db2.select('SELECT v FROM t', [], 5));
          db2.close();
          return out;
        }
        if (variant === 'memory-create') {
          const db = openDb(api, ':memory:', dc.durableConnectionOptions('create-new', 10), trk);
          const g = db.transaction(() => dc.durableSQLiteGeometry(db));
          out.ok = { pageSizePositive: g.pageSize > 0, pageCountNonNegative: g.pageCount >= 0 };
          out.journalViaRaw = attempt(() => {
            // PRAGMA via authorizer-denied select must fail AUTH; internal pragmaNumber already checked memory.
            return db.select('PRAGMA journal_mode', [], 1);
          });
          db.close();
          return out;
        }
        if (variant === 'open-known-wrong-app-id') {
          const plain = openDb(api, file, undefined, trk);
          plain.transaction(tx => tx.run('CREATE TABLE t (x INTEGER)', []));
          plain.close();
          out.openKnown = attempt(() => openDb(api, file, dc.durableConnectionOptions('open-known', 10), trk));
          out.openKnownMemory = attempt(() => openDb(api, ':memory:', dc.durableConnectionOptions('open-known', 10), trk));
          return out;
        }
        if (variant === 'create-new-nonempty') {
          const plain = openDb(api, file, undefined, trk);
          plain.transaction(tx => tx.run('CREATE TABLE t (x INTEGER)', []));
          plain.close();
          out.createNewOnTable = attempt(() => openDb(api, file, dc.durableConnectionOptions('create-new', 10), trk));
          // application_id non-zero on empty schema:
          const raw = openRaw(file, undefined, trk);
          raw.exec('DROP TABLE t');
          raw.exec(`PRAGMA application_id=${DURABLE_APP_ID - 1}`);
          raw.close();
          out.createNewOnNonZeroAppId = attempt(() => openDb(api, file, dc.durableConnectionOptions('create-new', 10), trk));
          // Handle closure check: after failed durable opens the file can be reopened raw and modified/deleted.
          const raw2 = openRaw(file, undefined, trk);
          out.rawReopenAfterFailures = attempt(() => { raw2.exec('CREATE TABLE ok (a INTEGER)'); return 'ok'; });
          raw2.close();
          return out;
        }
        if (variant === 'open-known-non-wal-journal') {
          const raw = openRaw(file, undefined, trk);
          raw.exec(`PRAGMA application_id=${DURABLE_APP_ID}`);
          raw.exec('CREATE TABLE t (a INTEGER)');
          raw.exec('PRAGMA journal_mode=DELETE');
          raw.close();
          out.openKnownNonWal = attempt(() => openDb(api, file, dc.durableConnectionOptions('open-known', 10), trk));
          out.normalOpen = attempt(() => openDb(api, file, undefined, trk));
          return out;
        }
        if (variant === 'normal-app-id-neighbor') {
          for (const id of [12345, DURABLE_APP_ID - 1, DURABLE_APP_ID + 1]) {
            const f = join(dir, `app-${id}.sqlite`);
            const raw = openRaw(f, undefined, trk);
            raw.exec(`PRAGMA application_id=${id}`);
            raw.close();
            const db = openDb(api, f, undefined, trk);
            out[`id_${id}`] = attempt(() => db.select('SELECT 1 AS v', [], 1));
            db.close();
          }
          return out;
        }
        if (variant === 'one-time-options') {
          const opts = dc.durableConnectionOptions('create-new', 15);
          const frozen = Object.isFrozen(opts);
          const db1 = openDb(api, ':memory:', opts, trk);
          // Second use of the SAME options object: marker already consumed -> plain normal open!
          const db2 = openDb(api, ':memory:', opts, trk);
          out.frozen = frozen;
          out.db1Length = attempt(() => dc.durableSQLiteLength(db1));
          out.db2Length = attempt(() => dc.durableSQLiteLength(db2));
          db1.close();
          db2.close();
          // Marker consumed even when constructor fails validation:
          const tooBig = dc.durableConnectionOptions('create-new', 0x80000000);
          out.tooBigFirst = attempt(() => openDb(api, ':memory:', tooBig, trk));
          out.tooBigSecondAfterConsume = attempt(() => openDb(api, ':memory:', tooBig, trk)); // now normal open -> still busyTimeout > 60000 -> INVALID_INPUT
          const badPathOpts = dc.durableConnectionOptions('create-new', 10);
          out.badPathConsume1 = attempt(() => openDb(api, '', badPathOpts, trk));
          // Now options object is plain (no marker), path ':memory:' should open as non-durable:
          out.afterConsumeNoMarker = attempt(() => {
            const db = openDb(api, ':memory:', badPathOpts, trk);
            try { return dc.durableSQLiteLength(db); } catch (e) { return projErr(e, api.SQLiteDatabaseError); }
            finally { db.close(); }
          });
          return out;
        }
        if (variant === 'busy-timeout-bounds') {
          for (const ms of [0, -1, 1.5, NaN, 0x80000000, '10', null]) {
            const db = openDb(api, ':memory:', dc.durableConnectionOptions('create-new', 5), trk);
            out[`ms_${String(ms)}_${typeof ms}`] = attempt(() => { dc.setDurableBusyTimeout(db, ms); return 'set'; });
            out[`after_${String(ms)}_${typeof ms}`] = attempt(() => db.select('SELECT 1 AS v', [], 1));
            db.close();
          }
          out.durableMaxAllowed = attempt(() => {
            const db = openDb(api, ':memory:', dc.durableConnectionOptions('create-new', 0x7fffffff), trk);
            db.close();
            return 'opened-max';
          });
          out.durableOverMax = attempt(() => openDb(api, ':memory:', dc.durableConnectionOptions('create-new', 0x80000000), trk));
          return out;
        }
        if (variant === 'durable-options-clone-loses-marker') {
          const seed = openDb(api, file, dc.durableConnectionOptions('create-new', 5), trk);
          seed.close();
          // Cloning durable options into a new plain object loses the WeakMap request marker:
          const clonedOpts = { ...dc.durableConnectionOptions('open-known', 5) };
          out.cloneOnDurableFile = attempt(() => openDb(api, file, clonedOpts, trk));
          out.cloneOnMemory = attempt(() => { const d = openDb(api, ':memory:', clonedOpts, trk); d.close(); return 'opened'; });
          return out;
        }
        throw new Error(`unknown durable variant ${variant}`);
      } finally {
        trk.closeAll();
      }
    });
  },
};

function versionOf(db) {
  return db.select('SELECT version FROM resource WHERE id=1', [], 1)[0].version;
}

function readPragmas(raw) {
  const one = sql => {
    const s = raw.prepare(sql);
    try { return s.get(); } finally { s.close(); }
  };
  // Only file-persistent pragmas are read on the independent raw connection (synchronous / temp_store
  // are per-connection settings whose defaults differ across drivers; initializeDurableConnection
  // already verified them on the durable connection itself before open succeeded).
  return {
    applicationId: one('PRAGMA application_id').application_id,
    journalMode: one('PRAGMA journal_mode').journal_mode,
  };
}

// ---------------------------------------------------------------- fault scenario runners (CONTROLLED_FAULT_INJECTION)

function injectedError(code, sentinels, fields) {
  const err = new Error(`driver failed at ${sentinels.path} for ${sentinels.sql} (${sentinels.token})`);
  err.path = sentinels.path;
  return Object.assign(err, fields ?? { sqliteCode: code, errcode: code, sqliteExtendedCode: code });
}

const FAULT_RUNNERS = {
  'classify'(api, args, ctx) {
    const [fields] = args;
    return withDir(dir => {
      const trk = tracker();
      const secrets = ['SECRET_'];
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, secrets);
      const file = join(dir, 'fault.sqlite');
      const sentinels = { path: join(dir, 'SECRET_SENTINEL_PATH'), sql: 'SECRET_SQL_B05', token: 'SECRET_TOKEN_B05' };
      const sentPath = sentinels.path;
      void sentPath;
      try {
        const db = openDb(api, file, undefined, trk);
        initResource(db);
        api.sqliteControlHooks.runner = (target, sql) => {
          if (sql === 'BEGIN IMMEDIATE') {
            const e = injectedError(0, { path: sentinels.path, sql: sentinels.sql, token: sentinels.token }, fields);
            e.message = `driver failed at ${sentinels.path} for ${sentinels.sql} (${sentinels.token})`;
            throw e;
          }
          target.exec(sql);
        };
        const outcome = attempt(() => db.transaction(tx => tx.run('UPDATE resource SET version=1 WHERE id=1', [])));
        api.sqliteControlHooks.runner = null;
        const usable = attempt(() => db.transaction(tx => tx.run('UPDATE resource SET version=1 WHERE id=1', []).changes));
        const v = versionOf(db);
        db.close();
        return { outcome, usable, v };
      } finally {
        api.sqliteControlHooks.runner = null;
        trk.closeAll();
      }
    });
  },

  'commit-unknown'(api, args, ctx) {
    const [publicErrorMode] = args;
    return withDir(dir => {
      const trk = tracker();
      const secrets = ['SECRET_'];
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, secrets);
      const file = join(dir, 'fault.sqlite');
      const sentinels = { path: join(dir, 'SECRET_SENTINEL_PATH'), sql: 'SECRET_SQL_B05', token: 'SECRET_TOKEN_B05' };
      try {
        const db = openDb(api, file, undefined, trk);
        initResource(db);
        let commitCalls = 0;
        let stale = null;
        api.sqliteControlHooks.runner = (target, sql) => {
          if (sql === 'COMMIT') {
            commitCalls += 1;
            target.exec(sql); // real commit happens!
            if (publicErrorMode) {
              throw new api.SQLiteDatabaseError('SQL', `SECRET_COMMIT ${sentinels.path}`, {}, { cause: injectedError(5, sentinels) });
            }
            throw injectedError(10, sentinels);
          }
          target.exec(sql);
        };
        const outcome = attempt(() => db.transaction(tx => { stale = tx; return tx.run('UPDATE resource SET version=version+1 WHERE id=1', []).changes; }));
        api.sqliteControlHooks.runner = null;
        const afterSelect = attempt(() => db.select('SELECT 1', [], 1));
        const afterTx = attempt(() => db.transaction(() => 0));
        const staleActive = stale ? stale.active : null;
        const staleRun = stale ? attempt(() => stale.run('UPDATE resource SET version=99 WHERE id=1', [])) : null;
        const staleGet = stale ? attempt(() => stale.get('SELECT 1', [])) : null;
        const close1 = attempt(() => db.close());
        const close2 = attempt(() => db.close());
        // Independent read-back after close (no retry, committed once).
        const raw = openRaw(file, undefined, trk);
        const s = raw.prepare('SELECT version FROM resource WHERE id=1');
        const diskVersion = s.get().version;
        s.close();
        raw.close();
        return { commitCalls, outcome, afterSelect, afterTx, staleActive, staleRun, staleGet, close1, close2, diskVersion };
      } finally {
        api.sqliteControlHooks.runner = null;
        trk.closeAll();
      }
    });
  },

  'rollback-failed'(api, args, ctx) {
    const [scenario] = args;
    return withDir(dir => {
      const trk = tracker();
      const secrets = ['SECRET_'];
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, secrets);
      const file = join(dir, 'fault.sqlite');
      const sentinels = { path: join(dir, 'SECRET_SENTINEL_PATH'), sql: 'SECRET_SQL_B05', token: 'SECRET_TOKEN_B05' };
      try {
        const db = openDb(api, file, undefined, trk);
        initResource(db);
        let rollbackCalls = 0;
        let stale = null;
        const rbFields = scenario === 'sdk-constraint-locked' ? { sqliteCode: 0x106, errcode: 0x106, sqliteExtendedCode: 0x106 }
          : scenario === 'begin' ? { sqliteCode: 5 } : { sqliteCode: 5, errcode: 5, sqliteExtendedCode: 5 };
        api.sqliteControlHooks.runner = (target, sql) => {
          if (sql === 'ROLLBACK') {
            rollbackCalls += 1;
            throw injectedError(5, sentinels, rbFields);
          }
          target.exec(sql);
        };
        const work = tx => {
          stale = tx;
          if (scenario === 'biz') {
            tx.run('UPDATE resource SET version=1 WHERE id=1', []);
            throw new BizError(`business failure at ${sentinels.path} for ${sentinels.sql} (${sentinels.token})`, 'RB_BIZ_SECRET');
          }
          if (scenario === 'biz-sqlite-pub') {
            throw new api.SQLiteDatabaseError('BUSY', `SECRET_STAGE ${sentinels.path}`, { primaryCode: 'IO' }, { cause: new BizError('nested secret', 'NC') });
          }
          // default: real SDK constraint failure (trusted origin) then rollback failure.
          tx.run("INSERT INTO resource VALUES (1, 0, 'duplicate')", []);
          return 'unreachable';
        };
        const outcome = attempt(() => db.transaction(work));
        api.sqliteControlHooks.runner = null;
        const afterSelect = attempt(() => db.select('SELECT 1', [], 1));
        const afterTx = attempt(() => db.transaction(() => 0));
        const staleActive = stale.active;
        const staleRun = attempt(() => stale.run('UPDATE resource SET version=99 WHERE id=1', []));
        const close1 = attempt(() => db.close());
        // Disk must not have uncommitted writes after close rolled back the underlying open transaction.
        const raw = openRaw(file, undefined, trk);
        const versionStmt = raw.prepare('SELECT version FROM resource WHERE id=1');
        const diskVersion = versionStmt.get().version;
        versionStmt.close();
        raw.close();
        return { rollbackCalls, outcome, afterSelect, afterTx, staleActive, staleRun, close1, diskVersion };
      } finally {
        api.sqliteControlHooks.runner = null;
        trk.closeAll();
      }
    });
  },

  'provenance'(api, args, ctx) {
    const [kind] = args;
    return withDir(dir => {
      const trk = tracker();
      const secrets = ['SECRET_'];
      const attempt = makeAttempt(api.SQLiteDatabaseError, dir, secrets);
      const file = join(dir, 'prov.sqlite');
      const sentinels = { path: join(dir, 'SECRET_SENTINEL_PATH'), sql: 'SECRET_SQL_B05', token: 'SECRET_TOKEN_B05' };
      try {
        const db = openDb(api, file, undefined, trk);
        initResource(db);
        api.sqliteControlHooks.runner = (target, sql) => {
          if (sql === 'ROLLBACK') throw injectedError(5, sentinels, { sqliteCode: 5, errcode: 5, sqliteExtendedCode: 5 });
          target.exec(sql);
        };
        let work;
        let identityNote = null;
        if (kind === 'public-ctor-stage') {
          work = () => { throw new api.SQLiteDatabaseError('SQL', `SECRET_STAGE ${sentinels.path} ${sentinels.sql}`); };
        } else if (kind === 'public-ctor-code') {
          work = () => { throw new api.SQLiteDatabaseError(`SECRET_CODE_${sentinels.token}`, `SECRET_STAGE ${sentinels.path}`); };
        } else if (kind === 'public-ctor-nested-cause') {
          work = () => {
            throw new api.SQLiteDatabaseError('SQL', 'looks harmless', {}, { cause: new BizError(`SECRET_NESTED ${sentinels.token}`, 'NEST') });
          };
        } else if (kind === 'forged-proto') {
          work = () => {
            const forged = new Error(`SECRET_FORGED ${sentinels.path}`);
            Object.setPrototypeOf(forged, api.SQLiteDatabaseError.prototype);
            throw forged;
          };
        } else if (kind === 'proxy-sdk-origin') {
          work = tx => {
            let origin = null;
            try { tx.run("INSERT INTO resource VALUES (1, 0, 'duplicate')", []); } catch (e) { origin = e; }
            throw new Proxy(origin, {});
          };
        } else if (kind === 'passthrough-in-work') {
          work = tx => {
            const own = new api.SQLiteDatabaseError('SQL', `SECRET_PASSTHROUGH ${sentinels.sql}`);
            const hostile = [];
            Object.defineProperty(hostile, 0, { get() { throw own; } });
            let sameInRun = false;
            try { tx.run('UPDATE resource SET version=? WHERE id=1', hostile); } catch (e) { sameInRun = e === own; }
            identityNote = sameInRun;
            throw own;
          };
        } else if (kind === 'sdk-origin-mutated') {
          work = tx => {
            let origin = null;
            try { tx.run("INSERT INTO resource VALUES (1, 0, 'duplicate')", []); } catch (e) { origin = e; }
            origin.code = `SECRET_CODE_${sentinels.token}`;
            origin.stage = `SECRET_STAGE ${sentinels.path}`;
            origin.message = `SECRET_MESSAGE ${sentinels.sql}`;
            origin.cause = new BizError(`SECRET_CAUSE_${sentinels.token}`, 'MC');
            origin.primaryCode = 'BUSINESS';
            throw origin;
          };
        } else {
          throw new Error(`unknown provenance kind ${kind}`);
        }
        const outcome = attempt(() => db.transaction(tx => { return work(tx); }));
        api.sqliteControlHooks.runner = null;
        const afterSelect = attempt(() => db.select('SELECT 1', [], 1));
        const close1 = attempt(() => db.close());
        const close2 = attempt(() => db.close());
        return { identityNote, outcome, afterSelect, close1, close2 };
      } finally {
        api.sqliteControlHooks.runner = null;
        trk.closeAll();
      }
    });
  },
};

// ---------------------------------------------------------------- case table

function c(caseId, kind, inputValues = [], doubles = undefined, manual = null) {
  return {
    case: caseId,
    input: inputValues.map((v, i) => encode(v, `/cases/${caseId}/input/${i}`)),
    ...(doubles ? { doubles } : {}),
    manual,
    run: (api, args, ctx) => {
      if (Object.prototype.hasOwnProperty.call(RUNNERS, kind)) return RUNNERS[kind](api, args, ctx);
      if (Object.prototype.hasOwnProperty.call(FAULT_RUNNERS, kind)) return runFaultScenario(kind, args, ctx);
      throw new Error(`unknown scenario kind ${kind}`);
    },
  };
}

const cases = [];

// Constructor validation (options & path)
const ctorCases = [
  ['default-memory', ':memory:', undefined],
  ['empty-opts-memory', ':memory:', {}],
  ['ro-false-memory', ':memory:', { readOnly: false }],
  ['ro-true-memory', ':memory:', { readOnly: true }],
  ['timeout-0', ':memory:', { busyTimeoutMs: 0 }],
  ['timeout-25', ':memory:', { busyTimeoutMs: 25 }],
  ['timeout-max-60000', ':memory:', { busyTimeoutMs: 60000 }],
  ['timeout-neg-zero', ':memory:', { busyTimeoutMs: -0 }],
  ['readOnly-undef-defaults', ':memory:', { readOnly: undefined }],
  ['busy-undef-defaults', ':memory:', { busyTimeoutMs: undefined }],
  ['opts-number-42', ':memory:', 42],
  ['opts-array-empty', ':memory:', []],
  ['tmpfile-default', { $tmp: 'basic.sqlite' }, undefined],
  ['path-empty', '', undefined],
  ['path-null', null, undefined],
  ['path-number', 123, undefined],
  ['path-undef', undefined, undefined],
  ['path-nul', 'bad\0path.sqlite', undefined],
  ['opts-null', ':memory:', null],
  ['readOnly-one', ':memory:', { readOnly: 1 }],
  ['readOnly-zero', ':memory:', { readOnly: 0 }],
  ['readOnly-null', ':memory:', { readOnly: null }],
  ['readOnly-str', ':memory:', { readOnly: 'false' }],
  ['busy-neg1', ':memory:', { busyTimeoutMs: -1 }],
  ['busy-60001', ':memory:', { busyTimeoutMs: 60001 }],
  ['busy-float', ':memory:', { busyTimeoutMs: 1.5 }],
  ['busy-nan', ':memory:', { busyTimeoutMs: NaN }],
  ['busy-inf', ':memory:', { busyTimeoutMs: Infinity }],
  ['busy-2p53', ':memory:', { busyTimeoutMs: 9007199254740992 }],
  ['busy-bool', ':memory:', { busyTimeoutMs: true }],
  ['busy-null', ':memory:', { busyTimeoutMs: null }],
  ['busy-str', ':memory:', { busyTimeoutMs: '10' }],
  ['busy-int32max-normal', ':memory:', { busyTimeoutMs: 0x7fffffff }],
];
for (const [label, p, o] of ctorCases) cases.push(c(`database/ctor/${label}`, 'ctor-open', [p, o]));

for (const v of ['missing-dir', 'ro-missing', 'ro-existing', 'garbage-file', 'nul-path']) {
  cases.push(c(`database/open-special/${v}`, 'open-special', [v]));
}

// Scalar binding and roundtrip
const scalarValues = [
  ['null', null], ['bool-true', true], ['bool-false', false],
  ['int0', 0], ['int1', 1], ['intneg1', -1], ['float15', 1.5], ['float2', 2.0], ['negzero', -0],
  ['max-safe', 9007199254740991], ['min-safe', -9007199254740991], ['two-p53-num', 9007199254740992],
  ['frac01', 0.1], ['big-real', 1e300], ['nan', NaN], ['pos-inf', Infinity], ['neg-inf', -Infinity],
  ['empty-str', ''], ['semi-str', 'a;b'], ['utf8-str', '中文🚀'], ['lone-high', 'a\ud800b'],
  ['lone-two-high', '\ud800\ud800'], ['lone-low', '\udc00'], ['nbsp-pair', '\u00a0x\u00a0'], ['num-str', '123'],
  ['blob-empty', new Uint8Array([])], ['blob-mixed', new Uint8Array([0, 1, 255])], ['blob-nul', new Uint8Array([97, 0, 98])],
  ['big-0n', 0n], ['big-5n', 5n], ['big-neg5n', -5n], ['big-maxsafe', 9007199254740991n], ['big-minsafe', -9007199254740991n],
  ['big-2p53', 2n ** 53n], ['big-2p60', 2n ** 60n], ['big-neg2p60', -(2n ** 60n)],
  ['big-int64max', 2n ** 63n - 1n], ['big-int64min', -(2n ** 63n)],
  ['big-over-int64', 2n ** 63n], ['big-under-int64', -(2n ** 63n) - 1n], ['big-huge', 2n ** 100n],
  ['undef-val', undefined], ['obj-val', { a: 1 }], ['arr-val', [1, 2]],
];
for (const [label, v] of scalarValues) cases.push(c(`database/scalar/${label}`, 'scalar', [v]));

const literalCases = [
  ['mixed-types', "SELECT 1 AS a, 1.5 AS b, -0.0 AS c, NULL AS d, x'0102' AS e, 'txt' AS f", [], 10],
  ['int-max-safe', 'SELECT 9007199254740991 AS v', [], 1],
  ['int-two-p53', 'SELECT 9007199254740992 AS v', [], 1],
  ['int-min-safe', 'SELECT -9007199254740991 AS v', [], 1],
  ['int-below-min-safe', 'SELECT -9007199254740992 AS v', [], 1],
  ['int-int64max', 'SELECT 9223372036854775807 AS v', [], 1],
  ['int-int64min', 'SELECT -9223372036854775808 AS v', [], 1],
  ['real-2p53', 'SELECT 9007199254740992.0 AS v, typeof(9007199254740992.0) AS t', [], 1],
  ['int-keys-order', 'SELECT 1 AS "2", 2 AS "10", 3 AS "1", 4 AS "a"', [], 1],
  ['dup-col', 'SELECT 1 AS a, 2 AS a', [], 1],
  ['empty-col-name', 'SELECT 1 AS ""', [], 1],
  ['bad-utf8-text', "SELECT CAST(x'80ff' AS TEXT) AS v", [], 1],
  ['recursive-cte', 'WITH RECURSIVE cnt(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM cnt WHERE x<4) SELECT x FROM cnt ORDER BY x', [], 10],
  ['functions', "SELECT upper('ab') AS u, abs(-3) AS a, hex(?) AS h", [new Uint8Array([0x61, 0, 0x62])], 1],
  ['zero-rows', 'SELECT 1 AS v WHERE 0', [], 5],
  ['limit-1-of-2', 'SELECT 1 AS v UNION ALL SELECT 2', [], 1],
  ['limit-0-of-1', 'SELECT 1 AS v', [], 0],
  ['limit-exact', 'SELECT 1 AS v UNION ALL SELECT 2', [], 2],
  ['big-int-second-row-under-limit', 'SELECT 1 AS v UNION ALL SELECT 9223372036854775807', [], 5],
  ['big-int-second-row-after-small', "SELECT 'ok' AS v UNION ALL SELECT '2' LIMIT 1", [], 5],
];
for (const [label, sql, p, lim] of literalCases) cases.push(c(`database/literal/${label}`, 'literal-select', [sql, p, lim]));

const limitVals = [0, 1, 2, 3, -1, 1.5, NaN, Infinity, 9007199254740992, true, '1', null, -0];
for (let i = 0; i < limitVals.length; i += 1) {
  cases.push(c(`database/select-limit/${String(i).padStart(2, '0')}`, 'select-limit', [limitVals[i]]));
}

// Single statement guard cases across select / tx.run / tx.get
const guardInputs = [
  ['select', 'SELECT id FROM resource; DELETE FROM resource', [], 5],
  ['select', 'SELECT id FROM resource WHERE id=1\0; DELETE FROM resource', [], 5],
  ['tx.run', 'UPDATE resource SET version=1 WHERE id=1; INSERT INTO resource VALUES (2, 0, \'x\')', [], 5],
  ['tx.run', 'UPDATE resource SET version=1 WHERE id=1; COMMIT', [], 5],
  ['tx.run', 'UPDATE resource SET version=1 WHERE id=1; ROLLBACK', [], 5],
  ['tx.get', 'SELECT version FROM resource WHERE id=1; UPDATE resource SET version=99 WHERE id=1', [], 5],
  ['select', 'SELECT id FROM resource ORDER BY id;', [], 5],
  ['select', 'SELECT id FROM resource ORDER BY id; -- trailing comment', [], 5],
  ['select', 'SELECT id FROM resource -- note; here', [], 5],
  ['select', 'SELECT id /* a;b */ FROM resource', [], 5],
  ['select', "SELECT 'a;b' AS v", [], 5],
  ['tx.run', 'CREATE TRIGGER note_change AFTER UPDATE ON resource BEGIN UPDATE resource SET label=label WHERE id=1; END', [], 5],
  ['select', 'SELECT id FROM resource WHERE id=1\0', [], 5],
  ['select', '', [], 5],
  ['select', '   ', [], 5],
  ['select', '\ufeff', [], 5],
  ['select', '\u00a0\t\n', [], 5],
  ['select', null, [], 5],
  ['select', 42, [], 5],
  ['select', true, [], 5],
  ['select', 'SELECT ? AS v', ['a\0b'], 5],
  ['tx.run', 'INSERT INTO resource (id, version, label) VALUES (?, ?, ?)', [2, 0, 'a\0b'], 5],
  ['select', 'SELECT FROM WHERE ;', [], 5],
  ['select', '-- only comment', [], 5],
  ['select', '/* only */', [], 5],
  ['tx.run', '-- only comment', [], 5],
  ['tx.get', '/* only */', [], 5],
  ['select', '-- only comment', ['a\0b'], 5],
  ['select', 'SELECT ? AS v', null, 5],
  ['select', 'SELECT ? AS v', 42, 5],
  ['select', 'SELECT ? AS v', { 0: 'x' }, 5],
  ['tx.run', 'UPDATE resource SET version=1', null, 5],
  ['select', 'SELECT ? AS v', ['a;b'], 5],
  ['select', 'SELECT ? AS v', undefined, 5],
  ['select', 'bad;sql', undefined, -1],
  ['select', 'SELECT 1', ['a\0b'], -1],
  ['tx.get', 'SELECT ? AS v', [], 5], // 0 params supplied for 1 placeholder -> driver binds NULL
  ['select', 'SELECT ? AS v', [], 5], // missing positional parameter
  ['select', 'SELECT ? AS v', ['x', 'y'], 5], // too many parameters
];
for (let i = 0; i < guardInputs.length; i += 1) {
  const [mp, sql, p, lim] = guardInputs[i];
  cases.push(c(`database/guard/${String(i).padStart(2, '0')}-${mp}`, 'statement-guard', [mp, sql, p, lim]));
}

// Authorizer cases
const authSelectSql = [
  'SELECT id FROM resource',
  'WITH value(v) AS (SELECT 3) SELECT v FROM value',
  'PRAGMA user_version',
  'PRAGMA foreign_keys',
  'COMMIT',
  'BEGIN',
  'SAVEPOINT s',
  "ATTACH DATABASE ':memory:' AS other",
  'DETACH DATABASE other',
  'UPDATE resource SET version=99 WHERE id=1',
  'UPDATE resource SET version=99 WHERE id=1 RETURNING version',
  'WITH selected AS (SELECT id FROM resource) DELETE FROM resource WHERE id IN (SELECT id FROM selected) RETURNING id',
  'INSERT INTO resource VALUES (2, 0, \'y\')',
  'CREATE TABLE hack (x INTEGER)',
  'DROP TABLE resource',
  "SELECT load_extension('foo') AS v",
  'VACUUM',
];
for (let i = 0; i < authSelectSql.length; i += 1) {
  cases.push(c(`database/authz/select-${String(i).padStart(2, '0')}`, 'authorizer', ['select', authSelectSql[i]]));
}
const authWriteSql = [
  ['tx.run', 'COMMIT'],
  ['tx.run', 'ROLLBACK'],
  ['tx.run', 'SAVEPOINT hidden'],
  ['tx.run', "ATTACH DATABASE ':memory:' AS other"],
  ['tx.run', 'DETACH DATABASE other'],
  ['tx.run', 'PRAGMA user_version=100'],
  ['tx.run', 'PRAGMA foreign_keys=OFF'],
  ['tx.run', 'SELECT 1 AS v'],
  ['tx.get', 'UPDATE resource SET version=99 RETURNING version'],
  ['tx.get', 'PRAGMA user_version'],
  ['tx.get', 'SELECT version FROM resource WHERE id=1'],
  ['tx.run', 'INSERT INTO resource VALUES (2, 0, \'ok\')'],
];
for (let i = 0; i < authWriteSql.length; i += 1) {
  cases.push(c(`database/authz/write-${String(i).padStart(2, '0')}`, 'authorizer', authWriteSql[i]));
}

cases.push(c('database/param-read-once', 'param-read-once'));
cases.push(c('database/fk-default', 'fk-default'));

for (const [label, val] of [['obj', { a: [1, 2], b: 'x' }], ['str', 'done'], ['num', 7], ['null', null], ['false', false], ['undef', undefined], ['negzero', -0], ['arr', [1, 2]]]) {
  cases.push(c(`database/tx-return/${label}`, 'tx-value-returns', [val]));
}
cases.push(c('database/tx-run-get-shapes', 'tx-run-get-shapes'));
cases.push(c('database/tx-active-stale', 'tx-active-stale'));
for (const k of ['plain-error', 'public-sqlite-error', 'mutated-sdk-error']) cases.push(c(`database/tx-biz/${k}`, 'tx-business-throw', [k]));
cases.push(c('database/tx-public-error-getter-passthrough', 'tx-public-error-passthrough-getter'));
for (const v of ['not-function-null', 'not-function-num', 'not-function-obj', 'async-fn', 'promise-resolve', 'promise-reject', 'then-getter-throws', 'then-nonfn-prop', 'proxy-empty', 'plain-object', 'array-return']) {
  cases.push(c(`database/tx-async/${v}`, 'tx-async-rejections', [v]));
}
cases.push(c('database/tx-reentrant/calls', 'tx-reentrant-calls'));
cases.push(c('database/tx-reentrant/param-getters', 'tx-reentrant-param-getter'));
cases.push(c('database/tx-auto-rollback/caught-inside', 'tx-implicit-rollback', []));
cases.push(c('database/tx-auto-rollback/uncaught-path', 'tx-implicit-rollback-uncaught'));

cases.push(c('database/locks/cas-busy', 'locks-cas'));
cases.push(c('database/locks/commit-busy-reader', 'locks-commit-busy-reader'));
cases.push(c('database/locks/begin-busy-timeout-25', 'locks-begin-busy-timeout', [25]));

for (const v of ['create-and-reopen-file', 'memory-create', 'open-known-wrong-app-id', 'create-new-nonempty', 'open-known-non-wal-journal', 'normal-app-id-neighbor', 'one-time-options', 'busy-timeout-bounds', 'durable-options-clone-loses-marker']) {
  cases.push(c(`database/durable/${v}`, 'durable-lifecycle', [v]));
}

// Fault-injection families (CONTROLLED_FAULT_INJECTION on real driver + temp DB; temp instrumented copy only).
const classifyFields = [
  ['io-10', { sqliteCode: 10 }],
  ['io-all', { errcode: 10, sqliteCode: 10, sqliteExtendedCode: 10 }],
  ['locked-ext-only', { sqliteExtendedCode: 0x106 }],
  ['locked-all', { errcode: 0x106, sqliteCode: 0x106, sqliteExtendedCode: 0x106 }],
];
for (const [label, f] of classifyFields) cases.push(c(`database/fault/classify-${label}`, 'classify', [f]));
cases.push(c('database/fault/commit-unknown-io', 'commit-unknown', [false]));
cases.push(c('database/fault/commit-unknown-public-error', 'commit-unknown', [true]));
cases.push(c('database/fault/rollback-failed-biz', 'rollback-failed', ['biz']));
cases.push(c('database/fault/rollback-failed-pub-err', 'rollback-failed', ['biz-sqlite-pub']));
cases.push(c('database/fault/rollback-failed-sdk-constraint', 'rollback-failed', ['sdk-constraint-locked']));
for (const k of ['public-ctor-stage', 'public-ctor-code', 'public-ctor-nested-cause', 'forged-proto', 'proxy-sdk-origin', 'passthrough-in-work', 'sdk-origin-mutated']) {
  cases.push(c(`database/fault/provenance-${k}`, 'provenance', [k]));
}

export const scenarios = [{ name: 'database', cases }];
