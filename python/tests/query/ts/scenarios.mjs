/** B03 TS reference scenarios for BoundedQueryElement, VectorQueryElement, GraphQueryElement.
 *
 * Every value a Python replay needs is encoded in `case.input` (TV list) and `case.doubles`:
 * callbacks are declarative `{"$cb": ...}` descriptors and non-wire values are `{"$special": ...}`
 * descriptors, materialized by `materialize()` on the TS side and mirrored by the Python harness.
 * Predicates/scopes count invocations through the built-in `effect-counter` double (`fx`).
 */
import { encode as E } from '../../../validation/oracle/ts/tagged.mjs';

export const extraModules = [];

const FX = { fx: { name: 'effect-counter' } };

// ---------------------------------------------------------------- descriptors -> runtime values

function special(name, params = {}) {
  return { $special: name, ...params };
}

function isStrictEq(a, b) {
  return a === b;
}

function buildCallback(spec, ctx, refs) {
  const hit = () => ctx.doubles.fx.effect(spec.effect);
  switch (spec.$cb) {
    case 'const':
      return () => { hit(); return materialize(spec.result, ctx, refs); };
    case 'identity':
      return item => { hit(); return item; };
    case 'item-gt':
      return item => { hit(); return typeof item === 'number' && item > spec.value; };
    case 'item-lt':
      return item => { hit(); return typeof item === 'number' && item < spec.value; };
    case 'item-eq':
      return item => { hit(); return isStrictEq(item, spec.value); };
    case 'field-eq':
      return item => {
        hit();
        return item !== null && typeof item === 'object' && isStrictEq(item[spec.field], spec.value);
      };
    case 'field-gt':
      return item => {
        hit();
        return item !== null && typeof item === 'object' && typeof item[spec.field] === 'number' && item[spec.field] > spec.value;
      };
    case 'field-gte':
      return item => {
        hit();
        return item !== null && typeof item === 'object' && typeof item[spec.field] === 'number' && item[spec.field] >= spec.value;
      };
    case 'throw-error':
      return () => { hit(); throw new Error(spec.message); };
    case 'promise-reject':
      return () => { hit(); return Promise.reject(new Error(spec.message)); };
    case 'promise-resolve':
      return () => { hit(); return Promise.resolve(materialize(spec.value, ctx, refs)); };
    case 'thenable-getter':
      return () => {
        hit();
        const out = {};
        Object.defineProperty(out, 'then', {
          get() { ctx.doubles.fx.effect('then-read'); throw new Error('must not read then'); },
        });
        return out;
      };
    case 'mutate-limits':
      return () => {
        hit();
        if ('maxVisited' in spec) refs.limits.maxVisited = spec.maxVisited;
        if ('maxReturned' in spec) refs.limits.maxReturned = spec.maxReturned;
        return spec.result;
      };
    case 'mutate-source-pop':
      return () => {
        hit();
        if (refs.source.length > 0) refs.source.pop();
        return spec.result;
      };
    case 'mutate-source-push':
      return () => {
        hit();
        refs.source.push(materialize(spec.item, ctx, refs));
        return spec.result;
      };
    case 'scope-mutate-query':
      return item => {
        hit();
        if (!('mutateOnItem' in spec) || item === spec.mutateOnItem) {
          refs.query.splice(0, refs.query.length, ...spec.replacement);
        }
        return spec.result;
      };
    case 'scope-mutate-alias-item':
      return item => {
        hit();
        refs.source[spec.index].item = materialize(spec.newItem, ctx, refs);
        return item !== null && typeof item === 'object' && isStrictEq(item[spec.field], spec.value);
      };
    default:
      throw new Error(`UNKNOWN_CB ${spec.$cb}`);
  }
}

