/** Scenario registry for the TS reference recorder (PROTOCOL.md §4, §7).
 *
 * A case = { case, input: [TV...], doubles?, run(api, args, ctx) }. `args` are the decoded wire
 * inputs, `ctx.doubles` the doubles built from the recorded spec. `run` returns the value or throws;
 * the recorder captures both. Anything a case needs that is not wire-representable (functions, Map,
 * proxies, cycles …) must come from the closed `SPECIALS` whitelist so both ends build the same thing.
 * Inputs here only produce wire; Python never executes this file.
 */
import { TextDecoder, TextEncoder } from 'node:util';
import { encode as E } from './tagged.mjs';

/** Dist modules (besides index.js) merged into `api`; they are TS-internal seams that later tasks port. */
export const extraModules = ['model-json'];

// ---------------------------------------------------------------- named JS values (wire producers)

const PROBE_TEXT = '"quote\\back\n\t\u0001\u001f\u007f';
// Holes are built explicitly: a sparse literal is exactly what these fixtures must carry, and the
// linter rightly forbids sparse literals everywhere else.
const sparse = (entries, length) => { const a = new Array(length); for (const [i, v] of entries) a[i] = v; return a; };
export const VALUES = {
  'undef': undefined, 'null': null, 'true': true, 'false': false,
  'zero': 0, 'neg-zero': -0, 'one': 1, 'neg-one': -1, 'half': 0.5, 'third': 1 / 3, 'one-and-half': 1.5,
  'max-safe-int': Number.MAX_SAFE_INTEGER, 'min-safe-int': Number.MIN_SAFE_INTEGER, 'two53': 2 ** 53, 'two53-plus1': 2 ** 53 + 1,
  'max-value': Number.MAX_VALUE, 'min-value': Number.MIN_VALUE, 'nan': NaN, 'infinity': Infinity, 'neg-infinity': -Infinity,
  '1e21': 1e21, '1e-7': 1e-7, '1e300': 1e300, '1e-323': 1e-323,
  'bigint-0': 0n, 'bigint-1': 1n, 'bigint-neg-1': -1n, 'bigint-two53-plus1': 9007199254740993n,
  'bigint-max-int64': 9223372036854775807n, 'bigint-min-int64': -9223372036854775808n, 'bigint-two64-minus1': 18446744073709551615n, 'bigint-big': 10n ** 30n,
  'str-empty': '', 'str-a': 'a', 'str-cjk': '中文', 'str-non-bmp': '\u{1D49C}', 'str-e-acute': '\u00e9', 'str-e-combining': 'e\u0301',
  'str-lone-high-surrogate': '\ud800', 'str-lone-low-surrogate': '\udc00', 'str-ffff': '\uffff', 'str-nul': 'a\u0000b', 'str-line-sep': '\u2028',
  'str-emoji-zwj': '\u{1F468}\u200d\u{1F469}\u200d\u{1F467}', 'str-emoji': '\u{1F600}', 'str-long': 'x'.repeat(5000), 'str-escape-me': PROBE_TEXT,
  'str-int-like': '42', 'str-ws': ' 1 ', 'str-ss': '\u00df', 'str-deseret': '\u{10400}',
  'bytes-empty': new Uint8Array([]), 'bytes-zero': new Uint8Array([0]), 'bytes-ff': new Uint8Array([255]), 'bytes-cjk': new TextEncoder().encode('中文'),
  'bytes-invalid-utf8': new Uint8Array([0xff, 0xfe, 0x80]), 'bytes-truncated': new Uint8Array([0xe4, 0xb8]), 'bytes-overlong': new Uint8Array([0xc0, 0x80]),
  'bytes-surrogate-enc': new Uint8Array([0xed, 0xa0, 0x80]), 'bytes-all': Uint8Array.from({ length: 256 }, (_, i) => i),
  'arr-empty': [], 'arr-one': [1], 'arr-nums': [1, 2, 3], 'arr-hole': sparse([[1, 1], [3, 3]], 4), 'arr-undef': [undefined], 'arr-null': [null], 'arr-only-hole': sparse([], 1),
  'arr-nested': [1, [2, [3]]], 'arr-mixed': [1, 'a', null, undefined, true, -0],
  'obj-empty': {}, 'obj-a': { a: 1 }, 'obj-insertion-ba': { b: 1, a: 2 }, 'obj-int-keys': JSON.parse('{"2":1,"1":1,"b":1,"a":1,"-1":1,"1.5":1,"01":1,"1e2":1,"0":1}'),
  'obj-undef-value': { a: undefined }, 'obj-null-proto': Object.assign(Object.create(null), { a: 1, b: undefined }),
  'obj-proto-own': JSON.parse('{"__proto__":1,"n":null}'), 'obj-nested': { x: { y: { z: [null, undefined, -0] } } }, 'obj-empty-key': { '': 1 },
  'obj-many': Object.fromEntries(Array.from({ length: 100 }, (_, i) => [`k${i}`, i])),
  'date-epoch': new Date(0), 'date-2023': new Date(1700000000123), 'date-invalid': new Date(NaN),
  'err-plain': new Error('m'), 'err-type': new TypeError('t'), 'err-code': Object.assign(new Error('x'), { code: 'E_X', stage: 2, flag: true }),
  'err-range-code7': Object.assign(new RangeError(''), { code: 7 }), 'err-cause': new Error('outer', { cause: new Error('inner') }),
  'err-custom-name': Object.assign(new Error('c'), { name: 'CustomError' }),
};

