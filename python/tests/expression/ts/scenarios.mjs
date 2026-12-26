/** B04 boundary scenario registry for BoundedExpressionElement (read-only TS reference runs).
 *
 * Inputs are wire tagged values (TV). Cases that need non-wire JS objects (proxies, getters,
 * cycles, null-prototype objects, non-enumerable properties) use the closed A01 SPECIALS whitelist
 * or the three closed named option constructions below; Python mirrors them via
 * dh_oracle.specials.build plus the documented dict equivalents in tests/expression/helpers.py.
 * `run` never uses non-deterministic values; every output is TV-representable.
 */
import { encode as E } from '../../../validation/oracle/ts/tagged.mjs';
import { SPECIALS } from '../../../validation/oracle/ts/scenarios.mjs';

const lit = value => ({ op: 'literal', value });
const get = (...path) => ({ op: 'get', path });
const op = (name, ...args) => ({ op: name, args });
const not = arg => ({ op: 'not', arg });

const LIT_ONE = JSON.stringify(lit(1));
const LIT_TRUE = JSON.stringify(lit(true));

const jsonAst = (name, ast, input = {}, limits) => raw(name, JSON.stringify(ast), JSON.stringify(input), limits);
const raw = (name, astText, inputText = '{}', limits) => ({
  case: `expression-b04/${name}`,
  input: [E(astText), E(inputText), limits === undefined ? E(undefined) : E(limits)],
  run: (api, [a, i, o]) => new api.BoundedExpressionElement().evaluate(a, i, o),
});
const twoArg = (name, astText, inputText = '{}') => ({
  case: `expression-b04/${name}`,
  input: [E(astText), E(inputText)],
  run: (api, [a, i]) => new api.BoundedExpressionElement().evaluate(a, i),
});
const specialCase = (name, where) => ({
  case: `expression-b04/special-${name}-${where}`,
  input: [E(name), E(where)],
  run: (api, [n, pos]) => {
    const value = Object.hasOwn(EXTRA_OPTIONS, n) ? EXTRA_OPTIONS[n]() : SPECIALS[n]();
    const element = new api.BoundedExpressionElement();
    return pos === 'ast' ? element.evaluate(value, '{}')
      : pos === 'input' ? element.evaluate(LIT_TRUE, value)
      : element.evaluate(LIT_TRUE, '{}', value);
  },
});

const EXTRA_OPTIONS = {
  'null-proto-options': () => Object.assign(Object.create(null), { maxOperations: 1 }),
  'non-enum-limit-zero': () => {
    const o = {};
    Object.defineProperty(o, 'maxOperations', { value: 0, enumerable: false });
    return o;
  },
  'own-proto-key-options': () => JSON.parse('{"__proto__":{"maxOperations":0},"maxOperations":1}'),
};

const errShape = (name, astText, inputText, limits) => ({
  case: `expression-b04/err-shape-${name}`,
  input: [E(astText), E(inputText), limits === undefined ? E(undefined) : E(limits)],
  run: (api, [a, i, o]) => {
    try {
      const value = new api.BoundedExpressionElement().evaluate(a, i, o);
      return { threw: false, value };
    } catch (err) {
      return {
        threw: true,
        name: err.name,
        message: err.message,
        ownKeys: Object.keys(err),
        isTypeError: err instanceof TypeError,
        protoIsTypeError: Object.getPrototypeOf(err) === TypeError.prototype,
      };
    }
  },
});

const multiCall = (name, calls) => ({
  case: `expression-b04/multi-call-${name}`,
  input: [E(calls)],
  run: (api, [script]) => {
    const element = new api.BoundedExpressionElement();
    const out = [];
    for (const [a, i, o] of script) {
      try {
        out.push({ ok: true, value: element.evaluate(a, i, o ?? undefined) });
      } catch (err) {
        out.push({ ok: false, name: err.name, message: err.message });
      }
    }
    return out;
  },
});

const nest = (keys, leaf) => keys.reduceRight((acc, key) => ({ [key]: acc }), leaf);
const repeat = (unit, count) => unit.repeat(count);
const depthTree = n => { let tree = lit(true); for (let i = 0; i < n; i += 1) tree = not(tree); return tree; };

