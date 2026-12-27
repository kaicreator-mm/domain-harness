// TS reference scenarios for B02 structured files (standard-files.ts).
//
// Case families and their Python candidate dispatch (python/tests/files/helpers.py):
// - files-read-json / files-read-yaml / files-write-json / files-write-yaml:
//     input = [TV(arg)] -> api.readJson / readYaml / writeJson / writeYaml(arg)
// - files-special-write-json / files-special-write-yaml:
//     input = [E(specialName)] -> api.writeJson(SPECIALS[name]()) / api.writeYaml(SPECIALS[name]())
// - files-generated-read-json / files-generated-read-yaml / files-generated-write-json / files-generated-write-yaml:
//     input = [E(specDescriptor)] -> materialize(spec) builds string/value -> read/write
// - files-roundtrip:
//     input = [E('json'|'yaml'), E(value)] -> write with format fn, then read the produced text when SUCCEEDED
// - files-readers:
//     input = [E(op), TV(arg)] -> JsonReader/YamlReader instance method (op in helpers.py READER_OPS)
//
// All run() return values are plain StandardFileOutcome objects or arrays of them (protocol-representable).

import { encode as E } from '../../../validation/oracle/ts/tagged.mjs';

const sparse = (entries, length) => {
  const a = new Array(length);
  for (const [i, v] of entries) a[i] = v;
  return a;
};
const nestText = (open, close, depth, leaf) => `${open.repeat(depth)}${leaf}${close.repeat(depth)}`;
const nestObj = (depth, leaf) => {
  let v = leaf;
  for (let i = 0; i < depth; i += 1) v = { child: v };
  return v;
};
const nestArr = (depth, leaf) => {
  let v = leaf;
  for (let i = 0; i < depth; i += 1) v = [v];
  return v;
};

/** Closed whitelist of non-wire input constructions, mirrored in helpers.py FILE_SPECIALS. */
export const SPECIALS = {
  'function': () => () => true,
  'promise': () => Promise.resolve(true),
  'map': () => new Map([['a', 1]]),
  'set': () => new Set([1, 2]),
  'symbol': () => Symbol('s'),
  'regexp': () => /a/u,
  'cyclic-object': () => { const o = {}; o.self = o; return o; },
  'cyclic-array': () => { const a = [1]; a.push(a); return a; },
  'shared-dag-array': () => { const sh = { v: 1 }; return [sh, sh]; },
  'shared-dag-obj': () => { const sh = { v: 1 }; return { x: sh, y: sh }; },
  'getter-throws': () => {
    const o = {};
    Object.defineProperty(o, 'secret', { enumerable: true, get() { throw new Error('SECRET_GETTER_MARKER'); } });
    return o;
  },
  'proxy-throws': () => new Proxy({}, {
    ownKeys() { throw new Error('SECRET_PROXY_MARKER'); },
    get() { throw new Error('SECRET_PROXY_MARKER'); },
  }),
  'frozen-object': () => Object.freeze({ a: 1 }),
  'non-enumerable': () => { const o = { a: 1 }; Object.defineProperty(o, 'hidden', { value: 2, enumerable: false }); return o; },
  'symbol-key': () => ({ [Symbol('s')]: 1, a: 2 }),
  'inherited-prop': () => { const o = Object.create({ inherited: 'private' }); o.own = 'ok'; return o; },
  'boxed-number': () => Object(1),
  'class-instance': () => new (class Widget { constructor() { this.a = 1; } })(),
  'noncanonical-array': () => { const a = [1, 2]; a.extra = 3; return a; },
  'null-proto': () => Object.assign(Object.create(null), { a: 1 }),
};

/** Materialize non-wire / huge-but-compactly-described inputs from a plain descriptor. Mirrored in helpers.py. */
export function materialize(spec) {
  switch (spec.kind) {
    case 'repeat-char': return spec.ch.repeat(spec.n);
    case 'json-deep-array': return nestText('[', ']', spec.depth, spec.leaf ?? '0');
    case 'json-deep-object': return nestText('{"a":', '}', spec.depth, '1');
    case 'yaml-deep-flow': return nestText('[', ']', spec.depth, '0');
    case 'yaml-deep-seq': return '- '.repeat(spec.depth) + 'x';
    case 'json-spaces-number': return ' '.repeat(spec.spaces) + (spec.num ?? '1');
    case 'json-single-key-null': return `{"${'k'.repeat(spec.keyLen)}":null}`;
    case 'write-deep-arr': return nestArr(spec.depth, null);
    case 'write-deep-obj': return nestObj(spec.depth, null);
    case 'write-array-len': return Array.from({ length: spec.n }, (_, i) => (spec.fill === 'index' ? i : null));
    case 'json-array-of-zero': return `[${Array.from({ length: spec.n }, () => '0').join(',')}]`;
    case 'json-source-of-bytes': return `${' '.repeat(spec.nBytes - 1)}1`;
    case 'yaml-source-of-bytes': return `#${'a'.repeat(spec.nBytes - 3)}\n1\n`;
    case 'json-cjk-string-chars': return `"${'中'.repeat(spec.chars)}"`;
    case 'yaml-cjk-comment-chars': return `# ${'中'.repeat(spec.chars)}\n1\n`;
    default: throw new Error(`UNKNOWN_MATERIALIZE_KIND ${spec.kind}`);
  }
}

const M = (note, value) => ({ note, kind: 'return', value: E(value) });
const okVal = (v) => ({ kind: 'SUCCEEDED', value: v });
const FAIL_INVALID = { kind: 'FAILED', failure: { code: 'DH_STD_FILE_INVALID', message: 'Invalid or unsafe file value' } };
const FAIL_SIZE = { kind: 'FAILED', failure: { code: 'DH_STD_FILE_SIZE', message: 'File size or complexity limit reached' } };
const UNKNOWN_INPUT = { kind: 'UNKNOWN', unknownReason: { code: 'DH_STD_FILE_INPUT', message: 'Invalid file input' } };

// ---------------------------------------------------------------- read_json cases

const readJsonTexts = [
  ['empty', ''], ['ws-only', ' \t\r\n'], ['null', 'null'], ['true', 'true'], ['false', 'false'],
  ['zero', '0'], ['neg-zero', '-0'], ['neg-zero-float', '-0.0'], ['one', '1'], ['float', '1.5'], ['exp', '1e2'], ['exp-plus', '1E+2'], ['exp-neg', '1E-2'],
  ['cjk-string', '"中文"'], ['empty-string', '""'], ['arr-empty', '[]'], ['obj-empty', '{}'], ['ws-around', '\t{\r\n"a"\t:\r1}\n'],
  ['nested-mixed', '{"a":[1,false,null,"中文",-0,1.25],"b":{"c":[]}}'], ['obj-int-keys', '{"2":1,"10":2,"1":3,"b":4,"01":5}'],
  ['obj-dup-key', '{"a":1,"a":2}'], ['obj-dup-order', '{"b":1,"a":2,"b":3}'], ['obj-dup-reserved', '{"__proto__":1,"__proto__":2}'],
  ['obj-proto', '{"__proto__":{"polluted":true}}'], ['obj-constructor', '{"constructor":1}'], ['obj-prototype', '{"prototype":1}'],
  ['obj-tostring', '{"toString":1}'], ['obj-hasown', '{"hasOwnProperty":2}'], ['obj-value-of-key', '{"valueOf":3}'],
  ['nested-proto', '{"a":{"__proto__":1}}'], ['nested-constructor', '{"a":[{"constructor":2}]}'],
  ['obj-unicode-key', '{"中":1,"":2}'], ['obj-empty-key', '{"":1}'],
  ['max-safe', '9007199254740991'], ['two53-plus1-round', '9007199254740993'], ['big-int-literal', '123456789012345678901234567890'],
  ['1e21', '1e21'], ['1e20', '1e20'], ['1e-6', '1e-6'], ['1e-7', '1e-7'], ['1e-400', '1e-400'], ['neg-1e-400', '-1e-400'],
  ['1e400', '1e400'], ['neg-1e400', '-1e400'], ['max-double', '1.7976931348623157e308'], ['over-max-double', '1.7976931348623159e308'],
  ['min-subnormal', '5e-324'], ['float-precise', '0.100000000000000005'],
  ['NaN', 'NaN'], ['Infinity', 'Infinity'], ['neg-Infinity', '-Infinity'], ['nan-lower', 'nan'], ['infinity-lower', 'infinity'],
  ['num-leading-zero', '01'], ['num-neg-leading-zero', '-01'], ['num-plus', '+1'], ['num-dot5', '.5'], ['num-trailing-dot', '1.'],
  ['num-hex', '0x10'], ['num-1e', '1e'], ['num-1eplus', '1e+'], ['num-minus', '-'], ['num-space-after-minus', '- 1'], ['num-underscore', '1_0'],
  ['str-escaped-unicode', '"\\u00e9"'], ['str-surrogate-pair', '"\\ud835\\udc9c"'], ['str-lone-high', '"\\ud800"'], ['str-lone-low', '"\\udc00"'],
  ['str-raw-surrogate-escape-pair', '"\\ud834\\udd1e"'], ['str-lone-high-then-char', '"\\ud800a"'],
  ['str-line-sep-raw', '"a\u2028b"'], ['str-line-sep-esc', '"a\\u2028b"'], ['str-nul-esc', '"a\\u0000b"'], ['str-controls-esc', '"\\b\\f\\n\\r\\t\\u0001\\u001f"'],
  ['str-solidus-esc', '"a\\/b"'], ['str-quote-backslash', '"a\\"\\\\b"'], ['str-emoji-raw', '"😀"'], ['str-non-bmp', '"\u{1D49C}"'],
  ['str-raw-newline', '"a\nb"'], ['str-raw-tab', '"a\tb"'], ['str-raw-ctrl', '"a\u0001b"'], ['str-bad-escape-x', '"\\x41"'], ['str-bad-unicode', '"\\u12"'],
  ['str-bad-unicode-hex', '"\\uZZZZ"'], ['str-unterminated', '"abc'], ['str-trailing-backslash', '"abc\\'], ['str-single-quotes', "'a'"],
  ['unclosed-obj', '{"x":'], ['unclosed-arr', '['], ['lone-close-obj', '}'], ['lone-close-arr', ']'],
  ['trailing-comma-obj', '{"a":1,}'], ['trailing-comma-arr', '[1,]'], ['hole-arr', '[1,,2]'], ['double-comma-obj', '{"a":1,,"b":2}'],
  ['unquoted-key', '{a:1}'], ['missing-colon', '{"a" 1}'], ['double-colon', '{"a"::1}'], ['no-comma', '{"a":1 "b":2}'], ['trailing-garbage', '{"a":1} x'],
  ['multi-root', 'true false'], ['literal-truex', 'truex'], ['literal-nullx', 'nullX'], ['block-comment', '{"a":1/*c*/}'], ['line-comment', '// x\n1'],
  ['hash-comment', '# c\n1'], ['bom-prefix', '\ufeff1'], ['nbsp-prefix', '\u00a01'], ['nbsp-suffix', '1\u00a0'], ['vtab-ws', '\v1'], ['ff-ws', '\f1'],
  ['u2028-outside', '\u20281'], ['colon-alone', ':'], ['comma-alone', ','], ['open-arr-close-obj', '[}'], ['open-obj-close-arr', '{]'],
  ['proto-array-nested', '[{"__proto__":null}]'], ['deep-key-prototype', '{"a":{"b":{"prototype":null}}}'],
  // scenarios from language-native-standard-files.test.ts
  ['ts-test-bad-json', '{"x":'], ['ts-test-proto-pollute', '{"__proto__":{"polluted":true}}'],
  ['business-two-a', '{"id":"a","amount":1}'], ['business-two-b', '{"id":"b","amount":2}'],
];
const readJsonNonStrCases = [
  ...Object.entries({
    'undef': undefined, 'null': null, 'true': true, 'zero': 0, 'neg-num': -2, 'nan': NaN, 'infinity': Infinity,
  }).map(([n, v]) => [`nonstring-${n}`, E(v)]),
  ['nonstring-arr-empty', E([])], ['nonstring-arr-one', E(['1'])], ['nonstring-obj-empty', E({})], ['nonstring-obj-a', E({ a: 1 })],
  ['nonstring-bytes', E(new TextEncoder().encode('1'))], ['nonstring-bigint', E(1n)], ['nonstring-date', E(new Date(0))],
  ['nonstring-date-invalid', E(new Date(NaN))], ['nonstring-err', E(new Error('x'))],
];

// ---------------------------------------------------------------- read_yaml cases

