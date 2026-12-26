/** I01 TS reference scenarios for standard-evidence.ts, standard-decision.ts, standard-candidates.ts.
 *
 * Every value a Python replay needs is encoded in `case.input` (TV list) and `case.doubles`:
 * policy callbacks are declarative `{"$cb": ...}` descriptors and non-wire values (async fns,
 * promises) are `{"$special": ...}` descriptors, materialized by `materialize()` on the TS side
 * and mirrored 1:1 by the Python harness (`decision_test_support.py`). `equal`/`rank`/`assess`/
 * `project` invocations are counted through the built-in `effect-counter` double (`fx`); callback
 * ordering evidence uses the built-in `recording-log` double (`log`). Sparse arrays (holes) are
 * built with `sparse()` and decoded to `HOLE` sentinels on the Python side.
 */
import { encode as E } from '../../../validation/oracle/ts/tagged.mjs';

export const extraModules = [];

const FX = { fx: { name: 'effect-counter' } };
const FXLOG = { fx: { name: 'effect-counter' }, log: { name: 'recording-log' } };

// ---------------------------------------------------------------- descriptors -> runtime values

function special(name, params = {}) {
  return { $special: name, ...params };
}

function buildCallback(spec, ctx) {
  const hit = () => ctx.doubles.fx.effect(spec.effect);
  const log = (name, payload) => ctx.doubles.log?.log(name, payload);
  switch (spec.$cb) {
    case 'equal-scalar':
      return (_key, left, right) => { hit(); return left === right; };
    case 'equal-json':
      return (_key, left, right) => { hit(); return JSON.stringify(left) === JSON.stringify(right); };
    case 'equal-async':
      return async (_key, _left, _right) => { hit(); throw new Error('PRIVATE'); };
    case 'equal-return':
      return (_key, left, right) => { hit(); return materialize(spec.value, ctx); };
    case 'equal-throw':
      return (_key, _left, _right) => { hit(); throw new Error(spec.message); };
    case 'rank-const':
      return () => { hit(); return spec.value; };
    case 'rank-by-source-id':
      return item => {
        hit();
        const ranks = spec.ranks;
        const id = item.source.id;
        return typeof id === 'string' && Object.prototype.hasOwnProperty.call(ranks, id) ? ranks[id] : 0;
      };
    case 'rank-async':
      return async () => { hit(); throw new Error('PRIVATE'); };
    case 'rank-return':
      return () => { hit(); return materialize(spec.value, ctx); };
    case 'rank-throw':
      return () => { hit(); throw new Error(spec.message); };
    case 'assess-const':
      return () => {
        hit();
        return spec.reason === undefined ? { status: spec.status } : { status: spec.status, reason: spec.reason };
      };
    case 'assess-by-value': {
      const rules = spec.rules;
      const fallback = spec.default;
      return item => {
        hit();
        for (const [match, status, reason] of rules) {
          if (item.value === match) return reason === undefined ? { status } : { status, reason };
        }
        return fallback && fallback.length ? { status: fallback[0], reason: fallback[1] } : { status: fallback[0] };
      };
    }
    case 'assess-async':
      return async () => { hit(); return { status: 'eligible' }; };
    case 'assess-return':
      return () => { hit(); return materialize(spec.value, ctx); };
    case 'assess-throw':
      return () => { hit(); throw new Error(spec.message); };
    case 'project-const':
      return () => { hit(); log('project', spec.marker ?? 'const'); return materialize(spec.projection, ctx); };
    case 'project-by-id': {
      const projections = spec.projections;
      const fallback = spec.default;
      return item => {
        hit();
        log('project', item.id);
        const own = typeof item.id === 'string' && Object.prototype.hasOwnProperty.call(projections, item.id);
        const template = own ? projections[item.id] : fallback;
        return materialize(template, ctx);
      };
    }
    case 'project-throw-on': {
      const projections = spec.projections;
      return item => {
        hit();
        log('project', item.id);
        if (item.id === spec.id) throw new Error(spec.message);
        return materialize(projections[item.id], ctx);
      };
    }
    case 'project-async':
      return async item => { hit(); return { label: item.id, priority: 1, cells: ['x'] }; };
    case 'project-return':
      return () => { hit(); return materialize(spec.value, ctx); };
    default:
      throw new Error(`UNKNOWN_CB ${spec.$cb}`);
  }
}

const SPECIALS = {
  'async-fn': () => async () => true,
  'promise-reject': (_marker, _ctx) => Promise.reject(new Error(_marker.message)),
  'promise-resolve': (marker, ctx) => Promise.resolve(materialize(marker.value, ctx)),
};

function materialize(value, ctx, refs = {}) {
  if (Array.isArray(value)) {
    const out = new Array(value.length);
    for (let i = 0; i < value.length; i += 1) {
      if (i in value) out[i] = materialize(value[i], ctx, refs);
    }
    return out;
  }
  if (value !== null && typeof value === 'object') {
    if (Object.prototype.hasOwnProperty.call(value, '$special')) {
      const build = SPECIALS[value.$special];
      if (!build) throw new Error(`UNKNOWN_SPECIAL ${value.$special}`);
      return build(value, ctx);
    }
    if (Object.prototype.hasOwnProperty.call(value, '$cb')) return buildCallback(value, ctx);
    const out = {};
    for (const k of Object.keys(value)) {
      Object.defineProperty(out, k, {
        value: materialize(value[k], ctx, refs), enumerable: true, writable: true, configurable: true,
      });
    }
    return out;
  }
  return value;
}

// ---------------------------------------------------------------- shared fixtures

const SRC = { id: 'owner', scope: 'tenant-a', revision: 'r1' };
const CONTEXT = { scope: 'tenant-a', revisions: { owner: 'r1', other: 'r1' }, asOf: 10 };
const CURRENT = { scope: 'tenant-a', revision: 'r2' };
const LIMITS = { maxVisited: 16, maxReturned: 16 };
const DEC_LIMITS = { maxItems: 32, maxDependencies: 64 };
const INV_LIMITS = { maxItems: 32, maxDependencies: 64 };

const req = (key, accepts = ['authority']) => ({ key, accepts });
const obs = (key, extra = {}) => ({ key, origin: 'authority', state: 'known', value: 1, source: SRC, ...extra });
const known = (key, value, extra = {}) => ({ key, origin: 'authority', state: 'known', value, source: SRC, ...extra });
const stateObs = (key, state) => ({ key, origin: 'authority', state, source: SRC });
const withSource = (source, extra = {}) => ({ ...extra, source });
const sparse = (length, pairs) => {
  const a = new Array(length);
  for (const [index, item] of pairs) a[index] = item;
  return a;
};