/** Closed whitelist of non-wire constructions. Python mirrors it in dh_oracle/specials.py. */
export const SPECIALS = {
  'function': () => () => true,
  'promise': () => Promise.resolve(true),
  'date': () => new Date(0),
  'map': () => new Map([['a', 1]]),
  'set': () => new Set([1, 2]),
  'class-instance': () => new (class Widget { constructor() { this.a = 1; } })(),
  'boxed-number': () => Object(1),
  'regexp': () => /a/u,
  'cyclic-object': () => { const o = {}; o.self = o; return o; },
  'getter-object': () => ({ get op() { throw new Error('getter'); } }),
  'getter-limits': () => ({ get maxOperations() { throw new Error('getter'); } }),
  'proxy': () => new Proxy({}, { get() { throw new Error('get'); }, ownKeys() { throw new Error('keys'); } }),
  'frozen-object': () => Object.freeze({ a: 1 }),
  'non-enumerable': () => { const o = { a: 1 }; Object.defineProperty(o, 'hidden', { value: 2, enumerable: false }); return o; },
  'symbol-key': () => ({ [Symbol('s')]: 1, a: 2 }),
  'arguments-object': () => (function () { return arguments; })(1, 2),
};

// ---------------------------------------------------------------- value-domain probes (raw JS semantics)

const byte = x => Buffer.from(x.buffer, x.byteOffset, x.byteLength);
const holes = x => { const out = []; for (let i = 0; i < x.length; i += 1) if (!(i in x)) out.push(i); return out; };
export const PROBES = {
  'js/typeof': x => typeof x,
  'js/string': x => String(x),
  'js/json-stringify': x => JSON.stringify(x),
  'js/not': x => !x,
  'js/eq-null': x => x == null,
  'js/object-is-neg-zero': x => Object.is(x, -0),
  'js/reciprocal': x => 1 / x,
  'js/number-is-integer': x => Number.isInteger(x),
  'js/number-is-safe-integer': x => Number.isSafeInteger(x),
  'js/number-is-finite': x => Number.isFinite(x),
  'js/math-trunc': x => Math.trunc(x),
  'js/number-add-one': x => x + 1,
  'js/compare-lt-one': x => x < 1,
  'js/number-to-bigint': x => BigInt(x),
  'js/bigint-as-int-n-64': x => BigInt.asIntN(64, x),
  'js/bigint-as-uint-n-64': x => BigInt.asUintN(64, x),
  'js/bigint-to-number': x => Number(x),
  'js/utf16-length': x => x.length,
  'js/utf16-code-units': x => Array.from({ length: x.length }, (_, i) => x.charCodeAt(i)),
  'js/utf8-bytes': x => new TextEncoder().encode(x),
  'js/to-well-formed': x => x.toWellFormed(),
  'js/to-upper-case': x => x.toUpperCase(),
  'js/normalize-nfc': x => x.normalize('NFC'),
  'js/bytes-length': x => x.byteLength,
  'js/bytes-to-base64': x => byte(x).toString('base64'),
  'js/bytes-to-hex': x => byte(x).toString('hex'),
  'js/text-decode-utf8': x => new TextDecoder('utf-8').decode(x),
  'js/text-decode-utf8-fatal': x => new TextDecoder('utf-8', { fatal: true }).decode(x),
  'js/array-is-array': x => Array.isArray(x),
  'js/array-length': x => x.length,
  'js/array-holes': holes,
  'js/array-join': x => x.join(','),
  'js/array-spread': x => [...x],
  'js/array-from': x => Array.from(x),
  'js/object-keys': x => Object.keys(x),
  'js/object-entries': x => Object.entries(x),
  'js/object-has-own-a': x => Object.hasOwn(x, 'a'),
  'js/date-iso': x => x.toISOString(),
  'js/date-time': x => x.getTime(),
  'js/error-name': x => x.name,
  'js/error-message': x => x.message,
  'js/error-to-string': x => String(x),
  'js/error-fields': x => ({ ...x }),
};