const readYamlTexts = [
  ['empty-stream', ''], ['ws-only', '   \n'], ['comment-only', '# only comment\n'], ['doc-start-empty', '---\n'], ['doc-end-only', '...\n'],
  ['null', 'null'], ['Null', 'Null'], ['NULL', 'NULL'], ['tilde', '~'], ['null-wrong-case', 'nULL'], ['tilde-x', '~x'],
  ['true', 'true'], ['True', 'True'], ['TRUE', 'TRUE'], ['false', 'false'], ['False', 'False'], ['FALSE', 'FALSE'],
  ['yes', 'yes'], ['Yes', 'Yes'], ['no', 'no'], ['on', 'on'], ['off', 'off'], ['y', 'y'], ['n', 'n'],
  ['zero', '0'], ['neg-zero', '-0'], ['pos-zero', '+0'], ['int-42', '42'], ['int-neg', '-42'], ['int-plus', '+42'],
  ['leading-zero-012', '012'], ['leading-zero-neg', '-012'], ['oct-0o17', '0o17'], ['oct-upper-prefix', '0O17'], ['oct-bad-digit', '0o8'],
  ['hex-0x1F', '0x1F'], ['hex-upper-prefix', '0X1F'], ['hex-neg', '-0x1F'], ['oct-pos', '+0o10'], ['oct-neg', '-0o10'],
  ['underscore-int', '1_000'], ['sexagesimal', '1:20'], ['bin-0b101', '0b101'], ['not-safe-int', '9007199254740993'],
  ['float-1.0', '1.0'], ['float-trailing-dot', '1.'], ['float-dot5', '.5'], ['float-neg-dot5', '-.5'], ['float-pos-dot5', '+.5'],
  ['float-1.5e3', '1.5e3'], ['float-1e3', '1e3'], ['float-1E3', '1E3'], ['float-1e-plus', '1e+3'], ['float-1e-neg', '1e-3'],
  ['float-.5e2', '.5e2'], ['float-0.9e-3', '0.9e-3'], ['timestamp-like', '2001-12-15'], ['timestamp-like-full', '2001-12-15T02:59:43.1Z'],
  ['inf', '.inf'], ['neg-inf', '-.inf'], ['pos-inf', '+.inf'], ['inf-cap', '.Inf'], ['inf-upper', '.INF'],
  ['nan', '.nan'], ['nan-cap', '.NaN'], ['nan-upper', '.NAN'], ['nan-neg-sign', '-.nan'], ['nan-pos-sign', '+.nan'],
  ['float-bad-exp', '1e'], ['float-underscore', '1_000.5'], ['float-overflow', '1e400'],
  ['plain-string', 'hello'], ['cjk-plain', '中文'], ['cjk-with-colon', '中文：测试'], ['url-like', 'http://example.com/a:b'],
  ['map-basic', 'id: c\namount: 3\n'], ['map-basic-d', 'id: d\namount: 4\n'], ['map-two', 'a: 1\nb: 2\n'], ['map-cjk', '名字: 张三\n城市: 北京\n'],
  ['seq-basic', '- 1\n- 2\n- 3\n'], ['seq-empty-nodes', '-\n-\n'], ['seq-inline-empty', '- []\n- {}\n'], ['map-null-values', 'a: null\nb:\n'],
  ['map-nested', 'a:\n  b:\n    c: [1, true, null, 中文]\n  d: {}\ne: []\n'], ['flow-mixed', '{a: [1, 2,], b: {c: null,},}'],
  ['flow-seq-pairs', '[a: 1, b: 2]'], ['flow-seq-inline-maps', '[{a: 1}, {b: 2}]'], ['compact-map-in-seq', '- a: 1\n  b: 2\n- c: 3\n'],
  ['indentless-seq', 'a:\n- 1\n- 2\n'], ['seq-of-seq', '- - 1\n  - 2\n- - 3\n'],
  ['key-null-str', 'null: x\n'], ['key-tilde-str', '~: y\n'], ['key-empty-colon', ': 1\n'], ['key-empty-second', 'a: 1\n: 2\n'],
  ['key-num-int', '42: a\n'], ['key-num-negzero', '-0: a\n'], ['key-num-hex', '0x10: a\n'], ['key-bool-True', 'True: a\n'], ['key-inf', '.inf: a\n'],
  ['key-seq-flow', '[1, 2]: a\n'], ['key-seq-explicit', '? [1, 2]\n: a\n'], ['key-map-empty', '{}: 1\n'], ['key-seq-empty', '[]: 1\n'],
  ['key-map-flow', '{a: 1}: x\n'], ['key-map-explicit', '? {a: 1}\n: x\n'], ['key-toString', 'toString: 1\n'], ['key-hasOwnProperty', 'hasOwnProperty: 2\n'],
  ['key-proto-plain', '__proto__: hacked\n'], ['key-constructor', 'constructor: x\n'], ['key-prototype', 'prototype: x\n'],
  ['key-proto-quoted', '"__proto__": 1\n'], ['key-proto-single', "'__proto__': 1\n"], ['key-proto-flow', '{__proto__: 1}'], ['key-proto-nested', 'a:\n  __proto__: 1\n'],
  ['key-proto-x-ok', '__proto__x: 1\n'], ['key-_proto_-ok', '_proto_: 1\n'],
  ['dup-plain-key', 'a: 1\na: 2\n'], ['dup-flow-key', '{a: 1, a: 2}'], ['dup-num-1-1.0', '1: a\n1.0: b\n'], ['dup-negzero-zero', '-0: a\n0: b\n'],
  ['dup-bool-True-true', 'true: a\nTrue: b\n'], ['dup-quoted-unquoted', '"a": 1\na: 2\n'], ['dup-null-tilde', 'null: x\n~: y\n'],
  ['dup-nan-allowed', '.nan: 1\n.nan: 2\n'], ['dup-seq-key-not-scalar', '[1]: a\n[1]: b\n'],
  ['distinct-str-num-key', '1: a\n"1": b\n'], ['distinct-key-stringified-collision', '[1]: a\n"[ 1 ]": b\n'],
  ['merge-key-plain-literal', '<<: {b: 2}\na: 1\n'], ['merge-key-with-anchor', 'base: &base {x: 1}\nchild:\n  <<: *base\n  y: 2\n'],
  ['merge-key-string', "'<<': 1\n"], ['non-str-merge-nested', 'a: {<<: 1}\n'],
  ['anchor-basic', 'a: &shared [1]\nb: [*shared, *shared]\n'], ['anchor-scalar-cjk', 'x: &s 中文\ny: *s\n'],
  ['anchor-block-map', 'base: &base\n  a: 1\n  b: [1, 2]\nuse1: *base\nuse2: *base\n'],
  ['anchor-block-seq', 'k: &k\n  - 1\n  - 2\nl: [*k]\nm: [*k, *k]\nn: [*k, *k, *k]\n'],
  ['alias-shared-dag', 'a: &a {v: 1}\nb: *a\nc: {p: *a, q: *a}\n'], ['anchor-same-name-later', 'a: &x 1\nb: &x 2\nc: *x\n'],
  ['anchor-same-name-before', 'a: &x 1\nb: *x\nc: &x 2\n'], ['anchor-undefined-name', '*missing\n'], ['alias-missing-value', 'a: *missing\n'],
  ['alias-before-anchor', 'a: *x\nb: &x 1\n'], ['alias-self-cycle-map', 'a: &self\n  b: *self\n'], ['alias-self-cycle-seq', '&x [*x]\n'],
  ['alias-self-cycle-block', '&x\n- *x\n'], ['alias-indirect-cycle', 'a: &a\n  b: &b\n    c: *a\n'], ['alias-with-anchor-prop', 'a: &x 1\nb: &y *x\n'],
  ['alias-with-tag-prop', 'a: &x 1\nb: !!str *x\n'], ['alias-ambiguous-colon', 'a: &x 1\nb: *x:\n'], ['anchor-in-value-not-alias', 'a: &x [*x]\n'],
  ['ts-test-self-alias', 'a: &self\n  b: *self\n'],
  // multi-document behavior under logLevel: 'silent' (standard-files.ts:96-100; yaml dist/public-api.js parseDocument :40-59, multi-doc branch :46-52)
  ['multidoc-two-start', '---\na: 1\n---\nb: 2\n'], ['multidoc-docend-bare', 'a: 1\n...\nb: 2\n'],
  ['multidoc-second-malformed', '---\na: 1\n---\n[unclosed\n'], ['multidoc-docend-then-bad', 'a: 1\n...\n[unclosed\n'],
  ['leading-docend-then-doc', '...\n---\na: 1\n'], ['leading-two-docend', '...\n...\n'], ['leading-docend-then-scalar', '...\nfoo\n'],
  ['explicit-doc-end', 'a: 1\n...\n'], ['explicit-doc-start-block', '---\na: 1\n'],
  // directives
  ['yaml11-directive', '%YAML 1.1\n---\nyes: 012\n'], ['yaml11-known-tag-disabled', '%YAML 1.1\n---\n!!timestamp 2023-01-01\n'],
  ['yaml12-directive', '%YAML 1.2\n---\na: 1\n'], ['yaml13-directive', '%YAML 1.3\n---\na: 1\n'], ['yaml10-directive', '%YAML 1.0\n---\na: 1\n'],
  ['yaml20-directive', '%YAML 2.0\n---\na: 1\n'], ['yaml-leading-zero-ver', '%YAML 01.2\n---\na: 1\n'],
  ['dup-yaml-directive', '%YAML 1.2\n%YAML 1.2\n---\na: 1\n'], ['yaml-directive-no-docstart', '%YAML 1.2\na: 1\n'],
  ['unknown-directive-with-start', '%FOO bar\n---\na: 1\n'], ['unknown-directive-no-start', '%FOO bar\na: 1\n'],
  ['tag-handle-custom-unresolved', '%TAG ! !tag:\n---\n!x 1\n'], ['tag-handle-to-yaml-core', '%TAG !e! tag:yaml.org,2002:\n---\n!e!str 5\n'],
  ['tag-handle-to-yaml-int', '%TAG !n! tag:yaml.org,2002:\n---\n!n!int 7\n'], ['tag-handle-dup', '%TAG !a! t:\n%TAG !a! t:\n---\na: 1\n'],
  ['tag-handle-dup-used', '%TAG !a! tag:yaml.org,2002:\n%TAG !a! tag:yaml.org,2002:\n---\n!a!int 8\n'],
  ['tag-handle-undefined', '!a!x 1\n'], ['tag-directive-bad-parts', '%TAG !a!\n---\na: 1\n'],
  // tags core 1.2
  ['tag-str-on-int', '!!str 123\n'], ['tag-str-on-null', '!!str null\n'], ['tag-str-empty', '!!str\n'], ['tag-str-single', "!!str 'abc'\n"],
  ['tag-int-quoted', '!!int "12"\n'], ['tag-int-bad', '!!int "abc"\n'], ['tag-int-hex', '!!int 0x10\n'], ['tag-int-oct', '!!int 0o10\n'],
  ['tag-int-dec-leading-zero', '!!int 010\n'], ['tag-float-quoted', '!!float "1.5"\n'], ['tag-float-int-like', '!!float 1\n'],
  ['tag-float-dot', '!!float 1.0\n'], ['tag-float-inf', '!!float .inf\n'], ['tag-float-exp', '!!float 1e3\n'],
  ['tag-bool-yes', '!!bool yes\n'], ['tag-bool-quoted-true', '!!bool "true"\n'], ['tag-bool-True', '!!bool True\n'],
  ['tag-null-quoted', '!!null "null"\n'], ['tag-null-tilde', '!!null ~\n'], ['tag-null-empty', '!!null\n'],
  ['tag-nonspecific-space', '! 123\n'], ['tag-local-nospace', '!123\n'], ['tag-local-str', '!foo bar\n'],
  ['tag-verbatim-str', '!<tag:yaml.org,2002:str> 123\n'], ['tag-verbatim-int', '!<tag:yaml.org,2002:int> 12\n'],
  ['tag-verbatim-unknown', '!<tag:example.com,2000:x> 1\n'], ['tag-verbatim-bang', '!<!>\n'], ['tag-verbatim-bangbang', '!<!!> x\n'],
  ['tag-map-on-scalar', '!!map a\n'], ['tag-seq-on-scalar', '!!seq a\n'], ['tag-map-on-seq', '!!map [1]\n'], ['tag-seq-on-map', '!!seq {a: 1}\n'],
  ['tag-map-on-map', '!!map {a: 1}\n'], ['tag-seq-on-seq', '!!seq [1]\n'], ['tag-nonspecific-on-seq', '! [1]\n'],
  ['tag-nonspecific-on-map', '! {a: 1}\n'], ['tag-str-on-seq', '!!str [1]\n'], ['tag-local-on-map', '!foo {a: 1}\n'],
  ['tag-timestamp-valid', '!!timestamp 2023-01-01\n'], ['tag-timestamp-invalid-date', '!!timestamp 2023-13-99\n'],
  ['tag-timestamp-not-date', '!!timestamp not-a-date\n'], ['tag-binary-base64', '!!binary SGVsbG8=\n'], ['tag-binary-bad', '!!binary !!!bad\n'],
  ['tag-merge-scalar', '!!merge <<\n'], ['tag-merge-key-num-val', '? !!merge <<\n: 1\n'], ['tag-merge-key-map-val', '? !!merge <<\n: {a: 1, b: 2}\n'],
  ['tag-merge-key-existing', 'a: 1\n? !!merge <<\n: {a: 2, b: 3}\n'],
  ['tag-set-valid', '!!set {a, b}\n'], ['tag-set-nonnull-val', '!!set {a: 1}\n'], ['tag-set-on-seq', '!!set [1]\n'],
  ['tag-omap-on-seq', '!!omap [a: 1]\n'], ['tag-omap-on-map', '!!omap {a: 1}\n'],
  ['tag-pairs-basic', '!!pairs [a: 1, b: 2]\n'], ['tag-pairs-scalars', '!!pairs [1, 2]\n'], ['tag-pairs-maps', '!!pairs [{a: 1}]\n'],
  ['tag-pairs-empty-map', '!!pairs [{}]\n'], ['tag-pairs-two-key-map', '!!pairs [{a: 1, b: 2}]\n'], ['tag-pairs-on-map', '!!pairs {a: 1}\n'],
  ['tag-pairs-nested-seqs', '!!pairs [[k, v]]\n'],
  // unsafe / malicious tags (no constructor side effects)
  ['tag-js-function', 'value: !!js/function hacked\n'], ['tag-js-function-space', '!!js/function >\n  function(){ return 1 }\n'],
  ['tag-python-apply', '!!python/object/apply:os.system ["echo unsafe"]\n'], ['tag-python-new', '!!python/object/new:builtins.dict {}\n'],
  ['tag-perl', '!!perl/hash {}\n'], ['tag-object-custom', '!<tag:yaml.org,2002:obj> 1\n'],
  // syntax, tabs, comments, flow indent, block scalars, quotes
  ['tab-after-colon', 'a:\t1\n'], ['tab-space-after-colon', 'a: \t1\n'], ['tab-after-dash', '-\t1\n'], ['tab-space-after-dash', '- \t1\n'],
  ['tab-leading-key', '\ta: 1\n'], ['tab-indent-map-value', 'a:\n\tb: 1\n'], ['tab-indent-scalar-value', 'a:\n\t1\n'],
  ['tab-in-flow', '[1,\t2]\n'], ['tab-before-comment', 'a: 1\t# c\n'], ['tab-on-blank-line', '\t\n  yes\n'], ['tab-before-comment-start', '\t# c\na: 1\n'],
  ['flow-unindented-after-key', 'a:\n[1, 2]\n'], ['flow-underindented-seq', 'a: [1,\n2]\n'], ['flow-indent-1-after-key', 'a: [1,\n 2]\n'],
  ['flow-closing-at-parent-indent', 'a: [1,\n  2\n]\n'], ['flow-closing-same-indent', 'a: [1,\n  2\n  ]\n'], ['flow-empty-closing-col0', 'a: [1,\n]\n'],
  ['flow-seq-item-indent-2', '- [1,\n  2]\n'], ['flow-seq-item-indent-1', '- [1,\n 2]\n'], ['flow-seq-item-closing', '- [1,\n  2\n]\n'],
  ['flow-root-unindented', '[1,\n2]\n'], ['flow-nested-block-bad', 'a:\n  b: [1,\n  2]\n'], ['flow-nested-block-ok', 'a:\n  b: [1,\n    2]\n'],
  ['flow-doc-marker-inside', 'a: [1,\n---\n]\n'], ['flow-dots-line-ok', '---\n[1,\n...]\n'],
  ['map-flow-value', 'a: [1, 2]\n'], ['map-colon-bare-flow', 'a:[1, 2]\n'], ['flow-plain-colon-nospace', '[a:b, a:1]\n'],
  ['flow-colon-empty-key', '{: 1}'], ['flow-explicit-empty-key', '{? : 1}'], ['flow-q-no-space', '[?a]\n'], ['flow-q-space', '[? a]\n'],
  ['block-q-empty-colon', '?: 1\n'], ['block-explicit-key', '? a\n: 1\n'], ['block-explicit-key-no-val', '? a\n'],
  ['comment-no-space-quoted', '"x"#c\n'], ['comment-no-space-after-map-key', '"x":#c\n'], ['quoted-key-no-space-colon', '"x":1\n'],
  ['quoted-key-ok', '"x": 1\n'], ['flow-quoted-colon-nospace', '["x":1]\n'], ['flow-quoted-colon-space', '["x": 1]\n'],
  ['unclosed-single', "'abc"], ['unclosed-double', '"abc'], ['single-escaped-quote', "'it''s'\n"], ['double-escapes-all', '"\\0\\a\\b\\t\\n\\v\\f\\r\\e\\"\\/\\\\\\N\\_\\L\\P\\x41\\u00e9\\U0001F600"\n'],
  ['double-escape-space-nl', '"\\ \\n"\n'], ['double-escaped-newline-cont', '"a\\\nb"\n'], ['double-lone-surrogate-esc', '"\\uD800"\n'],
  ['double-lone-surrogate-raw', '"\ud800"'], ['plain-lone-surrogate', 'a\ud800b'], ['plain-c1-raw', 'a\u0085b'],
  ['tab-inside-plain', 'a\tb'], ['tab-space-inside-plain', 'a\t b'], ['tab-in-flow-plain', '[a\tb]'], ['plain-continuations', 'plain\n  continuation\n\n  next para\n'],
  ['plain-colon-followed-nl', 'a:\nb\n'], ['plain-doc-marker-line', 'a\n--- b\n'], ['plain-percent-midline', 'a\n%b\n'],
  ['block-literal-basic', '|\n  a\n  b\n'], ['block-literal-root-col0', '|\na\n'], ['block-literal-clip', '|\n  a\n'], ['block-literal-strip', '|-\n  a\n'],
  ['block-literal-keep', '|+\n  a\n\n'], ['block-folded-basic', '>\n  a\n  b\n'], ['block-folded-blank', '>\n  a\n\n  b\n'], ['block-folded-two-blank', '>\n  a\n\n\n  b\n'],
  ['block-folded-strip', '>-\n  a\n  b\n'], ['block-folded-nested', 'a: >\n  folded\n  line\n\n  next\n'], ['block-indent-indicator', '|2\n   x\n'],
  ['block-indent-9', '|9\n         a\n'], ['block-indent-0-bad', '|0\n a\n'], ['block-header-comment-nospace', 'a: |#c\n  x\n'],
  ['block-header-comment-space', 'a: | #c\n  x\n'], ['block-more-indented-line', '|\n  a\n    b\n  c\n'], ['block-leading-space-line', '|2\n  a\n    b\n'],
  ['at-plain-start', '@foo'], ['backtick-plain-start', '`foo'], ['at-in-flow', '[@a]'], ['at-inside-plain', 'a@b'],
  ['reserved-comma-block-start', ',foo'], ['reserved-pct-mid-doc', '%foo'], ['unclosed-flow-seq', '[1, 2'], ['unclosed-flow-map', '{a: 1'],
  ['flow-trailing-garbage', '{k: v}, a'], ['flow-trailing-duplicate-close', '{k: v}}'], ['bare-close-bracket-root', ']'], ['bare-comma-root', ','],
  ['ts-test-yaml-valid', 'id: c\namount: 3\n'], ['ts-test-dup', 'a: 1\na: 2\n'], ['ts-test-malicious-tag', 'value: !!js/function hacked\n'],
  ['ts-test-proto-hacked', '__proto__: hacked\n'],
];

// Numeric-looking and indicator strings for write_yaml (>=60 required; we generate 250+ below).
const yamlWriteStrings = [
  '', ' ', '  ', '\t', 'a', 'A', '1', '0', '-0', '+0', '-1', '012', '-012', '42', '+42', '3.14', '0.0', '.5', '1.', '1e3', '1E-3', '0x1F', '0x0',
  '0o17', '0o0', '0o8', '0O17', '0X1F', 'true', 'True', 'TRUE', 'false', 'False', 'FALSE', 'yes', 'no', 'on', 'off', 'null', 'Null', 'NULL', '~',
  '.inf', '.Inf', '.INF', '-.inf', '+.inf', '.nan', '.NaN', '.NAN', '-.nan', '1:20', '1:2:3', '1_000', '2001-12-15', '<<', '=', '?', ':', '-',
  '中文', '中文测试', '你好，世界', '中文：带冒号', 'é', 'e\u0301', '😀', '𝒜', 'ñ', 'Привет',
  '"', "'", "''", '""', 'a"b', "a'b", 'a"b\'c', 'it\'s "fine"', "'leading", '"leading', "'s'", '"d"',
  ':a', ': a', '::', ':1', ': ', ' :a', '-a', '- a', '-  a', '--', '-1', '-.5', '?a', '? a', '?1', '? ',
  '#', '#c', ' #c', 'a #b', 'a#b', 'a\t#b', 'a\n#b', 'a\n #b', '# comment', '##',
  '*a', '*', '&a', '&', '!a', '!', '! 1', '!<tag>', '|a', '|', '>a', '>', '%a', '%', '@a', '@', '`a', '`',
  ',a', ',', '[a', '[a]', '[', ']', '{a}', '{', '}', '[]', '{}', '[1, 2]', '{a: 1}',
  'a: b', 'a:b', 'a:b:c', 'a:  b', 'a:\tb', 'a:\n b', 'http://x.y/z', 'key:value', 'a : b',
  'a\nb', 'a\n\nb', 'a\nb\nc', 'a\n', 'a\n\n', 'a\n\n\n', '\n', '\n\n', '\n\n\n', '\na', '\n\na', ' a\nb', '  a\n  b',
  'a\n ', 'a\n  ', 'a\n\t', 'a\n  \n', 'a\n\n ', 'a\n\n  ', 'a  \nb', 'a\t\nb', '\t\na', ' \n\n ',
  '---', '---\n', '---\nabc', '---abc', '----', '...\n', '...\na', '...\n', 'x\n---\ny', 'x\n...\ny', '%YAML 1.2', 'a\n%b', 'a\n---b', 'a\n...b',
  'x\n--- y', 'k\n---\n---\n', '---\n...\n',
  'a\u0000b', '\u0000', '\u0000\u0000', '\u0001', '\u0007', '\u000b', '\u001b', '\u001f', '\x7f', '\u0080', '\u009f',
  '\u0085', '\u00a0', '\u2028', '\u2029', 'a\u0085b', 'a\u00a0b', 'a\u2028b', 'a\u2029b',
  'a\tb', 'a\t b', '\ta', 'a\t', 'a\r\nb', 'a\rb', '\r\n', 'a\\b', '\\', 'a"b\\c', '\\n',
  '\ud800', '\udc00', 'a\ud800b', '\ud800\udc00x', '𝒜\nb',
  'x'.repeat(80), 'x'.repeat(81), 'x'.repeat(200), '中文'.repeat(50), 'word '.repeat(30) + 'end',
  'line one is fairly long here\n' + 'line two is also fairly long here\n' + 'line three',
  'a'.repeat(39) + '\n' + 'b', 'a'.repeat(40) + '\n' + 'b', 'x'.repeat(60) + '\n' + 'y'.repeat(60) + '\n' + 'z'.repeat(60),
];

const writeYamlSpecialStrings = [];
for (const prefix of ['', ' ', '  ', '\n', ' \n', '\n\n', '  \n', ' \n\n ', '\n ']) {
  for (const body of ['a', 'a\nb', 'a\n\nb', 'a  \nb', 'a\n  b']) {
    for (const suffix of ['', '\n', '\n\n', '\n\n\n', ' ', '\n ', '  ', '\t', '\n\t']) {
      writeYamlSpecialStrings.push(prefix + body + suffix);
    }
  }
}
const yamlWriteQuoting = [];
for (const L of [30, 37, 38, 39, 40, 41, 50]) {
  yamlWriteQuoting.push('a"b\n' + 'y'.repeat(L), "a'b\n" + 'y'.repeat(L), 'a"b\'c\n' + 'y'.repeat(L), 'a\n' + 'y'.repeat(L));
}
const yamlWriteKeys = [
  { '': 1, '~': 2, 'null': 3 }, { '2': 'two', '10': 'ten', '1': 'one', 'b': 1, '01': 2, '-1': 3, '1.5': 4, '4294967294': 5, '4294967295': 6 },
  { '中文': '值', 'a: b': 1, '1': 2, 'true': 3 }, { 'k\nk': 'v\nw' }, { 'a"b': 1 }, { "a'b": 2 },
  { ['k'.repeat(1023)]: 1 }, { ['k'.repeat(1024)]: 1 }, { ['k'.repeat(1025)]: 'x' }, { ['😀'.repeat(513)]: [1, 2] },
  { '---\ny': 1 }, { '<<': 1, 'constructor2': 2, 'constructor': 3 },
];

const writeJsonValues = [
  null, true, false, 0, -0.0, 1, -1, 1.5, -2.75, 0.1, 1e21, 1e20, 1e-6, 1e-7, Number.MAX_SAFE_INTEGER, Number.MIN_SAFE_INTEGER,
  2 ** 53, 2 ** 53 + 1, 1.7976931348623157e308, 5e-324, 'a', '中文', '"\\/\b\f\n\r\t', '\u2028\u2029', '\u0000\u001f', '😀', '𝒜',
  '', [], {}, [[]], { a: [] }, [null], { k: null }, { 空: [], 中文: '文本', 'null': null }, { id: 'hello', nested: [1, false, null] },
  { items: [1, 2, 3], meta: { ok: true, note: null } },
  JSON.parse('{"2":1,"10":2,"1":3,"b":4,"01":5}'),
  { b: 1, a: 2, '0': 3, '100': 4 }, { '': 'empty-key', 'a\nb': 5, 'q"uote': 6 },
];

