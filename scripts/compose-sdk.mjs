/** Build-time private SDK variant from an actual installed full SDK.
 * Whole-module closure of emitted JS + declarations, explicit public root selection.
 */
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,readdirSync,existsSync,mkdirSync,cpSync,statSync} from 'node:fs';
import {join,resolve,dirname,relative,isAbsolute} from 'node:path';
import {createHash} from 'node:crypto';
import {builtinModules} from 'node:module';
import {fileURLToPath} from 'node:url';
import ts from 'typescript';
const sdkName='@kaicreator/domain-harness';
const parse=p=>ts.createSourceFile(p,readFileSync(p,'utf8'),ts.ScriptTarget.Latest,true,p.endsWith('.js')?ts.ScriptKind.JS:ts.ScriptKind.TS);
const read=p=>JSON.parse(readFileSync(p,'utf8'));
const hash=b=>createHash('sha256').update(b).digest('hex');
const inside=(base,p)=>{const rel=relative(base,p);return rel&&!rel.startsWith('..')&&!isAbsolute(rel);};
const isBuiltin=s=>s.startsWith('node:')||builtinModules.includes(s);
const packageName=s=>s.startsWith('@')?s.split('/').slice(0,2).join('/'):s.split('/')[0];
const emit=p=>p.replace(/\.d\.ts$/u,'.js');
function modules(source,visit){
  const walk=node=>{
    if((ts.isImportDeclaration(node)||ts.isExportDeclaration(node))&&node.moduleSpecifier){
      assert.ok(ts.isStringLiteral(node.moduleSpecifier),'COMPOSE_DYNAMIC_MODULE');visit(node.moduleSpecifier.text,node);
    }else if(ts.isImportTypeNode(node)){
      assert.ok(ts.isLiteralTypeNode(node.argument)&&ts.isStringLiteral(node.argument.literal),'COMPOSE_DYNAMIC_TYPE');visit(node.argument.literal.text,node);
    }else if(ts.isCallExpression(node)&&(node.expression.kind===ts.SyntaxKind.ImportKeyword||ts.isIdentifier(node.expression)&&node.expression.text==='require')){
      assert.ok(node.arguments.length===1&&ts.isStringLiteral(node.arguments[0]),'COMPOSE_DYNAMIC_MODULE');visit(node.arguments[0].text,node);
    }
    ts.forEachChild(node,walk);
  };walk(source);
}
function namedRoot(path){
  const source=parse(path),rows=new Map();
  for(const stmt of source.statements){
    assert.ok(ts.isExportDeclaration(stmt)&&stmt.exportClause&&ts.isNamedExports(stmt.exportClause)&&stmt.moduleSpecifier&&ts.isStringLiteral(stmt.moduleSpecifier),'COMPOSE_ROOT_FORM');
    for(const e of stmt.exportClause.elements){
      assert.ok(!rows.has(e.name.text),'COMPOSE_DUPLICATE_EXPORT');
      rows.set(e.name.text,{module:stmt.moduleSpecifier.text,original:e.propertyName?.text??e.name.text,type:stmt.isTypeOnly||e.isTypeOnly});
    }
  }return rows;
}
function sourceFiles(dir){
  return readdirSync(dir,{withFileTypes:true}).flatMap(e=>e.isDirectory()?sourceFiles(join(dir,e.name)):e.isFile()&&/(?:\.js|\.d\.ts)$/u.test(e.name)?[join(dir,e.name)]:[]);
}
export function composeSdk({sdkDir,extDirs=[],availableExtDirs=[],symbols=[],output}){
  const sdk=resolve(sdkDir),dist=join(sdk,'dist'),out=resolve(output),pkg=read(join(sdk,'package.json'));
  assert.equal(pkg.name,sdkName);assert.equal(pkg.version,'0.11.10');
  assert.ok(!existsSync(out),'COMPOSE_OUTPUT_EXISTS');
  assert.ok(!existsSync(join(sdk,'composition.json')),'COMPOSE_REQUIRES_FULL_SDK');
  const decl=namedRoot(join(dist,'index.d.ts')),runtime=namedRoot(join(dist,'index.js'));
  const selected=new Set(symbols),exts=new Map(),available=new Map();
  function descriptor(dir){
    const path=resolve(dir),p=read(join(path,'package.json'));
    assert.ok(p.name.startsWith('@kaicreator/dh-ext-')&&p.version===pkg.version,'COMPOSE_EXT_ID');
    return {path,p};
  }
  for(const dir of availableExtDirs){const x=descriptor(dir);assert.ok(!available.has(x.p.name),'COMPOSE_DUPLICATE_EXT');available.set(x.p.name,x);}
  const requested=[];
  for(const dir of extDirs){
    const x=descriptor(dir);assert.ok(!exts.has(x.p.name),'COMPOSE_DUPLICATE_EXT');
    exts.set(x.p.name,x);requested.push(x.p.name);
  }
  // Map iteration includes appended dependencies, so the actual direct Ext closure is traversed.
  for(const {path,p} of exts.values()){
    for(const [dep,version] of Object.entries(p.dependencies??{})){
      if(dep===sdkName){assert.equal(version,pkg.version,'COMPOSE_EXT_SDK_VERSION');continue;}
      if(!exts.has(dep)){
        const candidate=available.get(dep);
        assert.ok(candidate,'COMPOSE_EXT_DEPENDENCY:'+dep);exts.set(dep,candidate);
      }
      assert.equal(exts.get(dep).p.version,version,'COMPOSE_EXT_VERSION:'+dep);
    }
    for(const file of sourceFiles(join(path,'dist')))modules(parse(file),(specifier,node)=>{
      if(specifier.startsWith(sdkName+'/'))throw Error('COMPOSE_PRIVATE_SDK_IMPORT');
      if(specifier!==sdkName)return;
      if(ts.isImportDeclaration(node)){
        const clause=node.importClause;
        assert.ok(clause&&!clause.name&&clause.namedBindings&&ts.isNamedImports(clause.namedBindings),'COMPOSE_SDK_IMPORT_FORM');
        for(const e of clause.namedBindings.elements)selected.add(e.propertyName?.text??e.name.text);
      }else if(ts.isExportDeclaration(node)&&node.exportClause&&ts.isNamedExports(node.exportClause)){
        for(const e of node.exportClause.elements)selected.add(e.propertyName?.text??e.name.text);
      }else if(ts.isImportTypeNode(node)&&node.qualifier&&ts.isIdentifier(node.qualifier))selected.add(node.qualifier.text);
      else throw Error('COMPOSE_SDK_IMPORT_FORM');
    });
  }
  assert.ok(selected.size,'COMPOSE_NO_SELECTION');
  for(const name of selected)assert.ok(decl.has(name),'COMPOSE_UNKNOWN_SYMBOL:'+name);
  const reachable=new Set(),external=new Set(),pending=[];
  function add(p){
    const f=resolve(p);assert.ok(inside(dist,f)&&existsSync(f)&&statSync(f).isFile()&&f!==join(dist,'index.js')&&f!==join(dist,'index.d.ts'),'COMPOSE_MODULE:'+f);
    if(!reachable.has(f)){reachable.add(f);pending.push(f);}
  }
  for(const name of selected){
    const row=decl.get(name),base=resolve(dist,row.module);
    add(base.replace(/\.js$/u,'.d.ts'));if(runtime.has(name))add(base);
  }
  while(pending.length){
    const f=pending.pop();
    modules(parse(f),specifier=>{
      if(specifier.startsWith('.')){
        const p=resolve(dirname(f),specifier);
        assert.ok(specifier.endsWith('.js'),'COMPOSE_RELATIVE_FORM');
        add(f.endsWith('.d.ts')?p.replace(/\.js$/u,'.d.ts'):p);
      }else if(!isBuiltin(specifier)){
        const dep=packageName(specifier);assert.ok(Object.hasOwn(pkg.dependencies??{},dep),'COMPOSE_UNDECLARED_DEP:'+dep);external.add(dep);
      }
    });
    // Conservative module atomicity: retain the counterpart when it exists.
    const other=f.endsWith('.d.ts')?emit(f):f.replace(/\.js$/u,'.d.ts');if(existsSync(other))add(other);
  }
  mkdirSync(join(out,'dist'),{recursive:true});
  const modulesOut=[];
  for(const f of [...reachable].sort()){
    const name=relative(dist,f),target=join(out,'dist',name);mkdirSync(dirname(target),{recursive:true});cpSync(f,target);
    modulesOut.push({file:name,sha256:hash(readFileSync(f)),bytes:statSync(f).size});
  }
  const root=(rows,types)=>[...selected].sort().filter(n=>rows.has(n)).map(n=>{
    const e=rows.get(n),exported=e.original===n?n:e.original+' as '+n;
    return 'export '+(types&&e.type?'type ':'')+'{ '+exported+' } from '+JSON.stringify(e.module)+';';
  }).join('\n')+'\n';
  writeFileSync(join(out,'dist/index.js'),root(runtime,false));
  writeFileSync(join(out,'dist/index.d.ts'),root(decl,true));
  const dependencies=Object.fromEntries([...external].sort().map(n=>[n,pkg.dependencies[n]])),bundled=(pkg.bundleDependencies??[]).filter(n=>external.has(n));
  const manifest={name:pkg.name,version:pkg.version,private:true,description:'Private generated DomainHarness SDK variant; not the full SDK',type:'module',engines:pkg.engines,main:'./dist/index.js',types:'./dist/index.d.ts',exports:pkg.exports,files:['dist','README.md','composition.json'],...(Object.keys(dependencies).length?{dependencies}:{}),...(bundled.length?{bundleDependencies:bundled}:{})};
  for(const n of bundled){const from=join(sdk,'node_modules',n);assert.ok(existsSync(join(from,'package.json')),'COMPOSE_BUNDLE_MISSING:'+n);cpSync(from,join(out,'node_modules',n),{recursive:true});}
  writeFileSync(join(out,'package.json'),JSON.stringify(manifest,null,2)+'\n');
  const fullFiles=sourceFiles(dist).sort();
  const fullIdentity=fullFiles.map(f=>[relative(dist,f).split('\\').join('/'),hash(readFileSync(f))]);
  const composition={schema:'dh-sdk-composition/v1',baseVersion:pkg.version,baseRootSha256:hash(readFileSync(join(dist,'index.d.ts'))),baseDistSha256:hash(JSON.stringify(fullIdentity)),requestedExtPackages:requested.sort(),selected:[...selected].sort(),runtimeExports:[...selected].filter(n=>runtime.has(n)).sort(),extPackages:[...exts.keys()].sort(),dependencies,modules:modulesOut,fullDistFiles:fullFiles.length,retainedDistFiles:modulesOut.length+2,fullDistBytes:fullFiles.reduce((n,f)=>n+statSync(f).size,0),retainedDistBytes:modulesOut.reduce((n,f)=>n+f.bytes,0)+statSync(join(out,'dist/index.js')).size+statSync(join(out,'dist/index.d.ts')).size};
  writeFileSync(join(out,'composition.json'),JSON.stringify(composition,null,2)+'\n');
  writeFileSync(join(out,'README.md'),'# Private SDK composition\n\nThis generated artifact is not the full SDK or a public release. Selected root symbols and retained module hashes are in composition.json. Whole-module closure; no runtime registry.\n');
  return composition;
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  const config=read(resolve(process.argv[2]));console.log(JSON.stringify(composeSdk(config),null,2));
}
