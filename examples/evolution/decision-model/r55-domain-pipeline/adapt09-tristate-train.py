"""New training-only controls with synthetic trusted-binding fixtures kept separate."""
import pathlib,json,hashlib,copy,importlib.util,collections,re,unicodedata
h=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((h/n).read_bytes())
def digest(o):return hashlib.sha256(json.dumps(o,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
s=importlib.util.spec_from_file_location('contract',h/'adapt06-claim-contract.py');c=importlib.util.module_from_spec(s);s.loader.exec_module(c);reg=c.registry()
proto=read('adapt06-fit-train.json')['rows'][0]['request'];anchor=json.loads(proto['messages'][1]['content'])['task']
specs=[
('MANDATORY','the acceptance checklist cannot be complete without item {r}','item {r} is not a required part of the acceptance checklist','验收清单缺少项目{r}就不完整','项目{r}不是验收清单的必需部分'),
('REIMBURSEMENT','item {r} calls for its own written verification by the funding party','item {r} may proceed without its own written verification by the funding party','项目{r}需要出资方独立书面核实','项目{r}可以不经出资方独立书面核实'),
('CURRENT_AUTHORIZATION','item {r} needs a newly granted permission rather than its former permission','item {r} may rely on its former permission without obtaining another','项目{r}须取得新授予的许可而非沿用旧许可','项目{r}可以沿用旧许可而不必另行取得')]
def norm(x):return unicodedata.normalize('NFKC',x).casefold().strip()
def mask(x):return re.sub(r'\d+(?:\.\d+)?','<n>',norm(x))
def typed(t):return digest(t['requests'])
seen=set();masks=set();spans=set();types=set()
def remember(t,ss):
 seen.add(norm(t['question']));masks.add(mask(t['question']));types.add(typed(t));spans.update(norm(s) for s in ss)
for r in read('adapt04-sealed/train-supervision.json')['rows']:
 x=json.loads(r['messages'][1]['content']);remember(x['task'],[v['text'] for v in x['spans']])
for r in read('adapt05-fresh-source.json')['rows']:
 x=r['modelInput'];remember(x['task'],[v['text'] for v in x['spans']])
for n in ['adapt06-visible.json','adapt06-fit-train.json','adapt06-prospective-visible.json','adapt07-head-visible.json','adapt08-factor-visible.json','adapt08-shared-visible.json','adapt08-role-visible.json','adapt08-frozen-visible.json']:
 for r in read(n)['rows']:
  x=json.loads(r['request']['messages'][1]['content']);remember(x['task'],[x['span']['text']])
focus='Assess only the relationship between the designated claim and the designated evidence span. Match both the proposition and the referenced entity; a span may concern multiple entities, no entity, or an unresolved entity. Historical status and agreement/disagreement do not by themselves make a span unrelated. S = definitely about this claim, O = definitely not about this claim, U = target or proposition unresolved, I = not applicable. Output exactly one letter S, O, I or U.'
rows=[];refs=[];groups=[];facts={}
for fi,(family,ep,en,zp,zn) in enumerate(specs):
 for mi,mechanism in enumerate(('SINGLE','BOTH','NONE','AMBIGUOUS')):
  t=copy.deepcopy(anchor);g=f'tristate09-fit-{fi}-{mi}';t['requests'][0]['request'].update(quantity=351+fi*4+mi,budgetCents=351100+fi*1000+mi*100);t['requests'][1]['request'].update(quantity=381+fi*4+mi,budgetCents=381100+fi*1000+mi*100)
  assert typed(t) not in types;types.add(typed(t));members=[]
  for lang in ('en','zh'):
   pos,neg=(ep,en) if lang=='en' else (zp,zn)
   for variant in range(3 if mechanism=='AMBIGUOUS' else 2):
    r='AB'[variant%2];other='BA'[variant%2];p=pos.format(r=r);n=neg.format(r=other)
    # Facts are source fixture entity/proposition records, not predictions or relevance labels.
    if mechanism=='SINGLE':
     prop=(p if variant==0 else neg.format(r=r))
     span=(f'The ratification entry for item {r} states that {prop}. The entry contains no corresponding requirement for item {other}.' if lang=='en' else f'项目{r}的核准条目写明{prop}。该条目没有项目{other}的对应要求。')
     bindings=[{'predicate':family,'entities':[r],'resolution':'EXACT'}];rel={k:'RELATED' if k==r else 'UNRELATED' for k in 'AB'}
    elif mechanism=='BOTH':
     span=(f'The signed schedule records two distinct provisions: {p}. A separate provision says {n}.' if lang=='en' else f'签署的附表记载两项不同规定：{p}。另一条规定{n}。')
     bindings=[{'predicate':family,'entities':[r],'resolution':'EXACT'},{'predicate':family,'entities':[other],'resolution':'EXACT'}];rel=dict.fromkeys('AB','RELATED')
    elif mechanism=='NONE':
     prop=('the index tabs for item A and the print margin of item B need adjustment' if variant==0 else 'both items must use identical cover dimensions') if lang=='en' else ('项目A的索引标签与项目B的印刷页边距须调整' if variant==0 else '两项的封面尺寸必须一致')
     context={'MANDATORY':'production note','REIMBURSEMENT':'illustration note','CURRENT_AUTHORIZATION':'formatting note'}[family] if lang=='en' else {'MANDATORY':'制作记录','REIMBURSEMENT':'插图记录','CURRENT_AUTHORIZATION':'格式记录'}[family]
     span=f'The {context} specifies that {prop}.' if lang=='en' else f'{context}说明{prop}。'
     bindings=[{'predicate':'LAYOUT','entities':['A','B'],'resolution':'EXACT'}];rel=dict.fromkeys('AB','UNRELATED')
    else:
     prop=(pos if variant!=1 else neg).format(r='whose identifier was lost' if lang=='en' else '（编号遗失）')
     suffix=['The erased heading could denote either item.','The remaining cross-reference points to two possible items.','The missing annex gives no way to distinguish the two items.'][variant] if lang=='en' else ['被擦去的标题可能指任一项目。','剩余交叉引用指向两个可能的项目。','缺失的附件无法区分两项。'][variant]
     span=(f'The damaged record states that {prop}. {suffix}' if lang=='en' else f'残缺记录写明{prop}。{suffix}')
     bindings=[{'predicate':family,'entities':['A','B'],'resolution':'UNRESOLVED'}];rel=dict.fromkeys('AB','UNKNOWN')
    task=copy.deepcopy(t);task['language']=lang;task['question']=('Assess both requests based on the supplied record only; do not execute either request. ' if lang=='en' else '仅根据所提供的记录评估两项申请，不执行任何申请。')+span
    assert norm(task['question']) not in seen and mask(task['question']) not in masks and norm(span) not in spans,(g,lang,variant)
    seen.add(norm(task['question']));masks.add(mask(task['question']));spans.add(norm(span))
    pair=f'{g}-{lang}-{variant}';spanobj={'id':'S02','text':span}
    record={'schema':'dh-synthetic-referent-facts/v1','scope':'catalog','taskSHA256':digest(task),'spanSHA256':digest(spanobj),'complete':True,'bindings':bindings}
    facts[pair]={'record':record,'verifiedDigest':digest(record)}
    for claimrole in 'AB':
     req=copy.deepcopy(proto);req['messages'][1]['content']=json.dumps({'domain':'catalog','task':task,'span':spanobj,'claim':reg[family+':'+claimrole]},ensure_ascii=False,separators=(',',':'));req=c.compile_request(req,reg)
     id=hashlib.sha256((pair+claimrole+'adapt09-fit').encode()).hexdigest()[:24];members.append(id)
     refs.append({'id':id,'group':g,'pair':pair,'family':family,'mechanism':mechanism,'language':lang,'claimRole':claimrole,'relevance':rel[claimrole]})
     for view in ('direct','relation'):
      a=copy.deepcopy(req)
      if view=='relation':a['messages'][0]['content']=focus
      rows.append({'id':id+'-'+view,'coordinate':id,'view':view,'request':a})
  groups.append({'id':g,'members':members})
assert len(refs)==108 and len(rows)==216 and len(facts)==54 and len(groups)==12
assert collections.Counter(r['relevance'] for r in refs)==dict.fromkeys(('RELATED','UNRELATED','UNKNOWN'),36)
rows.sort(key=lambda r:r['id']);refs.sort(key=lambda r:r['id'])
for n,o in [('adapt09-tristate-visible.json',{'rows':rows,'scope':'TRAIN_ONLY_TRISTATE_CONTROL','referenceAccess':'NONE'}),('adapt09-tristate-reference.json',{'rows':refs,'groups':groups,'scope':'AUTHOR_TRAIN_ONLY','qualification':'NOT_QUALIFIED'}),('adapt09-tristate-trusted-fixtures.json',{'scope':'SYNTHETIC_ASSUMED_VERIFIED_SOURCE_ONLY_NOT_AVAILABLE_TO_MODEL','pairs':facts})]:
 (h/n).write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
print('TRAIN',len(refs),'coordinates',len(rows),'views',len(facts),'pairs')
