// 只用固定 TS 工件。故障注入限于本进程的内存连接，并在 finally 中复原。
import { registerHooks } from 'node:module'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { readFileSync } from 'node:fs'
const root = resolve(process.argv[2])
const sha = JSON.parse(readFileSync(resolve(root, 'ts-reference-build.json'))).sha
if (sha !== '7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5') throw Error('wrong TS build')
const entry = resolve(root, 'packages/domain-harness/dist/index.js')
// 只替换驱动构造器，保留真实 SQLite 和原 SDK，不修改只读原型。
const hooks = registerHooks({
  resolve(specifier, context, next) {
    if (specifier !== '@photostructure/sqlite') return next(specifier, context)
    const original = next(specifier, context).url
    const source = `
      import { DatabaseSync as Driver } from '${original}'
      export * from '${original}'
      export class DatabaseSync extends Driver {
        fail = true
        close() {
          if (this.fail) {
            this.fail = false
            throw Object.assign(Error('simulated'), {sqliteCode:10})
          }
          return super.close()
        }
      }`
    return { url: 'data:text/javascript,' + encodeURIComponent(source), shortCircuit: true }
  }
})
const sdk = await import(pathToFileURL(entry))
hooks.deregister()
const record = { sha }
function probe(name, fn) {
  try { record[name] = { value: fn() ?? null } }
  catch (e) { record[name] = { error: e.message } }
}
const options = { metric: 'L2', dimension: 2, topK: 2, maxVisited: 10 }
probe('hole', () => new sdk.VectorQueryElement().search(
  [{ id: 'a', vector: [1,,] }], [1, 0], () => true, options))
const expression = new sdk.BoundedExpressionElement()
probe('empty', () => expression.evaluate('', '{}'))
probe('zero', () => expression.evaluate('{"op":"literal","value":true}', '-0'))
probe('keys', () => sdk.invalidateEvidence({}, [], [], {maxItems:1,maxDependencies:1}))
for (const [label, keys] of Object.entries({ sparse: { length: 1 }, over: { length: 2 }, dense: { length: 1, 0: 'a' }, zeroLength: { length: 0 } })) {
  probe(label, () => sdk.invalidateEvidence(keys, [], [], {maxItems:1,maxDependencies:1}))
}
probe('limits', () => sdk.invalidateEvidence([], [], [], null))
const db = new sdk.SQLiteDatabaseElement(':memory:')
probe('mixed', () => db.select('SELECT ?3 AS a, ? AS b, :name AS c', [], 1))
probe('close', () => db.close())
probe('blocked', () => db.select('SELECT 1', [], 1))
probe('retry', () => db.close())
probe('again', () => db.close())
console.log(JSON.stringify(record, null, 2))