// Policy descriptors.
const equalScalar = { $cb: 'equal-scalar', effect: 'equal' };
const equalJson = { $cb: 'equal-json', effect: 'equal' };
const eqReturn = value => ({ $cb: 'equal-return', effect: 'equal', value });
const eqThrow = message => ({ $cb: 'equal-throw', effect: 'equal', message });
const rankConst = value => ({ $cb: 'rank-const', effect: 'rank', value });
const rankById = ranks => ({ $cb: 'rank-by-source-id', effect: 'rank', ranks });
const rankReturn = value => ({ $cb: 'rank-return', effect: 'rank', value });
const rankThrow = message => ({ $cb: 'rank-throw', effect: 'rank', message });
const evPolicy = (equal, extra = {}) => ({ equal, ...extra });

// Candidates descriptors.
const entry = (id, value, extra = {}) => ({ id, scope: 'tenant-a', revision: 'r2', value, ...extra });
const src = (entries, status = 'complete') => ({ scope: 'tenant-a', revision: 'r2', status, entries });
const assessByValue = (rules, fallback) => ({ $cb: 'assess-by-value', effect: 'assess', rules, default: fallback });
const assessConst = (status, reason) => ({ $cb: 'assess-const', effect: 'assess', status, reason });
const assessReturn = value => ({ $cb: 'assess-return', effect: 'assess', value });
const assessThrow = message => ({ $cb: 'assess-throw', effect: 'assess', message });
const projectById = (projections, fallback) => ({ $cb: 'project-by-id', effect: 'project', projections, default: fallback });
const projectThrowOn = (id, message, projections) => ({ $cb: 'project-throw-on', effect: 'project', id, message, projections });
const projectReturn = value => ({ $cb: 'project-return', effect: 'project', value });
const projection = (id, value, extra = {}) => ({
  label: id, priority: value, reason: 'DOMAIN_PREFERENCE', recommended: true, cells: [String(value)], ...extra,
});
const candPolicy = (assess, project, comparisonLabels = ['Value']) => ({ assess, project, comparisonLabels });

// Decision descriptors.
const dec = (key, overrides = {}) => ({ key, dependsOn: [], applicable: 'yes', required: 'yes', satisfied: 'no', priority: 0, ...overrides });

// ---------------------------------------------------------------- runners

function runEvidence(api, args, ctx) {
  const refs = {};
  const requirements = materialize(args[0], ctx, refs);
  const observations = materialize(args[1], ctx, refs);
  const contextRaw = materialize(args[2], ctx, refs);
  const policy = materialize(args[3], ctx, refs);
  const maxItems = args.length > 4 ? args[4] : undefined;
  const context = contextRaw !== null && typeof contextRaw === 'object' && contextRaw.revisions !== undefined
    ? { ...contextRaw, revisions: new Map(Object.entries(contextRaw.revisions)) }
    : contextRaw;
  return api.resolveEvidence(requirements, observations, context, policy, maxItems);
}

function runInvalidate(api, args, ctx) {
  const refs = {};
  const keys = materialize(args[0], ctx, refs);
  const changed = materialize(args[1], ctx, refs);
  const declarations = materialize(args[2], ctx, refs);
  const limits = materialize(args[3], ctx, refs);
  return api.invalidateEvidence(keys, changed, declarations, limits);
}

function runDecision(api, args, ctx) {
  const refs = {};
  const decisions = materialize(args[0], ctx, refs);
  const limits = materialize(args[1], ctx, refs);
  return api.selectNextDecision(decisions, limits);
}

function runCandidates(api, args, ctx) {
  const refs = {};
  const source = materialize(args[0], ctx, refs);
  const current = materialize(args[1], ctx, refs);
  const policy = materialize(args[2], ctx, refs);
  const limits = materialize(args[3], ctx, refs);
  return api.prepareCandidates(source, current, policy, limits);
}

const evCase = (name, requirements, observations, context, policy, maxItems, doubles = FX) => ({
  case: `standard-evidence/${name}`,
  input: [E(requirements), E(observations), E(context), E(policy), E(maxItems)],
  doubles,
  run: runEvidence,
});
// maxItems 缺省用例：input 只带 4 个 TV，两端 run 都把缺失实参补成 undefined。
const evCaseNoMax = (name, requirements, observations, context, policy, doubles = FX) => ({
  case: `standard-evidence/${name}`,
  input: [E(requirements), E(observations), E(context), E(policy)],
  doubles,
  run: runEvidence,
});
const invCase = (name, keys, changed, declarations, limits = INV_LIMITS) => ({
  case: `standard-evidence/${name}`,
  input: [E(keys), E(changed), E(declarations), E(limits)],
  doubles: FX,
  run: runInvalidate,
});
const decCase = (name, decisions, limits = DEC_LIMITS) => ({
  case: `standard-decision/${name}`,
  input: [E(decisions), E(limits)],
  doubles: FX,
  run: runDecision,
});
const candCase = (name, source, current, policy, limits = LIMITS, doubles = FX) => ({
  case: `standard-candidates/${name}`,
  input: [E(source), E(current), E(policy), E(limits)],
  doubles,
  run: runCandidates,
});

// ---------------------------------------------------------------- standard-evidence: resolveEvidence