const probeCase = (probe, value) => ({
  case: `value/js-probe/${probe.slice(3)}/${value}`,
  input: [E(probe), E(VALUES[value])],
  run: (api, [name, x]) => PROBES[name](x),
});
const NUMBERS = ['zero', 'neg-zero', 'one', 'neg-one', 'half', 'third', 'one-and-half', 'max-safe-int', 'min-safe-int', 'two53', 'two53-plus1',
  'max-value', 'min-value', 'nan', 'infinity', 'neg-infinity', '1e21', '1e-7', '1e300', '1e-323'];
const BIGINTS = ['bigint-0', 'bigint-1', 'bigint-neg-1', 'bigint-two53-plus1', 'bigint-max-int64', 'bigint-min-int64', 'bigint-two64-minus1', 'bigint-big'];
const STRINGS = ['str-empty', 'str-a', 'str-cjk', 'str-non-bmp', 'str-e-acute', 'str-e-combining', 'str-lone-high-surrogate', 'str-lone-low-surrogate',
  'str-ffff', 'str-nul', 'str-line-sep', 'str-emoji-zwj', 'str-emoji', 'str-escape-me', 'str-int-like', 'str-ws', 'str-ss', 'str-deseret'];
const BYTES = ['bytes-empty', 'bytes-zero', 'bytes-ff', 'bytes-cjk', 'bytes-invalid-utf8', 'bytes-truncated', 'bytes-overlong', 'bytes-surrogate-enc'];
const ARRAYS = ['arr-empty', 'arr-one', 'arr-nums', 'arr-hole', 'arr-undef', 'arr-null', 'arr-only-hole', 'arr-nested', 'arr-mixed'];
const OBJECTS = ['obj-empty', 'obj-a', 'obj-insertion-ba', 'obj-int-keys', 'obj-undef-value', 'obj-null-proto', 'obj-proto-own', 'obj-nested', 'obj-empty-key'];
const DATES = ['date-epoch', 'date-2023', 'date-invalid'];
const ERRORS = ['err-plain', 'err-type', 'err-code', 'err-range-code7', 'err-cause', 'err-custom-name'];
const EVERYTHING = ['undef', 'null', 'true', 'false', ...NUMBERS, ...BIGINTS, ...STRINGS, ...BYTES, ...ARRAYS, ...OBJECTS, ...DATES, ...ERRORS];
const LONG = ['str-long', 'obj-many', 'bytes-all'];

