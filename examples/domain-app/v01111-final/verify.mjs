import assert from 'node:assert/strict';
import {realpathSync} from 'node:fs';
import {resolve,sep} from 'node:path';
import {discover,lookupComponent} from './lookup.mjs';
import {verifySdkOnly} from './sdk-only.mjs';
const sdk='@kaicreator/domain-harness',model='@kaicreator/dh-ext-model',consumer=realpathSync(process.cwd());
const cases=[
 ['解析 JSON 或 YAML 的结构化文本','structured-data','readJson'],
 ['SQLite 关系库的有界查询','bounded-query','SQLiteDatabaseElement'],
 ['构造工作流与澄清','workflow-interaction','bindWorkflowFunction'],
 ['持久记忆与暂停恢复','durable-memory','WorkflowMemoryElement'],
 ['通过 CLI 或 HTTP 访问可信工具','cli-http','HttpElement'],
 ['为实际运行做证据溯源','evidence','SourceEvidenceElement'],
 ['资源调度的确定性求解','deterministic-solver','solveResourceSchedule'],
 ['选择专项模型并执行自适应模型','adaptive-model','executeAdaptivePlan'],
 ['领域派生与训练配方','derivation','pinAdaptiveDerivation'],
 ['候选资产采用与回滚','lifecycle','CandidateAssetElement']
];
const only=process.argv.includes('--sdk-only'),app=await verifySdkOnly();
const checkFound=x=>{assert.equal(x.status,'FOUND');assert(x.path.startsWith(consumer+sep+'node_modules'+sep),'WORKSPACE_FALLBACK');assert(x.text.includes('## 实际声明与成员'));return {symbol:x.symbol,skillId:x.skillId,package:x.package,path:x.path.slice(consumer.length+1)};};
if(only){
 const r=discover(cases[7][0]);assert.equal(r.status,'PARTIAL');assert(r.components.every(x=>x.status==='PACKAGE_UNAVAILABLE'));
 assert.equal(lookupComponent(model,'createLinearModelElement').status,'PACKAGE_UNAVAILABLE');
 assert.equal(lookupComponent(sdk,'readJson').status,'FOUND');
 console.log(JSON.stringify({status:'SDK_ONLY_CONSUMER_PASS',app,unavailableOptional:'PACKAGE_UNAVAILABLE',optionalImported:false},null,2));
}else{
 const routing=cases.map(([query,intent,expected])=>{const r=discover(query);assert.equal(r.status,'FOUND',query);assert.equal(r.intent,intent);assert(r.components.some(x=>x.symbol===expected));return {query,intent,components:r.components.map(checkFound)};});
 const negatives=[['wrong package',lookupComponent(sdk,'createLinearModelElement').status,'UNKNOWN_COMPONENT'],['missing symbol',lookupComponent(model,'ImaginaryElement').status,'UNKNOWN_COMPONENT'],['unsupported package',lookupComponent('@kaicreator/imaginary','Foo').status,'UNKNOWN_COMPONENT'],['unknown task',discover('paint a landscape').status,'UNKNOWN_INTENT'],['mixed query',discover('JSON workflow').status,'AMBIGUOUS_INTENT']];
 for(const [name,actual,expected] of negatives)assert.equal(actual,expected,name);
 const {verifySolver}=await import('./solver.mjs'),{verifyAdaptive}=await import('./adaptive.mjs');
 const solver=await verifySolver(),adaptive=await verifyAdaptive(resolve(process.argv[2]));
 console.log(JSON.stringify({status:'Z04_INSTALLED_CONSUMER_PASS',routing,negativeLookup:negatives.map(([name,actual])=>({name,actual})),app,solver,adaptive,sourceFallback:false,llmBenchmark:false},null,2));
}
