// Per-code-point UTS46 behavior in non-leading position (Node side), Node v22.23.3.
// For every scalar code point cp (excluding URL-syntax characters) build labels "<base><cp>" for
// base 'a' (L) and base U+0627 (AL) and print "<cp hex>\t<a-result>\t<alef-result>"
// (result = hostname or '!'). Output format is frozen (see probe_cp.mjs).
//
// Usage: node probe_cp2.mjs <out.tsv>
import { createWriteStream } from 'node:fs';
const out = createWriteStream(process.argv[2]);
const skip = new Set([0x23, 0x2f, 0x3a, 0x3f, 0x40, 0x5c, 0x25]); // # / : ? @ \ %
const bases = ['a', '\u0627'];
let buf = [];
for (let cp = 0x21; cp <= 0x10ffff; cp++) {
  if (cp >= 0xd800 && cp <= 0xdfff || skip.has(cp)) continue;
  const ch = String.fromCodePoint(cp);
  const cells = bases.map(b => { try { return new URL('https://' + b + ch + '/x').hostname; } catch (e) { return '!'; } });
  buf.push(cp.toString(16) + '\t' + cells.join('\t'));
  if (buf.length >= 65536) { out.write(buf.join('\n') + '\n'); buf = []; }
}
if (buf.length) out.write(buf.join('\n') + '\n');
out.end(() => console.log(`node=${process.version} icu=${process.versions.icu} done`));