const valueProbeCases = [];
for (const value of [...EVERYTHING, ...LONG]) {
  for (const probe of ['js/typeof', 'js/json-stringify', 'js/string', 'js/not', 'js/eq-null']) valueProbeCases.push(probeCase(probe, value));
}
for (const value of NUMBERS) {
  for (const probe of ['js/object-is-neg-zero', 'js/reciprocal', 'js/number-is-integer', 'js/number-is-safe-integer', 'js/number-is-finite',
    'js/math-trunc', 'js/number-add-one', 'js/compare-lt-one', 'js/number-to-bigint']) valueProbeCases.push(probeCase(probe, value));
}
for (const value of [...BIGINTS, ...STRINGS]) {
  for (const probe of ['js/number-add-one', 'js/compare-lt-one']) valueProbeCases.push(probeCase(probe, value));
}
for (const value of BIGINTS) {
  for (const probe of ['js/bigint-as-int-n-64', 'js/bigint-as-uint-n-64', 'js/bigint-to-number']) valueProbeCases.push(probeCase(probe, value));
}
for (const value of [...STRINGS, 'str-long']) {
  for (const probe of ['js/utf16-length', 'js/utf8-bytes', 'js/to-well-formed', 'js/to-upper-case', 'js/normalize-nfc']) valueProbeCases.push(probeCase(probe, value));
}
for (const value of STRINGS) valueProbeCases.push(probeCase('js/utf16-code-units', value));
for (const value of [...BYTES, 'bytes-all']) {
  for (const probe of ['js/bytes-length', 'js/bytes-to-base64', 'js/bytes-to-hex', 'js/text-decode-utf8', 'js/text-decode-utf8-fatal']) valueProbeCases.push(probeCase(probe, value));
}
for (const value of ARRAYS) {
  for (const probe of ['js/array-is-array', 'js/array-length', 'js/array-holes', 'js/array-join', 'js/array-spread', 'js/array-from']) valueProbeCases.push(probeCase(probe, value));
}
for (const value of [...OBJECTS, 'obj-many']) {
  for (const probe of ['js/object-keys', 'js/object-entries', 'js/object-has-own-a', 'js/array-is-array']) valueProbeCases.push(probeCase(probe, value));
}
for (const value of DATES) for (const probe of ['js/date-iso', 'js/date-time']) valueProbeCases.push(probeCase(probe, value));
for (const value of ERRORS) for (const probe of ['js/error-name', 'js/error-message', 'js/error-to-string', 'js/error-fields']) valueProbeCases.push(probeCase(probe, value));

// ---------------------------------------------------------------- model-json (TS base value protocol, ported by A02)

const MAX = 1048576;
const parseJsonCase = (name, text, max = MAX) => ({
  case: `model-json/parse/${name}`, input: [E(text), E(max)], run: (api, [t, m]) => api.parseJson(t, m),
});
const snapshotWireCase = (value, max = MAX) => ({
  case: `model-json/snapshot/${value}${max === MAX ? '' : `-max${max}`}`, input: [E(VALUES[value]), E(max)], run: (api, [v, m]) => api.snapshotJson(v, m),
});
const snapshotSpecialCase = (name, max = MAX) => ({
  case: `model-json/snapshot/${name}`, input: [E(name), E(max)], run: (api, [n, m]) => api.snapshotJson(SPECIALS[n](), m),
});
const nest = (open, close, depth, leaf) => `${open.repeat(depth)}${leaf}${close.repeat(depth)}`;

