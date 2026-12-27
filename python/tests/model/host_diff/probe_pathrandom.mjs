// Random multi-segment path differential (Node side), Node v22.23.3.
// Deterministic xorshift32 PRNG (fixed seed); each case is
// "https://api.example.com" + path built from a pool of interesting code points
// (C0/space/DEL, '.', '%', '2', 'e', '/', non-ASCII UTF-8, '?', '#', 'a'), 1-3 random
// segments of length 1-4, plus the fixed suffix mix. 20,000 cases; prints
// "<JSON-escaped URL>\t<href or !>". The input column is losslessly re-derivable.
//
// Usage: node probe_pathrandom.mjs > <out.tsv>
const POOL = [0x61, 0x2e, 0x25, 0x32, 0x65, 0x2f, 0x00, 0x01, 0x09, 0x0a, 0x1f, 0x20, 0x7f,
  0xe9, 0x301, 0x22, 0x3c, 0x3e, 0x5e, 0x60, 0x7b, 0x7d, 0x7c, 0x27, 0x5b, 0x5d,
  0x3f, 0x23, 0x41, 0x30, 0x1f600, 0x2028, 0x2ebf0];
const SEED = 0x0d0c0de;
let s = SEED >>> 0;
const next = () => {
  s ^= s << 13; s >>>= 0;
  s ^= s >>> 17;
  s ^= s << 5; s >>>= 0;
  return s;
};
const pick = () => String.fromCodePoint(POOL[next() % POOL.length]);
const SUFFIXES = ['/v1/chat/completions', '', '/', '/v1/..', '/a/.', '/chat/completions/..'];
const N = 20000;
const out = [];
for (let i = 0; i < N; i++) {
  const nSegments = 1 + (next() % 3);
  const parts = [];
  for (let k = 0; k < nSegments; k++) {
    const len = 1 + (next() % 4);
    let seg = '';
    for (let j = 0; j < len; j++) seg += pick();
    parts.push(seg);
  }
  const suffix = SUFFIXES[next() % SUFFIXES.length];
  const url = 'https://api.example.com/' + parts.join('/') + suffix;
  let href;
  try { href = new URL(url).href; } catch (e) { href = '!'; }
  out.push(JSON.stringify(url) + '\t' + href);
}
process.stdout.write(out.join('\n') + '\n');
console.error(`node=${process.version} icu=${process.versions.icu} done rows=${N}`);