// Generated special wire inputs for write_* (wire TVs via E)
const wireWriteValues = [
  ['undef', undefined], ['null', null], ['nan', NaN], ['pos-inf', Infinity], ['neg-inf', -Infinity], ['neg-zero', -0],
  ['arr-with-nan', [NaN]], ['obj-with-inf', { n: Infinity }], ['arr-with-undef', [undefined]], ['obj-with-undef', { a: undefined }],
  ['nested-undef-deep', { a: [1, { b: undefined }] }],
  ['sparse-only-hole', sparse([], 1)], ['sparse-middle-hole', sparse([[1, 1]], 3)], ['sparse-tail-hole', sparse([[0, 1]], 3)],
  ['sparse-head-hole', sparse([[1, 2]], 2)], ['sparse-many-holes', sparse([[0, 0], [100, 100]], 101)],
  ['proto-own-key', JSON.parse('{"__proto__":1,"n":null}')], ['constructor-own-key', JSON.parse('{"constructor":1}')],
  ['prototype-own-key', JSON.parse('{"prototype":1}')], ['tostring-key', JSON.parse('{"toString":1}')],
  ['nested-proto-key', JSON.parse('{"a":{"__proto__":1}}')], ['obj-null-proto', (() => { const o = Object.create(null); o.a = 1; return o; })()],
  ['bytes-empty', new Uint8Array([])], ['bytes-some', new Uint8Array([1, 2, 255])], ['bigint-0', 0n], ['bigint-big', 9007199254740993n],
  ['date-epoch', new Date(0)], ['date-invalid', new Date(NaN)], ['err-plain', new Error('m')], ['err-fields', Object.assign(new Error('x'), { code: 'E', stage: 2 })],
  ['lone-surrogate', '\ud800'], ['lone-low-surrogate', '\udc00'],
];

// ---------------------------------------------------------------- build scenario families

const families = [];
const addFamily = (name, cases) => families.push({ name, cases });

// read_json family
{
  const cases = [];
  for (const [slug, text] of readJsonTexts) {
    cases.push({ case: `files/read-json/${slug}`, input: [E(text)], run: (api, [s]) => api.readJson(s) });
  }
  for (const [slug, tv] of readJsonNonStrCases) {
    cases.push({ case: `files/read-json/${slug}`, input: [tv], run: (api, [s]) => api.readJson(s) });
  }
  // manual expectations on key contract cases (from standard-files.ts)
  const withManual = {
    'files/read-json/null': M('standard-files.ts:42,94,103 JSON.parse("null") -> null; snapshot null branch returns null.', okVal(null)),
    'files/read-json/arr-empty': M('standard-files.ts:34,73,103 JSON.parse("[]") -> []; snapshot returns array.', okVal([])),
    'files/read-json/cjk-string': M('standard-files.ts:45,94 JSON.parse(\'"中文"\') string preserved.', okVal('中文')),
    'files/read-json/obj-dup-key': M('standard-files.ts:94 JSON.parse uses native duplicate-key last-wins (no unique key check unlike model-json.ts).', okVal({ a: 2 })),
    'files/read-json/obj-proto': M('standard-files.ts:24,56 DISALLOWED has __proto__ -> Error("Reserved property") -> catch non-LimitExceeded -> DH_STD_FILE_INVALID (lines 104-105).', FAIL_INVALID),
    'files/read-json/empty': M('standard-files.ts:94,105 JSON.parse("") SyntaxError -> catch non-LimitExceeded -> invalid(false).', FAIL_INVALID),
    'files/read-json/1e400': M('standard-files.ts:44,46 JSON.parse("1e400") = Infinity -> Number.isFinite false -> Not a JsonValue -> INVALID.', FAIL_INVALID),
    'files/read-json/nonstring-undef': M('standard-files.ts:90 typeof source !== "string" (undefined) -> unknown() DH_STD_FILE_INPUT.', UNKNOWN_INPUT),
    'files/read-json/nonstring-bytes': M('standard-files.ts:90 Uint8Array typeof is object, not string -> unknown().', UNKNOWN_INPUT),
  };
  for (const c of cases) if (withManual[c.case]) c.manual = withManual[c.case];
  addFamily('files-read-json', cases);
}

// read_yaml family
{
  const cases = [];
  for (const [slug, text] of readYamlTexts) {
    cases.push({ case: `files/read-yaml/${slug}`, input: [E(text)], run: (api, [s]) => api.readYaml(s) });
  }
  // non-string read_yaml inputs (reuse same TV constructors)
  for (const [slug, tv] of readJsonNonStrCases) {
    cases.push({ case: `files/read-yaml/${slug}`, input: [tv], run: (api, [s]) => api.readYaml(s) });
  }
  // alias count boundaries (generated compactly, string input ~ small)
  for (const k of [1, 2, 15, 30, 31, 32, 33]) {
    const s = `x: &x [1]\nlist: [${Array.from({ length: k }, () => '*x').join(', ')}]\n`;
    cases.push({ case: `files/read-yaml/alias-simple-${k}`, input: [E(s)], run: (api, [src]) => api.readYaml(src) });
  }
  for (const lv of [2, 3, 4, 5]) {
    const lines = ['a0: &a0 [1, 2]'];
    for (let i = 1; i < lv; i += 1) lines.push(`a${i}: &a${i} [*a${i - 1}, *a${i - 1}]`);
    lines.push(`z: [*a${lv - 1}, *a${lv - 1}]`);
    cases.push({ case: `files/read-yaml/alias-chain-lv${lv}-refs2`, input: [E(lines.join('\n') + '\n')], run: (api, [src]) => api.readYaml(src) });
  }
  for (const [slug, text, manual] of [
    ['empty-stream', '', M('standard-files.ts:96-103 parseDocument("") has no errors/warnings, toJS gives null -> snapshot(null) SUCCEEDED null.', okVal(null))],
    ['yes', 'yes', M('standard-files.ts:97 schema core (YAML 1.2): yes is a plain string, not boolean.', okVal('yes'))],
    ['leading-zero-012', '012', M('standard-files.ts:97 schema core int regex ^[-+]?[0-9]+$ (no octal 012) -> parseInt 12 (npm yaml int.js).', okVal(12))],
    ['inf', '.inf', M('standard-files.ts:44,97-103 .inf resolves to Infinity -> snapshot Number.isFinite fails -> INVALID.', FAIL_INVALID)],
    ['dup-plain-key', 'a: 1\na: 2\n', M('standard-files.ts:97,100 uniqueKeys: true -> DUPLICATE_KEY in document.errors -> Unsafe YAML -> INVALID.', FAIL_INVALID)],
    ['multidoc-two-start', '---\na: 1\n---\nb: 2\n', null],
  ]) {
    const found = cases.find(c => c.case === `files/read-yaml/${slug}`);
    if (found && manual) found.manual = manual;
  }
  addFamily('files-read-yaml', cases);
}

// write_json and write_yaml direct wire cases
{
  const jCases = [];
  for (const v of writeJsonValues) {
    // Slug from deterministic counter + type to keep ASCII and unique
    jCases.push({ case: `files/write-json/v${String(jCases.length).padStart(3, '0')}`, input: [E(v)], run: (api, [val]) => api.writeJson(val) });
  }
  for (const [slug, v] of wireWriteValues) {
    jCases.push({ case: `files/write-json/${slug}`, input: [E(v)], run: (api, [val]) => api.writeJson(val) });
  }
  const ymNull = M('standard-files.ts:42,114 JSON.stringify(null, null, 2) + "\\n" === "null\\n" (null is valid StandardJsonValue, distinct from undefined).', okVal('null\n'));
  jCases[0].manual = ymNull;
  for (const c of jCases) {
    if (c.case === 'files/write-json/undef') c.manual = M('standard-files.ts:110 value === undefined returns unknown() (DH_STD_FILE_INPUT), not FAILED.', UNKNOWN_INPUT);
    if (c.case === 'files/write-json/nan') c.manual = M('standard-files.ts:44,46 NaN fails Number.isFinite -> Not a JsonValue -> DH_STD_FILE_INVALID.', FAIL_INVALID);
    if (c.case === 'files/write-json/arr-with-undef') c.manual = M('standard-files.ts:46,69 nested undefined inside array fails snapshot Not a JsonValue -> INVALID (only top-level undefined is UNKNOWN).', FAIL_INVALID);
  }
  addFamily('files-write-json', jCases);

  const yCases = [];
  for (const s of yamlWriteStrings) {
    yCases.push({ case: `files/write-yaml/str-${String(yCases.length).padStart(3, '0')}`, input: [E(s)], run: (api, [val]) => api.writeYaml(val) });
  }
  for (const s of writeYamlSpecialStrings) {
    yCases.push({ case: `files/write-yaml/chomp-${String(yCases.length).padStart(4, '0')}`, input: [E(s)], run: (api, [val]) => api.writeYaml(val) });
  }
  for (const s of yamlWriteQuoting) {
    yCases.push({ case: `files/write-yaml/quote-${String(yCases.length).padStart(4, '0')}`, input: [E(s)], run: (api, [val]) => api.writeYaml(val) });
  }
  // 200 long string / unicode combinations for broad emitter coverage
  for (let i = 0; i < 120; i += 1) {
    const a = yamlWriteStrings[(i * 7) % yamlWriteStrings.length];
    const b = yamlWriteStrings[(i * 13 + 3) % yamlWriteStrings.length];
    yCases.push({ case: `files/write-yaml/combo-str-${i}`, input: [E(`${a}|${b}`)], run: (api, [val]) => api.writeYaml(val) });
  }
  const structuralVals = [
    [], {}, [[]], { a: [] }, { a: {} }, { a: [], b: {}, c: [[]] },
    { id: 'hello', nested: [1, false, null] }, { a: [1, 2], b: { c: 1, d: [true, null] } },
    [[1, 2], [3]], [{ a: 1, b: 2 }, { c: 3 }], { a: { b: [1, { c: 2 }] } },
    { '': 1, '~': 2, 'null': 3, 'true': 4, '1': 5, '0x1F': 6 },
    { '2': 'two', '10': 'ten', '1': 'one', b: 1, '01': 2, '-1': 3, '1.5': 4, '4294967294': 5, '4294967295': 6 },
    { '中文': '值', 'a: b': 1, '1': 2, 'true': 3 }, { 'k\nk': 'v\nw' }, { '---\ny': 1 },
    { a: null, b: null }, { null: 'key-via-js-string', True: 'bool-key' }, // JS literal keys coerced to strings 'null','True'
    { 'a: null': null, 'b': [null, { 'x': null }] },
    ...yamlWriteKeys,
    { '<<': 1, 'constructor2': 2, 'toString': 3 },
    { ['k'.repeat(1023)]: 1 }, { ['k'.repeat(1024)]: 1 }, { ['k'.repeat(1025)]: 'x' },
    { ['k'.repeat(1025)]: [1, 2] }, { ['k'.repeat(1025)]: { a: 1 } }, { ['😀'.repeat(513)]: 'v' },
    { 'constructor': 1 },
    JSON.parse('{"__proto__":1}'), JSON.parse('{"constructor":1}'), JSON.parse('{"prototype":1}'),
    ...writeJsonValues,
  ];
  for (const v of structuralVals) {
    yCases.push({ case: `files/write-yaml/val-${String(yCases.length).padStart(4, '0')}`, input: [E(v)], run: (api, [val]) => api.writeYaml(val) });
  }
  for (const [slug, v] of wireWriteValues) {
    yCases.push({ case: `files/write-yaml/${slug}`, input: [E(v)], run: (api, [val]) => api.writeYaml(val) });
  }
  // explicit hand-verifiable manual expectations for core YAML outputs
  const bySlug = new Map(yCases.map(c => [c.case, c]));
  yCases[0].manual = M('standard-files.ts:115, yaml stringifyString empty string matches nullTag.test (^(?:~|[Nn]ull|NULL)?$) -> doubleQuotedString "" + newline.', okVal('""\n'));
  for (const c of yCases) {
    if (c.input.length === 1 && c.input[0].t === 'null') c.manual = M('standard-files.ts:115 nullTag nullStr "null" and stringifyDocument trailing newline -> "null\\n".', okVal('null\n'));
  }
  for (const c of yCases) {
    if (c.case === 'files/write-yaml/undef') c.manual = M('standard-files.ts:110 value === undefined returns unknown().', UNKNOWN_INPUT);
    if (c.case === 'files/write-yaml/arr-with-nan') c.manual = M('standard-files.ts:44,86,119 NaN rejected by snapshot before stringify -> DH_STD_FILE_INVALID.', FAIL_INVALID);
  }
  // Explicit hand-pinned YAML outputs for L3 acceptance and key emitter cases (hand-derived from yaml 2.9.1 core stringifier source):
  const findValCase = (pred) => yCases.find(c => c.case.startsWith('files/write-yaml/val-') && pred(c.input[0]));
  const findStrCase = (str) => yCases.find(c => c.input[0].t === 'str' && c.input[0].v === str && c.case.startsWith('files/write-yaml/str-'));
  const pinCases = [
    [findStrCase('中文'), '中文\n', 'yaml core plainString: 中文 has no indicator/number match -> plain "中文" + doc newline.'],
    [findValCase(v => v && v.t === 'arr' && v.v.n === 0), '[]\n', 'yaml stringifyCollection empty lines -> flowChars [] + newline.'],
    [findValCase(v => v && v.t === 'obj' && v.v.length === 0), '{}\n', 'yaml stringifyCollection empty map lines -> flowChars {} + newline.'],
    [findStrCase('a: b'), '"a: b"\n', 'yaml plainString regex [\\n:][ \\t] matches ": " -> quotedString -> doubleQuotedString.'],
    [findStrCase('true'), '"true"\n', 'yaml plainString actualString boolTag.test matches "true" -> quotedString (singleQuote null -> double).'],
    [findStrCase('1'), '"1"\n', 'yaml plainString int.test matches "1" -> quotedString.'],
    [findStrCase('0x1F'), '"0x1F"\n', 'yaml plainString intHex.test matches "0x1F" -> quotedString.'],
    [findStrCase('0o17'), '"0o17"\n', 'yaml plainString intOct.test matches "0o17" -> quotedString.'],
    [findStrCase('1e3'), '"1e3"\n', 'yaml plainString floatExp.test matches "1e3" -> quotedString.'],
    [findStrCase('.inf'), '".inf"\n', 'yaml plainString floatNaN.test matches ".inf" -> quotedString.'],
    [findStrCase('a"b'), 'a"b\n', 'yaml plainString: interior double quote not special in plain scalar -> plain.'],
  ];
  for (const [c, expectedStr, note] of pinCases) {
    if (c) c.manual = M(`standard-files.ts:115 ${note}`, okVal(expectedStr));
  }
  addFamily('files-write-yaml', yCases);
}

// Special non-wire write cases
{
  const j = Object.keys(SPECIALS).map(name => ({
    case: `files/special-write-json/${name}`, input: [E(name)], run: (api, [n]) => api.writeJson(SPECIALS[n]()),
  }));
  for (const c of j) {
    if (c.case === 'files/special-write-json/cyclic-object') c.manual = M('standard-files.ts:46,69 cyclic object: seen.has(value) on revisit -> Error("Not a JsonValue") -> INVALID (not SIZE).', FAIL_INVALID);
    if (c.case === 'files/special-write-json/getter-throws') c.manual = M('standard-files.ts:60,104 Object.entries triggers getter throwing SECRET_GETTER_MARKER -> caught -> fixed INVALID outcome without leaking message.', FAIL_INVALID);
    if (c.case === 'files/special-write-json/frozen-object') c.manual = M('standard-files.ts:47-73 Object.freeze({a:1}) is plain object; own entries {a:1} copied -> JSON pretty 2-space + newline.', okVal('{\n  "a": 1\n}\n'));
  }
  addFamily('files-special-write-json', j);

  const y = Object.keys(SPECIALS).map(name => ({
    case: `files/special-write-yaml/${name}`, input: [E(name)], run: (api, [n]) => api.writeYaml(SPECIALS[n]()),
  }));
  for (const c of y) {
    if (c.case === 'files/special-write-yaml/proxy-throws') c.manual = M('standard-files.ts:53,118 Proxy ownKeys throws SECRET_PROXY_MARKER -> caught -> fixed INVALID outcome without leaking message.', FAIL_INVALID);
  }
  addFamily('files-special-write-yaml', y);
}