const modelJsonCases = [
  parseJsonCase('empty', ''), parseJsonCase('ws-only', ' \t\r\n'), parseJsonCase('null', 'null'), parseJsonCase('true', 'true'), parseJsonCase('false', 'false'),
  parseJsonCase('number-int', '42'), parseJsonCase('number-neg-zero', '-0'), parseJsonCase('number-float', '1.5'), parseJsonCase('number-exp', '1e2'),
  parseJsonCase('number-exp-neg', '1E-2'), parseJsonCase('number-1e400', '1e400'), parseJsonCase('number-leading-zero', '01'),
  parseJsonCase('number-plus', '+1'), parseJsonCase('number-dot5', '.5'), parseJsonCase('number-trailing-dot', '1.'), parseJsonCase('number-hex', '0x10'),
  parseJsonCase('number-neg-leading-zero', '-01'), parseJsonCase('number-double-dot', '1.2.3'), parseJsonCase('number-big-literal', '12345678901234567890'),
  parseJsonCase('number-minus-only', '-'), parseJsonCase('nan-literal', 'NaN'), parseJsonCase('infinity-literal', 'Infinity'),
  parseJsonCase('string-empty', '""'), parseJsonCase('string-escaped-unicode', '"\\u00e9"'), parseJsonCase('string-surrogate-pair-escape', '"\\ud835\\udc9c"'),
  parseJsonCase('string-lone-surrogate-escape', '"\\ud800"'), parseJsonCase('string-raw-control', '"a\u0001b"'), parseJsonCase('string-escaped-nul', '"\\u0000"'),
  parseJsonCase('string-escape-solidus', '"a\\/b"'), parseJsonCase('string-raw-non-ascii', '"中文"'), parseJsonCase('string-unterminated', '"abc'),
  parseJsonCase('string-raw-newline', '"a\nb"'), parseJsonCase('string-bad-escape', '"\\x41"'),
  parseJsonCase('array-empty', '[]'), parseJsonCase('array-ws', '[ ]'), parseJsonCase('array-nested-32', nest('[', ']', 32, '0')),
  parseJsonCase('object-nested-32', nest('{"a":', '}', 32, '1')),
  parseJsonCase('array-nested-33', nest('[', ']', 33, '0')), parseJsonCase('array-items-8192', `[${'0,'.repeat(8191)}0]`),
  parseJsonCase('array-items-8193', `[${'0,'.repeat(8192)}0]`), parseJsonCase('array-trailing-comma', '[1,]'), parseJsonCase('array-hole', '[1,,2]'),
  parseJsonCase('object-empty', '{}'), parseJsonCase('object-dup-key', '{"a":1,"a":2}'), parseJsonCase('object-proto-key', '{"__proto__":1}'),
  parseJsonCase('object-constructor-key', '{"constructor":1}'), parseJsonCase('object-prototype-key', '{"prototype":1}'),
  parseJsonCase('object-int-keys', '{"2":1,"1":1,"b":1}'), parseJsonCase('object-unicode-key', '{"中":1}'), parseJsonCase('object-empty-key', '{"":1}'),
  parseJsonCase('object-trailing-comma', '{"a":1,}'), parseJsonCase('object-non-string-key', '{a:1}'), parseJsonCase('object-single-quotes', "{'a':1}"),
  parseJsonCase('object-missing-colon', '{"a" 1}'), parseJsonCase('object-no-comma', '{"a":1 "b":2}'), parseJsonCase('object-nested-33', nest('{"a":', '}', 33, '1')),
  parseJsonCase('comment', '{"a":1/*c*/}'), parseJsonCase('line-comment', '// x\n1'), parseJsonCase('trailing-garbage', '{"a":1} x'),
  parseJsonCase('trailing-ws', '{"a":1} \n'), parseJsonCase('literal-true-x', 'truex'), parseJsonCase('literal-null-x', 'nullX'), parseJsonCase('leading-bom', '\ufeff1'),
  parseJsonCase('tab-ws', '\t{\r\n"a"\t:\r1}\n'), parseJsonCase('byte-limit-exceeded', '{"a":1}', 6), parseJsonCase('byte-limit-exact', '{"a":1}', 7),
  parseJsonCase('byte-limit-cjk', '"中"', 4), parseJsonCase('byte-limit-cjk-3', '"中"', 3), parseJsonCase('byte-limit-zero', '1', 0),
  parseJsonCase('string-longer-than-max', '"abc"', 2), parseJsonCase('mixed-document', '{"a":[1,{"b":null,"c":true}],"d":-1.5e3}'),
  ...EVERYTHING.filter(v => !['err-plain', 'err-type', 'err-code', 'err-range-code7', 'err-cause', 'err-custom-name'].includes(v)).map(v => snapshotWireCase(v)),
  snapshotWireCase('str-long', 4096), snapshotWireCase('obj-many', 64), snapshotWireCase('obj-many', 600), snapshotWireCase('arr-nums', 5), snapshotWireCase('arr-nums', 6),
  ...Object.keys(SPECIALS).map(name => snapshotSpecialCase(name)),
];

// ---------------------------------------------------------------- BoundedExpressionElement (ported by B04)