const scalarAndNumberCases = [
  raw('lit-0-1', '{"op":"literal","value":0.1}'),
  raw('lit-non-int-tiny', '{"op":"literal","value":1e-7}'),
  raw('lit-non-int-small', '{"op":"literal","value":0.000001}'),
  raw('lit-non-int-subnormal', '{"op":"literal","value":5e-324}'),
  raw('lit-exp-int-safe', '{"op":"literal","value":1e3}'),
  raw('lit-exp-int-unsafe', '{"op":"literal","value":1e21}'),
  raw('lit-1e300-integer-unsafe', '{"op":"literal","value":1e300}'),
  raw('lit-max-safe', '{"op":"literal","value":9007199254740991}'),
  raw('lit-min-safe', '{"op":"literal","value":-9007199254740991}'),
  raw('lit-two53', '{"op":"literal","value":9007199254740992}'),
  raw('lit-big-int-rounds-unsafe', '{"op":"literal","value":9007199254740993}'),
  raw('lit-fraction-rounds-integer-unsafe', '{"op":"literal","value":9007199254740991.5}'),
  raw('lit-underflow-pos-zero', '{"op":"literal","value":1e-400}'),
  raw('lit-underflow-neg-zero', '{"op":"literal","value":-1e-400}'),
  raw('lit-neg-0-dot-0', '{"op":"literal","value":-0.0}'),
  raw('lit-pos-0-dot-0', '{"op":"literal","value":0.0}'),
  raw('lit-inf-from-1e999', '{"op":"literal","value":-1e999}'),
  raw('lit-str-nul-escape', '{"op":"literal","value":"a\\u0000b"}'),
  raw('lit-str-escapes-all', '{"op":"literal","value":"\\b\\f\\n\\r\\t\\/\\\\\\""}'),
  raw('lit-str-lone-high-surrogate', '{"op":"literal","value":"\\ud800"}'),
  raw('lit-str-lone-low-surrogate', '{"op":"literal","value":"\\udc00"}'),
  raw('lit-str-surrogate-pair', '{"op":"literal","value":"\\ud83d\\ude00"}'),
  raw('lit-str-lone-surrogate-max2', '{"op":"literal","value":"\\ud800"}', '{}', { maxStringBytes: 2 }),
  raw('lit-str-lone-surrogate-max3', '{"op":"literal","value":"\\ud800"}', '{}', { maxStringBytes: 3 }),
  raw('lit-str-emoji-max3', '{"op":"literal","value":"\\ud83d\\ude00"}', '{}', { maxStringBytes: 3 }),
  raw('lit-str-emoji-max4', '{"op":"literal","value":"\\ud83d\\ude00"}', '{}', { maxStringBytes: 4 }),
  raw('lit-str-raw-emoji-vs-escape-eq', JSON.stringify({ op: 'eq', args: [lit('𝒜'), lit('𝒜')] })),
  raw('lit-str-escape-pair-eq', '{"op":"eq","args":[{"op":"literal","value":"\\ud83d\\ude00"},{"op":"literal","value":"😀"}]}'),
  raw('lit-str-lone-vs-pair-ne', '{"op":"ne","args":[{"op":"literal","value":"\\ud800\\udc00"},{"op":"literal","value":"\\udc00\\ud800"}]}'),
  jsonAst('lit-raw-astral-string', lit('𝒜')),
];