// Generated cases (deep structures, size limits, budget boundaries, output byte expansion)
{
  const grj = [];
  const gry = [];
  const gwj = [];
  const gwy = [];
  const LIMIT = 1_048_576;

  for (const d of [1, 63, 64, 65, 66, 100, 500]) {
    grj.push({ case: `files/gen-read-json/depth-arr-${d}`, input: [E({ kind: 'json-deep-array', depth: d })], run: (api, [s]) => api.readJson(materialize(s)) });
    grj.push({ case: `files/gen-read-json/depth-obj-${d}`, input: [E({ kind: 'json-deep-object', depth: d })], run: (api, [s]) => api.readJson(materialize(s)) });
    gry.push({ case: `files/gen-read-yaml/depth-flow-${d}`, input: [E({ kind: 'yaml-deep-flow', depth: d })], run: (api, [s]) => api.readYaml(materialize(s)) });
    gry.push({ case: `files/gen-read-yaml/depth-seq-${d}`, input: [E({ kind: 'yaml-deep-seq', depth: d })], run: (api, [s]) => api.readYaml(materialize(s)) });
  }
  for (const d of [20000]) {
    grj.push({ case: `files/gen-read-json/depth-arr-vdeep-${d}`, input: [E({ kind: 'json-deep-array', depth: d })], run: (api, [s]) => api.readJson(materialize(s)) });
    gry.push({ case: `files/gen-read-yaml/depth-flow-vdeep-${d}`, input: [E({ kind: 'yaml-deep-flow', depth: d })], run: (api, [s]) => api.readYaml(materialize(s)) });
    gry.push({ case: `files/gen-read-yaml/depth-seq-vdeep-${d}`, input: [E({ kind: 'yaml-deep-seq', depth: d })], run: (api, [s]) => api.readYaml(materialize(s)) });
  }

  grj.push({
    case: 'files/gen-read-json/unclosed-deep-arr-5000', input: [E({ kind: 'repeat-char', ch: '[', n: 5000 })],
    run: (api, [s]) => api.readJson(materialize(s)),
  });

  // Snapshot byte budget exact/over via single key with null value: budget.bytes = keyLen + 16 + 21 = keyLen + 37
  for (const delta of [-1, 0, 1]) {
    const keyLen = LIMIT - 37 + delta;
    grj.push({
      case: `files/gen-read-json/budget-key-${delta > 0 ? 'over' : delta === 0 ? 'exact' : 'under'}`,
      input: [E({ kind: 'json-single-key-null', keyLen })], run: (api, [s]) => api.readJson(materialize(s)),
    });
  }
  // write_json / write_yaml output byte expansion (snapshot passes budget, serialized output crosses LIMIT)
  for (const [tag, ch, sizes] of [
    ['lone-surrogate', '\ud800', [174762, 174763]],
    ['nul', '\u0000', [174762, 174763]],
  ]) {
    for (const n of sizes) {
      gwj.push({
        case: `files/gen-write-json/outbytes-${tag}-${n}`, input: [E({ kind: 'repeat-char', ch, n })],
        run: (api, [s]) => api.writeJson(materialize(s)),
      });
    }
  }
  for (const n of [524286, 524287]) {
    gwy.push({
      case: `files/gen-write-yaml/outbytes-nul-${n}`, input: [E({ kind: 'repeat-char', ch: '\u0000', n })],
      run: (api, [s]) => api.writeYaml(materialize(s)),
    });
  }
  for (const d of [63, 64, 65, 66]) {
    gwj.push({ case: `files/gen-write-json/depth-arr-${d}`, input: [E({ kind: 'write-deep-arr', depth: d })], run: (api, [s]) => api.writeJson(materialize(s)) });
    gwj.push({ case: `files/gen-write-json/depth-obj-${d}`, input: [E({ kind: 'write-deep-obj', depth: d })], run: (api, [s]) => api.writeJson(materialize(s)) });
    gwy.push({ case: `files/gen-write-yaml/depth-arr-${d}`, input: [E({ kind: 'write-deep-arr', depth: d })], run: (api, [s]) => api.writeYaml(materialize(s)) });
    gwy.push({ case: `files/gen-write-yaml/depth-obj-${d}`, input: [E({ kind: 'write-deep-obj', depth: d })], run: (api, [s]) => api.writeYaml(materialize(s)) });
  }
  for (const n of [4096, 16384, 32767, 32768, 32769, 40000]) {
    gwj.push({ case: `files/gen-write-json/array-len-${n}`, input: [E({ kind: 'write-array-len', n, fill: 'null' })], run: (api, [s]) => api.writeJson(materialize(s)) });
    gwy.push({ case: `files/gen-write-yaml/array-len-${n}`, input: [E({ kind: 'write-array-len', n, fill: 'null' })], run: (api, [s]) => api.writeYaml(materialize(s)) });
    grj.push({ case: `files/gen-read-json/array-items-${n}`, input: [E({ kind: 'json-array-of-zero', n })], run: (api, [s]) => api.readJson(materialize(s)) });
  }
  // read_json / read_yaml source UTF-8 byte limits exact & over via materialize kinds
  for (const [label, nBytes] of [
    ['exact-limit', LIMIT], ['over-limit', LIMIT + 1],
  ]) {
    grj.push({
      case: `files/gen-read-json/source-bytes-${label}`, input: [E({ kind: 'json-source-of-bytes', nBytes })],
      run: (api, [s]) => api.readJson(materialize(s)),
    });
    gry.push({
      case: `files/gen-read-yaml/source-bytes-${label}`, input: [E({ kind: 'yaml-source-of-bytes', nBytes })],
      run: (api, [s]) => api.readYaml(materialize(s)),
    });
  }
  grj.push({
    case: 'files/gen-read-json/cjk-source-chars-over-bytes', input: [E({ kind: 'json-cjk-string-chars', chars: 400000 })],
    run: (api, [s]) => api.readJson(materialize(s)),
  });
  gry.push({
    case: 'files/gen-read-yaml/cjk-comment-chars-over-bytes', input: [E({ kind: 'yaml-cjk-comment-chars', chars: 349525 })],
    run: (api, [s]) => api.readYaml(materialize(s)),
  });

  // Pin hand-derived manual expectations on exact/over budget and depth boundaries:
  for (const c of grj) {
    if (c.case === 'files/gen-read-json/source-bytes-exact-limit') c.manual = M('standard-files.ts:91 length == LIMIT (not >) passes pre-check; source is spaces + "1" -> JSON.parse -> snapshot small number SUCCEEDED 1.', okVal(1));
    if (c.case === 'files/gen-read-json/source-bytes-over-limit') c.manual = M('standard-files.ts:91 length == LIMIT + 1 > LIMIT -> invalid(true) DH_STD_FILE_SIZE.', FAIL_SIZE);
    if (c.case === 'files/gen-read-json/depth-arr-64') c.manual = M('standard-files.ts:22-23,40-41 depth counts from 0: 64 nested arrays put inner value at depth 64 (not > 64) -> SUCCEEDED.', okVal(nestArr(64, 0)));
    if (c.case === 'files/gen-read-json/depth-arr-65') c.manual = M('standard-files.ts:23,41 inner value at depth 65 > MAX_DEPTH(64) -> LimitExceeded -> DH_STD_FILE_SIZE.', FAIL_SIZE);
    if (c.case === 'files/gen-read-json/budget-key-exact') c.manual = undefined;
  }
  for (const c of gwj) {
    if (c.case === 'files/gen-write-json/depth-arr-64') c.manual = M('standard-files.ts:40-41,114 64 nested arrays: leaf null at depth 64 allowed -> SUCCEEDED JSON.stringify(...,null,2)+"\\n".', okVal(`${JSON.stringify(nestArr(64, null), null, 2)}\n`));
    if (c.case === 'files/gen-write-json/depth-arr-65') c.manual = M('standard-files.ts:41 depth 65 > MAX_DEPTH 64 -> LimitExceeded -> DH_STD_FILE_SIZE.', FAIL_SIZE);
    if (c.case === 'files/gen-write-json/outbytes-lone-surrogate-174763') c.manual = M('standard-files.ts:45 snapshot lone surrogate charges 3 UTF-8 bytes each (<LIMIT); line 116 well-formed JSON.stringify emits \\ud800 (6 ASCII bytes) * 174763 + 3 > LIMIT -> invalid(true) SIZE.', FAIL_SIZE);
  }

  addFamily('files-generated-read-json', grj);
  addFamily('files-generated-read-yaml', gry);
  addFamily('files-generated-write-json', gwj);
  addFamily('files-generated-write-yaml', gwy);
}

// Roundtrip family (L3 acceptance: empty list, Chinese, null + broad values)
{
  const vals = [
    null, [], '中文', [null], { 空: [], 中文: '文本', 'null': null }, '', 'a', 'a\nb', 'a\nb\n', 'a"b', "a'b", '1', 'true', '0x1F', ':a', '#x',
    0, -0.0, 1.5, true, false, [1, false, null, '中文'], { id: 'hello', nested: [1, false, null] },
  ];
  const cases = [];
  for (const fmt of ['json', 'yaml']) {
    for (let i = 0; i < vals.length; i += 1) {
      cases.push({
        case: `files/roundtrip/${fmt}-${String(i).padStart(3, '0')}`,
        input: [E(fmt), E(vals[i])],
        run: (api, [f, v]) => {
          const w = f === 'json' ? api.writeJson(v) : api.writeYaml(v);
          const r = w.kind === 'SUCCEEDED' ? (f === 'json' ? api.readJson(w.value) : api.readYaml(w.value)) : null;
          return { write: w, read: r };
        },
      });
    }
  }
  // roundtrip of hand-written text (read -> write -> read)
  const texts = [
    ['json', '[]'], ['json', '"中文"'], ['json', 'null'], ['json', '{"b":1,"a":[true,null]}'],
    ['yaml', '[]\n'], ['yaml', '中文\n'], ['yaml', 'null\n'], ['yaml', 'a: 1\nb: [x, y]\n'], ['yaml', ''], ['yaml', '"中文"\n'],
  ];
  for (let i = 0; i < texts.length; i += 1) {
    const [fmt, s] = texts[i];
    cases.push({
      case: `files/roundtrip/text-${fmt}-${String(i).padStart(2, '0')}`,
      input: [E(fmt), E(s)],
      run: (api, [f, src]) => {
        const r1 = f === 'json' ? api.readJson(src) : api.readYaml(src);
        const w = r1.kind === 'SUCCEEDED' ? (f === 'json' ? api.writeJson(r1.value) : api.writeYaml(r1.value)) : null;
        const r2 = w && w.kind === 'SUCCEEDED' ? (f === 'json' ? api.readJson(w.value) : api.readYaml(w.value)) : null;
        return { read1: r1, write: w, read2: r2 };
      },
    });
  }
  addFamily('files-roundtrip', cases);
}

// Reader class instances (JsonReader, YamlReader)
{
  const opsCases = [
    ['json.read', '{"k":1}'], ['json.read', '{"k":2}'], ['json.read', ''], ['json.read', '[]'], ['json.read', undefined], ['json.read', 123],
    ['json.write', { a: 1, b: [null, '中文'] }], ['json.write', undefined], ['json.write', NaN], ['json.write', []],
    ['yaml.read', 'k: 3\n'], ['yaml.read', 'k: 4\n'], ['yaml.read', ''], ['yaml.read', 'null\n'], ['yaml.read', undefined], ['yaml.read', 'a: 1\na: 2\n'],
    ['yaml.write', { a: 1, b: ['中文', null] }], ['yaml.write', undefined], ['yaml.write', []], ['yaml.write', '中文'],
  ];
  const cases = [];
  for (let i = 0; i < opsCases.length; i += 1) {
    const [op, arg] = opsCases[i];
    const safeOp = op.replace('.', '-');
    cases.push({
      case: `files/readers/${safeOp}-${String(i).padStart(2, '0')}`,
      input: [E(op), E(arg)],
      run: (api, [o, a]) => {
        const r = o.startsWith('json') ? new api.JsonReader() : new api.YamlReader();
        if (o.endsWith('.read')) return r.read(a);
        return r.write(a);
      },
    });
  }
  // Reuse same reader instance across multiple resources (TS test lines 5-15, 118-125)
  cases.push({
    case: 'files/readers/json-reuse-two-resources', input: [E('{"id":"a","amount":1}'), E('{"id":"b","amount":2}')],
    run: (api, [s1, s2]) => { const r = new api.JsonReader(); return [r.read(s1), r.read(s2)]; },
  });
  cases.push({
    case: 'files/readers/yaml-reuse-two-resources', input: [E('id: c\namount: 3\n'), E('id: d\namount: 4\n')],
    run: (api, [s1, s2]) => { const r = new api.YamlReader(); return [r.read(s1), r.read(s2)]; },
  });
  cases.push({
    case: 'files/readers/workflow-composition-readers', input: [E('{"k":1}'), E('{"k":2}'), E('k: 3\n'), E('k: 4\n')],
    run: (api, [j1, j2, y1, y2]) => {
      const json = new api.JsonReader(), yaml = new api.YamlReader();
      return [json.read(j1), json.read(j2), yaml.read(y1), yaml.read(y2)];
    },
  });
  cases[0].manual = M('standard-files.ts:149 JsonReader.read delegates to readJson.', { kind: 'SUCCEEDED', value: { k: 1 } });
  addFamily('files-readers', cases);
}

// round 3 追加：流序列/流映射空隐式键缩写与守卫负例、TAB_AS_INDENT 规则与 2 条随机 token 语料边界输入。
// 手工期望先于参照录制提交；本块追加在 scenarios 末尾，既有 1,669 条记录的顺序与内容保持不变。
{
  const note = (detail) => `standard-files.ts:96-104 ${detail}`;
  const flowPairRule = 'yaml lexer.js:649-659 pushIndicators 在 flow 中将后随空白或 ,[]{} 的 : 词法为 map-value-ind；resolve-flow-collection.js:90,101-108 有 sep 无 key 进入单对映射分支并以 composeEmptyNode（compose-node.js:76-83）补空键，addPairToJSMap.js:39-41 stringifyKey 将 null 键转为空串 ""';
  const rows = [
    ['empty-key-flow-close', '[:]', okVal([{ '': null }]), `${flowPairRule}；值 :144-148 因 valueProps.found 为真补空标量（null） -> SUCCEEDED [{"": null}]。`],
    ['empty-key-flow-val', '[: 1]', okVal([{ '': 1 }]), `${flowPairRule}；值 :144-145 composeNode 解析标量 1 -> SUCCEEDED [{"": 1}]。`],
    ['empty-key-flow-spaced-val', '[ : 1 ]', okVal([{ '': 1 }]), `${flowPairRule} -> SUCCEEDED [{"": 1}]。`],
    ['empty-key-then-item', '[: 1, a]', okVal([{ '': 1 }, 'a']), `${flowPairRule}；后续 , a 为独立序列元素（parser.js / resolve-flow-collection.js:26-28 逐 collItem 处理） -> SUCCEEDED [{"": 1}, "a"]。`],
    ['item-then-empty-key', '[a, : 1]', okVal(['a', { '': 1 }]), `${flowPairRule}；首个元素 a 为普通序列值（:90-96），逗号后第二个元素为单对映射 -> SUCCEEDED ["a", {"": 1}]。`],
    ['empty-key-space-close', '[: ]', okVal([{ '': null }]), `${flowPairRule} -> SUCCEEDED [{"": null}]。`],
    ['nested-empty-key-flow', '[[: 1]]', okVal([[{ '': 1 }]]), `${flowPairRule}；嵌套 flow-seq 各自递归 resolveFlowCollection（compose-collection.js） -> SUCCEEDED [[{"": 1}]]。`],
    ['block-empty-key-ctrl', ': 1', okVal({ '': 1 }), `块内空隐式键对照：yaml lexer.js:649-659（inFlow=false 且 isEmpty(ch1) 为真）将 ':' 词法为 map-value-ind；键为 null 时 addPairToJSMap.js:39-41 stringifyKey 返回 "" -> SUCCEEDED {"": 1}。`],
    ['flow-map-empty-key-ctrl', '{: 1}', okVal({ '': 1 }), `流映射空隐式键对照：resolve-flow-collection.js:15 isMap 为真，:101-108 缺 key 时补空键节点，addPairToJSMap.js:39-41 键字符串化为 "" -> SUCCEEDED {"": 1}。`],
    ['empty-key-only-spaces-close', '[ : ]', okVal([{ '': null }]), `${flowPairRule} -> SUCCEEDED [{"": null}]。`],
    ['flow-map-empty-key-close', '{:}', okVal({ '': null }), `yaml lexer.js:652（flowIndicatorChars 含 '}'）':' 后随 '}' 仍词法为 map-value-ind；resolve-flow-collection.js:101-108,144-148 空键空值 -> SUCCEEDED {"": null}。`],
    ['flow-map-empty-key-space', '{: }', okVal({ '': null }), `yaml lexer.js:652 ':' 后随空白词法为 map-value-ind；resolve-flow-collection.js:101-108,144-148 空键空值 -> SUCCEEDED {"": null}。`],
    ['empty-key-comma', '[:,]', okVal([{ '': null }]), `yaml lexer.js:652 flowIndicatorChars 含 ','，':' 后随 ',' 词法为 map-value-ind；resolve-flow-collection.js:101-108,144-148 -> SUCCEEDED [{"": null}]。`],
    ['empty-key-comma-then-val', '[:, 1]', okVal([{ '': null }, 1]), `yaml lexer.js:652 ':' 后随 ',' 词法为 map-value-ind；resolve-flow-collection.js:101-108 空键空值，逗号后第二项 1 为独立序列值（:90-96） -> SUCCEEDED [{"": null}, 1]。`],
    ['empty-key-flow-seq-val', '[:[1]]', okVal([{ '': [1] }]), `yaml lexer.js:652 flowIndicatorChars 含 '['，':' 后随 '[' 词法为 map-value-ind；resolve-flow-collection.js:101-108 空键、:144-145 值为 flow-seq -> SUCCEEDED [{"": [1]}]。`],
    ['empty-key-flow-map-val', '[:{a: 1}]', okVal([{ '': { 'a': 1 } }]), `yaml lexer.js:652 flowIndicatorChars 含 '{'，':' 后随 '{' 词法为 map-value-ind；resolve-flow-collection.js:101-108 空键、:144-145 值为 flow-map -> SUCCEEDED [{"": {"a": 1}}]。`],
    ['flow-map-empty-key-flow-seq', '{:[1]}', okVal({ '': [1] }), `yaml lexer.js:652 ':' 后随 '[' 为值指示符；resolve-flow-collection.js:15 isMap 为真、:101-108 空键 -> SUCCEEDED {"": [1]}。`],
    ['two-empty-key-pairs-in-seq', '[: 1, : 2]', okVal([{ '': 1 }, { '': 2 }]), `${flowPairRule}；两个空键分属两个不同的单对映射元素（uniqueKeys 按各 map 内部检查，互不冲突） -> SUCCEEDED [{"": 1}, {"": 2}]。`],
    ['map-val-with-flow-empty-key', 'a:\n  [:]', okVal({ 'a': [{ '': null }] }), `块映射值位置嵌套 flow-seq：yaml lexer.js:649-659 与 resolve-flow-collection.js:101-108 同规则作用于嵌套 '[...]' -> SUCCEEDED {"a": [{"": null}]}。`],
    ['map-val-with-flow-empty-key-val', 'b: [: 1]', okVal({ 'b': [{ '': 1 }] }), `块映射值位置嵌套 flow-seq：resolve-flow-collection.js:101-108 -> SUCCEEDED {"b": [{"": 1}]}。`],
    ['seq-item-flow-empty-key', '- [: 1]', okVal([[{ '': 1 }]]), `块序列项内嵌套 flow-seq：resolve-flow-collection.js:101-108 -> SUCCEEDED [[{"": 1}]]。`],
    ['empty-key-anchor-alias', '[: &x 1, *x]', okVal([{ '': 1 }, 1]), `${flowPairRule}；首元素值带锚点 &x 标量 1，第二元素别名 *x 解析为 1（standard-files.ts:101 toJS maxAliasCount=32 预算内） -> SUCCEEDED [{"": 1}, 1]。`],
    ['empty-key-comment-val', '[: # c\n  1]', okVal([{ '': 1 }]), `':' 后空白使 '#' 前空格分隔注释成立（yaml resolve-props.js:45-52 注释不报错），:144-145 值节点跨行后解析为标量 1 -> SUCCEEDED [{"": 1}]。`],
    ['dup-empty-key-flow-map-fail', '{: 1, : 2}', FAIL_INVALID, `同一个 flow map 内两个空隐式键均字符串化为 ""：standard-files.ts:97 uniqueKeys: true -> DUPLICATE_KEY 进入 document.errors -> standard-files.ts:100 Unsafe YAML -> FAILED DH_STD_FILE_INVALID。`],
    ['dup-null-empty-key-flow-map-fail', '{ : , : }', FAIL_INVALID, `同一个 flow map 内两个空键均 stringifyKey 为 ""：standard-files.ts:97 uniqueKeys: true -> DUPLICATE_KEY，standard-files.ts:100 errors 非空抛 Unsafe YAML -> FAILED DH_STD_FILE_INVALID。`],
    ['empty-key-missing-alias-fail', '[: *missing]', FAIL_INVALID, `未定义别名 *missing 在 standard-files.ts:101 document.toJS 的 Alias.resolve 抛出错误 -> standard-files.ts:104-105 catch 返回 invalid -> FAILED DH_STD_FILE_INVALID。`],
    ['empty-key-js-tag-fail', '[: !!js/function x]', FAIL_INVALID, `非 core/未知标签 !!js/function 产生 TAG_RESOLVE_FAILED / warning -> standard-files.ts:100 document.errors 或 warnings 非空抛 Unsafe YAML -> FAILED DH_STD_FILE_INVALID。`],
    ['empty-key-timestamp-tag-fail', '[: !!timestamp 2023-01-01]', FAIL_INVALID, `core schema（standard-files.ts:97 schema: 'core'）无 !!timestamp 默认 tag 解析支持产生 warning/error -> standard-files.ts:100 Unsafe YAML -> FAILED DH_STD_FILE_INVALID。`],
    ['empty-key-trailing-comment-unclosed-fail', '[: #c]', FAIL_INVALID, `':' 后空格使 '#c]' 整段成为注释直到 EOF，flow-seq 缺 ']' 产生 MISSING_CHAR error -> standard-files.ts:100 Unsafe YAML -> FAILED DH_STD_FILE_INVALID。`],
    ['soup1-tab-space-after-plain-scalar', 'null}\n\n  {-\t ', okVal('null}\n{-'), `随机 token 语料种子 777 索引 969：yaml lexer.js:572-613 parsePlainScalar 在块上下文允许 '}'/'{' 作为 plain 字符并在空白处截断、续行按 lexer.js:525-545 折叠为 "null}\\n{-"；尾随 '\\t ' 由 lexer.js:701-713 pushSpaces(true) 一并作为空白消费 -> errors/warnings 为空，standard-files.ts:103 SUCCEEDED "null}\\n{-"。`],
    ['soup2-tab-indent-before-block-map', ':\n  \t\t-null[1, 2]"d"{*a\'s\'{k: v}%YAML 1.2', FAIL_INVALID, `随机 token 语料种子 777 索引 1948：':' 空键后值位置第 2 行前导 '  \\t\\t' 含 tab 的 space token（yaml resolve-props.js:33-41 记录 tab），其后节点为 block-map（-null...{k 作键、v... 作值）-> resolve-props.js:129-133 next?.type === 'block-map' 触发 TAB_AS_INDENT -> standard-files.ts:100 Unsafe YAML -> FAILED DH_STD_FILE_INVALID。`],
    ['tab-indent-before-block-seq-fail', '  \t- 1', FAIL_INVALID, `行前空格+tab 的 space token 之后为 block-seq（'- 1'）-> yaml resolve-props.js:129-132 next?.type === 'block-seq' 触发 TAB_AS_INDENT -> standard-files.ts:100 Unsafe YAML -> FAILED DH_STD_FILE_INVALID。`],
    ['tab-under-parent-indent-value-fail', 'a:\n  b:\n  \t\tc', FAIL_INVALID, `内层块映射 b 的缩进 bm.indent=2，值行首个 tab 前空格数 tab.indent=2 且 atNewline 为真：yaml resolve-props.js:129-130 tab.indent <= parentIndent -> TAB_AS_INDENT -> standard-files.ts:100 FAILED DH_STD_FILE_INVALID。`],
    ['tab-over-parent-indent-scalar-ok', 'a:\n  \t\tx', okVal({ 'a': 'x' }), `值节点为 scalar（非 block-map/block-seq）且 tab.indent=2 > parentIndent=0（yaml resolve-props.js:129-133 两分支均不满足）-> 无 TAB_AS_INDENT -> standard-files.ts:103 SUCCEEDED {"a": "x"}。`],
    ['tab-same-line-after-colon-ok', 'a: \tx', okVal({ 'a': 'x' }), `tab 在 ':' 同行之后、value props 中无换行使 resolveProps atNewline 为假（yaml resolve-props.js:4 startOnNewline=false 且无 newline token）且 next 为 scalar（resolve-props.js:129-133）-> 无错误 -> standard-files.ts:103 SUCCEEDED {"a": "x"}。`],
    ['tab-over-inner-map-indent-ok', 'a:\n  b:\n    \t\tc', okVal({ 'a': { 'b': 'c' } }), `值行 tab.indent=4 > 内层块映射 bm.indent=2（yaml resolve-props.js:130 不满足）且值节点为 scalar（:131-132 不满足）-> 无错误 -> standard-files.ts:103 SUCCEEDED {"a": {"b": "c"}}。`],
  ];
  const cases = rows.map(([slug, text, outcome, detail]) => ({
    case: `files/read-yaml/${slug}`,
    input: [E(text)],
    manual: M(note(detail), outcome),
    run: (api, [src]) => api.readYaml(src),
  }));
  addFamily('files-read-yaml', cases);
}