const lit = value => ({ op: 'literal', value });
const get = (...path) => ({ op: 'get', path });
const op = (name, ...args) => ({ op: name, args });
const expr = (name, ast, input = {}, limits) => ({
  case: `expression/${name}`,
  input: [E(JSON.stringify(ast)), E(JSON.stringify(input)), ...(limits === undefined ? [E(undefined)] : [E(limits)])],
  run: (api, [astJson, inputJson, options]) => new api.BoundedExpressionElement().evaluate(astJson, inputJson, options),
});
const exprRaw = (name, astText, inputText, limits) => ({
  case: `expression/${name}`,
  input: [E(astText), E(inputText), ...(limits === undefined ? [E(undefined)] : [E(limits)])],
  run: (api, [astJson, inputJson, options]) => new api.BoundedExpressionElement().evaluate(astJson, inputJson, options),
});
const depthTree = n => { let tree = lit(true); for (let i = 0; i < n; i += 1) tree = { op: 'not', arg: tree }; return tree; };
const wideTree = () => { const group = op('and', ...Array.from({ length: 8 }, () => lit(true))); return op('and', group, group); };

const expressionCases = [
  expr('literal-int', lit(1)), expr('literal-neg', lit(-5)), expr('literal-float', lit(1.5)), expr('literal-string-cjk', lit('文')), expr('literal-null', lit(null)),
  expr('literal-true', lit(true)), expr('literal-false', lit(false)), expr('literal-empty-string', lit('')),
  ...[['eq', null, null], ['eq', 'a', 'a'], ['ne', 'a', 'b'], ['lt', 1, 2], ['le', 2, 2], ['gt', 2, 1], ['ge', 2, 2], ['add', 2, 3], ['sub', 2, 3],
    ['mul', 2, 3], ['div', 3, 2], ['and', true, false], ['or', false, true]].map(([o, a, b]) => expr(`op-${o}-${JSON.stringify(a)}-${JSON.stringify(b)}`, op(o, lit(a), lit(b)))),
  expr('not-false', { op: 'not', arg: lit(false) }), expr('not-true', { op: 'not', arg: lit(true) }),
  expr('and-three', op('and', lit(true), lit(true), lit(true))), expr('or-three', op('or', lit(false), lit(false), lit(true))),
  expr('get-approved', get('approved'), { approved: true }), expr('get-nested', get('quote', 'price'), { quote: { price: 50, ceiling: 80 } }),
  expr('get-and-le', op('and', get('approved'), op('le', get('quote', 'price'), get('quote', 'ceiling'))), { quote: { price: 50, ceiling: 80 }, approved: true }),
  expr('get-array-index', get('x', '0'), { x: [1] }), expr('get-missing', get('missing')), expr('get-undefined-path', get('a', 'b'), { a: 1 }),
  expr('short-circuit-and', op('and', lit(false), get('missing')), {}, { maxOperations: 2 }),
  expr('short-circuit-or', op('or', lit(true), op('div', lit(1), lit(0))), {}, { maxOperations: 2 }),
  expr('and-invalid-arg', op('and', lit(false), op('call'))), expr('or-constructor-path', op('or', lit(true), get('constructor'))),
  expr('and-missing-path', op('and', lit(true), get('missing'))),
  expr('ops-exact-boundary', get('a', 'b'), { a: { b: 1 } }, { maxOperations: 3 }), expr('ops-below-boundary', get('a', 'b'), { a: { b: 1 } }, { maxOperations: 2 }),
  expr('path-segments-below', get('a', 'b'), {}, { maxPathSegments: 1 }), expr('ops-zero', lit(1), {}, { maxOperations: 0 }),
  expr('path-nine-segments', get(...Array(9).fill('a'))), expr('ops-wide-tree', wideTree()),
  expr('ast-nodes-exact', lit(1), {}, { maxAstNodes: 1, maxAstDepth: 1 }), expr('ast-nodes-zero', lit(1), {}, { maxAstNodes: 0 }),
  expr('ast-depth-17', depthTree(17)), expr('ast-depth-16', depthTree(16)),
  ...[['add-one-arg', op('add', lit(1))], ['and-zero-args', op('and')], ['or-nine-args', op('or', ...Array.from({ length: 9 }, () => lit(true)))],
    ['literal-extra-key', { op: 'literal', value: 1, extra: 2 }], ['get-empty-path', get()], ['get-numeric-path', { op: 'get', path: [1] }],
    ['literal-object', lit({})], ['ast-null', null], ['ast-array', [lit(1)]], ['ast-string', 'literal'], ['unknown-op', op('xor', lit(1), lit(2))],
    ['literal-missing-value', { op: 'literal' }], ['not-array-arg', { op: 'not', arg: [lit(true)] }]].map(([n, ast]) => expr(n, ast)),
  exprRaw('raw-bytes-over-limit', '!'.repeat(32769), '{}'), exprRaw('input-bytes-over-limit', JSON.stringify(lit(1)), '!'.repeat(32769)),
  exprRaw('input-cjk-bytes-over', JSON.stringify(lit(1)), '"文"', { maxInputBytes: 4 }), exprRaw('input-cjk-bytes-exact', JSON.stringify(lit(1)), '"文"', { maxInputBytes: 5 }),
  expr('string-bytes-over', lit('文'), {}, { maxStringBytes: 2 }), expr('string-bytes-exact', lit('文'), {}, { maxStringBytes: 3 }), expr('input-string-bytes-over', lit(1), { x: 'a'.repeat(4097) }),
  expr('option-over-hard', lit(1), {}, { maxInputBytes: 32769 }), expr('option-over-hard-ops', lit(1), {}, { maxOperations: 257 }),
  expr('option-negative', lit(1), {}, { maxOperations: -1 }), expr('option-float', lit(1), {}, { maxOperations: 1.5 }), expr('option-string', lit(1), {}, { maxOperations: '2' }),
  exprRaw('ast-not-json', 'not JSON private payload', '{}'), exprRaw('input-not-json', JSON.stringify(lit(1)), 'bad private payload'),
  ...[['eq-number-string', op('eq', lit(1), lit('1'))], ['eq-null-false', op('eq', lit(null), lit(false))], ['add-string-number', op('add', lit('1'), lit(1))],
    ['div-by-zero', op('div', lit(1), lit(0))], ['add-unsafe-integer', op('add', lit(Number.MAX_SAFE_INTEGER), lit(1))],
    ['not-number', { op: 'not', arg: lit(1) }], ['mul-neg-zero', op('mul', lit(-1), lit(0))], ['lt-string-number', op('lt', lit('1'), lit(1))],
    ['eq-bool-number', op('eq', lit(true), lit(1))], ['ne-null-undefined-ish', op('ne', lit(null), lit(0))]].map(([n, ast]) => expr(n, ast)),
  exprRaw('literal-1e999', '{"op":"literal","value":1e999}', '{}'), exprRaw('literal-neg-zero', '{"op":"literal","value":-0}', '{}'),
  exprRaw('input-unsafe-integer', JSON.stringify(lit(1)), '{"x":9007199254740992}'),
  ...['__proto__', 'prototype', 'constructor'].map(key => expr(`forbidden-path-${key}`, get(key))),
  expr('inherited-path-toString', get('toString')), expr('get-object-not-scalar', get('x'), { x: {} }), expr('get-array-not-scalar', get('x', '0'), { x: [1] }),
  exprRaw('input-proto-key', JSON.stringify(lit(1)), '{"__proto__":{}}'), exprRaw('input-forbidden-constructor', JSON.stringify(lit(1)), '{"constructor":1}'),
  expr('sub-inventory', op('sub', get('stock'), get('reserved')), { stock: 12, reserved: 3 }), expr('gt-stock', op('gt', get('stock'), lit(20)), { stock: 12 }),
];