const operatorCases = [
  jsonAst('nest-add-mul-div', op('add', op('mul', lit(2), lit(3)), op('div', lit(10), lit(4)))),
  jsonAst('nest-mul-add', op('mul', op('add', lit(2), lit(3)), lit(4))),
  jsonAst('assoc-sub-left', op('sub', op('sub', lit(10), lit(3)), lit(2))),
  jsonAst('assoc-sub-right', op('sub', lit(10), op('sub', lit(3), lit(2)))),
  jsonAst('assoc-div-left', op('div', op('div', lit(8), lit(4)), lit(2))),
  jsonAst('assoc-div-right', op('div', lit(8), op('div', lit(4), lit(2)))),
  jsonAst('eq-null-null', op('eq', lit(null), lit(null))),
  jsonAst('ne-null-null', op('ne', lit(null), lit(null))),
  jsonAst('eq-bool-true-true', op('eq', lit(true), lit(true))),
  jsonAst('eq-bool-false-false', op('eq', lit(false), lit(false))),
  jsonAst('ne-bool-true-false', op('ne', lit(true), lit(false))),
  jsonAst('eq-str-cjk', op('eq', lit('文'), lit('文'))),
  jsonAst('eq-str-different', op('eq', lit('文'), lit('字'))),
  jsonAst('ne-num-unequal', op('ne', lit(1), lit(2))),
  rawTextEq('1.0', '1'),
  ...[
    ['eq-true-one', op('eq', lit(true), lit(1))],
    ['eq-false-zero', op('eq', lit(false), lit(0))],
    ['eq-one-true', op('eq', lit(1), lit(true))],
    ['eq-null-zero', op('eq', lit(null), lit(0))],
    ['eq-zero-null', op('eq', lit(0), lit(null))],
    ['eq-null-empty-str', op('eq', lit(null), lit(''))],
    ['eq-empty-str-null', op('eq', lit(''), lit(null))],
    ['eq-str-true', op('eq', lit('true'), lit(true))],
    ['ne-one-str-one', op('ne', lit(1), lit('1'))],
    ['ne-true-one', op('ne', lit(true), lit(1))],
    ['ne-null-false', op('ne', lit(null), lit(false))],
    ['ne-null-zero', op('ne', lit(null), lit(0))],
  ].map(([n, ast]) => jsonAst(n, ast)),
  jsonAst('lt-strings-rejected', op('lt', lit('a'), lit('b'))),
  jsonAst('le-bools-rejected', op('le', lit(true), lit(false))),
  jsonAst('gt-null-number-rejected', op('gt', lit(null), lit(1))),
  jsonAst('ge-number-bool-rejected', op('ge', lit(1), lit(true))),
  jsonAst('sub-bool-number', op('sub', lit(true), lit(1))),
  jsonAst('mul-null-number', op('mul', lit(null), lit(2))),
  jsonAst('div-str-number', op('div', lit('4'), lit(2))),
  jsonAst('add-bool-bool', op('add', lit(true), lit(false))),
  raw('eq-big-int-token-rounding', '{"op":"eq","args":[{"op":"literal","value":9007199254740993},{"op":"literal","value":9007199254740992}]}'),
  jsonAst('float-point-one-plus-two', op('add', lit(0.1), lit(0.2))),
  jsonAst('float-div-third', op('div', lit(1), lit(3))),
  jsonAst('float-mul-div-exact', op('mul', op('div', lit(1), lit(10)), lit(10))),
  jsonAst('div-overflow-inf', op('div', lit(1), get('tiny')), { tiny: 5e-324 }),
  jsonAst('div-underflow-neg-zero', op('div', lit(-1e-320), lit(1e10))),
  jsonAst('div-underflow-pos-zero', op('div', lit(1e-320), lit(1e10))),
  jsonAst('div-overflow-maxsafe-by-minsub', op('div', lit(9007199254740991), get('tiny')), { tiny: 5e-324 }),
  jsonAst('mul-underflow-pos-zero', op('mul', lit(1e-300), lit(1e-300))),
  jsonAst('add-unsafe-int-result', op('add', lit(9007199254740991), lit(2))),
  jsonAst('sub-safe-boundary-ok', op('sub', lit(-9007199254740991), lit(0))),
  jsonAst('div-by-neg-zero-divisor', '{"op":"div","args":[{"op":"literal","value":1},{"op":"literal","value":-0}]}'),
  jsonAst('div-str-num-and-zero', op('div', lit('1'), lit(0))),
  // Strict boolean operators: falsy/truthy non-booleans are errors, never coerced.
  jsonAst('and-zero-first', op('and', lit(0), lit(false))),
  jsonAst('or-zero-first', op('or', lit(0), lit(true))),
  jsonAst('and-true-then-zero', op('and', lit(true), lit(0))),
  jsonAst('or-false-then-empty-str', op('or', lit(false), lit(''))),
  jsonAst('not-null', not(lit(null))),
  jsonAst('and-nonbool-first-skips-missing-lookup', op('and', lit(1), get('missing'))),
  jsonAst('or-nonbool-first-skips-missing-lookup', op('or', lit('yes'), get('missing'))),
  jsonAst('and-nested-booleans-8-ok', op('and', ...Array.from({ length: 8 }, () => lit(true)))),
  jsonAst('or-nested-booleans-8-ok', op('or', ...Array.from({ length: 8 }, () => lit(false)), lit(true))),
  // Evaluation order: left operand before right operand.
  jsonAst('order-binary-left-missing-before-right-divzero', op('add', get('missingLeft'), op('div', lit(1), lit(0)))),
  jsonAst('order-binary-left-divzero-before-right-missing', op('add', op('div', lit(1), lit(0)), get('missingLeft'))),
  // Operation charging and short-circuit boundaries.
  jsonAst('ops-and-two-args-exact-3', op('and', lit(true), lit(true)), {}, { maxOperations: 3 }),
  jsonAst('ops-and-two-args-below-2', op('and', lit(true), lit(true)), {}, { maxOperations: 2 }),
  jsonAst('ops-or-both-false-exact-3', op('or', lit(false), lit(false)), {}, { maxOperations: 3 }),
  jsonAst('ops-or-false-true-below-2', op('or', lit(false), lit(true)), {}, { maxOperations: 2 }),
  jsonAst('ops-or-true-then-big-skip', op('or', lit(true), op('add', lit(1), lit(2))), {}, { maxOperations: 2 }),
  jsonAst('ops-not-chain-exact-3', not(not(lit(false))), {}, { maxOperations: 3 }),
  jsonAst('ops-not-chain-below-2', not(not(lit(false))), {}, { maxOperations: 2 }),
  jsonAst('ops-get-seg2-charge-before-hasown-missing', get('a', 'b'), { a: {} }, { maxOperations: 2 }),
  jsonAst('ops-get-seg2-charge-before-record-check', get('a', 'b'), { a: 1 }, { maxOperations: 2 }),
  jsonAst('ops-get-seg2-enough-then-hasown-missing', get('a', 'b'), { a: {} }, { maxOperations: 3 }),
  jsonAst('ops-get-seg2-enough-then-record-fails', get('a', 'b'), { a: 1 }, { maxOperations: 3 }),
  jsonAst('ops-binary-eval-order-charge-limit-before-right', op('add', lit(1), get('missing')), {}, { maxOperations: 3 }),
];