const SPECIALS = {
  'async-fn': () => async () => true,
  'gen-fn': () => function* gen() { yield true; },
  'getter-object': (marker, ctx) => {
    const out = {};
    for (const k of Object.keys(marker.props)) {
      Object.defineProperty(out, k, {
        enumerable: true,
        configurable: true,
        get() { ctx.doubles.fx.effect(`get:${k}`); return materialize(marker.props[k], ctx); },
      });
    }
    return out;
  },
  'changing-getter-candidate': (marker, ctx) => {
    const reads = { id: 0, vector: 0 };
    const candidate = { item: marker.item };
    Object.defineProperty(candidate, 'id', {
      enumerable: true,
      get() {
        reads.id += 1;
        ctx.doubles.fx.effect('id-read');
        return reads.id === 1 ? marker.id : marker.laterId;
      },
    });
    Object.defineProperty(candidate, 'vector', {
      enumerable: true,
      get() {
        reads.vector += 1;
        ctx.doubles.fx.effect('vector-read');
        return materialize(reads.vector === 1 ? marker.vector : marker.laterVector, ctx);
      },
    });
    return candidate;
  },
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
    if (Object.prototype.hasOwnProperty.call(value, '$cb')) return buildCallback(value, ctx, refs);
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

function runBounded(api, args, ctx) {
  const refs = {};
  const source = materialize(args[0], ctx, refs);
  refs.source = source;
  const limits = materialize(args[2], ctx, refs);
  refs.limits = limits;
  const predicate = materialize(args[1], ctx, refs);
  return new api.BoundedQueryElement().select(source, predicate, limits);
}

function runVector(api, args, ctx) {
  const refs = {};
  const source = materialize(args[0], ctx, refs);
  refs.source = source;
  const query = materialize(args[1], ctx, refs);
  refs.query = query;
  const options = materialize(args[3], ctx, refs);
  const inScope = materialize(args[2], ctx, refs);
  return new api.VectorQueryElement().search(source, query, inScope, options);
}

function runGraph(api, args, ctx) {
  const edges = materialize(args[0], ctx, {});
  const options = materialize(args[1], ctx, {});
  return new api.GraphQueryElement().search(edges, options);
}

// Callback descriptor helpers (all pure data, encoded into input with E()).
const pConst = result => ({ $cb: 'const', effect: 'predicate', result });
const sConst = result => ({ $cb: 'const', effect: 'scope', result });

// ---------------------------------------------------------------- BoundedQueryElement cases

const bCase = (name, source, pred, limits) => ({
  case: `standard-query/${name}`, input: [E(source), E(pred), E(limits)], doubles: FX, run: runBounded,
});

const orders = [{ id: 'o1', total: 12 }, { id: 'o2', total: 4 }, { id: 'o3', total: 14 }];
const inventory = [{ sku: 'B', available: 0 }, { sku: 'A', available: 5 }];

const boundedCases = [
  bCase('qualification-complete', orders, { $cb: 'field-gte', effect: 'predicate', field: 'total', value: 10 }, { maxVisited: 3, maxReturned: 2 }),
  bCase('inventory-complete', inventory, { $cb: 'field-gt', effect: 'predicate', field: 'available', value: 0 }, { maxVisited: 2, maxReturned: 2 }),
  bCase('early-result-limit-no-peek', orders, { $cb: 'field-gt', effect: 'predicate', field: 'total', value: -100 }, { maxVisited: 3, maxReturned: 1 }),
  bCase('visit-limit-never-invokes-next', orders, pConst(false), { maxVisited: 1, maxReturned: 2 }),
  bCase('empty-source-zero-limits', [], pConst(true), { maxVisited: 0, maxReturned: 0 }),
  bCase('empty-source-nonzero-limits', [], pConst(true), { maxVisited: 5, maxReturned: 5 }),
  bCase('zero-returned-and-zero-visited-nonempty', orders, pConst(true), { maxVisited: 0, maxReturned: 0 }),
  bCase('zero-returned-nonempty', orders, pConst(true), { maxVisited: 1, maxReturned: 0 }),
  bCase('zero-visited-nonempty', orders, pConst(true), { maxVisited: 0, maxReturned: 1 }),
  bCase('last-item-exactly-fills-result-budget', inventory, { $cb: 'field-gt', effect: 'predicate', field: 'available', value: 0 }, { maxVisited: 2, maxReturned: 1 }),
  bCase('partial-query-does-not-prove-absence', orders, { $cb: 'field-eq', effect: 'predicate', field: 'id', value: 'o3' }, { maxVisited: 1, maxReturned: 1 }),
  bCase('exact-both-limits-on-last-element', [1, 2, 3], { $cb: 'item-gt', effect: 'predicate', value: 0 }, { maxVisited: 3, maxReturned: 3 }),
  bCase('result-filled-before-last-element', [1, 2, 3], { $cb: 'item-gt', effect: 'predicate', value: 0 }, { maxVisited: 3, maxReturned: 2 }),
  bCase('visit-limit-exact-one-beyond', [1, 2, 3], pConst(false), { maxVisited: 2, maxReturned: 5 }),
  bCase('visit-limit-equals-length-complete', [1, 2], pConst(false), { maxVisited: 2, maxReturned: 5 }),
  bCase('max-safe-integer-limits', [1, 2, 3], { $cb: 'item-gt', effect: 'predicate', value: 1 }, { maxVisited: Number.MAX_SAFE_INTEGER, maxReturned: Number.MAX_SAFE_INTEGER }),
  bCase('neg-zero-limits-treated-as-zero', [1, 2, 3], pConst(true), { maxVisited: -0, maxReturned: -0 }),
  bCase('neg-zero-maxreturned-zero-result-limit', [1, 2, 3], pConst(true), { maxVisited: 5, maxReturned: -0 }),
  bCase('float-integer-valued-limits-accepted', [1, 2, 3], { $cb: 'item-gt', effect: 'predicate', value: 1 }, { maxVisited: 2.0, maxReturned: 2.0 }),
  bCase('invalid-source-null', null, pConst(true), { maxVisited: 1, maxReturned: 1 }),
  bCase('invalid-source-object', { 0: 'a', length: 1 }, pConst(true), { maxVisited: 1, maxReturned: 1 }),
  bCase('invalid-source-string', 'abc', pConst(true), { maxVisited: 1, maxReturned: 1 }),
  bCase('invalid-predicate-null', [1, 2], null, { maxVisited: 1, maxReturned: 1 }),
  bCase('invalid-predicate-number', [1, 2], 7, { maxVisited: 1, maxReturned: 1 }),
  bCase('invalid-predicate-object', [1, 2], {}, { maxVisited: 1, maxReturned: 1 }),
  bCase('limits-null', [1, 2], pConst(true), null),
  bCase('limits-array', [1, 2], pConst(true), [1, 1]),
  bCase('limits-number', [1, 2], pConst(true), 5),
  bCase('limits-string', [1, 2], pConst(true), 'ab'),
  bCase('limits-boolean', [1, 2], pConst(true), true),
];

for (const [label, v] of [
  ['neg1', -1], ['float', 1.5], ['nan', NaN], ['inf', Infinity], ['neg-inf', -Infinity],
  ['unsafe-int', Number.MAX_SAFE_INTEGER + 1], ['bool-true', true], ['bool-false', false],
  ['string', '1'], ['null', null], ['undef', undefined],
]) {
  boundedCases.push(bCase(`invalid-maxvisited-${label}`, [1, 2, 3], pConst(true), { maxVisited: v, maxReturned: 1 }));
  boundedCases.push(bCase(`invalid-maxreturned-${label}`, [1, 2, 3], pConst(true), { maxVisited: 1, maxReturned: v }));
}
boundedCases.push(
  bCase('missing-maxvisited-key', [1, 2, 3], pConst(true), { maxReturned: 1 }),
  bCase('missing-maxreturned-key', [1, 2, 3], pConst(true), { maxVisited: 1 }),
  bCase('missing-both-keys', [1, 2, 3], pConst(true), {}),
  bCase('async-predicate-rejected-without-calling', [1, 2], special('async-fn'), { maxVisited: 2, maxReturned: 1 }),
  bCase('async-predicate-rejected-after-invalid-limits', [1, 2], special('async-fn'), { maxVisited: -1, maxReturned: 1 }),
  bCase('gen-fn-predicate-returns-generator-not-bool', [1, 2], special('gen-fn'), { maxVisited: 2, maxReturned: 1 }),
  bCase('predicate-throws-domain-error', orders, { $cb: 'throw-error', effect: 'predicate', message: 'domain predicate failed' }, { maxVisited: 3, maxReturned: 3 }),
  bCase('predicate-rejected-promise-returned-sync-fn', [1], { $cb: 'promise-reject', effect: 'predicate', message: 'native' }, { maxVisited: 1, maxReturned: 1 }),
  bCase('predicate-resolved-promise-returned-sync-fn', [1], { $cb: 'promise-resolve', effect: 'predicate', value: true }, { maxVisited: 1, maxReturned: 1 }),
  bCase('predicate-thenable-getter-never-touched', [1], { $cb: 'thenable-getter', effect: 'predicate' }, { maxVisited: 1, maxReturned: 1 }),
  bCase('predicate-nonbool-on-second-element', [true, 1, false], { $cb: 'identity', effect: 'predicate' }, { maxVisited: 3, maxReturned: 3 }),
);

for (const [label, val] of [
  ['undef', undefined], ['null', null], ['zero', 0], ['one', 1], ['empty-str', ''], ['str-true', 'true'],
  ['arr', [true]], ['obj', { a: true }], ['bigint', 1n],
]) {
  boundedCases.push(bCase(`predicate-returns-nonbool-${label}`, [5, 6], pConst(val), { maxVisited: 2, maxReturned: 1 }));
}

for (const [admitted, changed, matches] of [
  [1, 3, true], [1, 3, false], [2, 0, true], [2, 0, false],
  [2, NaN, true], [2, NaN, false], [2, Infinity, true], [2, Infinity, false],
]) {
  boundedCases.push(bCase(
    `limits-mutation-admitted${admitted}-changed${String(changed)}-match${matches}`,
    [1, 2, 3],
    { $cb: 'mutate-limits', effect: 'predicate', maxVisited: changed, maxReturned: changed, result: matches },
    { maxVisited: admitted, maxReturned: admitted },
  ));
}

const sparseSource = (() => { const a = new Array(5); a[0] = 10; a[2] = 20; a[4] = 40; return a; })();
boundedCases.push(
  bCase('sparse-source-predicate-all-true-gets-undefined-holes', sparseSource, pConst(true), { maxVisited: 5, maxReturned: 10 }),
  bCase('sparse-source-numeric-gt-skips-holes', sparseSource, { $cb: 'item-gt', effect: 'predicate', value: 15 }, { maxVisited: 5, maxReturned: 10 }),
  bCase('source-pop-in-predicate-snapshot-length-kept', [1, 2, 3], { $cb: 'mutate-source-pop', effect: 'predicate', result: false }, { maxVisited: 3, maxReturned: 5 }),
  bCase('limits-getter-read-once', [1, 2, 3], { $cb: 'item-gt', effect: 'predicate', value: 0 }, special('getter-object', { props: { maxVisited: 2, maxReturned: 1 } })),
  bCase('limits-getter-read-once-before-validation', [1, 2, 3], pConst(true), special('getter-object', { props: { maxVisited: -1, maxReturned: 2 } })),
  bCase('extra-limit-getter-never-read', [1], pConst(true), special('getter-object', { props: { maxVisited: 1, maxReturned: 1, extra: 99 } })),
  bCase('source-utf16-and-lone-surrogate-items', ['\u{1D49C}', '\ue000', '\ud800', '\ud83d\ude00'], pConst(true), { maxVisited: 10, maxReturned: 10 }),
);

// ---------------------------------------------------------------- VectorQueryElement cases

const vCase = (name, source, query, scope, options) => ({
  case: `standard-vector/${name}`, input: [E(source), E(query), E(scope), E(options)], doubles: FX, run: runVector,
});

const vOptL2 = { metric: 'L2', dimension: 2, topK: 2, maxVisited: 10 };
const vOptCos = { metric: 'COSINE', dimension: 2, topK: 2, maxVisited: 10 };

const vectorCases = [
  vCase('t03-domain-scope-topk-tie', [
    { id: 'z', vector: [1, 0], item: { domain: 'repair' } },
    { id: 'foreign', vector: [NaN], item: { domain: 'inventory' } },
    { id: 'b', vector: [0, 1], item: { domain: 'repair' } },
    { id: 'a', vector: [1, 0], item: { domain: 'repair' } },
  ], [1, 0], { $cb: 'field-eq', effect: 'scope', field: 'domain', value: 'repair' }, { metric: 'COSINE', dimension: 2, topK: 2, maxVisited: 4 }),
  vCase('l2-tie-id-a-before-z-despite-source-order', [
    { id: 'z', vector: [0], item: 1 }, { id: 'a', vector: [0], item: 2 },
  ], [0], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 2 }),
  vCase('l2-visit-limit-no-peek-third-invalid-vector', [
    { id: 'z', vector: [0], item: 1 }, { id: 'a', vector: [0], item: 2 }, { id: 'late', vector: [NaN], item: 3 },
  ], [0], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 2 }),
  vCase('scope-false-excluded-candidate-id-and-vector-getters-unread', [
    special('getter-object', { props: { id: 'excluded', item: 0, vector: [9, 9] } }),
    special('getter-object', { props: { id: 'x', item: 1, vector: [1, 0] } }),
    special('getter-object', { props: { id: 'x', item: 2, vector: [1, 0] } }),
  ], [1, 0], { $cb: 'item-gt', effect: 'scope', value: 0 }, { metric: 'L2', dimension: 2, topK: 5, maxVisited: 3 }),
  vCase('duplicate-id-tie-keeps-source-index', [
    special('getter-object', { props: { id: 'excluded', item: -1, vector: [9, 9] } }),
    { id: 'x', vector: [1, 0], item: 1 },
    { id: 'x', vector: [1, 0], item: 2 },
  ], [1, 0], { $cb: 'item-gt', effect: 'scope', value: 0 }, { metric: 'L2', dimension: 2, topK: 5, maxVisited: 3 }),
  vCase('utf16-id-order-nonbmp-before-ue000', [
    { id: '\ue000', vector: [1, 0], item: 'bmp-e000' },
    { id: '\u{10000}', vector: [1, 0], item: 'nonbmp-10000' },
  ], [1, 0], sConst(true), { metric: 'COSINE', dimension: 2, topK: 2, maxVisited: 2 }),
  vCase('utf16-id-order-lone-surrogate-and-ascii', [
    { id: '\uffff', vector: [1, 0], item: 1 },
    { id: 'a', vector: [1, 0], item: 2 },
    { id: '\ud800', vector: [1, 0], item: 3 },
    { id: '\u{10000}', vector: [1, 0], item: 4 },
  ], [1, 0], sConst(true), { metric: 'COSINE', dimension: 2, topK: 4, maxVisited: 4 }),
  vCase('topk-truncation-still-complete-without-reason', [
    { id: 'd', vector: [4], item: 4 }, { id: 'c', vector: [3], item: 3 },
    { id: 'b', vector: [2], item: 2 }, { id: 'a', vector: [1], item: 1 },
  ], [0], sConst(true), { metric: 'L2', dimension: 1, topK: 2, maxVisited: 4 }),
  vCase('topk-equal-matches-complete', [
    { id: 'b', vector: [2], item: 2 }, { id: 'a', vector: [1], item: 1 },
  ], [0], sConst(true), { metric: 'L2', dimension: 1, topK: 2, maxVisited: 2 }),
  vCase('empty-source-valid-query-complete', [], [1], sConst(true), vOptL2),
  vCase('empty-source-zero-limits-complete', [], [1], sConst(true), { metric: 'L2', dimension: 1, topK: 0, maxVisited: 0 }),
  vCase('empty-source-cosine-zero-query-still-rejected', [], [0, 0], sConst(true), vOptCos),
  vCase('empty-source-wrong-dimension-query-still-rejected', [], [1], sConst(true), vOptL2),
  vCase('topk-zero-nonempty-result-limit', [{ id: 'x', vector: [1], item: 1 }], [1], sConst(true), { metric: 'L2', dimension: 1, topK: 0, maxVisited: 0 }),
  vCase('topk-zero-nonempty-maxvisited-positive-result-limit', [{ id: 'x', vector: [1], item: 1 }], [1], sConst(true), { metric: 'L2', dimension: 1, topK: 0, maxVisited: 3 }),
  vCase('maxvisited-zero-nonempty-visit-limit', [{ id: 'x', vector: [1], item: 1 }], [1], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 0 }),
  vCase('query-invalid-and-topk-zero-query-checked-first', [{ id: 'x', vector: [1], item: 1 }], [1, 2], sConst(true), { metric: 'L2', dimension: 1, topK: 0, maxVisited: 3 }),
  vCase('query-dimension-mismatch', [{ id: 'x', vector: [0], item: 1 }], [1, 0], sConst(true), { metric: 'L2', dimension: 2, topK: 1, maxVisited: 1 }),
  vCase('query-zero-norm-cosine', [{ id: 'x', vector: [1], item: 1 }], [0], sConst(true), { metric: 'COSINE', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('query-negzero-zero-norm-cosine', [{ id: 'x', vector: [1, 1], item: 1 }], [-0, 0], sConst(true), vOptCos),
  vCase('query-not-array-dimension-error', [{ id: 'x', vector: [1], item: 1 }], 'nope', sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('candidate-zero-norm-cosine', [{ id: 'z', vector: [0, 0], item: 1 }], [1, 0], sConst(true), vOptCos),
  vCase('candidate-zero-norm-l2-allowed', [{ id: 'z', vector: [0, 0], item: 1 }], [3, 4], sConst(true), vOptL2),
  vCase('candidate-zero-norm-cosine-excluded-by-scope-skipped', [{ id: 'z', vector: [0, 0], item: 0 }, { id: 'a', vector: [1, 0], item: 1 }], [1, 0], { $cb: 'item-gt', effect: 'scope', value: 0 }, vOptCos),
  vCase('candidate-nonfinite-nan-rejected-after-scope-true', [{ id: 'z', vector: [NaN], item: 1 }], [1], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('candidate-nonfinite-inf-excluded-by-scope-not-checked', [{ id: 'z', vector: [Infinity], item: 0 }, { id: 'a', vector: [2], item: 1 }], [0], { $cb: 'item-gt', effect: 'scope', value: 0 }, { metric: 'L2', dimension: 1, topK: 1, maxVisited: 2 }),
  vCase('candidate-vector-wrong-length-dimension-error', [{ id: 'x', vector: [1, 2], item: 1 }], [1], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('candidate-vector-not-array-dimension-error', [{ id: 'x', vector: 'abc', item: 1 }], [1], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('candidate-vector-missing-dimension-error', [{ id: 'x', item: 1 }], [1], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('candidate-id-empty-string-vector-id', [{ id: '', vector: [1], item: 1 }], [1], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('candidate-id-invalid-and-vector-nan-id-checked-first', [{ id: '', vector: [NaN], item: 1 }], [1], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('candidate-id-invalid-excluded-by-scope-not-checked', [{ id: '', vector: [NaN], item: 0 }, { id: 'a', vector: [1], item: 1 }], [0], { $cb: 'item-gt', effect: 'scope', value: 0 }, { metric: 'L2', dimension: 1, topK: 1, maxVisited: 2 }),
  vCase('candidate-null-vector-candidate', [null], [1], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('candidate-undefined-vector-candidate', [undefined], [1], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('candidate-zero-number-vector-candidate', [0], [1], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('candidate-string-vector-candidate', ['abc'], [1], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('candidate-array-object-then-vector-id-check', [[]], [1], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('async-scope-rejected-as-vector-input', [{ id: 'x', vector: [1], item: 1 }], [1], special('async-fn'), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('gen-fn-scope-returns-generator-scope-result', [{ id: 'x', vector: [1], item: 1 }], [1], special('gen-fn'), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('scope-not-function-number-vector-input', [{ id: 'x', vector: [1], item: 1 }], [1], 42, { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('scope-not-function-null-vector-input', [{ id: 'x', vector: [1], item: 1 }], [1], null, { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('source-not-array-vector-input', 'not-array', [1], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('options-null-vector-input', [{ id: 'x', vector: [1], item: 1 }], [1], sConst(true), null),
  vCase('options-array-vector-input', [{ id: 'x', vector: [1], item: 1 }], [1], sConst(true), []),
  vCase('scope-throws-error-propagates', [{ id: 'x', vector: [1], item: 1 }], [1], { $cb: 'throw-error', effect: 'scope', message: 'scope boom' }, { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('scope-rejected-promise-scope-result', [{ id: 'x', vector: [1], item: 1 }], [1], { $cb: 'promise-reject', effect: 'scope', message: 'scope' }, { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('scope-resolved-promise-scope-result', [{ id: 'x', vector: [1], item: 1 }], [1], { $cb: 'promise-resolve', effect: 'scope', value: true }, { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('scope-thenable-getter-never-read', [{ id: 'x', vector: [1], item: 1 }], [1], { $cb: 'thenable-getter', effect: 'scope' }, { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
];

for (const [label, v] of [
  ['neg1', -1], ['float', 1.5], ['nan', NaN], ['inf', Infinity], ['unsafe', Number.MAX_SAFE_INTEGER + 1],
  ['bool', true], ['str', '1'], ['null', null], ['undef', undefined],
]) {
  vectorCases.push(
    vCase(`topk-invalid-${label}`, [{ id: 'x', vector: [1], item: 1 }], [1], sConst(true), { metric: 'L2', dimension: 1, topK: v, maxVisited: 1 }),
    vCase(`maxvisited-invalid-${label}`, [{ id: 'x', vector: [1], item: 1 }], [1], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: v }),
  );
}
for (const [label, v] of [
  ['zero', 0], ['neg1', -1], ['float', 1.5], ['nan', NaN], ['inf', Infinity], ['unsafe', Number.MAX_SAFE_INTEGER + 1],
  ['bool', true], ['str', '2'], ['null', null],
]) {
  vectorCases.push(vCase(`dimension-invalid-${label}`, [{ id: 'x', vector: [1], item: 1 }], [1], sConst(true), { metric: 'L2', dimension: v, topK: 1, maxVisited: 1 }));
}
for (const [label, v] of [
  ['query-nan', NaN], ['query-inf', Infinity], ['query-neg-inf', -Infinity], ['query-str', '1'],
  ['query-bool', true], ['query-null', null], ['query-bigint', 1n],
]) {
  vectorCases.push(vCase(`${label}-value-error`, [{ id: 'x', vector: [1], item: 1 }], [v], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }));
}
vectorCases.push(
  vCase('query-component-bigint-js-value', [{ id: 'x', vector: [1], item: 1 }], [1n], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('candidate-component-bool-value-error', [{ id: 'x', vector: [true], item: 1 }], [1], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('candidate-component-bigint-value-error', [{ id: 'x', vector: [1n], item: 1 }], [1], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('candidate-id-null-vector-id', [{ id: null, vector: [1], item: 1 }], [1], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('candidate-id-number-vector-id', [{ id: 7, vector: [1], item: 1 }], [1], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('candidate-id-missing-vector-id', [{ vector: [1], item: 1 }], [1], sConst(true), { metric: 'L2', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('metric-invalid-lowercase', [{ id: 'x', vector: [1], item: 1 }], [1], sConst(true), { metric: 'cosine', dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('metric-invalid-missing', [{ id: 'x', vector: [1], item: 1 }], [1], sConst(true), { dimension: 1, topK: 1, maxVisited: 1 }),
  vCase('invalid-options-checked-before-query-snapshot', [{ id: 'x', vector: [1], item: 1 }], [NaN], sConst(true), { metric: 'L2', dimension: 1, topK: -1, maxVisited: 1 }),
  vCase('source-pop-in-scope-admitted-source-changed', [
    { id: '1', vector: [1], item: 1 }, { id: '2', vector: [2], item: 2 },
  ], [1], { $cb: 'mutate-source-pop', effect: 'scope', result: true }, { metric: 'L2', dimension: 1, topK: 2, maxVisited: 2 }),
  vCase('source-pop-in-scope-excluded-source-changed', [
    { id: '1', vector: [1], item: 1 }, { id: '2', vector: [2], item: 2 },
  ], [1], { $cb: 'mutate-source-pop', effect: 'scope', result: false }, { metric: 'L2', dimension: 1, topK: 2, maxVisited: 2 }),
  vCase('source-push-in-scope-source-changed', [
    { id: 'x', vector: [1, 0], item: 1 },
  ], [1, 0], { $cb: 'mutate-source-push', effect: 'scope', item: { id: 'y', vector: [0, 1], item: 2 }, result: true }, { metric: 'L2', dimension: 2, topK: 1, maxVisited: 2 }),
  vCase('source-pop-plus-nonbool-scope-scope-result-wins', [
    { id: '1', vector: [1], item: 1 }, { id: '2', vector: [2], item: 2 },
  ], [1], { $cb: 'mutate-source-pop', effect: 'scope', result: 'not-bool' }, { metric: 'L2', dimension: 1, topK: 2, maxVisited: 2 }),
  vCase('options-getter-read-once-before-validation', [
    { id: '1', vector: [1], item: 1 }, { id: '2', vector: [2], item: 2 },
  ], [1], { $cb: 'item-eq', effect: 'scope', value: 1 }, special('getter-object', { props: { topK: 1, dimension: 1, metric: 'L2', maxVisited: -1 } })),
  vCase('options-getter-read-once-valid', [
    { id: '1', vector: [1], item: 1 }, { id: '2', vector: [2], item: 2 },
  ], [1], { $cb: 'item-gt', effect: 'scope', value: 0 }, special('getter-object', { props: { topK: 1, dimension: 1, metric: 'L2', maxVisited: 1 } })),
  vCase('r43-alias-item-mutation-keeps-original-item', [
    { id: 'x', vector: [1, 0], item: { domain: 'repair' } },
  ], [1, 0], {
    $cb: 'scope-mutate-alias-item', effect: 'scope', index: 0, newItem: { domain: 'inventory' }, field: 'domain', value: 'repair',
  }, { metric: 'L2', dimension: 2, topK: 1, maxVisited: 2 }),
  vCase('r43-query-and-id-and-vector-snapshots-read-once', [
    special('changing-getter-candidate', { id: 'z', laterId: 'bad', vector: [1, 0], laterVector: [0, 1], item: 1 }),
    { id: 'a', item: 2, vector: [0, 1] },
  ], [1, 0], {
    $cb: 'scope-mutate-query', effect: 'scope', replacement: [0, 1], mutateOnItem: 2, result: true,
  }, { metric: 'L2', dimension: 2, topK: 1, maxVisited: 2 }),
  vCase('r43-query-snapshot-mutation-does-not-affect-distances', [
    { id: 'z', vector: [1, 0], item: 1 }, { id: 'a', vector: [0, 1], item: 2 },
  ], [1, 0], {
    $cb: 'scope-mutate-query', effect: 'scope', replacement: [0, 1], result: true,
  }, { metric: 'L2', dimension: 2, topK: 2, maxVisited: 2 }),
);

// Float calibration: subnormals, huge finite numbers, non-orthogonal dot products, 1-ulp sensitive vectors.
const floatScenarios = [
  ['min-value-axis', Number.MIN_VALUE, [Number.MIN_VALUE, 0], [[1, [Number.MIN_VALUE, 0]], ['diag', [Number.MIN_VALUE, Number.MIN_VALUE]], ['orth', [Number.MIN_VALUE, -Number.MIN_VALUE]]]],
  ['one-axis', 1, [1, 1], [['axis', [1, 0]], ['diag', [1, 1]], ['neg', [-1, -1]]]],
  ['max-value-axis', Number.MAX_VALUE, [Number.MAX_VALUE, Number.MAX_VALUE], [['axis', [Number.MAX_VALUE, 0]], ['diag', [Number.MAX_VALUE, Number.MAX_VALUE]], ['opp', [-Number.MAX_VALUE, -Number.MAX_VALUE]]]],
  ['decimal-thirds', 1, [0.1, 0.2], [['v1', [0.3, 0.4]], ['v2', [-0.1, 0.7]], ['v3', [1 / 3, 2 / 3]]]],
  ['tiny-subnormal-mix', 1e-300, [1e-300, 2e-300], [['v1', [3e-300, 1e-300]], ['v2', [1e-300, -1e-300]], ['v3', [5e-320, 5e-320]]]],
];
for (const [name, m, q, vecs] of floatScenarios) {
  const src = vecs.map(([suffix, vec], i) => ({ id: `${suffix}-${i}`, vector: vec, item: i }));
  vectorCases.push(
    vCase(`float-cosine-${name}`, src, q, sConst(true), { metric: 'COSINE', dimension: 2, topK: src.length, maxVisited: src.length }),
    vCase(`float-l2-${name}`, src, q, sConst(true), { metric: 'L2', dimension: 2, topK: src.length, maxVisited: src.length }),
  );
}
const hardVecs7 = [
  [0.3, 0.4, 0.5, -0.2, 0.1, -0.6, 0.9],
  [-0.7, 0.11, 0.23, 0.58, -0.44, 0.13, -0.29],
  [0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1],
  [1e150, -1e150, 1e-150, 3.141592653589793, -2.718281828459045, 0.5772156649015329, 1.4142135623730951],
  [-3.141592653589793, 2.718281828459045, 1e-8, 1e8, -1e8, 1e8, 7.38905609893065],
];
for (const metric of ['COSINE', 'L2']) {
  vectorCases.push(vCase(`hard-7d-${metric}`, hardVecs7.map((vector, i) => ({ id: `c${i}`, vector, item: i })),
    [0.2, -0.4, 0.7, 0.13, -0.29, 0.41, 0.6], sConst(true), { metric, dimension: 7, topK: 3, maxVisited: 5 }));
  vectorCases.push(vCase(`hard-7d-all-${metric}`, hardVecs7.map((vector, i) => ({ id: `c${i}`, vector, item: i })),
    [0.2, -0.4, 0.7, 0.13, -0.29, 0.41, 0.6], sConst(true), { metric, dimension: 7, topK: 5, maxVisited: 5 }));
}
vectorCases.push(
  vCase('l2-overflow-max-value-opposite-sign', [{ id: 'x', item: 1, vector: [-Number.MAX_VALUE, 0] }], [Number.MAX_VALUE, 0], sConst(true), { metric: 'L2', dimension: 2, topK: 1, maxVisited: 1 }),
);

vectorCases.push(
  vCase('cosine-orthogonal-huge-vectors-distance-one', [
    { id: 'o', item: 1, vector: [Number.MAX_VALUE, -Number.MAX_VALUE] },
  ], [Number.MAX_VALUE, Number.MAX_VALUE], sConst(true), { metric: 'COSINE', dimension: 2, topK: 1, maxVisited: 1 }),
  vCase('cosine-cross-scale-orthogonal-distance-bitexact', [
    { id: 'o2', item: 2, vector: [Number.MIN_VALUE, Number.MIN_VALUE] },
  ], [Number.MIN_VALUE, -Number.MIN_VALUE], sConst(true), { metric: 'COSINE', dimension: 2, topK: 1, maxVisited: 1 }),
  vCase('cosine-identical-vector-distance-bitexact', [
    { id: 's', item: 1, vector: [0.3, 0.4] },
  ], [0.3, 0.4], sConst(true), { metric: 'COSINE', dimension: 2, topK: 1, maxVisited: 1 }),
);

// ---------------------------------------------------------------- GraphQueryElement cases

const gCase = (name, edges, options) => ({
  case: `standard-graph/${name}`, input: [E(edges), E(options)], doubles: FX, run: runGraph,
});

const gEdges = [
  { from: 'A', to: 'B', type: 'RELATED' },
  { from: 'B', to: 'C', type: 'RELATED' },
  { from: 'C', to: 'A', type: 'RELATED' },
  { from: 'A', to: 'D', type: 'OWNED' },
  { from: 'D', to: 'E', type: 'RELATED' },
];
const gLimits = { maxDepth: 3, maxVisited: 100, maxReturned: 9 };

const graphCases = [
  gCase('t03-directed-bfs-cycle-suppression-shortest-paths', gEdges, { start: 'A', direction: 'OUT', limits: gLimits }),
  gCase('t03-incoming-direction-maxdepth1', gEdges, { start: 'A', direction: 'IN', limits: { ...gLimits, maxDepth: 1 } }),
  gCase('t03-out-relation-types-owned', gEdges, { start: 'A', direction: 'OUT', relationTypes: ['OWNED'], limits: gLimits }),
  gCase('t03-target-found', gEdges, { start: 'A', target: 'E', direction: 'OUT', limits: gLimits }),
  gCase('t03-target-absent-complete-empty', gEdges, { start: 'A', target: 'Z', direction: 'OUT', limits: gLimits }),
  gCase('t03-target-visit-limit-partial', gEdges, { start: 'A', target: 'E', direction: 'OUT', limits: { maxDepth: 3, maxVisited: 2, maxReturned: 1 } }),
  gCase('t03-overflow-result-limit-one-returned', gEdges, { start: 'A', direction: 'OUT', limits: { maxDepth: 1, maxVisited: 5, maxReturned: 1 } }),
  gCase('t03-exact-one-edge-one-visited-one-returned-complete', gEdges.slice(0, 1), { start: 'A', direction: 'OUT', limits: { maxDepth: 1, maxVisited: 1, maxReturned: 1 } }),
  gCase('t03-all-zero-limits-maxdepth-zero-complete', gEdges, { start: 'A', direction: 'OUT', limits: { maxDepth: 0, maxVisited: 0, maxReturned: 0 } }),
  gCase('t03-empty-edges-complete', [], { start: 'A', direction: 'OUT', limits: gLimits }),
  gCase('empty-relation-types-skips-scanning-with-zero-visited', gEdges, { start: 'A', direction: 'OUT', relationTypes: [], limits: { maxDepth: 2, maxVisited: 0, maxReturned: 1 } }),
  gCase('empty-relation-types-and-zero-maxreturned-still-complete', gEdges, { start: 'A', direction: 'OUT', relationTypes: [], limits: { maxDepth: 2, maxVisited: 5, maxReturned: 0 } }),
  gCase('empty-edges-and-zero-maxreturned-complete', [], { start: 'A', direction: 'OUT', limits: { maxDepth: 2, maxVisited: 5, maxReturned: 0 } }),
  gCase('maxdepth-zero-and-nonzero-maxreturned-complete', gEdges, { start: 'A', direction: 'OUT', limits: { maxDepth: 0, maxVisited: 5, maxReturned: 3 } }),
  gCase('nonempty-maxreturned-zero-result-limit', gEdges, { start: 'A', direction: 'OUT', limits: { maxDepth: 2, maxVisited: 5, maxReturned: 0 } }),
  gCase('nonempty-maxvisited-zero-visit-limit', gEdges, { start: 'A', direction: 'OUT', limits: { maxDepth: 2, maxVisited: 0, maxReturned: 5 } }),
  gCase('r43-both-relation-filter-target-c-intermediate-enqueued', [
    { from: 'B', to: 'A', type: 'R' }, { from: 'B', to: 'C', type: 'R' }, { from: 'A', to: 'C', type: 'X' },
  ], { start: 'A', target: 'C', direction: 'BOTH', relationTypes: ['R'], limits: { maxDepth: 2, maxVisited: 5, maxReturned: 1 } }),
  gCase('r43-zero-hop-target-equals-start-maxdepth0-maxvisited0', [
    { from: 'B', to: 'A', type: 'R' },
  ], { start: 'A', target: 'A', direction: 'BOTH', limits: { maxDepth: 0, maxVisited: 0, maxReturned: 1 } }),
  gCase('r43-zero-hop-target-equals-start-maxreturned0-result-limit', [
    { from: 'B', to: 'A', type: 'R' },
  ], { start: 'A', target: 'A', direction: 'BOTH', limits: { maxDepth: 3, maxVisited: 5, maxReturned: 0 } }),
  gCase('zero-hop-target-equals-start-empty-edges-still-path', [], { start: 'A', target: 'A', direction: 'IN', limits: { maxDepth: 0, maxVisited: 0, maxReturned: 2 } }),
  gCase('zero-hop-target-equals-start-empty-relation-types-still-path', gEdges, { start: 'A', target: 'A', direction: 'OUT', relationTypes: [], limits: { maxDepth: 0, maxVisited: 0, maxReturned: 1 } }),
  gCase('self-loop-and-cycle-skipped-but-counted-visited', [
    { from: 'A', to: 'A', type: 'SELF' },
    { from: 'A', to: 'B', type: 'R' },
    { from: 'B', to: 'B', type: 'SELF' },
    { from: 'B', to: 'A', type: 'BACK' },
  ], { start: 'A', direction: 'OUT', limits: { maxDepth: 5, maxVisited: 100, maxReturned: 10 } }),
  gCase('both-direction-parallel-edges-count-all-visited-once-node', [
    { from: 'A', to: 'B', type: 'R1' },
    { from: 'B', to: 'A', type: 'R2' },
    { from: 'B', to: 'A', type: 'X' },
    { from: 'C', to: 'A', type: 'R1' },
  ], { start: 'A', direction: 'BOTH', limits: { maxDepth: 2, maxVisited: 100, maxReturned: 10 } }),
  gCase('both-parallel-edge-filtered-first-type-lets-second-discover', [
    { from: 'A', to: 'B', type: 'X' },
    { from: 'A', to: 'B', type: 'R' },
    { from: 'B', to: 'C', type: 'R' },
  ], { start: 'A', direction: 'BOTH', relationTypes: ['R'], limits: { maxDepth: 2, maxVisited: 100, maxReturned: 10 } }),
  gCase('reverse-edges-out-vs-in', [
    { from: 'B', to: 'A', type: 'R' }, { from: 'C', to: 'B', type: 'R' },
  ], { start: 'A', direction: 'OUT', limits: { maxDepth: 3, maxVisited: 100, maxReturned: 10 } }),
  gCase('relation-types-duplicates-deduped-by-set', gEdges, { start: 'A', direction: 'OUT', relationTypes: ['RELATED', 'RELATED'], limits: gLimits }),
  gCase('graph-getter-options-and-limits-read-once', gEdges, special('getter-object', {
    props: { start: 'A', target: undefined, direction: 'OUT', relationTypes: undefined, limits: special('getter-object', { props: { maxDepth: 2, maxVisited: 100, maxReturned: 5 } }) },
  })),
  gCase('graph-getter-options-read-once-even-when-start-invalid', gEdges, special('getter-object', {
    props: { start: '', target: undefined, direction: 'OUT', relationTypes: undefined, limits: gLimits },
  })),
  gCase('graph-getter-limits-read-once-before-validation', gEdges, {
    start: 'A', direction: 'OUT', limits: special('getter-object', { props: { maxDepth: 2, maxVisited: -1, maxReturned: 5 } }),
  }),
];

// Graph maxVisited / maxReturned / maxDepth exact vs +/- 1 matrix on gEdges.
for (const mv of [1, 2, 5, 6, 7, 8, 9, 10, 11, 12, 14, 15, 16, 17, 19, 20, 21]) {
  graphCases.push(gCase(`maxvisited-sweep-${mv}`, gEdges, { start: 'A', direction: 'OUT', limits: { maxDepth: 3, maxVisited: mv, maxReturned: 20 } }));
}
for (const mr of [1, 2, 3, 4, 5]) {
  graphCases.push(gCase(`maxreturned-sweep-${mr}`, gEdges, { start: 'A', direction: 'OUT', limits: { maxDepth: 3, maxVisited: 100, maxReturned: mr } }));
}
for (const md of [1, 2, 3, 4]) {
  graphCases.push(gCase(`maxdepth-sweep-${md}`, gEdges, { start: 'A', direction: 'OUT', limits: { maxDepth: md, maxVisited: 100, maxReturned: 20 } }));
}
// Exact visit-limit edge pair: single edge A->B, maxVisited=1 (VISIT_LIMIT when B expanded) vs 2 (complete) vs maxDepth=1 (complete at 1).
graphCases.push(
  gCase('visit-exact1-maxdepth1-complete', [{ from: 'A', to: 'B', type: 'R' }], { start: 'A', direction: 'OUT', limits: { maxDepth: 1, maxVisited: 1, maxReturned: 5 } }),
  gCase('visit-exact1-maxdepth2-visit-limit-on-next-node', [{ from: 'A', to: 'B', type: 'R' }], { start: 'A', direction: 'OUT', limits: { maxDepth: 2, maxVisited: 1, maxReturned: 5 } }),
  gCase('visit-exact2-maxdepth2-complete', [{ from: 'A', to: 'B', type: 'R' }], { start: 'A', direction: 'OUT', limits: { maxDepth: 2, maxVisited: 2, maxReturned: 5 } }),
  // Lazy edge validation cases
  gCase('invalid-edge-first-graph-edge', [{ from: 'A', to: '', type: 'R' }], { start: 'A', direction: 'OUT', limits: gLimits }),
  gCase('invalid-edge-skipped-after-target-found-complete', [
    { from: 'A', to: 'B', type: 'R' }, { from: 'A', to: '', type: 'BAD' },
  ], { start: 'A', target: 'B', direction: 'OUT', limits: gLimits }),
  gCase('invalid-edge-hit-when-target-absent-graph-edge', [
    { from: 'A', to: 'B', type: 'R' }, { from: 'A', to: '', type: 'BAD' },
  ], { start: 'A', target: 'Z', direction: 'OUT', limits: gLimits }),
  gCase('invalid-edge-not-read-when-visit-budget-exhausted-visit-limit', [
    { from: 'A', to: 'B', type: 'R' }, { from: 'A', to: '', type: 'BAD' },
  ], { start: 'A', direction: 'OUT', limits: { maxDepth: 2, maxVisited: 1, maxReturned: 5 } }),
  gCase('invalid-disconnected-edge-still-checked-on-node-scan', [
    { from: 'A', to: 'B', type: 'R' }, { from: 'X', to: 'Y', type: '' },
  ], { start: 'A', direction: 'OUT', limits: gLimits }),
  gCase('invalid-edge-skipped-when-maxdepth-zero-complete', [{ from: '', to: 'B', type: '' }], { start: 'A', direction: 'OUT', limits: { maxDepth: 0, maxVisited: 10, maxReturned: 10 } }),
  gCase('invalid-edge-skipped-when-relation-types-empty-complete', [{ from: '', to: 'B', type: '' }], { start: 'A', direction: 'OUT', relationTypes: [], limits: gLimits }),
  gCase('invalid-edge-type-filter-does-not-skip-validation', [{ from: 'A', to: 'B', type: '' }], { start: 'A', direction: 'OUT', relationTypes: ['R'], limits: gLimits }),
  gCase('invalid-edge-null-element-graph-edge', [null], { start: 'A', direction: 'OUT', limits: gLimits }),
  gCase('invalid-edge-array-element-graph-edge', [[]], { start: 'A', direction: 'OUT', limits: gLimits }),
  gCase('invalid-edge-missing-type-graph-edge', [{ from: 'A', to: 'B' }], { start: 'A', direction: 'OUT', limits: gLimits }),
  gCase('invalid-edge-from-null-graph-edge', [{ from: null, to: 'B', type: 'R' }], { start: 'A', direction: 'OUT', limits: gLimits }),
);

for (const [label, opts] of [
  ['start-empty', { start: '', direction: 'OUT', limits: gLimits }],
  ['start-null', { start: null, direction: 'OUT', limits: gLimits }],
  ['start-missing', { direction: 'OUT', limits: gLimits }],
  ['target-empty-string', { start: 'A', target: '', direction: 'OUT', limits: gLimits }],
  ['target-null-not-undefined', { start: 'A', target: null, direction: 'OUT', limits: gLimits }],
  ['direction-lowercase', { start: 'A', direction: 'out', limits: gLimits }],
  ['direction-null', { start: 'A', direction: null, limits: gLimits }],
  ['limits-null', { start: 'A', direction: 'OUT', limits: null }],
  ['limits-missing', { start: 'A', direction: 'OUT' }],
  ['limits-false', { start: 'A', direction: 'OUT', limits: false }],
  ['limits-zero-number', { start: 'A', direction: 'OUT', limits: 0 }],
  ['maxdepth-negative', { start: 'A', direction: 'OUT', limits: { maxDepth: -1, maxVisited: 5, maxReturned: 5 } }],
  ['maxvisited-float', { start: 'A', direction: 'OUT', limits: { maxDepth: 2, maxVisited: 1.5, maxReturned: 5 } }],
  ['maxreturned-nan', { start: 'A', direction: 'OUT', limits: { maxDepth: 2, maxVisited: 5, maxReturned: NaN } }],
  ['maxreturned-unsafe-int', { start: 'A', direction: 'OUT', limits: { maxDepth: 2, maxVisited: 5, maxReturned: Number.MAX_SAFE_INTEGER + 1 } }],
  ['maxreturned-bool', { start: 'A', direction: 'OUT', limits: { maxDepth: 2, maxVisited: 5, maxReturned: true } }],
  ['relationtypes-null-not-undefined', { start: 'A', direction: 'OUT', relationTypes: null, limits: gLimits }],
  ['relationtypes-string', { start: 'A', direction: 'OUT', relationTypes: 'R', limits: gLimits }],
  ['relationtypes-empty-string-element', { start: 'A', direction: 'OUT', relationTypes: ['R', ''], limits: gLimits }],
  ['relationtypes-null-element', { start: 'A', direction: 'OUT', relationTypes: ['R', null], limits: gLimits }],
]) {
  graphCases.push(gCase(`graph-input-invalid-${label}`, gEdges, opts));
}
graphCases.push(
  gCase('graph-input-edges-not-array', null, { start: 'A', direction: 'OUT', limits: gLimits }),
  gCase('graph-input-options-null', gEdges, null),
  gCase('graph-input-options-false', gEdges, false),
  gCase('graph-input-options-number', gEdges, 5),
  gCase('graph-input-options-array', gEdges, []),
);

// Sparse graph edges array: hole decodes to undefined on TS side -> GRAPH_EDGE when reached.
const sparseEdges = (() => { const a = new Array(2); a[1] = { from: 'A', to: 'B', type: 'R' }; return a; })();
graphCases.push(gCase('sparse-edges-hole-at-zero-graph-edge', sparseEdges, { start: 'A', direction: 'OUT', limits: gLimits }));

export const scenarios = [
  { name: 'standard-query', cases: boundedCases },
  { name: 'standard-vector', cases: vectorCases },
  { name: 'standard-graph', cases: graphCases },
];