// Non-wire arguments: functions, proxies, getters, cycles and Promise are built by name on both ends.
const specialArg = (name, special, position) => ({
  case: `expression/${name}`,
  input: [E(special), E(position)],
  run: (api, [n, where]) => {
    const value = SPECIALS[n]();
    const element = new api.BoundedExpressionElement();
    return where === 'ast' ? element.evaluate(value, '{}') : where === 'input' ? element.evaluate(JSON.stringify(lit(true)), value) : element.evaluate(JSON.stringify(lit(true)), '{}', value);
  },
});
const expressionSpecialCases = ['function', 'promise', 'proxy', 'cyclic-object', 'getter-object', 'getter-limits'].flatMap(n => [
  specialArg(`special-${n}-ast`, n, 'ast'), specialArg(`special-${n}-input`, n, 'input'), specialArg(`special-${n}-options`, n, 'options'),
]);

// ---------------------------------------------------------------- registered doubles (self-test)
// These cases exercise every A01 double through a deterministic script so clock, ids, authz, cost,
// events and effects appear non-empty in the reference; dh_oracle/doubles.py must reproduce them.

const doublesCases = [
  {
    case: 'doubles/fake-clock', doubles: { clock: { name: 'fake-clock', ticks: [0, 5, 100] } }, input: [E(5)],
    run: (api, [count], ctx) => Array.from({ length: count }, () => ctx.doubles.clock.now()),
  },
  {
    case: 'doubles/fake-ids', doubles: { ids: { name: 'fake-ids', sequence: ['id-1', 'id-2'] } }, input: [E(3)],
    run: (api, [count], ctx) => Array.from({ length: count }, () => ctx.doubles.ids.next()),
  },
  {
    case: 'doubles/recording-log', doubles: { log: { name: 'recording-log' } }, input: [],
    run: (api, _args, ctx) => { ctx.doubles.log.log('enter', { index: 1, ok: true }); ctx.doubles.log.log('exit', null); return 'ok'; },
  },
  {
    case: 'doubles/effect-counter', doubles: { fx: { name: 'effect-counter' } }, input: [],
    run: (api, _args, ctx) => { ctx.doubles.fx.effect('exit'); ctx.doubles.fx.effect('exit'); ctx.doubles.fx.effect('init'); return 0; },
  },
  {
    case: 'doubles/cost-meter', doubles: { cost: { name: 'cost-meter' } }, input: [],
    run: (api, _args, ctx) => { ctx.doubles.cost.charge('calls', 2); ctx.doubles.cost.charge('units'); ctx.doubles.cost.charge('units', 4); return null; },
  },
  {
    case: 'doubles/authz-table', doubles: { authz: { name: 'authz-table', grants: [['scope:read', true], ['scope:write', false]], default: false } }, input: [],
    run: (api, _args, ctx) => [ctx.doubles.authz.check('scope:read'), ctx.doubles.authz.check('scope:write'), ctx.doubles.authz.check('scope:admin')],
  },
  {
    case: 'doubles/authz-default-allow', doubles: { authz: { name: 'authz-table', grants: [['scope:write', false]], default: true } }, input: [],
    run: (api, _args, ctx) => [ctx.doubles.authz.check('scope:admin'), ctx.doubles.authz.check('scope:write')],
  },
  {
    case: 'doubles/fault-at', doubles: { fault: { name: 'fault-at', step: 2, message: 'injected at 2' } }, input: [],
    run: (api, _args, ctx) => { for (let step = 1; step <= 3; step += 1) ctx.doubles.fault.fault(step); return 'done'; },
  },
  {
    case: 'doubles/fault-not-hit', doubles: { fault: { name: 'fault-at', step: 9, message: 'never' } }, input: [],
    run: (api, _args, ctx) => { for (let step = 1; step <= 3; step += 1) ctx.doubles.fault.fault(step); return 'done'; },
  },
  {
    case: 'doubles/combined',
    doubles: {
      clock: { name: 'fake-clock', ticks: [10, 20] }, ids: { name: 'fake-ids', sequence: ['r-1'] }, log: { name: 'recording-log' },
      fx: { name: 'effect-counter' }, cost: { name: 'cost-meter' }, authz: { name: 'authz-table', grants: [['run', true]] },
    },
    input: [],
    run: (api, _args, ctx) => {
      const id = ctx.doubles.ids.next();
      const started = ctx.doubles.clock.now();
      const allowed = ctx.doubles.authz.check('run');
      ctx.doubles.log.log('start', { id, started, allowed });
      ctx.doubles.cost.charge('calls');
      ctx.doubles.fx.effect('dispatch');
      ctx.doubles.fx.effect('dispatch');
      const ended = ctx.doubles.clock.now();
      ctx.doubles.log.log('end', { ended });
      return { id, allowed, elapsed: ended - started };
    },
  },
];

export const scenarios = [
  { name: 'value/js-probe', cases: valueProbeCases },
  { name: 'model-json', cases: modelJsonCases },
  { name: 'expression', cases: [...expressionCases, ...expressionSpecialCases] },
  { name: 'doubles', cases: doublesCases },
];
