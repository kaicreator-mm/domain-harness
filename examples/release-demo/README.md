# 0.11.9 release consumer demos

Two sequential, separately reported demonstrations against the final installed SDK+12 Ext archive, outside the repository/workspaces. Business data are synthetic; actual I/O, subprocesses, HTTP, SQLite, scheduling and asset consumption are real. These demonstrations supplement (not replace) the independently accepted exact product, CI3481 and platform receipts.

- Product accepted HEAD 4caf08ac99cb22d79f4063510aa250bca7fe356b / TREE ca7b269917411e6b949a268db485ed22ad4994dd; demo input business sources at doc-only successor d900fc9b49c46d8ed3522ca37397400294390074.
- Archive 67b60f1da3d3a941672e83405bc722f5cd1ec7af / tree 3f46341cb980639cc6c9ac20884c9e1d201f6e45; pack-set SHA256 d8ef0efc6e98a6767d55c8556a859ff9dc29a08b3cdcb70d6154e0f79575a352. All 13 actual tarballs verified SHA256/SHA512 and clean install lock integrity.
- [Original final independent acceptance](https://github.com/kaicreator-mm/domain-harness/issues/1854#issuecomment-7432639615). Prior physical two-host and three private SDK compositions remain accepted evidence; this new demo executes same-host distinct processes, not another physical cross-host or variant experiment.

## Stage A: 0.11.9 actual repair-order composition

Run v0119.mjs after preparing the independent consumer. Actual Document HTML -> Text/Data, FFmpeg inspection clip, BM25 + archived real embedding ranking -> repair intent, native/IPC/HTTP subprocess Workflow -> actual quote, price asset adoption, decision table, schedule, source/plan/verify and independent expected outcomes. 12 Ext packages exercised (Network through actual workflow subprocess). Initial 3 x 1200 = 3600, budget4000 APPROVE; changed input 2 x 1500 = 3000, budget2800 REVIEW; critical path8, actual constrained makespan10. Fixture accuracy1 only for two fixed expected decisions, not general quality.

## Stage B: 0.11.0–0.11.9 cumulative native business consumption

Run the strict consumer compilation and run-cumulative.mjs. 17 stage outputs; original order/Inventory lifecycle and real CLI, repair/AQI intent, Catalog and Water SQLite/vector/graph/expressions, actual authorized inventory effect and lost-ACK recovery, interaction and revision, actual local fixture OpenAI HTTP/tool contract, durable/currentness/experience and actual two-domain feedback, native Workshop, 36 Procurement cases, archived actual Laya/Embedding/ML outputs reconsumed, candidate adoption/rejection/rollback, actual earlier generated Content reconsumption with new facts and prior knowledge defect evidence. The original .4 authorized action scope was merged into .2. Current native semantics supersede the historical custom runtime interfaces; do not revive obsolete APIs or infer per-API exhaustive coverage. No new paid provider inference, training, GPU or SciPy/sklearn inference; historical actual professional and model evidence consumed where indicated. Original optional Sharp media archive and all previous platform qualification are inherited; this demo executes the actual new Ext Media processing instead.

## Reproduce on Linux with the accepted archive

Use an ordinary source checkout of this demo revision (REPO) and a separate checkout/download of the immutable archive directory (PACK_DIR). Use Node22.12.0 as the consumer (NODE22), the absolute npm CLI JS (NPM_CLI), and existing repository development TypeScript (TSC, node executable for dev toolchain) and Node typeRoots (NODE_TYPES). Python3 and FFmpeg/FFprobe must be available (DH_EXT_DOCUMENT_PYTHON, DH_EXT_FFMPEG, DH_EXT_FFPROBE override PATH defaults). No provider credentials needed. Prepare a fresh WORK outside the repository. These commands describe the actual preparation and compilation; use your actual paths. 

```sh
mkdir -p "$WORK"
cd "$WORK"
python3 - "$REPO" "$PACK_DIR" <<'PY'
import sys,pathlib,shutil,json,hashlib,base64
repo,pack=map(pathlib.Path,sys.argv[1:])
m=pack/'pack-set.json'
assert hashlib.sha256(m.read_bytes()).hexdigest()=='d8ef0efc6e98a6767d55c8556a859ff9dc29a08b3cdcb70d6154e0f79575a352'
pins={};a=pathlib.Path('archives');a.mkdir()
for p in json.loads(m.read_text())['packages']:
 b=(pack/p['filename']).read_bytes()
 assert hashlib.sha256(b).hexdigest()==p['sha256']
 assert 'sha512-'+base64.b64encode(hashlib.sha512(b).digest()).decode()==p['integrity']
 name=p['sha256'][:16]+'-'+p['filename'];(a/name).write_bytes(b)
 pins[p['name']]={'file':name,'sha256':p['sha256'],'integrity':p['integrity']}
pathlib.Path('pins.json').write_text(json.dumps(pins,indent=2))
pathlib.Path('package.json').write_text(json.dumps({'name':'dh-release-demo','version':'1.0.0','type':'module','private':True,'dependencies':{k:'file:archives/'+v['file'] for k,v in pins.items()}}))
paths=['examples/native-domain-app','examples/release-demo','examples/qualification/workflow-interaction','examples/qualification/workshop','examples/qualification/procurement-witness','examples/qualification/source-evidence','examples/qualification/evolution','examples/qualification/typed-decision']
for n in paths:
 shutil.copytree(repo/n,n,ignore=shutil.ignore_patterns('node_modules','dist'))
p=pathlib.Path('scripts/tests/fixtures/ext-embedding-actual.json');p.parent.mkdir(parents=True);shutil.copy2(repo/p,p)
PY
"$NODE22" "$NPM_CLI" install --package-lock-only --ignore-scripts --no-audit --no-fund
"$NODE22" "$NPM_CLI" ci --ignore-scripts --no-audit --no-fund
"$NODE22" -e 'const fs=require("fs");const pins=JSON.parse(fs.readFileSync("pins.json"));const lock=JSON.parse(fs.readFileSync("package-lock.json"));for(const [n,p] of Object.entries(pins))if(lock.packages["node_modules/"+n].integrity!==p.integrity)throw Error(n);console.log("13_LOCK_PASS")'
"$NODE22" examples/release-demo/v0119.mjs | tee v0119-demo.json
node "$TSC" --target ES2022 --module NodeNext --moduleResolution NodeNext --lib ES2022,DOM,ESNext.Disposable --strict --exactOptionalPropertyTypes --noUncheckedIndexedAccess --skipLibCheck false --types node --typeRoots "$NODE_TYPES" --rootDir . --outDir compiled \
  examples/release-demo/cumulative.ts \
  examples/native-domain-app/action/host.ts \
  examples/native-domain-app/combined/catalog-reasoning-verify.ts \
  examples/native-domain-app/combined/catalog-recovery-verify.ts \
  examples/native-domain-app/combined/catalog-revision-verify.ts \
  examples/native-domain-app/combined/verify-catalog-experience-qualification.ts \
  examples/native-domain-app/combined/verify-catalog-experience-early-ask.ts \
  examples/qualification/workshop/verify-ext-solver.ts \
  examples/qualification/workshop/verify-professional-archive.ts \
  examples/qualification/procurement-witness/verify.ts \
  examples/qualification/source-evidence/verify.ts \
  examples/qualification/source-evidence/verify-decision-feedback.ts \
  examples/qualification/evolution/verify-candidate.ts \
  examples/qualification/evolution/verify-evolution-archive.ts \
  examples/qualification/evolution/verify-remediation-archive.ts
python3 - <<'PY'
from pathlib import Path
import shutil
for p in Path('examples').rglob('*'):
 if p.is_file() and p.suffix in ('.json','.yaml','.mjs','.py') and 'node_modules' not in p.parts:
  dest=Path('compiled')/p;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest)
PY
"$NODE22" examples/release-demo/run-cumulative.mjs
```

## Actual results, 2026-12-05

- Fresh archive installation and 117 existing source Git blob checks: job_01M92C01JZ00FEW0RG6W4VP5XM EXIT0.
- Stage A actual: job_01M92C52SF003WF0BRWCARHDS4 EXIT0; [v0119-demo.json](evidence/v0119-demo.json).
- First cumulative execution job_01M92C91YE00K4GKYS09FEJVXY failed at COMBINED_HOST_START because the demo compilation entry list omitted dynamically spawned action/host.ts. Existing SDK and business sources unchanged. Added host.ts to compilation, job_01M92CB6RX003407Q8XHP17R68 EXIT0, 17/17 stages and 36 procurement cases; [cumulative-demo.json](evidence/cumulative-demo.json). Strict consumer TypeScript compilation passed. The final cumulative entry only removes one unused assert import, no execution statements changed; final lint and typecheck performed.
- Linux native Node v22.12.0; new demo only, original final Windows, real two-host and three composition variants inherited. No new production code or release permission. This is a controller actual demonstration, not a new independent verdict or exhaustive regression.
