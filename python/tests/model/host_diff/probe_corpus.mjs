// Tricky-host corpus probe (Node side), Node v22.23.3.
// Reads the label list (JSON array of strings) given as first argument, builds
// "https://<label>/x" for each and prints one JSON object per line:
// {"i":<n>,"host":<hostname or null>}   (null => URL parse failed).
// Output format is frozen: SHA-256 recorded in the provenance header.
//
// Usage: node probe_corpus.mjs <labels.json> > <out.jsonl>
import { readFileSync } from 'node:fs';
const labels = JSON.parse(readFileSync(process.argv[2], 'utf8'));
let i = 0;
for (const label of labels) {
  let out = null;
  try { out = new URL('https://' + label + '/x').hostname; } catch (e) { out = null; }
  console.log(JSON.stringify({ i: i++, host: out }));
}
console.error(`node=${process.version} icu=${process.versions.icu} done`);