const evidenceCases = [
  evCase('falsy-values-resolved-distinctly', [req('false'), req('zero')],
    [known('false', false), known('zero', 0)], CONTEXT, evPolicy(equalScalar), 16),
  evCase('status-matrix-missing-unknown-na-conflict',
    [req('missing'), req('unknown'), req('na'), req('conflict')],
    [stateObs('unknown', 'unknown'), stateObs('na', 'not-applicable'), known('conflict', 1), known('conflict', 2)],
    CONTEXT, evPolicy(equalScalar), 16),
  evCase('stale-revision-yields-no-applicable-evidence', [req('x')],
    [known('x', 1, { source: { ...SRC, revision: 'r0' } })], CONTEXT, evPolicy(equalScalar), 8),
  evCase('validity-inside-window-resolved', [req('x')],
    [known('x', 1, { source: { ...SRC, validity: { from: 0, until: 20 } } })], CONTEXT, evPolicy(equalScalar), 8),
  evCase('validity-until-bound-excluded', [req('x')],
    [known('x', 1, { source: { ...SRC, validity: { from: 0, until: 10 } } })], CONTEXT, evPolicy(equalScalar), 8),
  evCase('validity-before-from-excluded', [req('x')],
    [known('x', 1, { source: { ...SRC, validity: { from: 11, until: 12 } } })], CONTEXT, evPolicy(equalScalar), 8),
  evCase('validity-from-equals-asof-inclusive', [req('x')],
    [known('x', 1, { source: { ...SRC, validity: { from: 10, until: 12 } } })], CONTEXT, evPolicy(equalScalar), 8),
  evCase('validity-without-asof-not-applicable', [req('x')],
    [known('x', 1, { source: { ...SRC, validity: { from: 0, until: 20 } } })],
    { scope: 'tenant-a', revisions: { owner: 'r1', other: 'r1' } }, evPolicy(equalScalar), 8),
  evCase('recommendation-in-proposals-never-adjudicates', [req('x')],
    [known('x', 1, { origin: 'default' }), known('x', 2, { origin: 'recommendation' })],
    CONTEXT, evPolicy(equalScalar), 8),
  evCase('recommendation-proposal-alongside-resolved', [req('x')],
    [known('x', 1), known('x', 2, { origin: 'recommendation' })], CONTEXT, evPolicy(equalScalar), 8),
  evCase('default-origin-needs-explicit-accept', [req('x', ['default'])],
    [known('x', 1, { origin: 'default' }), known('x', 2, { origin: 'recommendation' })],
    CONTEXT, evPolicy(equalScalar), 8),
  evCase('user-origin-resolved', [req('x', ['user'])],
    [known('x', 1, { origin: 'default' }), known('x', 2, { origin: 'recommendation' }), known('x', 3, { origin: 'user' })],
    CONTEXT, evPolicy(equalScalar), 8),
  evCase('conflicting-known-tie-selects-all', [req('x')],
    [known('x', 1), known('x', 2)], CONTEXT, evPolicy(equalScalar), 8),
  evCase('rank-disambiguates-higher-source', [req('x')],
    [known('x', 1), known('x', 2, { source: { ...SRC, id: 'other' } })],
    CONTEXT, evPolicy(equalScalar, { rank: rankById({ owner: 2, other: 1 }) }), 8),
  evCase('rank-tie-keeps-both-conflict', [req('x')],
    [known('x', 1), known('x', 2)], CONTEXT, evPolicy(equalScalar, { rank: rankConst(5) }), 8),
  evCase('unknown-and-known-selected-explicit-unknown', [req('x')],
    [known('x', 1), stateObs('x', 'unknown')], CONTEXT, evPolicy(equalScalar), 8),
  evCase('not-applicable-with-known-conflicts', [req('x')],
    [known('x', 1), stateObs('x', 'not-applicable')], CONTEXT, evPolicy(equalScalar), 8),
  evCase('equal-json-compares-object-values', [req('x')],
    [known('x', { a: 1 }), known('x', { a: 1 })], CONTEXT, evPolicy(equalJson), 8),
  evCase('first-known-value-returned-on-agreement', [req('x')],
    [known('x', 2), known('x', 2)], CONTEXT, evPolicy(equalScalar), 8),
  evCase('snapshot-copies-metadata-only', [req('x')],
    [{ key: 'x', origin: 'authority', state: 'known', value: { revision: 'r1' }, private: 'PRIVATE',
       source: { ...SRC, validity: { from: 0, until: 20 }, token: 'PRIVATE' } }],
    CONTEXT, evPolicy({ $cb: 'equal-json', effect: 'equal' }), 8),
  evCase('missing-key-no-observation', [req('x'), req('y')], [known('y', 1)], CONTEXT, evPolicy(equalScalar), 8),
  evCase('observation-key-not-declared-invalid', [req('x')], [known('y', 1)], CONTEXT, evPolicy(equalScalar), 8),
  evCase('known-missing-value-invalid', [req('x')],
    [{ key: 'x', origin: 'authority', state: 'known', source: SRC }], CONTEXT, evPolicy(equalScalar), 8),
  evCase('known-undefined-value-invalid', [req('x')],
    [{ key: 'x', origin: 'authority', state: 'known', value: undefined, source: SRC }],
    CONTEXT, evPolicy(equalScalar), 8),
  evCase('empty-accepts-invalid', [req('x', [])], [], CONTEXT, evPolicy(equalScalar), 8),
  evCase('accepts-recommendation-invalid', [req('x', ['authority', 'recommendation'])], [], CONTEXT, evPolicy(equalScalar), 8),
  evCase('accepts-five-invalid', [req('x', ['authority', 'user', 'derived', 'default', 'user'])], [], CONTEXT, evPolicy(equalScalar), 8),
  evCase('accepts-duplicate-invalid', [req('x', ['authority', 'authority'])], [], CONTEXT, evPolicy(equalScalar), 8),
  evCase('accepts-non-string-invalid', [req('x', ['authority', 7])], [], CONTEXT, evPolicy(equalScalar), 8),
  evCase('blank-context-scope-invalid', [req('x')], [],
    { scope: '   ', revisions: { owner: 'r1' }, asOf: 10 }, evPolicy(equalScalar), 8),
  evCase('asof-nan-invalid', [req('x')], [],
    { scope: 'tenant-a', revisions: { owner: 'r1' }, asOf: NaN }, evPolicy(equalScalar), 8),
  evCase('asof-null-invalid', [req('x')], [],
    { scope: 'tenant-a', revisions: { owner: 'r1' }, asOf: null }, evPolicy(equalScalar), 8),
  evCase('validity-from-ge-until-invalid', [req('x')],
    [known('x', 1, { source: { ...SRC, validity: { from: 3, until: 3 } } })], CONTEXT, evPolicy(equalScalar), 8),
  evCase('validity-nonfinite-invalid', [req('x')],
    [known('x', 1, { source: { ...SRC, validity: { from: NaN, until: 5 } } })], CONTEXT, evPolicy(equalScalar), 8),
  evCase('origin-unknown-invalid', [req('x')],
    [{ key: 'x', origin: 'whisper', state: 'known', value: 1, source: SRC }], CONTEXT, evPolicy(equalScalar), 8),
  evCase('source-blank-id-invalid', [req('x')],
    [known('x', 1, { source: { ...SRC, id: '  ' } })], CONTEXT, evPolicy(equalScalar), 8),
  evCase('state-bogus-invalid', [req('x')],
    [{ key: 'x', origin: 'authority', state: 'maybe', source: SRC }], CONTEXT, evPolicy(equalScalar), 8),
  evCase('sparse-requirements-invalid', sparse(2, [[0, req('x')]]), [known('x', 1)], CONTEXT, evPolicy(equalScalar), 8),
  evCase('sparse-observations-invalid', [req('x')], sparse(2, [[1, known('x', 1)]]), CONTEXT, evPolicy(equalScalar), 8),
  evCase('sparse-accepts-invalid', [req('x', sparse(2, [[0, 'authority']]))], [], CONTEXT, evPolicy(equalScalar), 8),
  evCase('limit-maxitems-zero-nonempty', [req('x')], [known('x', 1)], CONTEXT, evPolicy(equalScalar), 0),
  evCase('limit-maxitems-4097', [req('x')], [known('x', 1)], CONTEXT, evPolicy(equalScalar), 4097),
  evCase('limit-maxitems-4096-empty-complete', [], [], { scope: 'x', revisions: {} }, evPolicy(equalScalar), 4096),
  evCase('limit-requirements-over-maxitems', [req('x'), req('y')], [], CONTEXT, evPolicy(equalScalar), 1),
  evCase('limit-requirements-exact-boundary', [req('x')], [known('x', 1)],
    { scope: 'tenant-a', revisions: { owner: 'r1' } }, evPolicy(equalScalar), 1),
  evCase('limit-observations-over-maxitems', [req('x')], [known('x', 1), known('x', 2)], CONTEXT, evPolicy(equalScalar), 1),
  evCase('limit-revisions-over-maxitems', [req('x')], [],
    { scope: 'tenant-a', revisions: { owner: 'r1', other: 'r1', third: 'r1' } }, evPolicy(equalScalar), 2),
  evCase('limit-maxitems-negative', [req('x')], [], CONTEXT, evPolicy(equalScalar), -1),
  evCase('limit-maxitems-float', [req('x')], [], CONTEXT, evPolicy(equalScalar), 1.5),
  evCaseNoMax('limit-maxitems-missing-undefined', [req('x')], [], CONTEXT, evPolicy(equalScalar)),
  evCase('policy-async-equal-not-invoked', [req('x')],
    [known('x', 1), known('x', 2)], CONTEXT, evPolicy({ $cb: 'equal-async', effect: 'equal' }), 8),
  evCase('policy-async-rank-not-invoked', [req('x')],
    [known('x', 1), known('x', 2)], CONTEXT, evPolicy(equalScalar, { rank: { $cb: 'rank-async', effect: 'rank' } }), 8),
  evCase('policy-rank-nan-fails', [req('x')],
    [known('x', 1), known('x', 2)], CONTEXT, evPolicy(equalScalar, { rank: rankConst(NaN) }), 8),
  evCase('policy-rank-infinity-fails', [req('x')],
    [known('x', 1)], CONTEXT, evPolicy(equalScalar, { rank: rankConst(Infinity) }), 8),
  evCase('policy-rank-promise-rejected-fails', [req('x')],
    [known('x', 1), known('x', 2)], CONTEXT,
    evPolicy(equalScalar, { rank: rankReturn(special('promise-reject', { message: 'PRIVATE' })) }), 8),
  evCase('policy-rank-promise-resolved-fails', [req('x')],
    [known('x', 1), known('x', 2)], CONTEXT,
    evPolicy(equalScalar, { rank: rankReturn(special('promise-resolve', { value: 1 })) }), 8),
  evCase('policy-rank-bool-true-fails', [req('x')],
    [known('x', 1)], CONTEXT, evPolicy(equalScalar, { rank: rankConst(true) }), 8),
  evCase('policy-rank-throw-fails', [req('x')],
    [known('x', 1), known('x', 2)], CONTEXT, evPolicy(equalScalar, { rank: rankThrow('PRIVATE') }), 8),
  evCase('policy-equal-nonboolean-fails', [req('x')],
    [known('x', 1), known('x', 2)], CONTEXT, evPolicy(eqReturn(1)), 8),
  evCase('policy-equal-promise-rejected-fails', [req('x')],
    [known('x', 1), known('x', 2)], CONTEXT,
    evPolicy(eqReturn(special('promise-reject', { message: 'PRIVATE' }))), 8),
  evCase('policy-equal-throw-fails', [req('x')],
    [known('x', 1), known('x', 2)], CONTEXT, evPolicy(eqThrow('PRIVATE')), 8),
  evCase('observation-without-source-throws', [req('x')],
    [{ key: 'x', origin: 'authority', state: 'known', value: 1 }], CONTEXT, evPolicy(equalScalar), 8),
  evCase('observation-null-source-throws', [req('x')],
    [{ key: 'x', origin: 'authority', state: 'known', value: 1, source: null }], CONTEXT, evPolicy(equalScalar), 8),
  evCase('context-without-revisions-throws', [req('x')], [known('x', 1)],
    { scope: 'tenant-a', asOf: 10 }, evPolicy(equalScalar), 8),
  evCase('requirements-undefined-throws', undefined, [known('x', 1)], CONTEXT, evPolicy(equalScalar), 8),
  evCase('accepts-missing-throws', [{ key: 'x' }], [], CONTEXT, evPolicy(equalScalar), 8),
];

