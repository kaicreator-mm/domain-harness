// Exhaustive two-position path differential (Node side), Node v22.23.3.
// For every code point cp (including lone surrogates — they are observable through the
// U+FFFD replacement in percent-encoding) build:
//   middle: "https://a.example/v1/<cp>/chat/completions"
//   end:    "https://api.example.com/v1/chat/completions<cp>"
// (the end position pins both the trailing C0/space strip and the path percent-encode set)
// and print "<cp hex>\t<middle-href or !>\t<end-href or !>". Output format frozen; SHA-256
// recorded in the pins provenance (generate_tables.py).
//
// Usage: node probe_path.mjs <out.tsv>
import { createWriteStream } from 'node:fs';
const out = createWriteStream(process.argv[2]);
let buf = [];
for (let cp = 0x00; cp <= 0x10ffff; cp++) {
  const ch = String.fromCodePoint(cp);
  const cells = [
    'https://a.example/v1/' + ch + '/chat/completions',
    'https://api.example.com/v1/chat/completions' + ch,
  ].map(u => { try { return new URL(u).href; } catch (e) { return '!'; } });
  buf.push(cp.toString(16) + '\t' + cells.join('\t'));
  if (buf.length >= 65536) { out.write(buf.join('\n') + '\n'); buf = []; }
}
if (buf.length) out.write(buf.join('\n') + '\n');
out.end(() => console.log(`node=${process.version} icu=${process.versions.icu} done`));
