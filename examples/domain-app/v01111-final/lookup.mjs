// Application-side documentation discovery; not a runtime tool registry or an LLM benchmark.
import {readFileSync,realpathSync,existsSync} from 'node:fs';
import {resolve,join,dirname,sep} from 'node:path';
import {fileURLToPath} from 'node:url';
const sdk='@kaicreator/domain-harness',ext=n=>'@kaicreator/dh-ext-'+n;
const target=(symbol,packageName=sdk)=>({symbol,package:packageName});
export const routes=[
 {id:'structured-data',match:/json|yaml|结构化文本/i,components:[target('readJson'),target('readYaml'),target('validateRecord',ext('data'))]},
 {id:'bounded-query',match:/sqlite|关系库|有界查询/i,components:[target('SQLiteDatabaseElement'),target('BoundedQueryElement')]},
 {id:'workflow-interaction',match:/workflow|工作流|澄清/i,components:[target('WorkflowElement'),target('StandardWorkflowSession'),target('bindWorkflowFunction'),target('InteractionElement')]},
 {id:'durable-memory',match:/durable|持久记忆|暂停恢复/i,components:[target('ClientWorkflowStoreElement'),target('DurableWorkflowElement'),target('WorkflowMemoryElement')]},
 {id:'cli-http',match:/cli|http|命令行/i,components:[target('CliElement'),target('HttpElement')]},
 {id:'evidence',match:/evidence|证据溯源|证据记录/i,components:[target('resolveEvidence'),target('SourceEvidenceElement',ext('evidence'))]},
 {id:'deterministic-solver',match:/schedule|调度|确定性求解/i,components:[target('solveResourceSchedule',ext('solver')),target('StandardWorkflowSession')]},
 {id:'adaptive-model',match:/adaptive|自适应模型|专项模型/i,components:[target('createLinearModelElement',ext('model')),target('createPolicyRole',ext('model')),target('selectAdaptivePlan',ext('model')),target('executeAdaptivePlan',ext('model'))]},
 {id:'derivation',match:/derivation|领域派生|训练配方/i,components:[target('pinAdaptiveFeedback',ext('model')),target('pinAdaptiveDerivation',ext('model'))]},
 {id:'lifecycle',match:/rollback|回滚|候选资产/i,components:[target('CandidateAssetElement',ext('asset')),target('pinAdaptiveFeedback',ext('model'))]}
];
const packages=[sdk,...['asset','data','document','evaluation','evidence','knowledge','media','model','network','rule','solver','text'].map(ext)];
function installed(pkg){
 if(!packages.includes(pkg))return null;
 let root;
 try{root=realpathSync(dirname(dirname(fileURLToPath(import.meta.resolve(pkg)))));}catch(e){if(e.code==='ERR_MODULE_NOT_FOUND')return null;throw e;}
 const manifest=JSON.parse(readFileSync(join(root,'package.json'),'utf8'));
 if(manifest.name!==pkg||manifest.version!=='0.11.11')throw Error('PACKAGE_IDENTITY_OR_VERSION');
 const dir=pkg===sdk?'skills/domain-harness-spec':'';
 const path=join(root,dir,pkg===sdk?'references/components/index.json':'skills/index.json');
 const index=JSON.parse(readFileSync(path,'utf8'));
 if(index.package!==pkg||index.version!=='0.11.11')throw Error('SKILL_INDEX_IDENTITY');
 return {root,dir,index};
}
export function lookupComponent(pkg,symbol){
 if(!packages.includes(pkg))return {status:'UNKNOWN_COMPONENT'};
 const p=installed(pkg);if(!p)return {status:'PACKAGE_UNAVAILABLE',package:pkg};
 const e=p.index.entries.find(x=>x.symbol===symbol);if(!e)return {status:'UNKNOWN_COMPONENT'};
 const path=realpathSync(resolve(p.root,p.dir,e.path));
 if(!path.startsWith(p.root+sep)||!existsSync(path))throw Error('SKILL_PATH');
 const text=readFileSync(path,'utf8');
 if(!text.startsWith('---\nname: '+e.skillId+'\n')||!text.includes('0.11.11'))throw Error('SKILL_IDENTITY');
 return {status:'FOUND',package:pkg,symbol,skillId:e.skillId,path,text};
}
export function discover(query){
 if(typeof query!=='string'||query.length>512)return {status:'UNKNOWN_INTENT'};
 const matches=routes.filter(x=>x.match.test(query));
 if(matches.length!==1)return {status:matches.length?'AMBIGUOUS_INTENT':'UNKNOWN_INTENT',matches:matches.map(x=>x.id)};
 const r=matches[0],components=r.components.map(x=>lookupComponent(x.package,x.symbol));
 return {status:components.every(x=>x.status==='FOUND')?'FOUND':'PARTIAL',intent:r.id,components};
}
