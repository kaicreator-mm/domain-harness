// Structural fixed-set path/href differential (Node side), Node v22.23.3.
// Reads the Controller-recorded input list (href-inputs*.json concatenation, 81 entries),
// EXCLUDES entries unobservable through captureProfile — username/password present or a
// non-empty query/fragment (u.search / u.hash truthy; the bare '?'/'#' markers ARE
// observable and kept) — and prints one JSON object per line:
// {"i":<n>,"url":<input>,"href":<href or null>}   (null => URL parse failed).
// Output format frozen; SHA-256 recorded in the pins provenance.
//
// Usage: node probe_hrefset.mjs <inputs.json> > <out.jsonl>
import { readFileSync } from 'node:fs';
const inputs = JSON.parse(readFileSync(process.argv[2], 'utf8'));
let i = 0;
for (const url of inputs) {
  let u;
  try { u = new URL(url); } catch (e) { console.log(JSON.stringify({ i: i++, url, href: null })); continue; }
  if (u.username || u.password || u.search || u.hash) continue; // unobservable through captureProfile
  console.log(JSON.stringify({ i: i++, url, href: u.href }));
}
console.error(`node=${process.version} icu=${process.versions.icu} done`);
