/** Tagged value (TV) protocol v1 — TS side. Normative text: ../PROTOCOL.md.
 * Mirror of ../dh_oracle/tagged.py: same closed tag set, same fail-closed rules. */
import { createHash } from 'node:crypto';

export const PROTOCOL = 'dh-oracle/tagged/v1';
/** Canonical quiet NaN bit pattern: NaN sign/payload differ by CPU architecture and carry no API semantics. */
export const NAN_BITS = '7ff8000000000000';
export const MAX_DEPTH = 256;
const TAGS = new Set(['undef','null','bool','num','int','str','bytes','arr','obj','date','err']);
const HEX16 = /^[0-9a-f]{16}$/u;
const INT_TEXT = /^-?(0|[1-9][0-9]*)$/u; // bigint and date payloads: decimal text, no leading zeros

export class ProtocolError extends Error {
  constructor(code, path, detail = '') {
    super(`${code} at ${path}${detail ? `: ${detail}` : ''}`);
    this.code = code;
    this.path = path;
    this.detail = detail;
  }
}

const buffer = new ArrayBuffer(8);
const view = new DataView(buffer);

/** IEEE754 binary64 bits as 16 lowercase hex digits (big endian). NaN is canonicalized. */
export function packDouble(value, path = '/') {
  if (typeof value !== 'number') throw new ProtocolError('NOT_A_FLOAT', path);
  if (Number.isNaN(value)) return NAN_BITS;
  view.setFloat64(0, value, false);
  return Buffer.from(buffer).toString('hex');
}

export function unpackDouble(bits, path = '/') {
  if (typeof bits !== 'string' || !HEX16.test(bits)) throw new ProtocolError('BAD_NUM_PAYLOAD', path, String(bits));
  Buffer.from(bits, 'hex').copy(Buffer.from(buffer));
  return view.getFloat64(0, false);
}

/** JS string as UTF-16 code units. */
export const utf16Units = text => {
  const units = new Array(text.length);
  for (let i = 0; i < text.length; i += 1) units[i] = text.charCodeAt(i);
  return units;
};
export const utf16Length = text => text.length;

const isPlainObject = value => {
  if (value === null || typeof value !== 'object') return false;
  const proto = Object.getPrototypeOf(value);
  return proto === Object.prototype || proto === null;
};
const isBytes = value => ArrayBuffer.isView(value) && value.BYTES_PER_ELEMENT === 1 && !(value instanceof DataView);
const toBase64 = value => Buffer.from(value.buffer, value.byteOffset, value.byteLength).toString('base64');
const pointerToken = token => token.replaceAll('~', '~0').replaceAll('/', '~1');

/** JS value -> tagged wire object. Anything outside the closed set raises instead of being approximated. */
export function encode(value, path = '/', depth = 0) {
  if (depth > MAX_DEPTH) throw new ProtocolError('DEPTH_EXCEEDED', path);
  if (value === undefined) return { t: 'undef', v: null };
  if (value === null) return { t: 'null', v: null };
  if (typeof value === 'boolean') return { t: 'bool', v: value };
  if (typeof value === 'number') return { t: 'num', v: packDouble(value, path) };
  if (typeof value === 'bigint') return { t: 'int', v: value.toString() };
  if (typeof value === 'string') return { t: 'str', v: value };
  if (isBytes(value)) return { t: 'bytes', v: toBase64(value) };
  if (Array.isArray(value)) {
    const items = [];
    for (let index = 0; index < value.length; index += 1) {
      if (!(index in value)) continue; // hole
      items.push([index, encode(value[index], `${path}/v/items/${index}/v`, depth + 1)]);
    }
    return { t: 'arr', v: { n: value.length, items } };
  }
  if (value instanceof Date) {
    const ms = value.getTime();
    return { t: 'date', v: Number.isNaN(ms) ? null : String(ms) };
  }
  if (value instanceof Error) {
    const fields = Object.keys(value).map(key => [key, encode(value[key], `${path}/v/fields/${pointerToken(key)}/v`, depth + 1)]);
    return { t: 'err', v: { name: value.name, message: value.message, fields } };
  }
  if (isPlainObject(value)) {
    // Object.keys order = JS property iteration order (integer-like keys ascending, then insertion order).
    const pairs = Object.keys(value).map(key => [key, encode(value[key], `${path}/v/${pointerToken(key)}/v`, depth + 1)]);
    return { t: 'obj', v: pairs };
  }
  throw new ProtocolError('UNSUPPORTED_VALUE', path, Object.prototype.toString.call(value));
}