function rawTextEq(aNum, bNum) {
  return raw(`eq-num-tokens-${aNum}-${bNum}`, `{"op":"eq","args":[{"op":"literal","value":${aNum}},{"op":"literal","value":${bNum}}]}`);
}

const astShapeCases = [
  raw('ast-root-number-one', '1'),
  raw('ast-root-string', '"x"'),
  raw('ast-root-bool-true', 'true'),
  raw('ast-root-empty-array', '[]'),
  raw('ast-root-number-depth0-limit-first', '1', '{}', { maxAstDepth: 0 }),
  raw('ast-root-number-nodes0-limit-first', '1', '{}', { maxAstNodes: 0 }),
  raw('ast-bad-json-nodes0-parse-first', 'not json', '{}', { maxAstNodes: 0 }),
  raw('ast-bad-json-max-input-bytes-zero', 'not json', '{}', { maxInputBytes: 0 }),
  raw('ast-depth-limit0-valid-literal', '{"op":"literal","value":1}', '{}', { maxAstDepth: 0 }),
  raw('ast-depth-16-exact-15-nots', JSON.stringify(depthTree(15))),
  raw('ast-depth-17-over-16-nots', JSON.stringify(depthTree(16))),
  raw('ast-nodes-exact-count', JSON.stringify(op('add', lit(1), lit(2))), '{}', { maxAstNodes: 3 }),
  raw('ast-nodes-below-count', JSON.stringify(op('add', lit(1), lit(2))), '{}', { maxAstNodes: 2 }),
  jsonAst('ast-short-circuit-subtree-7-nodes-max7-ok', op('and', lit(false), op('add', lit(1), op('add', lit(2), lit(3)))), {}, { maxAstNodes: 7, maxOperations: 2 }),
  jsonAst('ast-short-circuit-subtree-7-nodes-max6-limit', op('and', lit(false), op('add', lit(1), op('add', lit(2), lit(3)))), {}, { maxAstNodes: 6, maxOperations: 2 }),
  raw('ast-short-circuit-branch-depth16-ok', JSON.stringify(op('and', lit(false), depthTree(14)))),
  raw('ast-short-circuit-branch-depth17-limit', JSON.stringify(op('and', lit(false), depthTree(15)))),
  raw('not-extra-key', '{"op":"not","arg":{"op":"literal","value":true},"extra":1}'),
  raw('not-missing-arg', '{"op":"not"}'),
  raw('get-missing-path', '{"op":"get"}'),
  raw('get-string-path', '{"op":"get","path":"a"}'),
  raw('and-args-object', '{"op":"and","args":{"0":{"op":"literal","value":true}}}'),
  raw('add-args-null', '{"op":"add","args":null}'),
  raw('add-three-args', '{"op":"add","args":[{"op":"literal","value":1},{"op":"literal","value":2},{"op":"literal","value":3}]}'),
  raw('and-eight-args-ok', JSON.stringify(op('and', ...Array.from({ length: 8 }, () => lit(true))))),
  raw('op-non-string-number', '{"op":1,"value":1}'),
  raw('op-non-string-null', '{"op":null,"args":[]}'),
  raw('op-non-string-array', '{"op":["literal"],"value":1}'),
  raw('get-length-over-before-forbidden-segment', JSON.stringify(get('a', '__proto__', 'b', 'c', 'd', 'e', 'f', 'g', 'h')), '{}', { maxPathSegments: 8 }),
  raw('get-length-0-with-maxPath-0-invalid', JSON.stringify(get()), '{}', { maxPathSegments: 0 }),
  raw('get-length-1-with-maxPath-0-limit', JSON.stringify(get('a')), '{}', { maxPathSegments: 0 }),
  raw('get-path-max8-exact', JSON.stringify(get('a', 'b', 'c', 'd', 'e', 'f', 'g', 'h')),
    JSON.stringify(nest(['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h'], 'deep-ok')), { maxPathSegments: 8, maxOperations: 9 }),
  raw('get-forbidden-seg-before-key-size', JSON.stringify(get('constructor')), '{}', { maxStringBytes: 10 }),
  raw('get-long-segment-over-maxStringBytes', JSON.stringify(get('abcdefghij')), '{}', { maxStringBytes: 5 }),
  raw('get-long-segment-exact-maxStringBytes', JSON.stringify(get('abcdefghij')), JSON.stringify({ abcdefghij: 77 }), { maxStringBytes: 10 }),
  raw('get-empty-string-key-present', JSON.stringify(get('')), JSON.stringify({ '': 'empty-key-value' })),
  raw('get-empty-string-key-missing', JSON.stringify(get('')), '{}'),
  raw('get-own-tostring-shadows-proto', JSON.stringify(get('toString')), JSON.stringify({ toString: 'own-tostring' })),
  raw('get-own-valueOf-number', JSON.stringify(get('valueOf')), JSON.stringify({ valueOf: 7 })),
  raw('get-inherited-valueOf-missing', JSON.stringify(get('valueOf')), '{}'),
  raw('get-inherited-hasOwnProperty-missing', JSON.stringify(get('hasOwnProperty')), '{}'),
  raw('get-inherited-__defineGetter__-missing', JSON.stringify(get('__defineGetter__')), '{}'),
  ...['__class__', '__globals__', '__bases__', '__mro__', '__subclasses__', '__import__', '__dict__'].map(key =>
    raw(`host-like-key-${key}-absent`, JSON.stringify(get(key)), '{}')),
  raw('host-like-key-__class__-present-in-json', JSON.stringify(get('__class__')), '{"__class__":"data-only"}'),
  raw('host-like-key-__globals__-present-in-json', JSON.stringify(get('__globals__')), '{"__globals__":123}'),
  raw('host-like-key-__import__-present-in-json', JSON.stringify(get('__import__')), '{"__import__":"json-data"}'),
  raw('get-intermediate-array-numeric-key-rejected', JSON.stringify(get('a', '0')), '{"a":["arr-zero"]}'),
  raw('get-intermediate-object-numeric-key-ok', JSON.stringify(get('a', '0')), '{"a":{"0":"obj-zero"}}'),
  raw('get-array-length-prop-rejected', JSON.stringify(get('a', 'length')), '{"a":[1,2]}'),
  raw('get-intermediate-null-rejected', JSON.stringify(get('x', 'y')), '{"x":null}'),
  raw('get-root-null-scalar-ok', LIT_ONE, 'null'),
  raw('get-on-scalar-input-root-rejected', JSON.stringify(get('x')), '"hello"'),
  raw('lit-on-array-input-root-ok', LIT_ONE, '[1,{"a":true}]'),
  raw('get-on-array-input-root-rejected', JSON.stringify(get('0')), '[7]'),
  // Order of AST validation: args mapped left-to-right, literal validated at its position.
  jsonAst('ast-children-visited-left-to-right-invalid', op('add', { op: 'bad' }, { op: 'literal' })),
  raw('ast-literal-overlong-string-in-tree-limit', JSON.stringify(op('and', lit(false), lit('文'))), '{}', { maxStringBytes: 2 }),
];