// ---------------------------------------------------------------- standard-evidence: invalidateEvidence

const RESOLVE_COUNT = evidenceCases.length;

const INV_KEYS = ['source', 'derived', 'candidate', 'independent', 'untracked', 'dependent'];
const INV_DEPS = [
  { key: 'source', dependsOn: [] },
  { key: 'derived', dependsOn: ['source'] },
  { key: 'candidate', dependsOn: ['derived'] },
  { key: 'independent', dependsOn: [] },
  { key: 'dependent', dependsOn: ['untracked'] },
];

evidenceCases.push(
  invCase('invalidate-explicit-chain-plus-undeclared', INV_KEYS, ['source'], INV_DEPS),
  invCase('invalidate-empty-changed-retains-all', INV_KEYS, [], INV_DEPS),
  invCase('invalidate-partial-change-propagates-downstream', ['a', 'b', 'c', 'd'],
    ['c'], [{ key: 'a', dependsOn: [] }, { key: 'b', dependsOn: ['a'] }, { key: 'c', dependsOn: ['b'] }, { key: 'd', dependsOn: ['c'] }]),
  invCase('invalidate-cycle-two', ['a', 'b'], ['a'],
    [{ key: 'a', dependsOn: ['b'] }, { key: 'b', dependsOn: ['a'] }]),
  invCase('invalidate-self-loop', ['a', 'b'], ['a'], [{ key: 'a', dependsOn: ['a'] }]),
  invCase('invalidate-duplicate-declaration', ['a', 'b'], ['a'],
    [{ key: 'a', dependsOn: [] }, { key: 'a', dependsOn: [] }]),
  invCase('invalidate-duplicate-parent', ['a', 'b'], ['a'], [{ key: 'b', dependsOn: ['a', 'a'] }]),
  invCase('invalidate-undeclared-key-in-declaration', ['a', 'b'], ['a'], [{ key: 'missing', dependsOn: [] }]),
  invCase('invalidate-unknown-parent', ['a', 'b'], ['a'], [{ key: 'a', dependsOn: ['missing'] }]),
  invCase('invalidate-changed-not-in-keys', ['a', 'b'], ['missing'], []),
  invCase('invalidate-duplicate-keys', ['a', 'b', 'a'], ['a'], []),
  invCase('invalidate-blank-key', ['a', '  '], ['a'], []),
  invCase('invalidate-empty-changed-key-not-in-keys', ['a', 'b'], ['missing'], []),
  invCase('invalidate-limit-maxdependencies-zero-with-edge', ['a', 'b'], ['a'], [{ key: 'b', dependsOn: ['a'] }],
    { maxItems: 32, maxDependencies: 0 }),
  invCase('invalidate-limit-keys-over-maxitems', ['a', 'b'], ['a'], [], { maxItems: 1, maxDependencies: 64 }),
  invCase('invalidate-limit-cumulative-edges', ['a', 'b', 'c'], ['a'],
    [{ key: 'b', dependsOn: ['a'] }, { key: 'c', dependsOn: ['b'] }], { maxItems: 32, maxDependencies: 1 }),
  invCase('invalidate-limit-maxitems-invalid-negative', ['a', 'b'], [], [], { maxItems: -1, maxDependencies: 64 }),
  invCase('invalidate-limit-maxdependencies-invalid-negative', ['a', 'b'], ['a'], [], { maxItems: 32, maxDependencies: -1 }),
  invCase('invalidate-limit-changed-over-maxitems', ['a', 'b'], ['a', 'b'], [], { maxItems: 1, maxDependencies: 64 }),
  invCase('invalidate-limit-declarations-over-maxitems', ['a', 'b'], ['a'],
    [{ key: 'b', dependsOn: [] }, { key: 'a', dependsOn: [] }], { maxItems: 1, maxDependencies: 64 }),
  invCase('invalidate-limit-maxitems-exact', ['a'], ['a'], [], { maxItems: 1, maxDependencies: 64 }),
  invCase('invalidate-sparse-declarations-invalid', ['a', 'b'], ['a'], sparse(2, [[0, { key: 'a', dependsOn: [] }]])),
  invCase('invalidate-sparse-depends-on-invalid', ['a', 'b'], ['a'], [{ key: 'b', dependsOn: sparse(2, [[0, 'a']]) }]),
  invCase('invalidate-long-chain-order-preserved', ['a', 'b', 'c', 'd', 'e'], ['a'],
    [{ key: 'b', dependsOn: ['a'] }, { key: 'd', dependsOn: ['c'] }, { key: 'e', dependsOn: ['d'] }, { key: 'c', dependsOn: ['b'] }]),
);