// round 4 追加（B02-r4）：文档根第 0 列行首 tab + 流集合的 doc-start 豁免（A），
// 以及流映射/流序列作键时的键字符串化（B）。
// 手工期望先于参照录制提交；本块追加在 scenarios 末尾，既有 1,705 条记录的顺序与内容保持不变。
{
  const note = (detail) => `standard-files.ts:96-104 ${detail}`;
  // A 组规则前缀：文档级 resolveProps 唯一调用点（compose-doc.js:18-25，indicator='doc-start'、
  // parentIndent=0、next=文档值 token）；space token 含 '\t' 时 resolve-props.js:33-41 记录 tab，
  // 但 :37-38 在 indicator==='doc-start' 且 next?.type==='flow-collection' 时豁免（tab 不记录），
  // 随后 :26-31（atNewline 且 tokens 内后随非注释/换行 token）与 :129-133（atNewline 且
  // tab.indent<=parentIndent，或 next?.type 为 block-map/block-seq）的 TAB_AS_INDENT 全部不触发。
  const docTabOk = `compose-doc.js:18-25 文档级 resolveProps 的 next 为 flow-collection token，resolve-props.js:37-38 豁免 doc-start+flow-collection：space token 中的 tab 不记录为 tab，:26-31 与 :129-133 的 TAB_AS_INDENT 均不触发；lexer.js:319-337 parseDocument 以 pushSpaces(true)（:701-713，' ' 与 '\\t' 一并合并为单个 space token）收集行首空白`;
  const docTabFail = `tab 被记录（resolve-props.js:37-38 豁免要求 next?.type==='flow-collection'）后触发 TAB_AS_INDENT（:26-31 atNewline 且 tokens 内后随非注释/换行 token，或 :129-133 atNewline 且 tab.indent<=parentIndent / next?.type 为 block-map/block-seq）→ standard-files.ts:100 Unsafe YAML -> FAILED DH_STD_FILE_INVALID`;
  // B 组规则前缀：集合键字符串化。
  const r4Key = `addPairToJSMap.js:39-63 stringifyKey（jsKey 非标量时以 strCtx.inFlow=true、strCtx.anchors 调 key.toString，:45-61）-> YAMLMap.js:278-294（itemIndent=ctx.indent||''、flowChars {}）/ YAMLSeq.js:377-387（itemIndent=+2 空格、flowChars []）-> stringifyCollection.js:63-145 stringifyFlowCollection（indentStep '  ' :65、fcPadding ' ' :64,142、reqNewline :107 与 :131-134、换行缩进 :135-139）；内层 pair 由 stringifyPair.js:163-305 拼 'k: v'（:219,253）`;
  const r4Valueless = `resolve-flow-collection.js:144-148 无 value token 且 valueProps.found 为空时 valueNode=null、:159 Pair(keyNode, null)（块映射对应 resolveBlockMap.js:105）；YAMLMap.js:285-286 hasAllNullValues -> allNullValues=true，stringifyPair.js:195-200 在 ctx.inFlow 且 value==null 时提前返回键串（str 空返回 '?'，explicitKey 返回 '? '+str），不再输出 ': '`;
  const r4Scalar = `compose-scalar.js:230-233,250-251 隐式标量按 core schema test 命中 tag 并把 tag.format 写入 scalar.format；stringify.js:50-68 getTagObject 先按 item.format 匹配 tag -> null.js:12-14 / bool.js:11-18 命中 test 时保留 source，int.js:7-12,30-38 '0o'/'0x' 前缀 + toString(radix)，float.js:24-28 floatExp 用 toExponential，:35-41 resolve 设 minFractionDigits，stringifyNumber.js:3-24 Object.is(-0)->'-0' 且按 minFractionDigits 补尾零（仅 !format 且 tag 为空或 float）`;
  const rows = [
    // ---------- A：文档根第 0 列 tab + 流集合 ----------
    ['r4-tab-doc-root-flow-seq', '\t[x]', okVal(['x']), `${docTabOk} -> SUCCEEDED ["x"]。`],
    ['r4-tab-doc-root-flow-map', '\t{a: 1}', okVal({ a: 1 }), `${docTabOk} -> SUCCEEDED {"a":1}。`],
    ['r4-tab-doc-root-flow-map-quoted-key', '\t{"a": 1}', okVal({ a: 1 }), `${docTabOk}（双引号键在流内照常词法化）-> SUCCEEDED {"a":1}。`],
    ['r4-tab-doc-root-flow-seq-items', '\t[a, b]', okVal(['a', 'b']), `${docTabOk} -> SUCCEEDED ["a","b"]。`],
    ['r4-tab-doc-root-flow-multiline', '\t[a,\n b]', okVal(['a', 'b']), `首行 tab 同 docTabOk 豁免；第二行前导空白在流内由 lexer.js:362-378 parseFlowCollection 处理（流上下文 resolve-props.js:29-37 的 flow 参数为真值，tab 永不记录，:36-37 注释 'only the parser handles indent'），:377-384 缩进检查 indent(0) < indentNext(0) 不成立 -> SUCCEEDED ["a","b"]。`],
    ['r4-tab-doc-root-flow-empty-seq', '\t[]', okVal([]), `${docTabOk} -> SUCCEEDED []。`],
    ['r4-tab-doc-root-flow-empty-map', '\t{}', okVal({}), `${docTabOk} -> SUCCEEDED {}。`],
    ['r4-tab-doc-root-flow-inner-tab', '\t[a,\n\tb]', okVal(['a', 'b']), `同上：行首 tab 在文档根被 :37-38 豁免，流内第 2 行 '\tb' 由 lexer.js:362-378 pushSpaces 处理且 :377-384 缩进检查不成立 -> SUCCEEDED ["a","b"]。`],
    ['r4-tab-doc-root-inner-tabs', '\t\t\t[a,\n\t\tb]', okVal(['a', 'b']), `${docTabOk}（'\t\t\t' 合并为单个 space token）-> SUCCEEDED ["a","b"]。`],
    ['r4-tab-doc-root-after-comment-line', '\t#\n\t[x]', okVal(['x']), `首行 '\t#' 为仅空白+注释行（lexer.js:164-174 atLineEnd），文档级 resolveProps 只遍历 [space('\t'), comment] 且 :37-38 豁免；第 2 行同第 1 条 -> SUCCEEDED ["x"]。`],
    ['r4-tab-doc-root-mixed-ws', '\t \t [a]', okVal(['a']), `${docTabOk}（'\t \t ' 单个 space token，token.source.includes('\t') 仍命中豁免分支）-> SUCCEEDED ["a"]。`],
    ['r4-tab-doc-root-multi-tab', '\t\t[x]', okVal(['x']), `${docTabOk} -> SUCCEEDED ["x"]。`],
    ['r4-tab-doc-root-trailing-comment', '\t[x] # c', okVal(['x']), `docTabOk；']' 后的 ' # c' 由 resolve-end.js 作为注释收集（resolve-props.js:44-54 注释不报错）-> SUCCEEDED ["x"]。`],
    ['r4-tab-doc-root-after-docstart', '---\n\t[x]', okVal(['x']), `显式 doc-start 同走 compose-doc.js:18-25（props.found=true 仅在 :28-31 对 block-map/block-seq 且无换行才报 MISSING_CHAR）；第 2 行 tab+flow 由 :37-38 豁免 -> SUCCEEDED ["x"]。`],
    ['r4-tab-doc-root-directive-docstart', '%YAML 1.2\n---\n\t[x]', okVal(['x']), `指令 + 显式 doc-start 后同 'r4-tab-doc-root-after-docstart' 条规则 -> SUCCEEDED ["x"]。`],
    ['r4-tab-doc-root-space-tab', ' \t[x]', okVal(['x']), `对照（此形态在修实现前两端一致）：' \t' 亦为单个 space token 且 :37-38 豁免 -> SUCCEEDED ["x"]。`],
    ['r4-tab-doc-root-same-line-docstart', '--- \t[x]', okVal(['x']), `tab 在 '---' 同行（compose-doc.js:18-25 start=[space(' \t')]，仍为 doc-start+flow-collection 豁免）-> SUCCEEDED ["x"]。`],
    ['r4-tab-doc-root-flow-in-brace', '\t{x: 1}', okVal({ x: 1 }), `行内 ': 1' 位于流映射 depth 1，行级冒号判定按 flow 深度处理（lexer.js:311-317 仅把空白后的 -/?: 视为块指示符）+ ${docTabOk} -> SUCCEEDED {"x":1}。`],
    ['r4-seq-item-tab-before-flow', '- \t[x]', okVal([['x']]), `'- ' 同行后的 tab：resolveBlockSeq.js:134-141 的 item resolveProps 中 tab 被记录（:37-38 豁免仅限 doc-start），但 :129-133 需 tab.indent(1) <= parentIndent(0) 不成立且 next 为 flow-collection -> 无错误 -> SUCCEEDED [["x"]]。`],
    ['r4-map-value-tab-space-before-flow', 'a:\n  \t[1]', okVal({ a: [1] }), `值位置 valueProps（resolveBlockMap.js:66-73 map-value-ind）：tab 被记录，但值 token 属于 next 不入 tokens，:26-31 不触发；:129-133 atNewline && tab.indent(1) <= parentIndent(bm.indent=0) 不成立且 next 为 flow-collection -> SUCCEEDED {"a":[1]}。`],
    ['r4-tab-inside-flow-map-key', '[{\ta: 1}: 2]', okVal([{ '{ a: 1 }': 2 }]), `流映射内的 tab 由 lexer.js:345-361 flow 状态 pushSpaces(true) 收集（resolve-props.js:29-37 flow 真值永不记录 tab）；键字符串化 ${r4Key} -> SUCCEEDED [{"{ a: 1 }":2}]。`],
    ['r4-tab-inside-flow-map', '{\t a: 1}', okVal({ a: 1 }), `流内 tab 同上（flow 上下文 tab 永不记录）-> SUCCEEDED {"a":1}。`],
    ['r4-tab-doc-root-block-seq-fail', '\t- a', FAIL_INVALID, `${docTabFail}：composeDoc 的 next 为 block-seq（resolve-props.js:129-132 next?.type==='block-seq'）-> FAILED。`],
    ['r4-tab-doc-root-block-map-fail', '\ta: 1', FAIL_INVALID, `${docTabFail}：next 为 block-map（:129-132）-> FAILED。`],
    ['r4-tab-doc-root-scalar-plain-fail', '\ttrue', FAIL_INVALID, `${docTabFail}：tokens 内 tab 后首个非 space token 是标量且 atNewline 为真 -> :26-31 立即 TAB_AS_INDENT -> FAILED。`],
    ['r4-tab-doc-root-scalar-quoted-fail', '\t"x"', FAIL_INVALID, `${docTabFail}：同上（double-quoted-scalar token）-> FAILED。`],
    ['r4-tab-doc-root-scalar-int-fail', '\t1', FAIL_INVALID, `${docTabFail}：同上（标量 token）-> FAILED。`],
    ['r4-tab-doc-root-tag-flow-fail', '\t!x [1]', FAIL_INVALID, `失败与 tab 无关：tag token 后无空白直接接 flow-seq-start，resolve-props.js:19-24,121-127 reqSpace 报 MISSING_CHAR（tab 本身仍被 :37-38 豁免）-> Unsafe YAML -> FAILED。`],
    ['r4-tab-doc-root-block-map-after-pair-fail', 'a: 1\n\t[x]', FAIL_INVALID, `第 2 行是 block map 的第二个 key：resolveBlockMap.js:21-28 keyProps（explicit-key-ind，parentIndent=bm.indent）中 tab 被记录且 :26-31 在后随 flow-seq-start token 时立即 TAB_AS_INDENT -> FAILED。`],
    ['r4-tab-doc-root-map-value-col0-fail', 'a:\n\t[x]', FAIL_INVALID, `值位置 valueProps（map-value-ind）tab.indent=0 <= parentIndent=0（resolve-props.js:129-130）-> TAB_AS_INDENT -> FAILED。`],
    ['r4-tab-doc-root-flow-then-block-key-fail', '\t[x]: y', FAIL_INVALID, `文档级 tab 虽被 :37-38 豁免，但 flow-collection 随后成为 block map 隐式键：resolveBlockMap.js:21-28 keyProps 遍历到同一 space token 时 indicator!=='doc-start' -> :26-31 立即 TAB_AS_INDENT -> FAILED。`],
    ['r4-tab-doc-root-flow-map-then-block-key-fail', '\t{a: 1}: x', FAIL_INVALID, `同上：'\t{a: 1}' 作为 block map 键在 keyProps（explicit-key-ind）中触发 :26-31 TAB_AS_INDENT -> FAILED。`],
    ['r4-tab-doc-root-two-flow-second-fail', ' \t[x]\n \t[y]', FAIL_INVALID, `失败与 tab 无关：首个文档值 [x] 之后出现第二个 flow-collection token -> parser 报 'Unexpected flow-seq-start at node end' -> Unsafe YAML -> FAILED。`],
    ['r4-tab-doc-root-flow-then-scalar-fail', '\t[a] x', FAIL_INVALID, `文档值 [a] 之后同源出现标量 token -> parser 'Unexpected scalar at node end'（与 tab 无关）-> FAILED。`],
    // ---------- B：流映射/流序列作键时的键字符串化 ----------
    ['r4-key-flow-map-nospace-valueless', '[{a:1}: 2]', okVal([{ '{ a:1 }': 2 }]), `{a:1} 中 ':' 后随普通字符不作 map-value-ind（lexer.js:649-659 pushIndicators 仅 ':' 后随空白或 ,[]{} 时词法为 map-value-ind），'a:1' 为单个 plain scalar；${r4Valueless}（值为 null）；键串 'a:1' -> '{ a:1 }' -> SUCCEEDED [{"{ a:1 }":2}]。`],
    ['r4-key-flow-map-basic', '[{a: 1}: 2]', okVal([{ '{ a: 1 }': 2 }]), `${r4Key} -> SUCCEEDED [{"{ a: 1 }":2}]。`],
    ['r4-key-flow-map-two-pairs', '[{a: 1, b: 2}: 3]', okVal([{ '{ a: 1, b: 2 }': 3 }]), `${r4Key}（项间逗号+空格 join :142）-> SUCCEEDED [{"{ a: 1, b: 2 }":3}]。`],
    ['r4-key-flow-seq-two-ints', '[[1, 2]: 3]', okVal([{ '[ 1, 2 ]': 3 }]), `${r4Key}（YAMLSeq flowChars []）-> SUCCEEDED [{"[ 1, 2 ]":3}]。`],
    ['r4-key-flow-seq-scalar', '[[a]: 1]', okVal([{ '[ a ]': 1 }]), `${r4Key} -> SUCCEEDED [{"[ a ]":1}]。`],
    ['r4-key-flow-map-empty', '[{}: 1]', okVal([{ '{}': 1 }]), `${r4Key}；stringifyCollection.js:127-129 空集合直接返回 start+end '{}' -> SUCCEEDED [{"{}":1}]。`],
    ['r4-key-flow-seq-empty', '[[]: 1]', okVal([{ '[]': 1 }]), `${r4Key}；空集合 '[]' -> SUCCEEDED [{"[]":1}]。`],
    ['r4-key-explicit-flow-map', '[? {a: 1}: 2]', okVal([{ '{ a: 1 }': 2 }]), `显式键 '?'（resolve-props.js:92-102 explicit-key-ind）；${r4Key} -> SUCCEEDED [{"{ a: 1 }":2}]。`],
    ['r4-key-map-explicit-flow-seq', '{? [x]: 1}', okVal({ '[ x ]': 1 }), `${r4Key}（YAMLSeq）-> SUCCEEDED {"[ x ]":1}。`],
    ['r4-key-map-explicit-flow-map', '{? {a: 1}: 2}', okVal({ '{ a: 1 }': 2 }), `${r4Key}（YAMLMap）-> SUCCEEDED {"{ a: 1 }":2}。`],
    ['r4-key-nested-flow-seq-value', '[{k: [v]}: 1]', okVal([{ '{ k: [ v ] }': 1 }]), `${r4Key}（嵌套 YAMLSeq 递归 stringifyFlowCollection）-> SUCCEEDED [{"{ k: [ v ] }":1}]。`],
    ['r4-key-nested-deep-map', '[{a: {b: {c: 1}}}: 2]', okVal([{ '{ a: { b: { c: 1 } } }': 2 }]), `${r4Key}（逐层 fcPadding）-> SUCCEEDED [{"{ a: { b: { c: 1 } } }":2}]。`],
    ['r4-key-flow-seq-explicit-no-value', '[? a]: 1', okVal({ '[ { a } ]': 1 }), `[? a] 为单对映射包装：props.found（explicit-key-ind）、无 value -> ${r4Valueless} -> 内层 pair 'a' -> 包装 map '{ a }' -> 键 '[ { a } ]' -> SUCCEEDED {"[ { a } ]":1}。`],
    ['r4-key-flow-seq-explicit-collection', '[? [a]: 1]', okVal([{ '[ a ]': 1 }]), `显式键为 flow-seq、值 1 非空 -> ${r4Key} -> SUCCEEDED [{"[ a ]":1}]。`],
    ['r4-key-seq-explicit-valueless-wrapper', '[[? {a}]]: 1', okVal({ '[ [ { ? { a } } ] ]': 1 }), `外层 seq 的项为显式键单对映射（键 map{a}->null）：${r4Valueless} 的 explicitKey 分支返回 '? { a }' -> 包装 map '{ ? { a } }' -> 外层键 '[ { ? { a } } ]' -> SUCCEEDED。`],
    ['r4-key-valueless-pair', '[{a}: 2]', okVal([{ '{ a }': 2 }]), `{a} 的 ':' 缺失 -> ${r4Valueless} -> 键串 'a' -> '{ a }' -> SUCCEEDED [{"{ a }":2}]。`],
    ['r4-key-valueless-trailing-comma', '[{a,}]: 1', okVal({ '[ { a } ]': 1 }), `resolve-flow-collection.js:39-52 末位空 item 仅收集注释/offset 不报错，map 仅含 ('a'->null) 单对；${r4Valueless} -> SUCCEEDED {"[ { a } ]":1}。`],
    ['r4-key-valueless-with-pair', '[{a, b: 2}: 3]', okVal([{ '{ a, b: 2 }': 3 }]), `null 值对 'a'（${r4Valueless}）与正常对 'b: 2' 并存（value==null 逐对判断，与 allNullValues 无关）-> SUCCEEDED [{"{ a, b: 2 }":3}]。`],
    ['r4-key-two-valueless-maps', '[{a}: 1, {a}: 2]', okVal([{ '{ a }': 1 }, { '{ a }': 2 }]), `${r4Valueless}；两个独立 flow map 对象经 util-map-includes 的节点同一性比较不相等，无 DUPLICATE_KEY -> SUCCEEDED 两元素。`],
    ['r4-key-valueless-explicit-map', '{? {a}: 2}', okVal({ '{ a }': 2 }), `${r4Valueless}（stringifyKey 作用于 map{a->null} 的内层对，键串 'a'）-> SUCCEEDED {"{ a }":2}。`],
    ['r4-key-colon-empty-value-not-valueless', '[[a: ]]: 1', okVal({ '[ [ { a: } ] ]': 1 }), `':' 后无值但 valueProps.found 为真 -> composeEmptyNode 产出 Scalar('') 节点（node 非 null，:144-148 第二分支）-> 不走 stringifyPair.js:195-200 早退 -> :219 拼 'a:' 且 :290-292 ws='' -> SUCCEEDED {"[ [ { a: } ] ]":1}。`],
    ['r4-key-valueless-mixed-keys', '[{a: 1}: 1, [2]: 2]', okVal([{ '{ a: 1 }': 1 }, { '[ 2 ]': 2 }]), `同一 flow seq 内两种单对映射键形态并存 -> ${r4Key} -> SUCCEEDED。`],
    ['r4-key-alias-in-key-fail', 'n: &n 1\n[{a: *n}: 2]', FAIL_INVALID, `键集合内的别名：toJS.js:24 ctx.anchors 以锚点目标的 JS 值为键，addPairToJSMap.js:47-49 取 .anchor 全为 undefined -> strCtx.anchors 不含 'n'，Alias.toString 锚点校验失败抛错 -> standard-files.ts:104-105 catch -> FAILED DH_STD_FILE_INVALID。`],
    ['r4-key-multiline-flow-map-fail', '[{a: 1,\nb: 2}]: 3', FAIL_INVALID, `strict 下 flow seq 单对的隐式键含换行：resolve-flow-collection.js:53-55（containsNewline(key)）MULTILINE_IMPLICIT_KEY -> Unsafe YAML -> FAILED。`],
    ['r4-key-long-multiline', `[{${'a'.repeat(92)}: 1}: 2]`, okVal([{ ['{\n  ' + 'a'.repeat(92) + ': 1\n}']: 2 }]), `键 map 串长超过 lineWidth 80：stringifyCollection.js:131-134 reqNewline -> :135-139 '\n'+indentStep+indent 逐项换行 -> SUCCEEDED（键含换行的对象）。`],
    ['r4-key-seq-hex-lowercase', '[0x1F]: 1', okVal({ '[ 0x1f ]': 1 }), `${r4Scalar}（intHex 前缀 '0x' + 31.toString(16) 小写）-> SUCCEEDED {"[ 0x1f ]":1}。`],
    ['r4-key-seq-oct', '[0o17]: 1', okVal({ '[ 0o17 ]': 1 }), `${r4Scalar}（intOct 前缀 '0o' + 15.toString(8)）-> SUCCEEDED {"[ 0o17 ]":1}。`],
    ['r4-key-seq-float-minfrac', '[1.0]: 1', okVal({ '[ 1.0 ]': 1 }), `${r4Scalar}（minFractionDigits=1 补尾零）-> SUCCEEDED {"[ 1.0 ]":1}。`],
    ['r4-key-seq-float-minfrac-two', '[1.50]: 1', okVal({ '[ 1.50 ]': 1 }), `${r4Scalar}（minFractionDigits=2）-> SUCCEEDED {"[ 1.50 ]":1}。`],
    ['r4-key-seq-float-exp', '[1e3]: 1', okVal({ '[ 1e+3 ]': 1 }), `${r4Scalar}（floatExp toExponential -> '1e+3'）-> SUCCEEDED {"[ 1e+3 ]":1}。`],
    ['r4-key-seq-point-float', '[.5]: 1', okVal({ '[ 0.5 ]': 1 }), `${r4Scalar}（stringifyNumber JSON.stringify(0.5)）-> SUCCEEDED {"[ 0.5 ]":1}。`],
    ['r4-key-map-null-source', '[{a: ~}: 2]', okVal([{ '{ a: ~ }': 2 }]), `${r4Scalar}（nullTag stringify 命中 test 保 source '~'，值节点为 Scalar(null) 非 node-null，不走 stringifyPair.js:195-200）-> SUCCEEDED [{"{ a: ~ }":2}]。`],
    ['r4-key-map-bool-source', '[{a: True}: 2]', okVal([{ '{ a: True }': 2 }]), `${r4Scalar}（boolTag stringify 命中 test 且 value===sv 保 source 'True'）-> SUCCEEDED [{"{ a: True }":2}]。`],
    ['r4-key-map-negzero-minfrac', '[{a: -0.0}: 2]', okVal([{ '{ a: -0.0 }': 2 }]), `${r4Scalar}（stringifyNumber.js:9 Object.is(-0)->'-0' + minFractionDigits=1 -> '-0.0'）-> SUCCEEDED [{"{ a: -0.0 }":2}]。`],
    ['r4-key-map-explicit-float-minfrac', '[{a: !!float 1.0}: 2]', okVal([{ '{ a: !!float 1.0 }': 2 }]), `${r4Scalar}；显式 !!float 时 stringify.js:89 输出 tag props（!!float）且 stringifyNumber 的 tag===float 允许补尾零 -> SUCCEEDED [{"{ a: !!float 1.0 }":2}]。`],
    ['r4-key-map-tag-str', '[{a: !!str 1}: 2]', okVal([{ '{ a: !!str "1" }': 2 }]), `显式 !!str：schema/common/string.js:11 actualString=true，stringifyString.js:289-294 因 '1' 仍被 int tag test 命中而 quotedString -> SUCCEEDED [{"{ a: !!str \"1\" }":2}]。`],
    ['r4-key-map-tag-int', '[{a: !!int 5}: 2]', okVal([{ '{ a: !!int 5 }': 2 }]), `显式 !!int：stringify.js:89 node.tag 非默认 -> props '!!int'；int stringify '5' plain 不加引号（actualString 仅 str tag 设置）-> SUCCEEDED [{"{ a: !!int 5 }":2}]。`],
    ['r4-key-map-anchor-on-value', '[{a: &anc 1}: 2]', okVal([{ '{ a: &anc 1 }': 2 }]), `集合内标量项的 props 走 stringify.js:80-92,126-128（'&anc 1'）-> SUCCEEDED [{"{ a: &anc 1 }":2}]。`],
    ['r4-key-anchor-on-collection', '[&k {a: 1}: 2]', okVal([{ '{ a: 1 }': 2 }]), `集合键的 &k 不进键串：stringifyKey 直接调 YAMLMap.toString（YAMLMap.js:278-294），props 产物仅在 stringify.js:116-128 的标量路径出现 -> SUCCEEDED [{"{ a: 1 }":2}]。`],
    ['r4-key-tag-on-collection', '[!!map {a: 1}: 2]', okVal([{ '{ a: 1 }': 2 }]), `同上：集合键 toString 不输出 !!map tag -> SUCCEEDED [{"{ a: 1 }":2}]。`],
    ['r4-key-map-quoted-value', '[{a: "y"}: 2]', okVal([{ '{ a: "y" }': 2 }]), `${r4Key}（double-quoted 项原样）-> SUCCEEDED [{"{ a: \"y\" }":2}]。`],
    ['r4-key-dup-same-stringified-ok', '[{a: 1}: 1, {a: 1}: 2]', okVal([{ '{ a: 1 }': 1 }, { '{ a: 1 }': 2 }]), `键字符串化相同也不触发 uniqueKeys：util-map-includes.js 对非 scalar 键用节点同一性 ===（两个独立 flow map 对象不等）；两个单对映射分属不同包装 map -> SUCCEEDED 两元素。`],
    ['r4-key-dup-different-ok', '[{a: 1}: 1, {a: 2}: 2]', okVal([{ '{ a: 1 }': 1 }, { '{ a: 2 }': 2 }]), `${r4Key}；键串不同 -> SUCCEEDED 两元素。`],
    ['r4-key-dup-same-shape-ok', '[{a: 1}: 2, {a: 1}: 3]', okVal([{ '{ a: 1 }': 2 }, { '{ a: 1 }': 3 }]), `同 'r4-key-dup-same-stringified-ok' -> SUCCEEDED 两元素。`],
    ['r4-root-explicit-key-valueless', '[? a]', okVal([{ a: null }]), `根级流序列显式键无值：${r4Valueless} 的解析侧（Pair(keyNode, null)）-> toJS {"a":null}（根序列不做键字符串化）-> SUCCEEDED [{"a":null}]。`],
  ];
  const cases = rows.map(([slug, text, outcome, detail]) => ({
    case: `files/read-yaml/${slug}`,
    input: [E(text)],
    manual: M(note(detail), outcome),
    run: (api, [src]) => api.readYaml(src),
  }));
  addFamily('files-read-yaml', cases);
}