const inputValidationCases = [
  raw('input-nested-forbidden-constructor-deep-raw', LIT_ONE, '{"a":[{"b":{"constructor":1}}]}'),
  raw('input-nested-forbidden-prototype-in-array', LIT_ONE, '[{"a":[0,{"prototype":2}]}]'),
  raw('input-proto-key-null-value-still-forbidden', LIT_ONE, '{"__proto__":null}'),
  raw('input-unsafe-int-in-unvisited-branch', LIT_ONE, '{"unused":[1,2,{"deep":9007199254740992}]}'),
  raw('input-neg-zero-in-unvisited-branch', LIT_ONE, '{"unused":-0}'),
  raw('input-inf-from-1e999', LIT_ONE, '{"x":1e999}'),
  raw('input-neg-inf-from-1e999', LIT_ONE, '{"x":-1e999}'),
  raw('input-pos-underflow-zero-valid', LIT_ONE, '{"x":1e-400}'),
  raw('input-neg-underflow-neg-zero-rejected', LIT_ONE, '{"x":-1e-400}'),
  raw('input-big-int-token-rounds-to-2pow53', LIT_ONE, '{"x":9007199254740993}'),
  raw('input-fraction-noninteger-big-valid', LIT_ONE, '{"x":1.5e15}'),
  raw('input-key-over-maxStringBytes-code-limit', LIT_ONE, '{"a":1}', { maxStringBytes: 0 }),
  raw('input-empty-key-with-maxStringBytes-0-ok', LIT_ONE, '{"":1}', { maxStringBytes: 0 }),
  raw('get-empty-key-with-maxStringBytes-0-ok', JSON.stringify(get('')), '{"":5}', { maxStringBytes: 0 }),
  raw('input-constructor-key-longer-than-maxString', LIT_ONE, '{"constructor":1}', { maxStringBytes: 10 }),
  raw('input-constructor-key-with-default-maxString', LIT_ONE, '{"constructor":1}', { maxStringBytes: 11 }),
  raw('input-index-key-order-vs-insertion-order', LIT_ONE, '{"constructor":1,"10":1}', { maxStringBytes: 1 }),
  raw('input-lifo-array-longstr-then-unsafe', LIT_ONE, JSON.stringify(['x'.repeat(5000), 9007199254740992])),
  raw('input-lifo-array-unsafe-then-longstr', LIT_ONE, JSON.stringify([9007199254740992, 'x'.repeat(5000)])),
  raw('input-object-entries-js-key-order-lifo-1', LIT_ONE, '{"10":"' + 'x'.repeat(5000) + '","2":9007199254740992}'),
  raw('input-object-entries-js-key-order-lifo-2', LIT_ONE, '{"2":9007199254740992,"10":"' + 'x'.repeat(5000) + '"}'),
  raw('input-object-entries-js-key-order-lifo-3', LIT_ONE, '{"10":9007199254740992,"2":"' + 'x'.repeat(5000) + '"}'),
  raw('input-dup-forbidden-key-still-present', LIT_ONE, '{"__proto__":1,"__proto__":2}'),
  raw('input-maxInputBytes-exact-7', LIT_ONE, '{"a":1}', { maxInputBytes: 7 }),
  raw('input-maxInputBytes-below-6', LIT_ONE, '{"a":1}', { maxInputBytes: 6 }),
  raw('input-cjk-textlen3-bytes5-max3', LIT_ONE, '"文"', { maxInputBytes: 3 }),
  raw('input-cjk-textlen3-bytes5-max4', LIT_ONE, '"文"', { maxInputBytes: 4 }),
  raw('input-astral-textlen4-bytes6-max4', LIT_ONE, '"𝒜"', { maxInputBytes: 4 }),
  raw('input-astral-textlen4-bytes6-max5', LIT_ONE, '"𝒜"', { maxInputBytes: 5 }),
  raw('input-astral-textlen4-bytes6-max6', LIT_ONE, '"𝒜"', { maxInputBytes: 6 }),
  raw('input-raw-lone-surrogate-bytes5-max4', LIT_ONE, '"\ud800"', { maxInputBytes: 4 }),
  raw('input-raw-lone-surrogate-bytes5-max5-str2', LIT_ONE, '"\ud800"', { maxInputBytes: 5, maxStringBytes: 2 }),
  raw('lone-surrogate-raw-input-and-literal-roundtrip', '{"op":"literal","value":"\\ud800"}', '"\ud800"', { maxInputBytes: 5, maxStringBytes: 3 }),
  raw('get-lone-surrogate-from-escaped-input', JSON.stringify(get('x')), '{"x":"\\ud800"}', { maxStringBytes: 3 }),
  raw('input-deep-nested-arrays-16384-exact-32768-bytes', LIT_ONE, '['.repeat(16384) + ']'.repeat(16384)),
  raw('input-deep-nested-arrays-with-scalar-leaf', LIT_ONE, '['.repeat(16000) + '0' + ']'.repeat(16000)),
  raw('input-deep-nested-arrays-over-32768-bytes', LIT_ONE, '['.repeat(17000) + ']' .repeat(17000)),
];