// ---------------------------------------------------------------- standard-decision: selectNextDecision

const decisionCases = [
  decCase('priority-order-first-of-ties-next', [
    dec('low', { priority: 1 }), dec('high', { priority: 9 }), dec('tie', { priority: 9 }),
    dec('done', { satisfied: 'yes', priority: 100 }), dec('unused', { applicable: 'no', priority: 100 }),
    dec('optional', { required: 'no', priority: 100 }),
  ]),
  decCase('same-priority-input-order-first', [dec('tie', { priority: 9 }), dec('high', { priority: 9 }), dec('low', { priority: 1 })]),
  decCase('dependency-blocks-higher-priority', [
    dec('grand', { dependsOn: ['child'], priority: 99 }),
    dec('child', { dependsOn: ['parent'], satisfied: 'yes', priority: 98 }),
    dec('parent'),
  ]),
  decCase('parent-satisfied-unblocks-grand', [
    dec('grand', { dependsOn: ['child'], priority: 99 }),
    dec('child', { dependsOn: ['parent'], satisfied: 'yes', priority: 98 }),
    dec('parent', { satisfied: 'yes' }),
  ]),
  decCase('all-satisfied-ready', [dec('a', { satisfied: 'yes' }), dec('b', { satisfied: 'yes' })]),
  decCase('skipped-parent-blocks-child', [dec('parent', { applicable: 'no', satisfied: 'yes' }), dec('child', { dependsOn: ['parent'] })]),
  decCase('optional-parent-satisfied-feeds-child', [dec('parent', { required: 'no', satisfied: 'yes' }), dec('child', { dependsOn: ['parent'] })]),
  decCase('optional-parent-unsatisfied-blocks-child', [dec('parent', { required: 'no' }), dec('child', { dependsOn: ['parent'] })]),
  decCase('unknown-applicability-unresolved', [dec('x', { applicable: 'unknown' })]),
  decCase('conflict-applicability-conflict', [dec('x', { applicable: 'conflict' })]),
  decCase('unknown-necessity-unresolved', [dec('x', { required: 'unknown' })]),
  decCase('conflict-necessity-conflict', [dec('x', { required: 'conflict' })]),
  decCase('unknown-satisfaction-unresolved', [dec('x', { satisfied: 'unknown' })]),
  decCase('conflict-satisfaction-conflict-status', [dec('x', { satisfied: 'conflict' })]),
  decCase('required-unknown-with-satisfied-yes-unresolved', [dec('x', { required: 'unknown', satisfied: 'yes' })]),
  decCase('not-applicable-dominates-other-uncertainty',
    [dec('x', { applicable: 'no', required: 'unknown', satisfied: 'conflict' })]),
  decCase('blocked-by-lists-unavailable-parents-in-order', [
    dec('p1', { applicable: 'no' }), dec('p2', { satisfied: 'yes' }), dec('p3', { applicable: 'no' }),
    dec('child', { dependsOn: ['p1', 'p2', 'p3'] }),
  ]),
  decCase('satisfied-but-blocked-is-blocked', [
    dec('child', { dependsOn: ['parent'], satisfied: 'yes', priority: 5 }), dec('parent'),
  ]),
  decCase('eligible-beats-ready-status-selection', [
    dec('done', { satisfied: 'yes' }), dec('ask', { satisfied: 'no', priority: 3 }),
  ]),
  decCase('duplicate-decision-invalid', [dec('a'), dec('a')]),
  decCase('priority-infinity-invalid', [dec('a', { priority: Infinity })]),
  decCase('priority-nan-invalid', [dec('a', { priority: NaN })]),
  decCase('blank-key-invalid', [dec('  ')]),
  decCase('unknown-condition-invalid', [dec('a', { applicable: 'maybe' })]),
  decCase('priority-missing-invalid', [{ key: 'a', dependsOn: [], applicable: 'yes', required: 'yes', satisfied: 'no' }]),
  decCase('sparse-decisions-invalid', sparse(2, [[0, dec('a')]])),
  decCase('dependency-cycle-two-invalid', [dec('a', { dependsOn: ['b'] }), dec('b', { dependsOn: ['a'] })]),
  decCase('self-dependency-invalid', [dec('a', { dependsOn: ['a'] })]),
  decCase('duplicate-depends-on-invalid', [dec('a'), dec('b', { dependsOn: ['a', 'a'] })]),
  decCase('unknown-depends-on-invalid', [dec('a', { dependsOn: ['ghost'] })]),
  decCase('sparse-depends-on-invalid', [dec('a'), dec('b', { dependsOn: sparse(1, []) })]),
  decCase('limit-decisions-over-maxitems', [dec('a'), dec('b')], { maxItems: 1, maxDependencies: 64 }),
  decCase('limit-maxitems-negative', [dec('a')], { maxItems: -1, maxDependencies: 64 }),
  decCase('limit-maxdependencies-negative', [dec('a')], { maxItems: 32, maxDependencies: -1 }),
  decCase('limit-cumulative-edges', [dec('a'), dec('b', { dependsOn: ['a'] }), dec('c', { dependsOn: ['b'] })],
    { maxItems: 32, maxDependencies: 1 }),
  decCase('limit-maxitems-exact-one-decision', [dec('a')], { maxItems: 1, maxDependencies: 64 }),
  decCase('empty-decisions-zero-limits-ready', [], { maxItems: 0, maxDependencies: 0 }),
  decCase('empty-decisions-standard-limits-ready', []),
  decCase('higher-priority-eligible-beats-lower', [dec('a', { priority: 1 }), dec('b', { priority: 9 })]),
];

