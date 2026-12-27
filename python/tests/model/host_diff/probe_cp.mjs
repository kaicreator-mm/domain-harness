// Exhaustive single-code-point differential (Node side), Node v22.23.3.
// For every scalar code point (excluding URL-syntax characters) build "https://<cp>/x" and print
// "<cp hex><TAB><hostname or !>" per line. Output format is frozen: the SHA-256 of this file's
// output is recorded in the exception-table provenance header (generate_tables.py) and must keep
// matching the Controller-recorded reference copy.
//
// Usage: node probe_cp.mjs <out.tsv>
import { createWriteStream } from 'node:fs';
const out = createWriteStream(process.argv[2]);
const skip = new Set([0x23, 0x2f, 0x3a, 0x3f, 0x40, 0x5c, 0x25]); // # / : ? @ \ %
let buf = [];
for (let cp = 0x21; cp <= 0x10ffff; cp++) {
  if (cp >= 0xd800 && cp <= 0xdfff) continue;
  if (skip.has(cp)) continue;
  let host;
  try { host = new URL('https://' + String.fromCodePoint(cp) + '/x').hostname; } catch (e) { host = '!'; }
  buf.push(cp.toString(16) + '\t' + host);
  if (buf.length >= 65536) { out.write(buf.join('\n') + '\n'); buf = []; }
}
if (buf.length) out.write(buf.join('\n') + '\n');
out.end(() => console.log(`node=${process.version} icu=${process.versions.icu} done`));
