// Generate or verify construction Skills from exact R4 component inventory.
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {dirname,join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
const dir=dirname(fileURLToPath(import.meta.url)),root=resolve(dir,'../..'),base='5406e32195e79971100d77eb7d1e1fdfdfe8c7d8';
const json=p=>JSON.parse(readFileSync(p,'utf8'));
const guidance=json(join(dir,'construction-guidance.json'));
const components=json(join(root,'docs/product/v0.11.11/r4/z02/component-skill-index.json'));
const by=new Map(components.entries.map(x=>[x.symbol,x]));
const ids=new Set(guidance.map(x=>x.id)),mode=process.argv[2];
assert.equal(by.size,115);assert.equal(ids.size,10);assert(['--write','--check'].includes(mode));
const files=new Map(),entries=[],q=s=>String.fromCharCode(96)+s+String.fromCharCode(96),hash=b=>createHash('sha256').update(b).digest('hex');
for(const g of guidance){
 assert(g.steps.length>=4&&g.next.every(x=>ids.has(x))&&g.refs.length>=4);
 const refs=g.refs.map(symbol=>{
  const e=by.get(symbol);assert(e,symbol);
  return {symbol,package:e.package,skillId:e.skillId,installedPath:e.installedPath,sha256:e.sha256};
 });
 // Witness may be outside a sparse checkout; exact pinned witness digest is recorded separately.
 const ref='https://github.com/kaicreator-mm/domain-harness/blob/'+base+'/'+g.witness;
 const body=['---','name: '+g.id,'description: '+JSON.stringify(g.trigger),'---','','# '+g.title,'','## 适用条件',g.trigger,'','## 输入',g.inputs,'','## 交付物',g.output,'','## 实施步骤',...g.steps.map((x,i)=>(i+1)+'. '+x),'','## 组件选择（按需读取，不是强制依赖）','先使用 '+q('resolve.mjs')+' 对实际安装项目核验选定叶文件；缺少可选包则选择适当替代或显式安装，不自动补权限。','| 公开组件 | 软件包 | Skill ID |','| --- | --- | --- |',...refs.map(x=>'| '+q(x.symbol)+' | '+q(x.package)+' | '+q(x.skillId)+' |'),'','## 验证与停止条件',g.verify,'','## 反例与恢复',g.avoid,'若不满足输入合同或权限，停止相关效果并保留真实结果；修复后只重跑受影响范围。','','## 实际示例','[精确版本现有示例]('+ref+')。该链接是历史已验证的代码或指南入口，不表示本建设 Skill 本身已由 LLM 自主执行。使用 A01 安装包，在独立项目中运行对应示例及测试；不能用复制示例代替真实业务输入。','','## 后续 Skill',...g.next.map(x=>'- ['+x+'](../'+x+'/SKILL.md)'),''].join('\n');
 files.set(g.id+'/SKILL.md',body);
 entries.push({id:g.id,title:g.title,intent:g.intent,trigger:g.trigger,path:g.id+'/SKILL.md',sha256:hash(body),components:refs,witness:{head:base,path:g.witness},next:g.next});
}
const index={schema:'dh-v01111-construction-skills/v1',version:'0.11.11',componentBaseline:base,componentUniverse:115,entries};
files.set('index.json',JSON.stringify(index,null,2)+'\n');
const rootGuide=['---','name: domain-harness-construction','description: "从实际领域需求建设、接入、验证和进化 Domain Harness 0.11.11。"','---','','# Domain Harness 建设级导航','','先明确需求和已有真实入口。先用一个可验证的任务闭环，再按缺口选择工具/模型。构建 Skill 只指导工程过程，不增加 SDK API，不授予运行外部效果的权限。','','| 阶段 | 读取 |','| --- | --- |',...entries.map(x=>'| '+x.title+' | ['+x.id+']('+x.path+') |'),'','## 选择和验证','新项目从 domain-analysis 开始；已有项目从 legacy-integration 开始。然后按 domain-architecture、component-selection 选择最小结构。根据实际任务选择 element/workflow/knowledge/model，最后 domain-testing；只有实际反馈缺口才 domain-evolution。不要将十份建设指南或115份叶 Skill 一次加载。','','使用 A01 安装指南（../distribution/README.md）。例如，在已安装项目执行：',q('node /path/to/consumer-kit/skills/resolve.mjs /path/to/app workflow-development --component StandardWorkflowSession --read'),'查询实际安装的单个叶 Skill。无 --component 时只列推荐组件状态，不输出叶正文。未安装包返回 PACKAGE_UNAVAILABLE，不自动安装；版本、文件摘要或路径不一致停止。','','现有 SDK 文件返回 kind SUCCEEDED、Workflow status COMPLETE、Durable kind accepted；保留独立结果合同。R4 实际示例见 index.json 精确 source refs。不要猜测 API，不深导入，不改变 SDK 包版本，不把演示当生产验证。',''].join('\n');
files.set('SKILL.md',rootGuide);
files.set('AGENTS.md',['# Domain project agent instructions','','在领域项目根 AGENTS.md 引用本目录的 SKILL.md（使用实际复制或固定 checkout 路径）。从一个真实任务及可执行验收开始。读取单个建设级 Skill，再定位实际已安装的组件 Skill；不要全量加载。','','1. 新项目先 domain-analysis；已有项目先 legacy-integration。','2. 使用 A01 精确锁定分发；独立项目持有业务合同及授权。','3. 读实际公开声明及叶 Skill；组件选择不等于授权；模型是辅助，强确定性基线优先。','4. 运行真实测试，记录每次尝试、结果、证据及失败；保持 UNKNOWN/REJECT/ASK/WAIT/FAILED。','5. 有实际验证反馈才派生/采用，保留独立守卫及回滚。','','如缺少真实源、依赖、权限或可执行环境，明确停止或缩小范围。不编造完成证据。',''].join('\n'));
for(const [p,s] of files){const path=join(dir,p);if(mode==='--write'){mkdirSync(dirname(path),{recursive:true});writeFileSync(path,s);}else assert.equal(readFileSync(path,'utf8'),s,'STALE_CONSTRUCTION_SKILL '+p);}
console.log(JSON.stringify({status:'CONSTRUCTION_SKILLS_'+mode.slice(2).toUpperCase()+'_PASS',skills:entries.length,componentLinks:entries.reduce((n,x)=>n+x.components.length,0),distinctComponents:new Set(entries.flatMap(x=>x.components.map(c=>c.skillId))).size}));