// ---------------------------------------------------------------- standard-candidates: prepareCandidates

const BASE_ASSESS = assessByValue([[-99, 'excluded', 'HARD_CONSTRAINT'], [0, 'unknown', 'NOT_VERIFIED']], ['eligible']);

const candCases = [
  candCase('available-sorted-stable-and-issues',
    src([entry('low', 1), entry('bad', -99), entry('high', 3), entry('tie', 3)]),
    CURRENT,
    candPolicy(BASE_ASSESS, projectById({ low: projection('low', 1), bad: projection('bad', -99), high: projection('high', 3), tie: projection('tie', 3) })),
    LIMITS, FXLOG),
  candCase('reverse-input-tie-keeps-input-order',
    src([entry('tie', 3), entry('high', 3), entry('low', 1), entry('bad', -99)]),
    CURRENT,
    candPolicy(BASE_ASSESS, projectById({ low: projection('low', 1), bad: projection('bad', -99), high: projection('high', 3), tie: projection('tie', 3) })),
    LIMITS, FXLOG),
  candCase('assessment-unknown-marks-incomplete',
    src([entry('low', 1), entry('unknown', 0), entry('high', 3)]),
    CURRENT,
    candPolicy(BASE_ASSESS, projectById({ low: projection('low', 1), unknown: projection('unknown', 0), high: projection('high', 3) })),
    LIMITS),
  candCase('visit-limit-and-source-incomplete',
    src([entry('low', 1), entry('unknown', 0), entry('high', 3)], 'incomplete'),
    CURRENT,
    candPolicy(BASE_ASSESS, projectById({ low: projection('low', 1), unknown: projection('unknown', 0) })),
    { maxVisited: 2, maxReturned: 2 }),
  candCase('result-limit-caps-returned',
    src([entry('a', 1), entry('b', 2), entry('c', 3)]),
    CURRENT,
    candPolicy(assessByValue([], ['eligible']), projectById({ a: projection('a', 1), b: projection('b', 2), c: projection('c', 3) })),
    { maxVisited: 16, maxReturned: 1 }),
  candCase('exact-budget-complete-recommended',
    src([entry('one', 1)]),
    CURRENT,
    candPolicy(assessByValue([], ['eligible']), projectById({ one: projection('one', 1) })),
    { maxVisited: 1, maxReturned: 1 }),
  candCase('empty-entries-complete-empty', src([]), CURRENT,
    candPolicy(BASE_ASSESS, projectById({})), LIMITS),
  candCase('all-excluded-empty-complete', src([entry('bad', -99)]), CURRENT,
    candPolicy(BASE_ASSESS, projectById({ bad: projection('bad', -99) })), LIMITS),
  candCase('incomplete-source-empty-unknown', src([], 'incomplete'), CURRENT,
    candPolicy(BASE_ASSESS, projectById({})), LIMITS),
  candCase('visit-limit-zero-unknown-status', src([entry('one', 1)]), CURRENT,
    candPolicy(assessByValue([], ['eligible']), projectById({ one: projection('one', 1) })),
    { maxVisited: 0, maxReturned: 1 }),
  candCase('result-limit-zero-unknown-status', src([entry('one', 1)]), CURRENT,
    candPolicy(assessByValue([], ['eligible']), projectById({ one: projection('one', 1) })),
    { maxVisited: 1, maxReturned: 0 }),
  candCase('source-failed-failure', { scope: 'tenant-a', revision: 'r2', status: 'failed' }, CURRENT,
    candPolicy(BASE_ASSESS, projectById({})), LIMITS),
  candCase('assess-failed-stops-before-projection',
    src([entry('good', 1), entry('bad', 2)]),
    CURRENT,
    candPolicy(assessByValue([[2, 'failed', 'PRIVATE']], ['eligible']), projectById({ good: projection('good', 1) })),
    LIMITS, FXLOG),
  candCase('assess-throw-failure', src([entry('one', 1)]), CURRENT,
    candPolicy(assessThrow('PRIVATE'), projectById({ one: projection('one', 1) })), LIMITS),
  candCase('project-throw-failure', src([entry('good', 1), entry('bad', 2)]), CURRENT,
    candPolicy(assessByValue([], ['eligible']), projectThrowOn('bad', 'PRIVATE', { good: projection('good', 1) })),
    LIMITS, FXLOG),
  candCase('stale-scope-source', src([entry('one', 1)]), { scope: 'other', revision: 'r2' },
    candPolicy(BASE_ASSESS, projectById({})), LIMITS),
  candCase('stale-revision-source', src([entry('one', 1)]), { scope: 'tenant-a', revision: 'r3' },
    candPolicy(BASE_ASSESS, projectById({})), LIMITS),
  candCase('stale-candidate-entry', src([entry('one', 1, { scope: 'tenant-b' })]), CURRENT,
    candPolicy(BASE_ASSESS, projectById({})), LIMITS),
  candCase('duplicate-entry-id-invalid', src([entry('one', 1), entry('one', -1)]), CURRENT,
    candPolicy(BASE_ASSESS, projectById({})), LIMITS),
  candCase('entry-id-constructor-invalid', src([entry('constructor', 1)]), CURRENT,
    candPolicy(BASE_ASSESS, projectById({})), LIMITS),
  candCase('entry-id-prototype-invalid', src([entry('prototype', 1)]), CURRENT,
    candPolicy(BASE_ASSESS, projectById({})), LIMITS),
  candCase('entry-id-blank-invalid', src([entry('bad id', 1)]), CURRENT,
    candPolicy(BASE_ASSESS, projectById({})), LIMITS),
  candCase('entry-missing-value-invalid', src([{ id: 'one', scope: 'tenant-a', revision: 'r2' }]), CURRENT,
    candPolicy(BASE_ASSESS, projectById({})), LIMITS),
  candCase('sparse-entries-invalid', src(sparse(2, [[0, entry('one', 1)]])), CURRENT,
    candPolicy(BASE_ASSESS, projectById({})), LIMITS),
  candCase('null-entry-invalid', src([null]), CURRENT,
    candPolicy(BASE_ASSESS, projectById({})), LIMITS),
  candCase('limit-entries-4097', src(sparse(4097, [])), CURRENT,
    candPolicy(BASE_ASSESS, projectById({})), LIMITS),
  candCase('limit-labels-33', src([entry('one', 1)]), CURRENT,
    candPolicy(assessByValue([], ['eligible']), projectById({ one: projection('one', 1) }),
      Array.from({ length: 33 }, (_, i) => `L${i}`)),
    LIMITS),
  candCase('labels-32-accepted-available', src([entry('one', 1)]), CURRENT,
    candPolicy(assessByValue([], ['eligible']),
      projectById({ one: { label: 'one', priority: 1, cells: Array.from({ length: 32 }, (_, i) => `c${i}`), reason: 'R', recommended: true } }),
      Array.from({ length: 32 }, (_, i) => `L${i}`)),
    LIMITS),
  candCase('label-blank-invalid', src([entry('one', 1)]), CURRENT,
    candPolicy(assessByValue([], ['eligible']), projectById({ one: projection('one', 1) }), ['  ']),
    LIMITS),
  candCase('labels-duplicate-invalid', src([entry('one', 1)]), CURRENT,
    candPolicy(assessByValue([], ['eligible']), projectById({ one: projection('one', 1) }), ['X', 'X']),
    LIMITS),
  candCase('scope-blank-invalid', src([entry('one', 1)]), { scope: ' ', revision: 'r2' },
    candPolicy(BASE_ASSESS, projectById({})), LIMITS),
  candCase('maxreturned-257-limit', src([entry('one', 1)]), CURRENT,
    candPolicy(BASE_ASSESS, projectById({})), { maxVisited: 16, maxReturned: 257 }),
  candCase('maxvisited-4097-limit', src([entry('one', 1)]), CURRENT,
    candPolicy(BASE_ASSESS, projectById({})), { maxVisited: 4097, maxReturned: 16 }),
  candCase('maxvisited-exact-4096-available', src([entry('one', 1), entry('two', 2)]), CURRENT,
    candPolicy(assessByValue([], ['eligible']),
      projectById({ one: projection('one', 1), two: projection('two', 2) })),
    { maxVisited: 4096, maxReturned: 2 }),
  candCase('projection-priority-infinite-failure', src([entry('one', 1)]), CURRENT,
    candPolicy(assessByValue([], ['eligible']),
      projectById({ one: { label: 'one', priority: Infinity, cells: ['1'] } })),
    LIMITS),
  candCase('projection-priority-string-failure', src([entry('one', 1)]), CURRENT,
    candPolicy(assessByValue([], ['eligible']),
      projectById({ one: { label: 'one', priority: '3', cells: ['1'] } })),
    LIMITS),
  candCase('projection-cells-wrong-length-failure', src([entry('one', 1)]), CURRENT,
    candPolicy(assessByValue([], ['eligible']),
      projectById({ one: { label: 'one', priority: 1, cells: [] } })),
    LIMITS),
  candCase('projection-recommended-without-reason-failure', src([entry('one', 1)]), CURRENT,
    candPolicy(assessByValue([], ['eligible']),
      projectById({ one: { label: 'one', priority: 1, recommended: true, cells: ['1'] } })),
    LIMITS),
  candCase('projection-blank-label-failure', src([entry('one', 1)]), CURRENT,
    candPolicy(assessByValue([], ['eligible']),
      projectById({ one: { label: '  ', priority: 1, cells: ['1'] } })),
    LIMITS),
  candCase('projection-cells-oversize-failure', src([entry('one', 1)]), CURRENT,
    candPolicy(assessByValue([], ['eligible']),
      projectById({ one: { label: 'one', priority: 1, cells: ['字'.repeat(400)] } })),
    LIMITS),
  candCase('projection-cells-empty-allowed', src([entry('one', 1)]), CURRENT,
    candPolicy(assessByValue([], ['eligible']),
      projectById({ one: { label: 'one', priority: 1, cells: [''], reason: 'R', recommended: true } })),
    LIMITS),
  candCase('projection-scope-reason-carried-not-recommended-false', src([entry('one', 1)]), CURRENT,
    candPolicy(assessByValue([], ['eligible']),
      projectById({ one: { label: 'one', priority: 1, cells: ['1'], reason: 'R', scope: 'tenant-a', recommended: false } })),
    LIMITS),
  candCase('comparison-two-labels',
    src([entry('current', 7), entry('downtime', 10), entry('unknown', 0), entry('wrong', -1)]),
    CURRENT,
    candPolicy(
      assessByValue([[0, 'unknown', 'SOLVE_UNKNOWN'], [-1, 'excluded', 'NOT_APPLICABLE']], ['eligible']),
      projectById({
        current: { label: 'current', priority: 0, scope: 'shop-v1', reason: 'Different policy scenario', cells: ['shop-v1', '7'] },
        downtime: { label: 'downtime', priority: 0, scope: 'shop-v2', reason: 'Different policy scenario', cells: ['shop-v2', '10'] },
        unknown: { label: 'unknown', priority: 0, scope: 'shop-v3', reason: 'Different policy scenario', cells: ['shop-v3', '0'] },
        wrong: { label: 'wrong', priority: 0, scope: 'shop-v4', reason: 'Different policy scenario', cells: ['shop-v4', '1'] },
      }),
      ['Policy', 'Slots'],
    ),
    LIMITS),
  candCase('assess-async-not-invoked', src([entry('one', 1)]), CURRENT,
    candPolicy({ $cb: 'assess-async', effect: 'assess' }, projectById({ one: projection('one', 1) })), LIMITS),
  candCase('project-async-not-invoked', src([entry('one', 1)]), CURRENT,
    candPolicy(assessByValue([], ['eligible']), { $cb: 'project-async', effect: 'project' }), LIMITS),
  candCase('assess-returns-rejected-promise-failure', src([entry('one', 1)]), CURRENT,
    candPolicy(assessReturn(special('promise-reject', { message: 'PRIVATE' })), projectById({})), LIMITS),
  candCase('project-returns-rejected-promise-failure', src([entry('one', 1)]), CURRENT,
    candPolicy(assessByValue([], ['eligible']), projectReturn(special('promise-reject', { message: 'PRIVATE' }))), LIMITS),
  candCase('assessment-non-object-failure', src([entry('one', 1)]), CURRENT,
    candPolicy(assessReturn(7), projectById({})), LIMITS),
  candCase('assessment-array-failure', src([entry('one', 1)]), CURRENT,
    candPolicy(assessReturn([]), projectById({})), LIMITS),
  candCase('assessment-unknown-reason-blank-failure', src([entry('one', 1)]), CURRENT,
    candPolicy(assessConst('unknown', '  '), projectById({})), LIMITS),
  candCase('assessment-status-bogus-failure', src([entry('one', 1)]), CURRENT,
    candPolicy(assessConst('maybe', 'R'), projectById({})), LIMITS),
  candCase('duplicate-id-after-visit-limit', src([entry('a', 1), entry('a', 2), entry('b', 3)]), CURRENT,
    candPolicy(assessByValue([], ['eligible']), projectById({ a: projection('a', 1), b: projection('b', 3) })),
    { maxVisited: 2, maxReturned: 2 }),
  candCase('entries-dict-not-array-invalid',
    { scope: 'tenant-a', revision: 'r2', status: 'complete', entries: { a: 1 } }, CURRENT,
    candPolicy(BASE_ASSESS, projectById({})), LIMITS),
  candCase('entries-missing-throws', { scope: 'tenant-a', revision: 'r2', status: 'complete' }, CURRENT,
    candPolicy(BASE_ASSESS, projectById({})), LIMITS),
  candCase('comparisonlabels-missing-throws', src([entry('one', 1)]), CURRENT,
    { assess: assessByValue([], ['eligible']), project: projectById({}) }, LIMITS),
  candCase('maxreturned-exact-256-available',
    src(Array.from({ length: 256 }, (_, i) => entry(`c${i}`, i))),
    CURRENT,
    candPolicy(assessByValue([], ['eligible']),
      projectById(Object.fromEntries(Array.from({ length: 256 }, (_, i) => [`c${i}`, projection(`c${i}`, i)])))),
    { maxVisited: 256, maxReturned: 256 }),
];