const needWire = (tv, path) => {
  if (tv === null || typeof tv !== 'object' || Array.isArray(tv)) throw new ProtocolError('NOT_A_TAGGED_VALUE', path);
  const keys = Object.keys(tv);
  if (keys.length !== 2 || keys[0] !== 't' || keys[1] !== 'v') throw new ProtocolError('BAD_TAGGED_SHAPE', path, JSON.stringify(keys));
  if (!TAGS.has(tv.t)) throw new ProtocolError('UNKNOWN_TAG', `${path}/t`, String(tv.t));
  return [tv.t, tv.v];
};
const needString = (payload, path) => {
  if (typeof payload !== 'string') throw new ProtocolError('BAD_PAYLOAD', path, JSON.stringify(payload));
  return payload;
};
const needLeaf = (payload, tag, path) => {
  if (payload !== null) throw new ProtocolError('BAD_PAYLOAD', `${path}/v`, `${tag} payload must be null`);
};

/** Tagged wire object -> JS value. Strict mirror of the Python decoder. */
export function decode(tv, path = '/', depth = 0) {
  if (depth > MAX_DEPTH) throw new ProtocolError('DEPTH_EXCEEDED', path);
  const [tag, payload] = needWire(tv, path);
  switch (tag) {
    case 'undef': needLeaf(payload, tag, path); return undefined;
    case 'null': needLeaf(payload, tag, path); return null;
    case 'bool':
      if (typeof payload !== 'boolean') throw new ProtocolError('BAD_PAYLOAD', `${path}/v`, JSON.stringify(payload));
      return payload;
    case 'num': return unpackDouble(payload, `${path}/v`);
    case 'int': {
      const text = needString(payload, `${path}/v`);
      if (!INT_TEXT.test(text) || text === '-0') throw new ProtocolError('BAD_PAYLOAD', `${path}/v`, text);
      return BigInt(text);
    }
    case 'str': return needString(payload, `${path}/v`);
    case 'bytes': {
      const text = needString(payload, `${path}/v`);
      const bytes = Buffer.from(text, 'base64');
      if (bytes.toString('base64') !== text) throw new ProtocolError('BAD_PAYLOAD', `${path}/v`, text);
      return new Uint8Array(bytes);
    }
    case 'date':
      if (payload === null) return new Date(NaN);
      const text = needString(payload, `${path}/v`);
      if (!INT_TEXT.test(text) || text === '-0') throw new ProtocolError('BAD_PAYLOAD', `${path}/v`, text);
      return new Date(Number(text));
    case 'arr': {
      if (payload === null || typeof payload !== 'object' || Array.isArray(payload)) throw new ProtocolError('BAD_PAYLOAD', `${path}/v`);
      const keys = Object.keys(payload);
      if (keys.length !== 2 || keys[0] !== 'n' || keys[1] !== 'items' || !Array.isArray(payload.items)) throw new ProtocolError('BAD_PAYLOAD', `${path}/v`);
      const count = payload.n;
      if (!Number.isSafeInteger(count) || count < 0) throw new ProtocolError('BAD_PAYLOAD', `${path}/v/n`, String(count));
      const result = new Array(count);
      let previous = -1;
      payload.items.forEach((entry, position) => {
        const itemPath = `${path}/v/items/${position}`;
        if (!Array.isArray(entry) || entry.length !== 2) throw new ProtocolError('BAD_PAYLOAD', itemPath, JSON.stringify(entry));
        const index = entry[0];
        if (!Number.isSafeInteger(index) || index < 0 || index >= count) throw new ProtocolError('BAD_INDEX', itemPath, String(index));
        if (index <= previous) throw new ProtocolError('UNSORTED_INDEX', itemPath, `${index} after ${previous}`);
        previous = index;
        result[index] = decode(entry[1], `${itemPath}/v`, depth + 1);
      });
      return result;
    }
    case 'obj': return decodePairs(payload, path, depth);
    default: { // err
      if (payload === null || typeof payload !== 'object' || Array.isArray(payload)) throw new ProtocolError('BAD_PAYLOAD', `${path}/v`);
      const keys = Object.keys(payload);
      if (keys.length !== 3 || keys[0] !== 'name' || keys[1] !== 'message' || keys[2] !== 'fields') throw new ProtocolError('BAD_PAYLOAD', `${path}/v`);
      const error = new Error(needString(payload.message, `${path}/v/message`));
      Object.defineProperty(error, 'name', { value: needString(payload.name, `${path}/v/name`), writable: true, enumerable: false, configurable: true });
      const fields = decodePairs(payload.fields, `${path}/v/fields`, depth);
      for (const key of Object.keys(fields)) Object.defineProperty(error, key, { value: fields[key], writable: true, enumerable: true, configurable: true });
      return error;
    }
  }
}