const jsonGrammarCases = [
  raw('json-valid-whitespace-around-ast', ' \t\r\n { "op" : "literal" , "value" : 42 } \r\n\t ', ' \n { "k" : [ true , null ] } \r '),
  raw('json-nbsp-before-ast-rejected', '\u00a0{"op":"literal","value":1}'),
  raw('json-bom-before-ast-rejected', '\ufeff{"op":"literal","value":1}'),
  raw('json-vtab-before-ast-rejected', '\v{"op":"literal","value":1}'),
  raw('json-formfeed-after-ast-rejected', '{"op":"literal","value":1}\f'),
  raw('json-nbsp-input-rejected', LIT_ONE, '\u00a0{}'),
  ...[
    ['leading-zero', '01'], ['neg-leading-zero', '-01'], ['plus-sign', '+1'], ['leading-dot', '.5'],
    ['trailing-dot', '1.'], ['dot-exp', '1.e2'], ['hex', '0x10'], ['nan-literal', 'NaN'],
    ['inf-literal', 'Infinity'], ['neg-inf-literal', '-Infinity'], ['separator', '1_000'],
    ['minus-only', '-'], ['exp-empty', '1e'], ['exp-sign-only', '1e+'], ['undefined-token', 'undefined'],
  ].map(([slug, tok]) =>
    raw(`json-bad-number-token-${slug}`, `{"op":"literal","value":${tok}}`)),
  ...[['leading-zero', '01'], ['nan-literal', 'NaN'], ['inf-literal', 'Infinity'], ['plus-sign', '+1'], ['trailing-dot', '1.']].map(([slug, tok]) =>
    raw(`json-input-bad-number-${slug}`, LIT_ONE, `{"x":${tok}}`)),
  raw('json-raw-tab-in-string-rejected', '{"op":"literal","value":"a\tb"}'),
  raw('json-raw-newline-in-string-rejected', '{"op":"literal","value":"a\nb"}'),
  raw('json-bad-escape-x', '{"op":"literal","value":"\\x41"}'),
  raw('json-bad-unicode-hex', '{"op":"literal","value":"\\u12g4"}'),
  raw('json-short-unicode-escape', '{"op":"literal","value":"\\u123"}'),
  raw('json-unterminated-string', '{"op":"literal","value":"abc}'),
  raw('json-single-quoted-string', "{\"op\":\"literal\",\"value\":'abc'}"),
  raw('json-trailing-comma-object', '{"op":"literal","value":1,}'),
  raw('json-trailing-comma-input-array', LIT_ONE, '[1,]'),
  raw('json-missing-colon', '{"op":"literal" "value":1}'),
  raw('json-single-quoted-keys', "{'op':'literal','value':1}"),
  raw('json-unquoted-keys', '{op:"literal",value:1}'),
  raw('json-comment-line', '{"op":"literal","value":1 // c\n}'),
  raw('json-comment-block', '{"op":"literal","value":1/*c*/}'),
  raw('json-trailing-garbage-after-valid', '{"op":"literal","value":1} true'),
  raw('json-trailing-comma-input-object', LIT_ONE, '{"a":1,}'),
  raw('json-dup-value-key-last-wins-two-keys', '{"op":"literal","value":1,"value":2}'),
  raw('json-dup-op-key-changes-kind-exact', '{"op":"literal","op":"get","path":["a"]}', '{"a":"from-dup"}'),
  raw('json-dup-op-key-three-unique-keys-invalid', '{"op":"add","op":"literal","value":7,"args":[{"op":"literal","value":1},{"op":"literal","value":2}]}'),
  raw('json-duplicate-keys-with-proto-and-normal', LIT_ONE, '{"__proto__":0,"a":1,"__proto__":2}'),
];