// round 5 追加（B02-r5）：文档根第 0 列行首 tab + props（anchor/tag，含带参数 verbatim tag）+ 流集合
// 的 doc-start 豁免（关闭 round 4 遗留的最后一处已知合法输入窄差异）。
// 手工期望先于参照录制提交；本块追加在 scenarios 末尾，既有 1,784 条记录的顺序与内容保持不变。
// 每条期望的值均由 npm yaml@2.9.1 源码规则推导（compose-doc.js:18-25 / resolve-props.js / lexer.js），
// 并与 TS 实际观察逐条核对一致。
{
  const note = (detail) => `standard-files.ts:96-104 ${detail}`;
  // 成功侧规则前缀：文档级 resolveProps 的豁免链。
  const ok = `compose-doc.js:18-25 文档级 resolveProps 的 next 为 flow-collection token，resolve-props.js:37-39 豁免 doc-start+flow-collection（space token 含 '\\t' 也不记录 tab），:26-31 与 :129-133 的 TAB_AS_INDENT 均不触发；lexer.js:319-345 parseDocument 以 pushSpaces(true)（:701-713，' ' 与 '\\t' 合并为单个 space token）收集行首空白后，pushIndicators（:635-663）按 '&'（pushUntil(isNotAnchorChar)，:87-88 invalidAnchorChars=' ,[]{}\\n\\r\\t'）与 '!'（pushTag :667-685，tagChars :85）交错 pushSpaces(true) 消费 props token，随后 switch（:332-345）命中 '['/'{' 即文档值 token；prop 后 space 满足 reqSpace（resolve-props.js:19-25 in-loop、:121-128 尾查）`;
  const fail = `tab 被记录（resolve-props.js:37-39 豁免要求 indicator==='doc-start' 且 next?.type==='flow-collection'）后触发 TAB_AS_INDENT（:26-31 start tokens 内 tab space 之后首个 token 为 anchor/tag 且 atNewline，或 :129-133 尾查）→ standard-files.ts:100 Unsafe YAML -> FAILED DH_STD_FILE_INVALID`;
  const rows = [
    // ---------- 成功侧：tab + props + 流集合，豁免成立 ----------
    ['r5-tabprops-anchor-flow-seq', '\t&x [1]', okVal([1]), `${ok}；anchor '&x' 挂到节点（compose-node.js:36 node.anchor = anchor.source.substring(1)）不影响 toJS -> SUCCEEDED [1]。`],
    ['r5-tabprops-anchor-flow-map', '\t&x {a: 1}', okVal({ a: 1 }), `${ok} -> SUCCEEDED {"a":1}。`],
    ['r5-tabprops-tag-flow-seq', '\t!!seq [1]', okVal([1]), `${ok}；'!!seq' 经 directives.js:104-142 tagName（'!!' 前缀 -> tag:yaml.org,2002:seq）与流序列类型匹配，走 compose-collection.js:26-31 快捷分支 -> SUCCEEDED [1]。`],
    ['r5-tabprops-tag-flow-map', '\t!!map {a: 1}', okVal({ a: 1 }), `${ok}；同上（tag:yaml.org,2002:map）-> SUCCEEDED {"a":1}。`],
    ['r5-tabprops-anchor-tag-order-a', '\t&x !!seq [1]', okVal([1]), `${ok}；anchor 与 tag 各至多一个（resolve-props.js:71-73 MULTIPLE_ANCHORS、:82-84 MULTIPLE_TAGS 均不触发），prop 间 space 满足 reqSpace（:19-25、:121-128）-> SUCCEEDED [1]。`],
    ['r5-tabprops-anchor-tag-order-b', '\t!!seq &x [1]', okVal([1]), `${ok}；tag 与 anchor 顺序无关（pushIndicators :635-663 按 '&'/'!' 交错消费）-> SUCCEEDED [1]。`],
    ['r5-tabprops-ws-around-props', '\t  &x  [1]', okVal([1]), `${ok}（'\\t  ' 与 '  ' 各合并为单个 space token，含 '\\t' 的命中豁免）-> SUCCEEDED [1]。`],
    ['r5-tabprops-tab-between-props-flow', '\t&x\t[1]', okVal([1]), `${ok}；anchor 后的 '\\t' 由 pushIndicators 的 pushSpaces(true)（:640-663）并入单个 space token，仍命中 :37-39 豁免 -> SUCCEEDED [1]。`],
    ['r5-tabprops-flow-two-items', '\t&x [a, b]', okVal(['a', 'b']), `${ok} -> SUCCEEDED ["a","b"]。`],
    ['r5-tabprops-flow-multiline', '\t&x [a,\n b]', okVal(['a', 'b']), `首行 tab+props 同 ${ok}（豁免只看 next?.type==='flow-collection'，与换行无关）；流内第二行由 parseFlowCollection（lexer.js:355-383）处理，flow 上下文 tab 永不记录（resolve-props.js:35-36 flow 参数为真）-> SUCCEEDED ["a","b"]。`],
    ['r5-tabprops-after-comment-line', '\t#\n\t&x [1]', okVal([1]), `首行 '\\t#' 为 space+comment（lexer.js:164-174 atLineEnd、parseDocument switch '#' :326-330 pushCount）+ newline；第 2 行 start=[space('\\t'),anchor,space] 同 ${ok} -> SUCCEEDED [1]。`],
    ['r5-tabprops-after-docstart', '---\n\t&x [1]', okVal([1]), `doc-start 与其后的 newline、space('\\t')、anchor、space 全部入 doc.start（parser.js:400-419 document() 的 start case 列表）；:37-39 豁免仍成立（next=flow-collection），compose-doc.js:28-31 的 MISSING_CHAR 仅限 value 为 block-map/block-seq 且无换行 -> SUCCEEDED [1]。`],
    ['r5-tabprops-same-line-docstart', '--- \t&x [1]', okVal([1]), `tab 在 '---' 同行（parseDocument pushSpaces(true) 将 ' \t' 合并为单个 space token 入 start，仍为 doc-start+flow-collection 豁免）-> SUCCEEDED [1]。`],
    ['r5-tabprops-directive-docstart', '%YAML 1.2\n---\n\t&x [1]', okVal([1]), `指令行 + 显式 doc-start 后同 'r5-tabprops-after-docstart' 条规则 -> SUCCEEDED [1]。`],
    ['r5-tabprops-space-tab-prefix', ' \t&x [1]', okVal([1]), `parseLineStart 的 pushSpaces(false)（lexer.js:301-308）先产出 space(' ')，parseDocument 的 pushSpaces(true) 再产出 space('\\t')；豁免不看 space token 个数 -> SUCCEEDED [1]。`],
    ['r5-tabprops-cross-line-flow', '\t&x\n[1]', okVal([1]), `${ok}：props 后换行仍豁免——doc.start=[space('\\t'),anchor('&x'),newline]（parser.js:400-419 把 newline 入 start），reqSpace 由 newline token 满足（resolve-props.js:20-22 'newline' 在列），flow-seq-start 经 startBlockValue（parser.js:421-441）成为文档值，:37-39 只看 next?.type -> SUCCEEDED [1]。`],
    // ---------- TS 实际 FAILED 的成功侧候选（任务书成功侧清单中两端一致为 FAILED 的三条） ----------
    ['r5-tabprops-seq-item-tab-props-fail', '- \t&x [1]', FAIL_INVALID, `块序列 item（resolve-block-seq.js:17-23，indicator='seq-item-ind'、startOnNewline=true、parentIndent=bs.indent=0）的 start=[space(' \\t'),anchor,space]（'-' 后 [' \\t']* 由 parseBlockStart pushSpaces(true) lexer.js:311-317 合并）；:37-39 豁免要求 indicator==='doc-start'，seq-item-ind 下 tab 被记录（:33-41），'-'（case indicator :92-99）与 startOnNewline 使 atNewline=true，anchor 为 tab 后首个 start token -> :26-31 in-loop TAB_AS_INDENT -> FAILED。`],
    ['r5-tabprops-map-value-tab-props-fail', 'a:\n  \t&x [1]', FAIL_INVALID, `块映射值 valueProps（resolve-block-map.js:66-73，indicator='map-value-ind'、startOnNewline=true）：sep=[map-value-ind,newline,space('  '),space('\\t'),anchor,space]（parser.js blockMap 把 ':' 后 newline/space/anchor 压入 it.sep）；newline 后 atNewline=true，space('\\t') 记录 tab（:33-41），anchor in-loop :26-31 TAB_AS_INDENT -> FAILED。`],
    ['r5-tabprops-verbatim-tag-unknown-fail', '\t!<tag:example.com,2020:x> [1]', FAIL_INVALID, `tab+props+flow 的豁免本身成立（${ok}），失败与 tab 无关：verbatim tag 'tag:example.com,2020:x' 不在 schema.tags（compose-collection.js:62-64），knownTags 无此条 -> TAG_RESOLVE_FAILED warning（:68-71，onError 第 4 参 -> composer.js:65-68 warnings），standard-files.ts:100 对 document.warnings 同样抛 'Unsafe YAML' -> FAILED。`],
    // ---------- 对照侧：必须仍然 FAILED ----------
    ['r5-tabprops-block-seq-fail', '\t&x - a', FAIL_INVALID, `文档值 token 为 block-seq（pushIndicators :646-657 对 '-' 后随空白产出 seq-item-ind，parser.js startBlockValue 建 block-seq）-> next?.type!=='flow-collection'，space('\\t') 记录 tab，anchor 为 tab 后首个 start token -> :26-31 in-loop TAB_AS_INDENT（compose-collection.js:36-43 block-seq props 后缺换行的 MISSING_CHAR 同向）-> FAILED。`],
    ['r5-tabprops-block-map-fail', '\t&x a: 1', FAIL_INVALID, `文档值经 scalar('a') + map-value-ind 组成 block-map（parser.js:443-460 scalar 遇 map-value-ind 建 block-map，getFirstKeyStartProps :30-47 把 space/anchor props 划入 item.start）-> next?.type==='block-map'，tab 记录后 anchor in-loop :26-31 -> FAILED。`],
    ['r5-tabprops-anchor-only-eof-fail', '\t&x', FAIL_INVALID, `anchor 后即流尾：doc.value 为空（compose-doc.js:33-34 走 composeEmptyNode），next=undefined -> :37-39 豁免不成立，space('\\t') 记录 tab；start 内 anchor 为 tab 之后 token -> :26-31 in-loop（atNewline=startOnNewline=true）TAB_AS_INDENT -> FAILED。`],
    ['r5-tabprops-quoted-scalar-fail', '\t&x "s"', FAIL_INVALID, `文档值 token 为 double-quoted-scalar -> 豁免不成立，space('\\t') 记录 tab，anchor in-loop :26-31 -> FAILED。`],
    ['r5-tabprops-plain-scalar-fail', '\t&x 1', FAIL_INVALID, `文档值 token 为 scalar -> 同上（:26-31 in-loop TAB_AS_INDENT）-> FAILED。`],
    ['r5-tabprops-alias-doc-fail', '\t*x [1]', FAIL_INVALID, `alias token 不入 doc.start（parser.js:400-419 document() 的 start case 列表无 alias；'*' 在 parseDocument :344-346 pushUntil(isNotAnchorChar) 后经 startBlockValue flowScalar 成为文档值 token）-> next?.type==='alias' 豁免不成立，space('\\t') 记录 tab；start 内 tab 之后无其它 token，:129-133 尾查 atNewline 且 tab.indent(0)<=parentIndent(0) -> TAB_AS_INDENT -> FAILED。`],
    ['r5-tabprops-second-key-fail', 'a: 1\n\t&x [1]', FAIL_INVALID, `第 2 行是 block map 的第二个 key：resolve-block-map.js:21-28 keyProps（parentIndent=bm.indent=0）中 space('\\t') 记录 tab（:37-39 豁免仅 doc-start），anchor 为 tab 后首个 start token -> :26-31 in-loop TAB_AS_INDENT -> FAILED。`],
    ['r5-tabprops-map-value-col0-fail', 'a:\n\t&x [1]', FAIL_INVALID, `值位置 valueProps（resolve-block-map.js:66-73）：sep=[map-value-ind,newline,space('\\t'),anchor,space]，newline 后 atNewline=true，tab 记录（:33-41），anchor in-loop :26-31 -> FAILED。`],
    ['r5-tabprops-content-after-flow-fail', '\t&x [1] x', FAIL_INVALID, `文档值 [1] 之后的标量 'x' 被并入 flow-collection token 的 end（parser.js:471-483 lineEnd default 分支），resolve-end.js:31 报 'Unexpected scalar at node end' -> FAILED（与 tab 无关，:37-39 豁免不受影响）。`],
    ['r5-tabprops-second-document-fail', '\t&x [1]\n\t&y [2]', FAIL_INVALID, `首文档在值后换行处 yield（parser.js:471-483 lineEnd newline -> pop），'&y' anchor token 落在 stream 态（parser.js:369-399 stream 的 case 列表无 anchor）-> 'Unexpected anchor token in YAML stream' error 挂到 document.errors -> FAILED。`],
    ['r5-tabprops-local-tag-fail', '\t!x [1]', FAIL_INVALID, `失败与 tab 无关（space('\\t') 仍被 :37-39 豁免）：本地 tag '!x'（pushTag :667-685；directives.js:104-142 handle '!' 返回本地 tag）不在 schema.tags -> TAG_RESOLVE_FAILED warning（compose-collection.js:68-71）-> standard-files.ts:100 warnings 亦拒 -> FAILED。`],
    ['r5-tabprops-comma-anchor-fail', '\t&x, y', FAIL_INVALID, `',' 不是 anchor 终止符（invalidAnchorChars=' ,[]{}\\n\\r\\t' lexer.js:87 不含逗号），anchor token 为 '&x,'；文档值为标量 'y' -> 豁免不成立，space('\\t') 记录 tab，anchor in-loop :26-31 -> FAILED。`],
    ['r5-tabprops-cross-line-block-map-fail', '\t&x\n\ty: 1', FAIL_INVALID, `文档值 token 为 block-map（第 2 行标量 'y'+map-value-ind，parser.js:443-460；parseLineStart pushSpaces(false) 不含 '\\t'，parseDocument pushSpaces(true) 产出 space('\\t')）-> next?.type!=='flow-collection'，space('\\t') 记录 tab，anchor in-loop :26-31 -> FAILED。`],
    // ---------- 收录与实现精度守卫 ----------
    ['r5-tabprops-nospace-before-flow-fail', '\t&x[1]', FAIL_INVALID, `${ok} 中 prop 后必须 whitespace：anchor 后 pushSpaces(true) 无空白可并入，props 数组以 anchor 结束且 next=flow-collection -> :121-128 尾查 reqSpace MISSING_CHAR（'[' 不在 space/newline/comma 之列）-> FAILED。`],
    ['r5-tabprops-empty-anchor-fail', '\t& [1]', FAIL_INVALID, `pushUntil(isNotAnchorChar) 在空格处止步，anchor token 为 '&'；compose-node.js:53-54 node.anchor==='' -> BAD_ALIAS 'Anchor cannot be an empty string'（错误非 warning）-> FAILED。`],
    ['r5-tabprops-nonspecific-tag-ok', '\t! [1]', okVal([1]), `${ok}；pushTag :667-685 对裸 '!' 产出非特定 tag token，directives.js:105-106 tagName('!')==='!' -> compose-collection.js:24-25 非特定 tag 快捷分支按纯流集合处理 -> SUCCEEDED [1]。`],
    ['r5-tabprops-two-anchors-fail', '\t&a &b [1]', FAIL_INVALID, `resolve-props.js:71-73 第二个 anchor -> MULTIPLE_ANCHORS -> FAILED（tab 本身被 :37-39 豁免，失败与 tab 无关）。`],
    ['r5-tabprops-two-tags-fail', '\t!!a !!b [1]', FAIL_INVALID, `resolve-props.js:82-84 第二个 tag -> MULTIPLE_TAGS -> FAILED（tab 本身被豁免）。`],
    ['r5-tabprops-cross-blank-line-flow-ok', '\t&x\n\n[1]', okVal([1]), `${ok} 跨行变体：props 后空行（newline token 仍入 doc.start）+ 流集合，:37-39 只看 next?.type -> SUCCEEDED [1]。`],
    ['r5-tabprops-cross-indent-flow-ok', '\t&x\n\t[1]', okVal([1]), `${ok} 跨行变体：第 2 行 space('\\t') 亦入 doc.start 且同样命中 :37-39 豁免 -> SUCCEEDED [1]。`],
    ['r5-tabprops-cross-comment-flow-ok', '\t&x\n#c\n[1]', okVal([1]), `${ok} 跨行变体：注释 token 在 start 内不改变 atNewline 语义（resolve-props.js:51-59 comment case 保存注释），文档值仍为 flow-collection -> SUCCEEDED [1]。`],
    ['r5-tabprops-cross-block-seq-fail', '\t&x\n- a', FAIL_INVALID, `跨行后文档值 token 为 block-seq（'-' 后随空白产出 seq-item-ind，parser.js startBlockValue）-> 豁免不成立，space('\\t') 记录 tab，anchor in-loop :26-31 -> FAILED。`],
    ['r5-tabprops-tag-nospace-flow-fail', '\t&x !!seq[1]', FAIL_INVALID, `tag 后无空白直接接 '['：props 以 tag 结束且 next=flow-collection -> resolve-props.js:121-128 尾查 reqSpace MISSING_CHAR -> FAILED（tab 本身被豁免）。`],
    ['r5-tabprops-props-eol-no-collection-fail', '\t&x  ', FAIL_INVALID, `anchor 与尾随空白后即流尾：doc.value 为空、next=undefined -> 豁免不成立，space('\\t') 记录 tab，anchor in-loop :26-31 TAB_AS_INDENT -> FAILED。`],
    ['r5-tabprops-cross-crlf-flow-ok', '\t&x\r\n[1]', okVal([1]), `${ok} 跨行变体（CRLF）：lexer pushNewline（:688-699）与 parser newline token 处理 '\r\n'，:37-39 豁免只看 next?.type -> SUCCEEDED [1]。`],
  ];
  const cases = rows.map(([slug, text, outcome, detail]) => ({
    case: `files/read-yaml/${slug}`,
    input: [E(text)],
    manual: M(note(detail), outcome),
    run: (api, [src]) => api.readYaml(src),
  }));
  addFamily('files-read-yaml', cases);
}