// 65536-byte boundary: labels computed so JSON.stringify({options, comparison}) is exactly 65535
// (accepted) and 65536 (LIMIT). Computed once here; the wire carries the exact strings, so the
// Python replay never recomputes anything — it just emits the same option/comparison shapes.
function boundaryLabels(target) {
  const n = 256;
  const probe = labels => {
    const options = labels.map((label, i) => ({ id: `c${i}`, label, reason: 'R', recommended: true }));
    const comparison = [{ label: 'L', cells: Object.fromEntries(labels.map((_, i) => [`c${i}`, 'y'])) }];
    return Buffer.byteLength(JSON.stringify({ options, comparison }));
  };
  const uniform = k => Array.from({ length: n }, () => 'x'.repeat(k));
  const base = Math.floor((target - 17496) / 256) - 4; // 与精确字节数保持 ≥1024 的调整余量
  const measured = probe(uniform(base));
  const per = target - measured;
  if (per < 0 || per > n * 800) throw new Error(`BOUNDARY_DELTA_OUT_OF_RANGE ${per}`);
  const add = Math.floor(per / n);
  const rem = per % n;
  const labels = uniform(base).map((label, i) => label + 'x'.repeat(add + (i < rem ? 1 : 0)));
  if (probe(labels) !== target || labels.some(label => label.length > 1024)) {
    throw new Error(`BOUNDARY_MISSED ${probe(labels)}`);
  }
  return labels;
}

// TS 判据是 `> 65536`：恰好 65535/65536 字节都接受，65537 才 LIMIT——两侧各钉一条。
for (const [name, target] of [
  ['json-bytes-exact-65535-available', 65535],
  ['json-bytes-exact-65536-boundary-available', 65536],
  ['json-bytes-exact-65537-limit', 65537],
]) {
  const labels = boundaryLabels(target);
  candCases.push(candCase(name,
    src(labels.map((label, i) => entry(`c${i}`, i))),
    CURRENT,
    candPolicy(assessByValue([], ['eligible']),
      projectById(Object.fromEntries(labels.map((label, i) => [`c${i}`, { label, priority: i, reason: 'R', recommended: true, cells: ['y'] }]))),
      ['L']),
    { maxVisited: 256, maxReturned: 256 }));
}

export const scenarios = [
  { name: 'standard-evidence', cases: evidenceCases.slice(0, RESOLVE_COUNT) },
  { name: 'standard-evidence-invalidate', cases: evidenceCases.slice(RESOLVE_COUNT) },
  { name: 'standard-decision', cases: decisionCases },
  { name: 'standard-candidates', cases: candCases },
];