const byteBoundaryCases = [
  // AST parse always uses hard.maxInputBytes (32768), never options.maxInputBytes (L150 vs L151).
  raw('ast-limit-not-options-maxInputBytes', LIT_ONE, '{}', { maxInputBytes: 5 }),
  raw('input-limit-uses-options-maxInputBytes', LIT_ONE, '{}', { maxInputBytes: 1 }),
  raw('input-json-invalid-but-byte-limit-first', LIT_ONE, '!'.repeat(101), { maxInputBytes: 100 }),
  raw('ast-json-invalid-but-byte-limit-first', '!'.repeat(32769), '{}'),
  raw('ast-valid-json-padded-to-32768-exact', ' '.repeat(32768 - LIT_ONE.length) + LIT_ONE, '{}'),
  raw('ast-valid-json-padded-to-32769-over', ' '.repeat(32769 - LIT_ONE.length) + LIT_ONE, '{}'),
  (() => {
    const prefix = JSON.stringify(lit('文'.repeat(100)));
    const pad = 32768 - Buffer.byteLength(prefix, 'utf8');
    return raw('ast-valid-json-padded-cjk-byte-boundary', prefix + ' '.repeat(pad), '{}');
  })(),
  raw('ast-cjk-over-utf8-but-under-32768-u16', '{\"op\":\"literal\",\"value\":\"' + '\u6587'.repeat(11000) + '\"}'),
];

const limitsOptionCases = [
  twoArg('options-omitted-two-args', LIT_ONE, '{"a":1}'),
  raw('options-explicit-null-rejected', LIT_ONE, '{}', null),
  raw('options-explicit-false-rejected', LIT_ONE, '{}', false),
  raw('options-explicit-zero-rejected', LIT_ONE, '{}', 0),
  raw('options-explicit-empty-string-rejected', LIT_ONE, '{}', ''),
  raw('options-explicit-number-42-rejected', LIT_ONE, '{}', 42),
  raw('options-explicit-string-rejected', LIT_ONE, '{}', 'limits'),
  raw('options-array-rejected', LIT_ONE, '{}', []),
  raw('options-maxOperations-bool-true-limit-code', LIT_ONE, '{}', { maxOperations: true }),
  raw('options-maxOperations-null-limit-code', LIT_ONE, '{}', { maxOperations: null }),
  raw('options-maxOperations-NaN', LIT_ONE, '{}', { maxOperations: NaN }),
  raw('options-maxOperations-Infinity', LIT_ONE, '{}', { maxOperations: Infinity }),
  raw('options-maxOperations-neg-infinity', LIT_ONE, '{}', { maxOperations: -Infinity }),
  raw('options-maxOperations-2pow53-unsafe', LIT_ONE, '{}', { maxOperations: 9007199254740992 }),
  raw('options-maxOperations-neg-zero-accepted-as-zero', LIT_ONE, '{}', { maxOperations: -0 }),
  raw('options-maxOperations-float-2-dot-0', LIT_ONE, '{}', { maxOperations: 2.0 }),
  raw('options-maxInputBytes-zero-limit-on-input-parse', LIT_ONE, '{}', { maxInputBytes: 0 }),
  raw('options-maxStringBytes-zero-with-empty-string-literal', JSON.stringify(lit('')), '{}', { maxStringBytes: 0 }),
  raw('options-maxStringBytes-zero-with-nonempty-string-literal', JSON.stringify(lit('a')), '{}', { maxStringBytes: 0 }),
  ...[
    ['maxAstNodes', 128], ['maxAstDepth', 16], ['maxInputBytes', 32768],
    ['maxOperations', 256], ['maxPathSegments', 8], ['maxStringBytes', 4096],
  ].flatMap(([key, hardMax]) => [
    jsonAst(`option-${key}-hard-exact`, lit(1), {}, { [key]: hardMax }),
    jsonAst(`option-${key}-one-over-hard`, lit(1), {}, { [key]: hardMax + 1 }),
    jsonAst(`option-${key}-zero-value`, lit(1), {}, { [key]: 0 }),
  ]),
  // options validation precedes AST text parsing; first failing key follows L36-38 read order.
  raw('options-checked-before-ast-syntax', 'not json', '{}', { maxOperations: -1 }),
  raw('options-checked-before-ast-too-long', '!'.repeat(40000), '{}', { maxAstNodes: -1 }),
  raw('options-checked-before-input', LIT_ONE, 'bad input json', { maxPathSegments: -1 }),
];