function decodePairs(payload, path, depth) {
  if (!Array.isArray(payload)) throw new ProtocolError('BAD_PAYLOAD', `${path}/v`, JSON.stringify(payload));
  const result = {};
  const seen = new Set();
  payload.forEach((entry, position) => {
    const itemPath = `${path}/v/${position}`;
    if (!Array.isArray(entry) || entry.length !== 2) throw new ProtocolError('BAD_PAYLOAD', itemPath, JSON.stringify(entry));
    const key = needString(entry[0], itemPath);
    if (seen.has(key)) throw new ProtocolError('DUPLICATE_KEY', itemPath, key);
    seen.add(key);
    Object.defineProperty(result, key, { value: decode(entry[1], `${itemPath}/v`, depth + 1), writable: true, enumerable: true, configurable: true });
  });
  return result;
}

export const restore = (value, path = '/') => decode(encode(value, path), path);

// ---------------------------------------------------------------- strict JSON text

/** Recursive-descent JSON parser that rejects duplicate keys, NaN/Infinity literals and deep nesting. */
export function parseStrictJson(text, path = '/') {
  if (typeof text !== 'string') throw new ProtocolError('BAD_JSON', path, 'not a string');
  let index = 0;
  const ws = () => { while (index < text.length && '\x20\x09\x0a\x0d'.includes(text[index])) index += 1; };
  const fail = why => { throw new ProtocolError('BAD_JSON', `${path}:${index}`, why); };
  const literal = word => { if (!text.startsWith(word, index)) fail(`expected ${word}`); index += word.length; };
  function string() {
    if (text[index] !== '"') fail('expected string');
    index += 1;
    let out = '';
    for (;;) {
      const ch = text[index];
      if (ch === undefined) fail('unterminated string');
      index += 1;
      if (ch === '"') return out;
      if (ch === '\\') {
        const esc = text[index++];
        if (esc === 'u') {
          const hex = text.slice(index, index + 4);
          if (!/^[0-9a-fA-F]{4}$/u.test(hex)) fail('bad \\u escape');
          index += 4;
          out += String.fromCharCode(Number.parseInt(hex, 16));
        } else if ('"\\/bfnrt'.includes(esc)) out += JSON.parse(`"\\${esc}"`);
        else fail('bad escape');
      } else if (ch >= '\u0000' && ch <= '\u001f') fail('raw control character');
      else out += ch;
    }
  }
  function value(depth) {
    if (depth > MAX_DEPTH) fail('depth exceeded');
    ws();
    const ch = text[index];
    if (ch === '"') return string();
    if (ch === '{') {
      index += 1;
      const out = {};
      const seen = new Set();
      ws();
      if (text[index] === '}') { index += 1; return out; }
      for (;;) {
        ws();
        const key = string();
        if (seen.has(key)) throw new ProtocolError('DUPLICATE_KEY', `${path}:${index}`, key);
        seen.add(key);
        ws();
        if (text[index] !== ':') fail('expected :');
        index += 1;
        Object.defineProperty(out, key, { value: value(depth + 1), writable: true, enumerable: true, configurable: true });
        ws();
        if (text[index] === ',') { index += 1; continue; }
        if (text[index] === '}') { index += 1; return out; }
        fail('expected , or }');
      }
    }
    if (ch === '[') {
      index += 1;
      const out = [];
      ws();
      if (text[index] === ']') { index += 1; return out; }
      for (;;) {
        out.push(value(depth + 1));
        ws();
        if (text[index] === ',') { index += 1; continue; }
        if (text[index] === ']') { index += 1; return out; }
        fail('expected , or ]');
      }
    }
    if (text.startsWith('null', index)) { index += 4; return null; }
    if (text.startsWith('true', index)) { index += 4; return true; }
    if (text.startsWith('false', index)) { index += 5; return false; }
    if (text.startsWith('NaN', index) || text.startsWith('Infinity', index) || text.startsWith('-Infinity', index)) fail('non-finite literal');
    const match = /^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?/u.exec(text.slice(index, index + 40));
    if (!match || match[0] === '-' || match[0] === '') fail('bad number');
    index += match[0].length;
    const number = Number(match[0]);
    if (!Number.isFinite(number)) fail('number overflow');
    return number;
  }
  const result = value(0);
  ws();
  if (index !== text.length) fail('trailing content');
  return result;
}

