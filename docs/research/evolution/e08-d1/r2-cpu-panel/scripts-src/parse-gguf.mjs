// Minimal GGUF v3 KV metadata parser (read-only; scalars/strings full, arrays count+first 8).
// Usage: node parse-gguf.mjs <file.gguf> <out.json>
import {readFileSync, writeFileSync, openSync, readSync, closeSync} from 'node:fs';
const [file, out] = process.argv.slice(2);
const fd = openSync(file, 'r');
const buf = Buffer.alloc(1 << 20);
let pos = 0, fill = 0;
function need(n) { if (pos + n > fill) { readSync(fd, buf, 0, buf.length, fill === 0 ? 0 : null); } }
// simpler: read whole file header lazily via a cursor over incremental reads is overkill;
// read first 64 MiB which comfortably covers the KV section (tokenizer arrays included).
const head = Buffer.alloc(64 * 1024 * 1024);
const got = readSync(fd, head, 0, head.length, 0);
closeSync(fd);
let o = 0;
const u8 = () => head[o++];
const u16 = () => { const v = head.readUInt16LE(o); o += 2; return v; };
const u32 = () => { const v = head.readUInt32LE(o); o += 4; return v; };
const u64 = () => { const v = head.readBigUInt64LE(o); o += 8; return Number(v); };
const f32 = () => { const v = head.readFloatLE(o); o += 4; return v; };
const f64 = () => { const v = head.readDoubleLE(o); o += 8; return v; };
const i8 = () => { const v = head.readInt8(o); o += 1; return v; };
const i16 = () => { const v = head.readInt16LE(o); o += 2; return v; };
const i32 = () => { const v = head.readInt32LE(o); o += 4; return v; };
const i64 = () => { const v = head.readBigInt64LE(o); o += 8; return Number(v); };
const str = () => { const len = u64(); const v = head.toString('utf8', o, o + len); o += len; return v; };
const magic = head.toString('ascii', 0, 4); o = 4;
if (magic !== 'GGUF') { console.error('bad magic ' + magic); process.exit(1); }
const version = u32();
if (version !== 3) console.error('note: gguf version ' + version + ' (parser targets v3 layout)');
const tensorCount = u64(), kvCount = u64();
const readValue = (t) => {
  switch (t) {
    case 0: return u8(); case 1: return i8(); case 2: return u16(); case 3: return i16();
    case 4: return u32(); case 5: return i32(); case 6: return f32(); case 7: return u8() !== 0;
    case 8: return str(); case 10: return u64(); case 11: return i64(); case 12: return f64();
    case 9: { const et = u32(), n = u64();
      const limit = 8, vals = [];
      for (let i = 0; i < Math.min(n, limit); i++) vals.push(readValue(et));
      if (n > limit) { // skip rest: need element size
        const sizes = {0:1,1:1,2:2,3:2,4:4,5:4,6:4,7:1,10:8,11:8,12:8};
        if (et === 8) { for (let i = limit; i < n; i++) { const l = u64(); o += l; } }
        else if (et === 9) { throw new Error('nested array skip unsupported'); }
        else o += (n - limit) * sizes[et];
        return {arrayType: et, count: n, first: vals, truncated: true};
      }
      return {arrayType: et, count: n, items: vals};
    }
    default: throw new Error('unknown kv type ' + t);
  }
};
const kv = {};
for (let i = 0; i < kvCount; i++) { const k = str(); const t = u32(); kv[k] = readValue(t); }
const consumed = o;
if (consumed > got) { console.error(`FATAL: KV section (${consumed}B) exceeds first read (${got}B)`); process.exit(2); }
writeFileSync(out, JSON.stringify({file, ggufVersion: version, tensorCount, kvCount, kvSectionBytes: consumed, kv}, null, 2) + '\n');
console.log(`GGUF_META_OK version=${version} kvCount=${kvCount} tensors=${tensorCount} kvBytes=${consumed}`);