const phasePrecedenceCases = [
  // limitsOf -> parse AST -> validateAst -> parse input -> validateInput -> run
  raw('phase-options-before-ast', 'bad ast', 'bad input', { maxOperations: -1 }),
  raw('phase-ast-bytes-before-ast-json', '!'.repeat(40000), '{}', { maxInputBytes: 32768 }),
  raw('phase-ast-invalid-json-before-input-invalid-json', 'not json', 'also not json'),
  raw('phase-ast-invalid-shape-before-input-invalid-json', '{"op":"unknown"}', 'bad input'),
  raw('phase-ast-invalid-shape-before-input-over-bytes', '{"op":"unknown"}', '!'.repeat(100), { maxInputBytes: 10 }),
  raw('phase-ast-string-limit-before-input-invalid-json', JSON.stringify(lit('文')), 'bad input', { maxStringBytes: 2 }),
  raw('phase-input-bytes-before-input-json', LIT_ONE, 'bad input long', { maxInputBytes: 5 }),
  raw('phase-input-validate-before-eval-budget', LIT_ONE, '{"bad":9007199254740992}', { maxOperations: 0 }),
  raw('phase-validate-whole-ast-before-input-parse', '{"op":"literal","value":1,"x":1}', 'bad input'),
  raw('phase-validate-input-before-get-missing', JSON.stringify(get('missing')), '{"__proto__":1}'),
  raw('phase-budget-before-get-missing', JSON.stringify(get('missing')), '{}', { maxOperations: 0 }),
  raw('phase-eval-div0-vs-input-missing', JSON.stringify(op('div', lit(1), get('missing'))), '{}'),
  raw('phase-eval-left-missing-vs-right-div0', JSON.stringify(op('sub', get('missing'), op('div', lit(1), lit(0)))), '{}'),
  // AST path validation vs input forbidden key: AST runs first.
  raw('phase-ast-forbidden-path-vs-input-forbidden-key', JSON.stringify(get('__proto__')), '{"constructor":1}'),
];

const specialCases = [
  ...Object.keys(SPECIALS).sort().flatMap(name => [
    specialCase(name, 'ast'), specialCase(name, 'input'), specialCase(name, 'options'),
  ]),
  ...Object.keys(EXTRA_OPTIONS).map(name => specialCase(name, 'options')),
];

const projectionCases = [
  errShape('EXPRESSION_INVALID', 'not json', '{}', undefined),
  errShape('EXPRESSION_LIMIT', LIT_ONE, '{}', { maxOperations: 0 }),
  errShape('EXPRESSION_INPUT', LIT_ONE, 'bad json', undefined),
  errShape('EXPRESSION_EVALUATION', JSON.stringify(op('div', lit(1), lit(0))), '{}', undefined),
  multiCall('stateless-after-limits-and-errors', [
    [LIT_ONE, '{}', { maxOperations: 0 }],
    [LIT_ONE, '{"__proto__":1}', undefined],
    ['{"op":"literal","value":7}', '{}', undefined],
    ['{"op":"div","args":[{"op":"literal","value":1},{"op":"literal","value":0}]}', '{}', undefined],
    [LIT_ONE, '{}', undefined],
  ]),
];

export const scenarios = [
  {
    name: 'expression',
    cases: [
      ...scalarAndNumberCases,
      ...operatorCases,
      ...astShapeCases,
      ...inputValidationCases,
      ...jsonGrammarCases,
      ...byteBoundaryCases,
      ...limitsOptionCases,
      ...phasePrecedenceCases,
      ...specialCases,
      ...projectionCases,
    ],
  },
];
