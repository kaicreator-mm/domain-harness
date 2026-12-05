/** 静态生成 Ext 公开接口目录；不参与运行时派发或注册。 */
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,readdirSync} from 'node:fs';
import {join,resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import ts from 'typescript';
const root=resolve(dirname(fileURLToPath(import.meta.url)),'..');
const base=join(root,'packages');
const dirs=readdirSync(base).filter(n=>n.startsWith('ext-')).sort();
const files=dirs.map(d=>join(base,d,'dist/index.d.ts'));
const program=ts.createProgram(files,{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.NodeNext,moduleResolution:ts.ModuleResolutionKind.NodeNext,skipLibCheck:true,noEmit:true});
const checker=program.getTypeChecker();
const rows=[];
const normalize=s=>s.replace(/\s+/gu,' ').trim();
const signatures=(type,decl)=>checker.getSignaturesOfType(type,ts.SignatureKind.Call).map(s=>normalize(checker.signatureToString(s,decl,ts.TypeFormatFlags.NoTruncation)));
for(const [i,d] of dirs.entries()){
  const pkg=JSON.parse(readFileSync(join(base,d,'package.json'),'utf8')),skill=readFileSync(join(base,d,'SKILL.md'),'utf8');
  assert.deepEqual(Object.keys(pkg.exports),['.']);
  const source=program.getSourceFile(files[i]);assert.ok(source,'EXT_DECLARATIONS_MISSING:'+d);
  const module=checker.getSymbolAtLocation(source);assert.ok(module,'EXT_ROOT_MISSING:'+d);
  const exports=checker.getExportsOfModule(module).map(a=>{
    const s=a.flags&ts.SymbolFlags.Alias?checker.getAliasedSymbol(a):a;
    const decl=s.valueDeclaration??s.declarations?.[0];assert.ok(decl);
    const kind=s.flags&ts.SymbolFlags.Class?'class':s.flags&ts.SymbolFlags.Function?'function':s.flags&ts.SymbolFlags.Interface?'interface':s.flags&ts.SymbolFlags.TypeAlias?'type':'value';
    const value=kind==='class'||kind==='function'||kind==='value';
    if(value)assert.ok(skill.includes(a.name),'EXT_SKILL_VALUE_MISSING:'+d+':'+a.name);
    const entry={name:a.name,kind};
    if(kind==='function')entry.signatures=signatures(checker.getTypeOfSymbolAtLocation(s,decl),decl);
    if(kind==='class'){
      entry.constructors=checker.getSignaturesOfType(checker.getTypeOfSymbolAtLocation(s,decl),ts.SignatureKind.Construct).map(v=>normalize(checker.signatureToString(v,decl,ts.TypeFormatFlags.NoTruncation)));
      entry.members=checker.getPropertiesOfType(checker.getDeclaredTypeOfSymbol(s)).filter(p=>!p.name.startsWith('#')&&!p.declarations?.some(v=>(ts.getCombinedModifierFlags(v)&(ts.ModifierFlags.Private|ts.ModifierFlags.Protected))!==0)).map(p=>{
        const pd=p.valueDeclaration??p.declarations?.[0]??decl,t=checker.getTypeOfSymbolAtLocation(p,pd),calls=signatures(t,pd);
        return {name:p.name,...(calls.length?{signatures:calls}:{type:normalize(checker.typeToString(t,pd,ts.TypeFormatFlags.NoTruncation))})};
      }).sort((a,b)=>a.name<b.name?-1:a.name>b.name?1:0);
    }
    return entry;
  }).sort((a,b)=>a.name<b.name?-1:a.name>b.name?1:0);
  rows.push({package:pkg.name,version:pkg.version,node:pkg.engines.node,dependencies:pkg.dependencies??{},skill:'packages/'+d+'/SKILL.md',exports});
}
const content=JSON.stringify({schema:'dh-ext-capabilities/v1',packages:rows},null,2)+'\n',out=join(root,'docs/engineering/DomainHarness_EXT_CAPABILITIES.json');
if(process.argv[2]==='--write')writeFileSync(out,content);else{assert.equal(process.argv[2],'--check');assert.equal(readFileSync(out,'utf8'),content,'EXT_CAPABILITIES_STALE');}
console.log(JSON.stringify({status:'EXT_CAPABILITY_CATALOG_PASS',packages:rows.length,runtimeValues:rows.flatMap(r=>r.exports).filter(e=>['class','function','value'].includes(e.kind)).length}));
