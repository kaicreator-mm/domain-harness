// Bidi representative combination probe (Node side), Node v22.23.3.
// 24 representative characters (22 Bidi classes plus a second L and EN representative); all
// length-2 and length-3 sequences over that alphabet (24*24*25 = 14,400 rows; length-1 coverage
// comes from probe_cp.mjs), each embedded as "https://<seq>/x"; prints
// "<class1>|<class2>|<class3>\t<JSON-escaped input>\t<hostname or !>".
// The input column is the JSON-escaped label so every row is losslessly re-derivable.
//
// Usage: node probe_bidi.mjs > <out.tsv>
const REPS = [
  ['L', 'a'],
  ['R', '\u05D0'],   // HEBREW LETTER ALEF
  ['AL', '\u0627'],  // ARABIC LETTER ALEF
  ['AN', '\u0661'],  // ARABIC-INDIC DIGIT ONE
  ['EN', '2'],
  ['ES', '+'],
  ['CS', ','],
  ['ET', '\u00A2'],  // CENT SIGN
  ['ON', '!'],
  ['BN', '\u200B'],  // ZERO WIDTH SPACE (mapped to nothing by UTS46)
  ['NSM', '\u0300'], // COMBINING GRAVE ACCENT
  ['WS', '\u2028'],  // LINE SEPARATOR (category Zl, rejected by validity)
  ['S', '\u0009'],   // CHARACTER TABULATION (stripped before parsing on both ends)
  ['B', '\u2029'],   // PARAGRAPH SEPARATOR (category Zp)
  ['LRE', '\u202A'], // LEFT-TO-RIGHT EMBEDDING (Cf, mapped to nothing)
  ['RLE', '\u202B'],
  ['PDF', '\u202C'],
  ['RLO', '\u202E'],
  ['LRI', '\u2066'],
  ['RLI', '\u2067'],
  ['FSI', '\u2068'],
  ['PDI', '\u2069'],
  ['L2', 'b'],       // a second L representative (exercises LTR labels with more shape)
  ['EN2', '7'],      // a second EN representative
];
const names = REPS.map(r => r[0]);
const chars = Object.fromEntries(REPS);
let buf = [];
for (const n1 of names) {
  for (const n2 of names) {
    for (const n3 of ['', ...names]) {
      const label = chars[n1] + chars[n2] + (n3 ? chars[n3] : '');
      let host;
      try { host = new URL('https://' + label + '/x').hostname; } catch (e) { host = '!'; }
      const key = [n1, n2, n3].filter(Boolean).join('|');
      buf.push(key + '\t' + JSON.stringify(label) + '\t' + host);
    }
  }
}
process.stdout.write(buf.join('\n') + '\n');
console.error(`node=${process.version} icu=${process.versions.icu} done rows=${buf.length}`);