const ASCII_STRING = /^[\x20-\x7e]*$/u; // printable ASCII only; canonical text never needs escapes
// Same escapes as Python json.dumps(ensure_ascii=True): JSON.stringify's control-char forms, then
// every code unit >= 0x7F as \uXXXX (lone surrogates included). Matched per UTF-16 code unit (no `u` flag).
const ascii = text => JSON.stringify(text).replace(/[\u007f-\uffff]/g, ch => `\\u${ch.charCodeAt(0).toString(16).padStart(4, '0')}`);

/** Canonical text for digests. Restricted domain: objects with printable-ASCII string keys, arrays,
 * strings, booleans, null and safe integers. No floats — doubles travel as hex. Mirrors Python. */
export function canonicalJson(value, path = '/') {
  if (value === null || typeof value === 'boolean') return JSON.stringify(value);
  if (typeof value === 'string') return ascii(value);
  if (typeof value === 'number') {
    if (!Number.isSafeInteger(value)) throw new ProtocolError('UNSAFE_INT', path, String(value));
    return JSON.stringify(value);
  }
  if (Array.isArray(value)) return `[${value.map((item, i) => canonicalJson(item, `${path}/${i}`)).join(',')}]`;
  if (isPlainObject(value)) {
    const keys = Object.keys(value);
    for (const key of keys) {
      if (!ASCII_STRING.test(key)) throw new ProtocolError('NON_ASCII_KEY', path, ascii(key));
    }
    keys.sort();
    return `{${keys.map(key => `${ascii(key)}:${canonicalJson(value[key], `${path}/${pointerToken(key)}`)}`).join(',')}}`;
  }
  throw new ProtocolError('UNSANITIZABLE', path, Object.prototype.toString.call(value));
}

export const sha256Hex = data => createHash('sha256').update(data).digest('hex');
export const digestOf = value => sha256Hex(canonicalJson(value));

/** Record digest: identical definition in both ends. */
export const recordDigest = record => digestOf({
  case: record.case, scenario: record.scenario, doubles: record.doubles,
  input: record.input, expected: record.expected, manual: record.manual,
});