// round 6 追加（B02-r6）：块序列项 '-' 与显式键 '?' 指示符的同行 tab 空白串 + 嵌套指示符/props
// 形态（关闭 round 5 报告的两处 indicator 交错残余：'- \t- &x a' 与 '? \t&x [1]\n: v'）。
// 手工期望先于参照录制提交；本块追加在 scenarios 末尾，既有 1,828 条记录的顺序与内容保持不变。
// 每条期望的值均由 npm yaml@2.9.1 源码规则推导（resolve-props.js / resolve-block-seq.js /
// resolve-block-map.js / parser.js / lexer.js），并与 TS 实际观察逐条核对一致。
{
  const note = (detail) => `standard-files.ts:96-104 ${detail}`;
  // 形态 1 规则前缀：块序列 item 的 resolveProps（resolve-block-seq.js:17-23，indicator='seq-item-ind'、
  // startOnNewline=true、parentIndent=bs.indent）。parser.js blockSequence（:715-724）把 '-' 之后同行
  // 空白/注释与 anchor/tag 压入 item.start；item 值为嵌套块集合时嵌套 block-seq/block-map token 在
  // pop 时成为该 item 的 value（parser.js:324-339），即 resolveProps 的 next。
  const seqBase = `resolve-block-seq.js:17-23 item 的 resolveProps（indicator='seq-item-ind'、startOnNewline=true、parentIndent=bs.indent）：lexer.js parseBlockStart（:310-317）以 pushSpaces(true)（:701-713）把 '-' 后 [' \\t']* 合并为单个 space token，含 '\\t' 时 :33-41 记录 tab（:37-39 豁免要求 indicator==='doc-start'，seq-item-ind 不适用）；'-'（case indicator :92-99）与 :99-100 使 atNewline 恒为真`;
  const seqFail = `${seqBase}；item 值 token 为嵌套 block-seq/block-map 时 resolve-props.js:129-133 尾查的 next?.type 条件无条件成立 -> TAB_AS_INDENT -> standard-files.ts:100 Unsafe YAML -> FAILED DH_STD_FILE_INVALID`;
  const seqOk = `${seqBase}；item 值 token 非 block-seq/block-map（标量/流集合）时 :129-133 的 next 条件不成立，:26-31 in-loop 在 tab 后无 anchor/tag token 时不触发，首支 atNewline && tab.indent<=parentIndent 因 tab.indent（space token 产出时 parser.js:211-214 的缩进计数，'- ' 计 1）大于 parentIndent(bs.indent=0) 不成立 -> SUCCEEDED`;
  // 形态 2 规则前缀：显式键 keyProps（resolve-block-map.js:21-28，indicator='explicit-key-ind'、
  // startOnNewline=true、parentIndent=bm.indent）。parser.js blockMap 把 '?' 后的 newline/space 与
  // anchor/tag 压入 item.start（:494-528、:558-566）；标量/流集合/alias 走 it.key 不入 start。
  const keyBase = `resolve-block-map.js:21-28 显式键 keyProps（indicator='explicit-key-ind'、startOnNewline=true、parentIndent=bm.indent）：lexer.js parseBlockStart（:310-317）在 '?' 后以 pushSpaces(true) 合并 [' \\t']* 为单个 space token，含 '\\t' 时 :33-41 记录 tab（:37-39 豁免要求 indicator==='doc-start'）；'?'（case indicator :92-99）与 :99-100 使 atNewline=true；anchor/tag token 紧随其后入 item.start（parser.js blockMap :558-566）`;
  const keyFail = `${keyBase}；resolve-props.js:26-31 in-loop：tab 记录后 start 内首个后随 token 为 anchor/tag（非 comment/newline）且 atNewline -> TAB_AS_INDENT -> standard-files.ts:100 Unsafe YAML -> FAILED DH_STD_FILE_INVALID`;
  const keyOk = `${keyBase}；key 位置只出现标量/流集合/alias token（parser.js blockMap :672-690 经 startBlockValue/pop 成为 it.key，不入 item.start）或换行/注释时，:26-31 的后随 token 为 newline（tab 即刻清空 :30）或 start 内 tab 之后无 anchor/tag，:129-133 尾查因 tab.indent（'?' 计 1 > parentIndent 0）或 next 非 block-seq/block-map 不成立 -> SUCCEEDED`;
  const rows = [
    // ---------- 形态 1：块序列项 tab 空白串 + 嵌套块指示符（round 5 残余 1 及直接变体） ----------
    ['r6-indicator-seqitem-nested-seq', '- \t- a', FAIL_INVALID, `${seqFail}；嵌套 '-'（parser.js blockSequence case 'seq-item-ind' :731-736 以 this.indent!==seq.indent 分流进 startBlockValue）建 block-seq token 为 item1 的 value -> FAILED。`],
    ['r6-indicator-seqitem-nested-seq-anchor', '- \t- &x a', FAIL_INVALID, `${seqFail}；round 5 报告的残余形态：嵌套 block-seq 为 item1 的 value（anchor &x 挂在其内层标量上，不影响 item1 的 start=[seq-item-ind,space(' \\t')] 与 next?.type）-> FAILED。`],
    ['r6-indicator-seqitem-nested-flow-item', '- \t- [1]', FAIL_INVALID, `${seqFail}；嵌套 '-' 后值为流集合 [1] 不改变 item1 的 next（嵌套 block-seq token）-> FAILED。`],
    ['r6-indicator-seqitem-nested-map-compact', '- \tb: c', FAIL_INVALID, `${seqFail}；标量 b 遇 map-value-ind（parser.js scalar() :440-460）以 it.start 的空白后半段为 item.start 建 block-map 成为 item1 的 value，next?.type==='block-map' -> FAILED。`],
    ['r6-indicator-seqitem-second-item', '- a\n- \t- b', FAIL_INVALID, `${seqFail}；外层第 2 个 item（parentIndent 仍为 bs.indent=0）的 value 为嵌套 block-seq -> FAILED。`],
    ['r6-indicator-seqitem-wide-tab-run', '- \t  - a', FAIL_INVALID, `${seqFail}；tab 空白串宽窄与多空格不影响（pushSpaces(true) 仍合并为单个含 '\\t' 的 space token）-> FAILED。`],
    ['r6-indicator-seqitem-following-item', '- \t- a\n- b', FAIL_INVALID, `${seqFail}；item1 的 value 为嵌套 block-seq 即报（item2 '- b' 的存在不改变 item1 的 start/next）-> FAILED。`],
    ['r6-indicator-seqitem-double-nested', '- - \t- a', FAIL_INVALID, `${seqFail}；tab 位于第 2 层 item 的 start=[seq-item-ind,space(' \\t')]，其 value 为第 3 层 block-seq（外层两段空白均不含 tab 不触发）-> FAILED。`],
    // ---------- 形态 1 对照侧：TS 成功，修复后必须保持成功 ----------
    ['r6-indicator-seqitem-plain-scalar-ok', '- \ta', okVal(['a']), `${seqOk}；'a' 为标量 token（next 非 block-seq/block-map）-> SUCCEEDED ["a"]。`],
    ['r6-indicator-seqitem-quoted-scalar-ok', '- \t"a"', okVal(['a']), `${seqOk}；'"a"' 为 double-quoted-scalar token -> SUCCEEDED ["a"]。`],
    ['r6-indicator-seqitem-flow-ok', '- \t[b]', okVal([['b']]), `${seqOk}；'[' 为 flow-seq-start（startBlockValue 建 flow-collection 作 item 值，next?.type==='flow-collection' 非 block）-> SUCCEEDED [["b"]]。`],
    ['r6-indicator-seqitem-empty-item-ok', '- \t', okVal([null]), `${seqOk}；流尾：found='-'（case indicator）成立，无 anchor/tag/value -> composeEmptyNode 补空节点（resolve-block-seq.js:39-41）-> SUCCEEDED [null]。`],
    ['r6-indicator-seqitem-comment-ok', '- \t# c\n- a', okVal([null, 'a']), `${seqOk} 跨行变体：'# c' comment token 在 :26-31 被排除且 tab 随即清空（:30 tab=null），第 2 项 '- a' 正常 -> SUCCEEDED [null,"a"]。`],
    ['r6-indicator-seqitem-tab-newline-nested-ok', '- \t\n  - a', okVal([['a']]), `${seqOk} 跨行变体：newline token 使 :26-31 跳过并清空 tab（:30），其后 '  ' 不含 tab；嵌套 '-' 在第 2 行由 blockSequence 缩进分流为嵌套 block-seq，item1 的 start 内已无 tab -> SUCCEEDED [["a"]]。`],
    // ---------- 形态 2：显式键 '?' tab 空白串 + props（round 5 残余 2 及直接变体） ----------
    ['r6-indicator-explicit-key-anchor-flow', '? \t&x [1]\n: v', FAIL_INVALID, `${keyFail}；round 5 报告的残余形态：item.start=[explicit-key-ind,space(' \\t'),anchor(&x),space]，anchor 为 tab 后首个后随 token -> FAILED。`],
    ['r6-indicator-explicit-key-anchor-empty-key', '? \t&x\n: v', FAIL_INVALID, `${keyFail}；空键变体：map-value-ind 分支（parser.js blockMap :560-563 includesToken(start,'newline')）只改写 key/sep、item.start 保留 anchor token，in-loop 照报；key 经 composeEmptyNode 补空节点（resolve-block-map.js:57-59），stringifyKey(null)='' 不影响 FAILED。`],
    ['r6-indicator-explicit-key-tag-flow', '? \t!!seq [1]\n: v', FAIL_INVALID, `${keyFail}；tag token 同 anchor（blockMap case 'tag' 入 item.start）为 tab 后首个后随 token -> FAILED。`],
    ['r6-indicator-explicit-key-scalar-anchor-tag', '? \t&x !!str 1\n: v', FAIL_INVALID, `${keyFail}；anchor 在 tab 后（iter3 触发），!!str tag 与标量 1 随后 -> FAILED。`],
    ['r6-indicator-explicit-key-scalar-anchor', '? \t&x y\n: v', FAIL_INVALID, `${keyFail}；标量 y 经 startBlockValue 成为 it.key 不入 start，但 anchor 在 tab 后已触发 in-loop -> FAILED。`],
    ['r6-indicator-explicit-key-nested-map', 'a:\n  ? \t&x [1]\n  : v', FAIL_INVALID, `${keyFail} 嵌套变体：第 2 行行首 '  ' 由 parseLineStart pushSpaces(false)（lexer.js:301-308）出不含 tab 的 space token，'? \\t' 由 parseBlockStart 合并出含 tab 的 space token（parentIndent=bm.indent=2），anchor in-loop 触发 -> FAILED。`],
    ['r6-indicator-explicit-key-anchor-flow-multiline', '? \t&x [a,\n b]\n: v', FAIL_INVALID, `${keyFail}；流集合跨行不改变 keyProps 的 start=[?,space(' \\t'),anchor,space] 与 in-loop 触发点 -> FAILED。`],
    // ---------- 形态 2 对照侧：TS 成功，修复后必须保持成功 ----------
    ['r6-indicator-explicit-key-plain-scalar-ok', '? \ta\n: v', okVal({ a: 'v' }), `${keyOk}；'a' 标量入 it.key，start=[?,space(' \\t')] 内 tab 之后无 anchor/tag，:129-133 尾查 tab.indent=1>parentIndent=0 且 next 为标量 -> SUCCEEDED {"a":"v"}。`],
    ['r6-indicator-explicit-key-quoted-scalar-ok', '? \t"x"\n: v', okVal({ x: 'v' }), `${keyOk}；'"x"' double-quoted-scalar 同上 -> SUCCEEDED {"x":"v"}。`],
    ['r6-indicator-explicit-key-flow-no-props-ok', '? \t[1]\n: v', okVal({ '[ 1 ]': 'v' }), `${keyOk}；'[' flow-seq-start 经 pop（parser.js:324-339）成为 it.key（不入 item.start），尾查 next?.type==='flow-collection' 非 block -> SUCCEEDED（键为流集合按 stringifyKey 字符串化 '[ 1 ]'，addPairToJSMap.js:45-61）。`],
    ['r6-indicator-explicit-key-tab-after-props-ok', '? &x\t[1]\n: v', okVal({ '[ 1 ]': 'v' }), `${keyOk}；tab 位于 anchor 之后（'&x' 已置 atNewline=false，resolve-props.js:87），start=[?,space(' '),anchor,space(' \\t')]，尾查 :129-133 因 atNewline 为假且 next 为流集合不触发 -> SUCCEEDED {"[ 1 ]":"v"}。`],
    ['r6-indicator-explicit-key-tab-newline-ok', '? \t\n: v', okVal({ '': 'v' }), `${keyOk}；newline token 使 :26-31 跳过并清空 tab（:30）；key=null 空节点 stringifyKey(null)=''（addPairToJSMap.js:40-41）-> SUCCEEDED {"":"v"}。`],
    ['r6-indicator-explicit-key-eof-ok', '? \t', okVal({ '': null }), `${keyOk}；流尾：found='?' 成立，key 经 composeEmptyNode 补空节点、无 sep 走 'key with no value' 分支（resolve-block-map.js:94-107 Pair(keyNode)）-> SUCCEEDED {"":null}。`],
  ];
  const cases = rows.map(([slug, text, outcome, detail]) => ({
    case: `files/read-yaml/${slug}`,
    input: [E(text)],
    manual: M(note(detail), outcome),
    run: (api, [src]) => api.readYaml(src),
  }));
  addFamily('files-read-yaml', cases);
}

