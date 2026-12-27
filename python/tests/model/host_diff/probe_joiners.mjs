// ContextJ (CheckJoiners) focused probe (Node side), Node v22.23.3.
// Systematic ZWNJ / ZWJ contexts over Arabic-family letters (joining classes R, D, C, L from
// the Node-side joining tables), Arabic transparent marks, viramas and a few non-joining
// controls, in single- and multi-joiner patterns. Prints
// "<pattern>\t<JSON-escaped input>\t<hostname or !>" per row.
//
// Usage: node probe_joiners.mjs > <out.tsv>
const LETTERS = [
  // R (right-joining)
  ['alef', '\u0627'], ['waw', '\u0648'], ['reh', '\u0631'], ['yeh-barree', '\u06D2'],
  ['alef-wasla', '\u0671'], ['dal', '\u062F'], ['seen?R?', '\u0710'], ['alef-ext', '\u08AA'],
  // D (dual-joining)
  ['beh', '\u0628'], ['teh', '\u062A'], ['jeem', '\u062C'], ['meem', '\u0645'],
  ['noon', '\u0646'], ['yeh', '\u064A'], ['ain', '\u0639'], ['seen', '\u0633'],
  ['lam', '\u0644'], ['feh', '\u0641'], ['qaf', '\u0642'], ['kaf', '\u0643'],
  ['gaf', '\u06A9'], ['peh', '\u067E'], ['veh', '\u06CC'], ['ain-alt', '\u063A'],
  // C (join-causing)
  ['tatweel', '\u0640'],
  // L (left-joining)
  ['phenomena', '\uA872'],
  // transparent combining marks (Arabic)
  ['fathatan', '\u064B'], ['shadda', '\u0651'], ['sukun', '\u0652'], ['hamza-above', '\u0654'],
  ['small-high-jeem', '\u06DC'], ['quranic-mark', '\u0610'],
  // viramas (ccc=9 / explicit virama list)
  ['devanagari-virama', '\u094D'], ['bengali-virama', '\u09CD'], ['kannada-virama', '\u0CCD'],
  // non-joining controls
  ['latin-a', 'a'], ['latin-b', 'b'], ['combining-grave', '\u0300'], ['greek', '\u03B2'],
  ['hebrew-alef', '\u05D0'],
];
const JOINERS = ['\u200C', '\u200D'];
const REF_D = '\u0628';   // dual-joining reference
const REF_R = '\u0627';   // right-joining reference
const VIRAMA = '\u094D';
const patterns = [];
for (const [name, ch] of LETTERS) {
  for (const jname of ['zwnj', 'zwj']) {
    const j = jname === 'zwnj' ? JOINERS[0] : JOINERS[1];
    patterns.push([`${name}+${jname}`, ch + j]);
    patterns.push([`${jname}+${name}`, j + ch]);
    patterns.push([`${name}+${jname}+refD`, ch + j + REF_D]);
    patterns.push([`refD+${jname}+${name}`, REF_D + j + ch]);
    patterns.push([`${name}+${jname}+refR`, ch + j + REF_R]);
    patterns.push([`${name}+${jname}+${name}`, ch + j + ch]);
    patterns.push([`refD+${name}+${jname}+refD`, REF_D + ch + j + REF_D]);
    patterns.push([`${name}+virama+${jname}+refD`, ch + VIRAMA + j + REF_D]);
    patterns.push([`virama+${jname}+${name}`, VIRAMA + j + ch]);
    patterns.push([`${name}+mark+${jname}+refD`, ch + '\u0651' + j + REF_D]);
    patterns.push([`${name}+${jname}+mark+refD`, ch + j + '\u0651' + REF_D]);
  }
}
// fixed multi-joiner / edge patterns
patterns.push(['virama+zwj+zwj', VIRAMA + '\u200D\u200D']);
patterns.push(['beh+zwnj+teh+zwj', REF_D + '\u200C' + '\u062A' + '\u200D']);
patterns.push(['beh+zwnj+beh+zwnj+teh', REF_D + '\u200C' + REF_D + '\u200C' + '\u062A']);
patterns.push(['beh+zwj+beh', REF_D + '\u200D' + REF_D]);
patterns.push(['beh+zwnj', REF_D + '\u200C']);
patterns.push(['zwnj+beh', '\u200C' + REF_D]);
patterns.push(['zwj+zwj', '\u200D\u200D']);
patterns.push(['zwnj+zwnj', '\u200C\u200C']);
patterns.push(['beh+mark+zwnj+mark+teh', REF_D + '\u0651' + '\u200C' + '\u0651' + '\u062A']);
patterns.push(['beh+virama+zwnj+teh', REF_D + VIRAMA + '\u200C' + '\u062A']);
const out = [];
for (const [pattern, label] of patterns) {
  let host;
  try { host = new URL('https://' + label + '/x').hostname; } catch (e) { host = '!'; }
  out.push(pattern + '\t' + JSON.stringify(label) + '\t' + host);
}
process.stdout.write(out.join('\n') + '\n');
console.error(`node=${process.version} icu=${process.versions.icu} done rows=${patterns.length}`);
