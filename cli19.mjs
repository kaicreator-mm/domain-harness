import { CliElement } from './packages/domain-harness/src/standard-cli.ts'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { execFileSync } from 'node:child_process'
import assert from 'node:assert/strict'
assert.equal(createHash('sha256').update(readFileSync('packages/domain-harness/src/standard-cli.ts')).digest('hex'),'df0a2cfdda4f7f5d764eaca76b30540585f5b3ae4087bed8ceaa07e362800eae')
const exe=execFileSync('python',['-c','import sys;print(sys.executable)'],{encoding:'utf8'}).trim()
const child='import sys;sys.stdout.buffer.write(sys.argv[1].encode("utf-8"));sys.stderr.buffer.write(sys.argv[2].encode("utf-8"));sys.stdout.buffer.flush();sys.stderr.buffer.flush();sys.exit(int(sys.argv[3]))'
for(const limit of [30,3]) {
 const counts={}
 async function group(){
  const cli=new CliElement(5000,5)
  const r=await Promise.allSettled(['xy','xyz',''].map(e=>cli.run(exe,['-B','-c',child,'abc',e,'0'])))
  const key=JSON.stringify(r.map(x=>x.status==='fulfilled'?x.value:x.reason.message))
  counts[key]=(counts[key]??0)+1
 }
 for(let i=0;i<6;i++){
  let n=0
  await Promise.all(Array.from({length:limit},async()=>{while(n++<30)await group()}))
 }
 console.log('R19_TS',JSON.stringify({limit,counts}))
 if(limit===3)assert.equal(counts['["abc","CLI_OUTPUT_LIMIT","abc"]'],180)
}