// round 7 追加（HYG3a-C，issue #1986 CTRL-OBS-7）：core 1.2 指令行的空白口径。JS 侧规则：
// lexer.js:253-271 指令 token 的 source 从 '%' 到 dirEnd——行只按 '\n' 分（紧邻 '\n' 的 '\r' 从
// 行尾去掉，孤 '\r' 在行内）、'# ' 须前邻 ' '/'\t' 才截断、行尾 ' '/'\t' 裁出 token；directives.js:63
// `line.trim().split(/[ \t]+/)` 的 trim 用 ECMAScript 集合（White_Space ∪ LineTerminator，ES2024
// §27.1.24：含 U+FEFF/U+2028/U+2029/Zs 类，不含 U+0085/U+200B），split 只认 ' '/'\t'。原 Python 侧
// `raw.strip()`（含 U+0085、不含 U+FEFF）叠加 PyYAML 原生 scan_directive 的名字/值子扫描边界
// （post-name 只认 '\0 \r\n\x85\u2028\u2029'）在 %YAML\t1.2、%TAG …:\u00A0、%YAML 1.2\uFEFF 与
// %YAML 1.2\u0085 四类形态上与 TS 分歧（探针矩阵 111 例实测），Python 侧以 _CoreScanner
// scan_directive 整行切片 + _ecma_trim 收敛。手工期望先于参照录制提交；本块追加在 scenarios
// 末尾，既有 1,855 条记录的顺序与内容保持不变。每条期望的值均由 npm yaml@2.9.1 源码规则推导
// （lexer.js / directives.js / composer.js / compose-collection.js），并与 TS 实际观察逐条核对一致。
{
  const note = (detail) => `standard-files.ts:96-104 ${detail}`;
  const okDoc = okVal({ a: 1 });
  const rows = [
    // ---------- name/value 分隔与 trim 集合（ECMAScript：含 U+FEFF/LS/PS/Zs，不含 U+0085/U+200B） ----------
    ['r7-directive-tab-between-yaml-ok', '%YAML\t1.2\n---\na: 1\n', okDoc, `lexer.js:253-271 整行切片 source='%YAML\\t1.2'（无 '#'、行尾无 ' '/'\\t'）；directives.js:63 split(/[ \\t]+/) 以 tab 分隔 name 与 value -> version '1.2'（:88-93）-> SUCCEEDED {"a":1}。`],
    ['r7-directive-tab-between-tag-ok', '%TAG\t!e! tag:example.com,2000:\n---\na: 1\n', okDoc, `同上整行切片；directives.js:63 split 后 parts=['!e!','tag:example.com,2000:']，:69-80 两部分 -> handle 表直接覆盖（:78）-> SUCCEEDED {"a":1}。`],
    ['r7-directive-feff-after-value-yaml-ok', '%YAML 1.2\uFEFF\n---\na: 1\n', okDoc, `U+FEFF（ZWNBSP）∈ ECMAScript trim 集（ES2024 §27.1.24）-> directives.js:63 裁掉 -> version '1.2' -> SUCCEEDED {"a":1}；Python str.strip() 缺省集不含 U+FEFF（HYG3a-C 收敛点）。`],
    ['r7-directive-nbsp-after-value-yaml-ok', '%YAML 1.2\u00A0\n---\na: 1\n', okDoc, `U+00A0（NBSP，Zs 类）∈ trim 集 -> directives.js:63 裁掉 -> version '1.2' -> SUCCEEDED {"a":1}；PyYAML 原生扫描器 post-value 边界拒绝（探针实测），Python 侧已收敛。`],
    ['r7-directive-ideospace-after-value-tag-ok', '%TAG !e! tag:example.com,2000:\u3000\n---\na: 1\n', okDoc, `U+3000（表意空格，Zs 类）∈ trim 集 -> prefix 'tag:example.com,2000:' 干净存表（directives.js:78）-> SUCCEEDED {"a":1}。`],
    ['r7-directive-nel-after-value-yaml-fail', '%YAML 1.2\u0085\n---\na: 1\n', FAIL_INVALID, `U+0085（NEL，Cc 类）∉ White_Space 也非 LineTerminator（ES2024 §27.1.24）-> directives.js:63 trim 保留 -> parts=['1.2\\u0085'] -> 非 '1.1'/'1.2' 且 /^\\d+\\.\\d+$/（directives.js:91）不匹配 -> onError(6,'Unsupported YAML version…',isValid=false) error -> standard-files.ts:101 Unsafe YAML -> FAILED；lexer 行只按 '\\n' 分，U+0085 不截行。`],
    ['r7-directive-zwnbsp-after-value-tag-ok', '%TAG !e! tag:example.com,2000:\u200B\n---\na: 1\n', okDoc, `U+200B（ZWSP）∉ trim 集 -> prefix 'tag:example.com,2000:\\u200B' 原样存表（directives.js:78 不校验 prefix 字符集）；文档未引用该 tag -> SUCCEEDED {"a":1}。`],
    ['r7-directive-ls-after-value-yaml-ok', '%YAML 1.2\u2028\n---\na: 1\n', okDoc, `U+2028（LS）∈ LineTerminator -> directives.js:63 裁掉 -> version '1.2' -> SUCCEEDED {"a":1}；lexer 行只按 '\\n' 分（lexer.js:200-211），LS 不截行。`],
    ['r7-directive-ps-after-value-tag-ok', '%TAG !e! tag:example.com,2000:\u2029\n---\na: 1\n', okDoc, `U+2029（PS）∈ LineTerminator -> 同上 -> prefix 干净存表 -> SUCCEEDED {"a":1}。`],
    // ---------- '#' 截断规则（须前邻 ' '/'\t'，lexer.js:257-263）与行尾 ' '/'\t'（:265-270） ----------
    ['r7-directive-feff-comment-yaml-ok', '%YAML 1.2\uFEFF # comment\n---\na: 1\n', okDoc, `'#' 前邻 ' '（lexer.js:258-263）-> dirEnd 截到 ' # comment' 之前 -> source='%YAML 1.2\\uFEFF' -> trim 裁 U+FEFF -> version '1.2' -> SUCCEEDED {"a":1}。`],
    ['r7-directive-nel-comment-yaml-fail', '%YAML 1.2\u0085 # comment\n---\na: 1\n', FAIL_INVALID, `'#' 前邻 ' ' 截断后 source='%YAML 1.2\\u0085'（U+0085 非 ' '/'\\t'，lexer.js:265-270 不裁）-> trim 保留 -> version 非法（directives.js:88-93）-> FAILED。`],
    ['r7-directive-hash-adjacent-nbsp-yaml-fail', '%YAML 1.2\u00A0# c\n---\na: 1\n', FAIL_INVALID, `'#' 前是 U+00A0（非 ' '/'\\t'）-> lexer.js:259-263 不截断、继续找下一个 '#'（无）-> source='%YAML 1.2\\u00A0# c'（行尾 'c' 非 ' '/'\\t' 不裁）-> split(/[ \\t]+/) parts=['1.2\\u00A0#','c'] -> %YAML 两部分 -> onError '%YAML directive should contain exactly one part'（directives.js:83-86）-> FAILED。`],
    ['r7-directive-tab-eof-no-docstart-fail', '%YAML 1.2\t', FAIL_INVALID, `行尾 '\\t' 被 lexer.js:265-270 裁出 token -> version '1.2' 合法；但指令后无 '---' 即流尾 -> composer.js:214-216 end(forceDoc) 时 atDirectives -> onError 'MISSING_CHAR Missing directives-end indicator line' -> FAILED。`],
    // ---------- tag 引用侧：trim 后 prefix 干净，失败来自未知 tag 而非指令行 ----------
    ['r7-directive-tag-used-nbsp-prefix-fail', '%TAG !e! tag:example.com,2000:\u00A0\n---\n!e!x 1\n', FAIL_INVALID, `U+00A0 ∈ trim 集 -> prefix 'tag:example.com,2000:' 干净存表；'!e!x 1' 解析为 tag:example.com,2000:x，不在 schema.tags -> TAG_RESOLVE_FAILED warning（compose-collection.js:68-71）-> standard-files.ts:100 对 warnings 同样抛 Unsafe YAML -> FAILED（失败与指令行空白无关）。`],
  ];
  const cases = rows.map(([slug, text, outcome, detail]) => ({
    case: `files/read-yaml/${slug}`,
    input: [E(text)],
    manual: M(note(detail), outcome),
    run: (api, [src]) => api.readYaml(src),
  }));
  addFamily('files-read-yaml', cases);
}

// round 8 追加（HYG3a 第二轮 #1，PR #2006 Review/Validation 门禁事件）：指令行只能在「流首」
// 或「显式 '...' 文档结束回到 'stream' 态之后」出现。TS 侧机制：lexer.js:245-278 parseStream 只在
// 'stream' 态把行首 '%' 切成 directive token，:286-309 parseLineStart 无 '%' 分支、:292-307 的
// '...' 分支回到 'stream' 态；隐式文档内或 '---' 之后的行首 '%' 走 parseDocument 的 plain scalar
// 路径，compose 期被 compose/resolve-flow-scalar.js:43-68 plainValue 拒绝（:54 case '%'、:68
// onError BAD_SCALAR_START "Plain value cannot start with directive indicator character %"），
// 经 standard-files.ts:101 errors 非空收敛为 FAILED / DH_STD_FILE_INVALID。Python 侧原缺陷：
// PyYAML check_directive（scanner.py:683-688）对任意列 0 '%' 返回 True，_build_ast 对第二个
// DocumentStartEvent 直接 break（:1002-1003 只取首个文档）——内容后的 '%YAML/%TAG' 行被当作下一
// 文档指令放行；修复为 _CoreScanner.check_directive 位置门禁（'---' 重开为 False、显式 '...'
// 重开为 True；块标量/注释里的 '%' 行不经 token 分发，不受影响）。手工期望先于参照录制提交；
// 本块追加在 scenarios 末尾，既有 1,869 条记录的顺序与内容保持不变。每条期望的值均由 npm
// yaml@2.9.1 源码规则推导（lexer.js / resolve-flow-scalar.js / composer.js）并与 TS 实际观察
// （含 15 例 directive-after-content 矩阵）逐条核对一致。
{
  const note = (detail) => `standard-files.ts:96-104 ${detail}`;
  const okDoc = okVal({ a: 1 });
  const rows = [
    // ---------- 分歧修复侧：内容之后出现指令行，TS 拒绝（修复前 Python 放行） ----------
    ['r8-dac-content-then-yaml', 'a: 1\n%YAML 1.2\n---\nb: 2\n', FAIL_INVALID, `隐式文档内行首 '%' 不是指令：lexer.js parseStream（:245-278）只在 'stream' 态切 directive token，内容后的 '%YAML 1.2' 行走 parseDocument 的 plain scalar 路径 -> resolve-flow-scalar.js:43-68 plainValue :54 case '%' -> :68 onError BAD_SCALAR_START（另有 parser 层 MISSING_CHAR）-> standard-files.ts:101 errors 非空 -> FAILED。`],
    ['r8-dac-content-then-tag', 'a: 1\n%TAG !e! tag:example.com,2000:\n---\nb: 2\n', FAIL_INVALID, `同上：'%TAG' 行在文档内容之后同为 plain scalar 起点 -> BAD_SCALAR_START（resolve-flow-scalar.js:54/:68）-> FAILED。`],
    ['r8-dac-content-then-yaml-tab', 'a: 1\n%YAML\t1.2\n---\nb: 2\n', FAIL_INVALID, `同上；tab 分隔的指令样行在内容之后仍走 plain scalar -> BAD_SCALAR_START -> FAILED。`],
    ['r8-dac-blank-line-then-yaml', 'a: 1\n\n%YAML 1.2\n---\nb: 2\n', FAIL_INVALID, `空行不重开指令位置（lexer 'stream' 态只在流首与显式 '...' 之后恢复）-> 同 BAD_SCALAR_START -> FAILED。`],
    ['r8-dac-dots-merged-scalar', 'a: 1 ...\n%YAML 1.2\n---\nb: 2\n', FAIL_INVALID, `plain scalar '1 ...' 之后（无显式 '...' 文档结束）的 '%YAML 1.2' 行仍非指令位置 -> BAD_SCALAR_START -> FAILED（标量本身 '1 ...' 合法，失败来自指令样行）。`],
    // ---------- 对照侧：TS 成功，修复后必须保持成功（防「修过头」） ----------
    ['r8-cons-explicit-doc-end', '---\na: 1\n...\n%YAML 1.2\n---\nb: 2\n', okDoc, `显式 '...'（lexer.js:292-307）回到 'stream' 态 -> 行首 '%' 合法指令（parseStream :253-271 切片）-> 指令合法、第二文档被 parseDocument 单文档语义忽略 -> SUCCEEDED {"a":1}。`],
    ['r8-cons-block-scalar', 'a: |\n  %YAML 1.2\n', okVal({ a: '%YAML 1.2\n' }), `块标量内容由 fetch_literal 的 scan_block_scalar 消费，不经过行首指示符分发，'%' 行是数据 -> SUCCEEDED {"a":"%YAML 1.2\\n"}。`],
    ['r8-cons-comment', 'a: 1\n# %YAML 1.2\n', okDoc, `'%YAML 1.2' 在 '# ' 注释内（lexer 注释 token）-> 不是指令也不是 plain scalar 起点 -> SUCCEEDED {"a":1}。`],
    ['r8-cons-multidoc-no-directive', 'a: 1\n---\nb: 2\n', okDoc, `多文档无指令：parseDocument 只返回首个文档 -> SUCCEEDED {"a":1}。`],
    ['r8-cons-stream-start-multidoc', '%YAML 1.2\n---\na: 1\n---\nb: 2\n', okDoc, `流首指令合法（directives.js:63 口径）-> parseDocument 首文档语义 -> SUCCEEDED {"a":1}。`],
    // ---------- 失败侧对照：锁住「不放行」且与 TS 失败原因一致 ----------
    ['r8-cons-no-docstart-after', 'a: 1\n%YAML 1.2\n', FAIL_INVALID, `指令行无后续 '---'：TS 同为 BAD_SCALAR_START（内容后 '%' 非 plain scalar 起点，resolve-flow-scalar.js:54/:68）-> FAILED。`],
    ['r8-cons-unknown-after-content', 'a: 1\n%FOO bar\n---\nb: 2\n', FAIL_INVALID, `内容后的未知指令样行：TS 仍是 BAD_SCALAR_START（'%'-行根本没进 Directives.add）-> FAILED。`],
    ['r8-cons-inline-percent', 'a: %x\n', FAIL_INVALID, `plain scalar 值不能以 '%' 开头（保留指示符）：resolve-flow-scalar.js:54/:68 BAD_SCALAR_START（值位置，line 1 col 4）-> FAILED。`],
    ['r8-edge-docstart-resets', '%YAML 1.2\n---\n%TAG !e! tag:example.com,2000:\n---\na: 1\n', FAIL_INVALID, `'---'（doc-start）之后指令位置不重开：'%' 行是文档值位置的 plain scalar -> BAD_SCALAR_START -> FAILED（显式 '...' 才重开）。`],
  ];
  const cases = rows.map(([slug, text, outcome, detail]) => ({
    case: `files/read-yaml/${slug}`,
    input: [E(text)],
    manual: M(note(detail), outcome),
    run: (api, [src]) => api.readYaml(src),
  }));
  addFamily('files-read-yaml', cases);
}

export const scenarios = families;
