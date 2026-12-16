/** Generate per-component Skills from actual public declarations and task-specific guidance. */
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join,resolve,dirname,relative,sep} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import ts from 'typescript';
import {inventory,compareDeclarations} from './sdk-capability-catalog.mjs';

const root=resolve(dirname(fileURLToPath(import.meta.url)),'..'),base='d3f4c152a33d0cc3f6a97a3466d2427e96b2683c',coreDir='.agents/skills/domain-harness-spec',r4='docs/product/v0.11.11/r4';
const read=p=>readFileSync(join(root,p),'utf8'),json=p=>JSON.parse(read(p)),mode=process.argv[2];
assert(['--write','--check'].includes(mode));
const baseline=json(r4+'/component-skill-baseline.json'),guide=new Map(read(r4+'/z02/component-guidance.tsv').trim().split('\n').map(line=>{const [name,...parts]=line.split('|');assert.equal(parts.length,4,name);assert(parts.every(x=>x.trim()));return [name,parts];}));
assert.equal(guide.size,115);
const core=inventory(),coreDecl=inventory(join(root,'packages/domain-harness/dist/index.d.ts'),{requireTags:false});
compareDeclarations(core,coreDecl);
const by=new Map(core.filter(x=>x.form!=='type').map(r=>[r.name,{...r,package:'@kaicreator/domain-harness',decl:'dist/'+r.file}]));
const ext=json('docs/engineering/DomainHarness_EXT_CAPABILITIES.json');
const normalize=x=>x.replace(/\s+/gu,' ').trim(),flag=ts.TypeFormatFlags.NoTruncation|ts.TypeFormatFlags.UseAliasDefinedOutsideCurrentScope;
const visible=d=>!(ts.getCombinedModifierFlags(d)&(ts.ModifierFlags.Private|ts.ModifierFlags.Protected))&&!(d.name&&ts.isPrivateIdentifier(d.name));
const paths=ext.packages.map(p=>p.skill.replace('/SKILL.md','/dist/index.d.ts')).map(p=>join(root,p));
const program=ts.createProgram(paths,{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.NodeNext,moduleResolution:ts.ModuleResolutionKind.NodeNext,skipLibCheck:true,noEmit:true});
const checker=program.getTypeChecker(),sigs=t=>t.getCallSignatures().map(s=>normalize(checker.signatureToString(s,undefined,flag)));
for(const [i,p] of ext.packages.entries()){
 const module=checker.getSymbolAtLocation(program.getSourceFile(paths[i]));
 const expected=p.exports.filter(x=>['function','class','value'].includes(x.kind));
 const real=checker.getExportsOfModule(module).map(a=>({a,s:a.flags&ts.SymbolFlags.Alias?checker.getAliasedSymbol(a):a})).filter(x=>!!(x.s.flags&ts.SymbolFlags.Value));
 assert.deepEqual(real.map(x=>x.a.name).sort(),expected.map(x=>x.name).sort());
 for(const {a,s} of real){
  const d=s.valueDeclaration??s.declarations?.[0],t=checker.getTypeOfSymbolAtLocation(s,d),isClass=!!(s.flags&ts.SymbolFlags.Class);
  const type=checker.getDeclaredTypeOfSymbol(s),owned=d=>d.getSourceFile().fileName.startsWith(dirname(paths[i])+sep)&&visible(d);
  const members=(type,scope)=>checker.getPropertiesOfType(type).filter(x=>x.name!=='prototype'&&x.declarations?.some(owned)).map(x=>{
    const decl=x.declarations.find(owned),mt=checker.getTypeOfSymbolAtLocation(x,decl);
    return {name:decl.name&&ts.isComputedPropertyName(decl.name)?decl.name.getText():x.name,scope,signature:normalize(checker.typeToString(mt,decl,flag)),calls:sigs(mt),constructors:[]};
  }).sort((a,b)=>a.name.localeCompare(b.name,'en'));
  const cs=t.getConstructSignatures().map(x=>normalize(checker.signatureToString(x,undefined,flag)));
  const row={name:a.name,package:p.package,form:isClass?'class':'function',kind:isClass?'class':'function',access:isClass?(cs.length?'public':'factory'):undefined,decl:'dist/'+relative(dirname(paths[i]),d.getSourceFile().fileName).split(sep).join('/'),signatures:isClass?cs:sigs(t),members:isClass?[...members(type,'instance'),...members(t,'static')]:[]};
  assert(row.signatures.length||row.form==='class','CALLABLE_SIGNATURE_MISSING '+a.name);
  assert(!by.has(a.name));by.set(a.name,row);
 }
}
assert.equal(by.size,115);
const witnesses=json(r4+'/z02/witness-index.json');
assert.equal(Object.keys(witnesses).length,115);
const witness=name=>{const w=witnesses[name];assert(w&&w.path&&w.line>0&&/^[a-f0-9]{64}$/.test(w.sha256));if(w.local)assert.equal(createHash('sha256').update(readFileSync(join(root,w.path))).digest('hex'),w.sha256,'STALE_LOCAL_WITNESS '+name);return w;};
const hash=b=>createHash('sha256').update(b).digest('hex'),output=new Map(),links=[],entries=[];
const tick=String.fromCharCode(96),q=s=>tick+s.replaceAll(tick,'\\'+tick)+tick,fence=tick.repeat(3);
for(const e of baseline.entries){
 const row=by.get(e.symbol),g=guide.get(e.symbol);assert(row&&g&&row.package===e.package);
 const [purpose,steps,boundary,alternative]=g;assert(by.has(alternative),alternative);
 const alt=baseline.entries.find(x=>x.symbol===alternative),w=witness(e.symbol),isCore=e.package==='@kaicreator/domain-harness';
 const title=e.symbol,access=row.access??'function';
 const acquisition=access==='public'?'公开构造器，按下列签名传参。':access==='abstract'?'抽象合同：继承并实现，不直接 new。':access==='borrowed'?'仅从真实 Workflow 回调借用，不能自行 new。':access==='factory'?'仅通过真实 factory 或拥有者获得，不直接 new。':'从包根导入并直接调用，不构造类。';
 const signatures=(['abstract','borrowed','factory'].includes(access)?[]:row.signatures).map(s=>'- '+q(s)).join('\n');
 const members=row.members.map(m=>'- '+q((m.scope==='static'?'static ':'')+m.name)+' — '+q(m.signature??m.calls.join(' / '))+(m.calls.length?'；调用：'+m.calls.map(q).join(' / '):'')+(m.constructors?.length?'；构造：'+m.constructors.map(q).join(' / '):'')).join('\n');
 const packRoot=isCore?coreDir:dirname(dirname(dirname(e.sourcePath)));
 const ref=isCore?'[完整签名及合同类型](../../capabilities.md#'+title.toLowerCase()+')':'[包级说明及示例](../../README.md)';
 const family=isCore?'[场景指南](../../capabilities/'+row.family+'.md)':'[包级导航](../../SKILL.md)';
 const witnessText=w.local?(isCore?'[实际示例源](../../examples/'+w.path.split('/').at(-1)+')':'[可运行包内示例](../examples/'+w.path.split('/').at(-1)+')')+'，第 '+w.line+' 行。'+(w.sourceHead?'既有示例，非本轮重复执行。':'本轮实际验证的有限技术示例，不是模型质量或远程授权证据。'):'[实际消费者/测试源](https://github.com/kaicreator-mm/domain-harness/blob/'+w.sourceHead+'/'+w.path+'#L'+w.line+')。沿该用例查看后续实际调用及断言；此为历史源码见证，不代表本次重跑。';
 const body=['---','name: '+e.skillId,'description: '+JSON.stringify(purpose+'；'+title+'，'+e.package+' 0.11.11。'),'---','','# '+title,'','## 选择与边界',purpose+'。',boundary+'。','相近替代：'+q(alternative)+'（'+alt.package+'）；按任务选择，不要仅按名称猜测 API。','','## 获取与调用','版本：0.11.11；Node >=22.12.0；公共包根导入。',fence+'ts','import { '+title+' } from "'+e.package+'";',fence,acquisition,steps+'。','','## 实际声明与成员','安装包声明位置：'+q(row.decl)+'。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。',signatures||'无公开构造调用签名。',members||'无独立实例成员；使用上述调用合同。','','## 验证与组合','按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。',boundary+'。','组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。','','## 示例与参考',witnessText,ref+' · '+family,''].join('\n');
 output.set(e.sourcePath,body);entries.push({...e,status:'DELIVERED_SOURCE_SKILL',kind:row.kind,access,description:purpose,alternative:alt.skillId,declaration:row.decl,signatureCount:row.signatures.length,memberCount:row.members.length,members:row.members.map(m=>({name:m.name,scope:m.scope})),witness:w,sha256:hash(body)});
 links.push({e,row,packRoot,purpose});
}
const groups=new Map();
for(const x of links){const key=x.packRoot;if(!groups.has(key))groups.set(key,[]);groups.get(key).push(x);}
for(const [pack,rows] of groups){
 const isCore=pack===coreDir,folder=isCore?'references/components':'skills';
 const index=rows.map(({e,purpose})=>({skillId:e.skillId,package:e.package,symbol:e.symbol,description:purpose,path:e.sourcePath.slice(pack.length+1)}));
 const content=['# Component Skills','', '先根据真实任务选择组件，只加载相关叶 Skill。签名/权限以实际安装版本为准；不可用组件应显式安装或选择替代。','','| 组件 | 用途 | Skill |','| --- | --- | --- |',...index.map(x=>'| '+x.symbol+' | '+x.description+' | [读取]('+x.path.slice(folder.length+1)+') |'),''].join('\n');
 output.set(pack+'/'+folder+'/README.md',content);
 output.set(pack+'/'+folder+'/index.json',JSON.stringify({schema:'dh-component-skills/v1',version:'0.11.11',package:rows[0].e.package,entries:index},null,2)+'\n');
 const router=pack+'/SKILL.md',old=read(router),marker='<!-- DH_R4_COMPONENT_SKILL_INDEX -->';
 const prefix=old.includes(marker)?old.split(marker)[0].trimEnd():old.trimEnd();
 output.set(router,prefix+'\n\n'+marker+'\n## 组件级 Skill（0.11.11）\n\n[按组件选择使用指南]('+folder+'/README.md) · [机器可读索引]('+folder+'/index.json)。优先加载任务所需叶文件；不一次加载全部 Skill。每个叶包含真实获取、调用、边界、实际声明、成员和示例来源。\n');
 if(!isCore){const file=pack+'/package.json',p=json(file);if(!p.files.includes('skills'))p.files.push('skills');output.set(file,JSON.stringify(p,null,2)+'\n');}
}
const index={schema:'dh-r4-component-skills/v1',version:'0.11.11',baselineHead:base,counts:{packages:groups.size,core:49,ext:66,total:entries.length,publicMembers:entries.reduce((n,e)=>n+e.memberCount,0),sourceWitnesses:entries.filter(e=>e.witness).length},entries};
output.set(r4+'/z02/component-skill-index.json',JSON.stringify(index,null,2)+'\n');
assert.equal(groups.size,13);assert.equal(entries.length,115);
for(const [p,s] of output){const dest=join(root,p);if(mode==='--write'){mkdirSync(dirname(dest),{recursive:true});writeFileSync(dest,s);}else assert.equal(read(p),s,'STALE_SKILL '+p);}
console.log(JSON.stringify({status:'COMPONENT_SKILLS_'+mode.slice(2).toUpperCase()+'_PASS',...index.counts,missingWitness:entries.filter(e=>!e.witness).map(e=>e.symbol),files:output.size}));
