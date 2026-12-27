// Random multi-character differential (Node side), Node v22.23.3.
// Deterministic xorshift32 PRNG (fixed seed), pool of interesting code points (ignored /
// combining / joiners / mapped dots / eszett family / superscript digits / CJK extension I /
// RTL letters / ACE prefix / percent / IPv4 radix digits), lengths 1..4 for single labels and
// 2..3 labels of length 1..3 for multi-label hosts (label separators '.' and the mapped
// full-width dots U+FF0E / U+3002 / U+FF61). Prints
// "<JSON-escaped input>\t<hostname or !>" per row; the input column is losslessly re-derivable.
//
// Usage: node probe_random.mjs > <out.tsv>
const POOL = [
  0x61, 0x62, 0x78, 0x6e, 0x58, 0x4e, 0x2d, 0x30, 0x37, 0x38, 0x39, 0x66, 0x46, 0x25, 0x22, 0x27,
  0xdf, 0x3c2, 0x3a3, 0x3c3, 0x1e9e, 0xe9, 0x301, 0x327,
  0xad, 0x200b, 0x200c, 0x200d, 0x200e, 0xfeff, 0xfe0f, 0xe0100, 0x180b, 0x34f,
  0xff0e, 0x3002, 0xff61, 0xff41, 0xff10,
  0x627, 0x628, 0x644, 0x640, 0x661, 0x662, 0x6f1, 0x621, 0x60c, 0x600, 0x601,
  0x5d0, 0x5b0,
  0x10a0, 0x17b4, 0x115f, 0x3164, 0xffa0,
  0x915, 0x94d, 0x95f, 0x93e,
  0xb2, 0x2070, 0xbd, 0x2167, 0x2460, 0x130,
  0x2ebf0, 0x767d, 0x1f680, 0xe000, 0x378, 0x2028, 0x13b8,
];
const SEED = 0x1d0c0de;
let s = SEED >>> 0;
const next = () => {
  s ^= s << 13; s >>>= 0;
  s ^= s >>> 17;
  s ^= s << 5; s >>>= 0;
  return s;
};
const pick = () => String.fromCodePoint(POOL[next() % POOL.length]);
const SEPS = ['.', '\uFF0E', '\u3002', '\uFF61'];
const rows = [];
const N_SINGLE = 15000;
const N_MULTI = 10000;
for (let i = 0; i < N_SINGLE; i++) {
  const len = 1 + (next() % 4);
  let label = '';
  for (let j = 0; j < len; j++) label += pick();
  rows.push(label);
}
for (let i = 0; i < N_MULTI; i++) {
  const nLabels = 2 + (next() % 2);
  const labels = [];
  for (let k = 0; k < nLabels; k++) {
    const len = 1 + (next() % 3);
    let label = '';
    for (let j = 0; j < len; j++) label += pick();
    labels.push(label);
  }
  const sep = SEPS[next() % SEPS.length];
  rows.push(labels.join(sep));
}
const out = [];
for (const label of rows) {
  let host;
  try { host = new URL('https://' + label + '/x').hostname; } catch (e) { host = '!'; }
  out.push(JSON.stringify(label) + '\t' + host);
}
process.stdout.write(out.join('\n') + '\n');
console.error(`node=${process.version} icu=${process.versions.icu} done rows=${rows.length}`);
