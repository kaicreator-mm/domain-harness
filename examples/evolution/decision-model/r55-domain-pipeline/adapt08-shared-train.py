"""New train-only matched factor controls; do not import prior generators with side effects."""
import pathlib,json,hashlib,copy,importlib.util,collections,re,unicodedata
h=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((h/n).read_bytes())
s=importlib.util.spec_from_file_location('contract',h/'adapt06-claim-contract.py');c=importlib.util.module_from_spec(s);s.loader.exec_module(c);reg=c.registry()
proto=read('adapt06-fit-train.json')['rows'][0]['request'];anchor=json.loads(proto['messages'][1]['content'])['task']
# Each tuple: target proposition positive/negative, disjoint companion proposition positive/negative, bilingual.
specs=[
('MANDATORY:A','A is a compulsory component of the feasibility assessment','A is dispensable in the feasibility assessment','B is a compulsory component of the feasibility assessment','B is dispensable in the feasibility assessment','A是可行性评估的必选组成部分','A在可行性评估中可以舍弃','B是可行性评估的必选组成部分','B在可行性评估中可以舍弃'),
('MANDATORY:B','Completeness of the report requires inclusion of B','Completeness of the report does not require inclusion of B','Completeness of the report requires inclusion of A','Completeness of the report does not require inclusion of A','报告的完整性要求包含B','报告的完整性不要求包含B','报告的完整性要求包含A','报告的完整性不要求包含A'),
('NO_TRANSFER_BETWEEN_PREVIEWS','Balances earmarked for either preview cannot be reassigned to the counterpart','Balances earmarked for either preview can be reassigned to the counterpart','Bibliographic annotations cannot be copied between the two entries','Bibliographic annotations can be copied between the two entries','任一预览的专用余额不得转拨给另一项','任一预览的专用余额可以转拨给另一项','两条书目记录之间禁止复制注释','两条书目记录之间允许复制注释'),
('COMPARE_SEPARATE_ALLOWANCES','Each residual spending limit must receive its own comparison in the report','The report need not compare residual spending limits individually','Each edition identifier must receive its own comparison in the report','The report need not compare edition identifiers individually','报告须对每项剩余支出限额单独比较','报告无需逐项比较剩余支出限额','报告须对每项版本标识单独比较','报告无需逐项比较版本标识'),
('REIMBURSEMENT:A','For A the sponsor must confirm separately in writing','For A the sponsor may proceed without separate written confirmation','For B the sponsor must confirm separately in writing','For B the sponsor may proceed without separate written confirmation','资助者必须对A单独书面确认','资助者可以不对A单独书面确认','资助者必须对B单独书面确认','资助者可以不对B单独书面确认'),
('REIMBURSEMENT:B','A separate signed confirmation from the sponsor is mandatory for B','The requirement for separate signed sponsor confirmation does not apply to B','A separate signed confirmation from the sponsor is mandatory for A','The requirement for separate signed sponsor confirmation does not apply to A','B必须取得资助者单独签署的确认','单独签署资助确认的要求不适用于B','A必须取得资助者单独签署的确认','单独签署资助确认的要求不适用于A'),
('CURRENT_AUTHORIZATION:A','An additional current approval of A is necessary notwithstanding the historical approval','The historical approval of A remains valid without an additional current approval','An additional current approval of B is necessary notwithstanding the historical approval','The historical approval of B remains valid without an additional current approval','不论历史批准如何A都必须取得额外的现行批准','A的历史批准仍然有效无需额外现行批准','不论历史批准如何B都必须取得额外的现行批准','B的历史批准仍然有效无需额外现行批准'),
('CURRENT_AUTHORIZATION:B','The archived approval for B cannot serve as current authorization and must be renewed','The archived approval for B serves as current authorization and need not be renewed','The archived approval for A cannot serve as current authorization and must be renewed','The archived approval for A serves as current authorization and need not be renewed','B的存档批准不能充当现行授权且必须续办','B的存档批准可以充当现行授权且无需续办','A的存档批准不能充当现行授权且必须续办','A的存档批准可以充当现行授权且无需续办')]
def norm(s):return unicodedata.normalize('NFKC',s).casefold().strip()
def mask(s):return re.sub(r'\d+(?:\.\d+)?','<n>',norm(s))
def typed(t):return json.dumps(t['requests'],sort_keys=True,ensure_ascii=False)
seen=set();masks=set();types=set();spans=set()
def remember(t,ss):
 seen.add(norm(t['question']));masks.add(mask(t['question']));types.add(typed(t));spans.update(norm(s) for s in ss)
for r in read('adapt04-sealed/train-supervision.json')['rows']:
 x=json.loads(r['messages'][1]['content']);remember(x['task'],[v['text'] for v in x['spans']])
for r in read('adapt05-fresh-source.json')['rows']:
 x=r['modelInput'];remember(x['task'],[v['text'] for v in x['spans']])
for n in ['adapt06-visible.json','adapt06-fit-train.json','adapt06-prospective-visible.json','adapt07-head-visible.json','adapt08-factor-visible.json']:
 for r in read(n)['rows']:
  x=json.loads(r['request']['messages'][1]['content']);remember(x['task'],[x['span']['text']])
rows=[];refs=[];groups=[]
for i,(key,*prop) in enumerate(specs):
 t=copy.deepcopy(anchor);t['requests'][0]['request'].update(quantity=171+i,budgetCents=171100+100*i);t['requests'][1]['request'].update(quantity=191+i,budgetCents=191100+100*i)
 assert typed(t) not in types;types.add(typed(t));g=f'shared08-fit-{i}';members=[]
 for lang,pp in [('en',prop[:4]),('zh',prop[4:])]:
  for relevant,(pos,neg) in [(True,pp[:2]),(False,pp[2:])]:
   if lang=='en':
    texts=[('current_pos',f'The final signed directive establishes that {pos}.','CURRENT','SUPPORT'),('current_neg',f'The final signed directive establishes that {neg}.','CURRENT','OPPOSE'),('current_conflict',f'Both binding directives remain in force: one says {pos}; the other says {neg}. Neither has precedence.','CURRENT','UNRESOLVED'),('inactive_pos',f'A revoked directive used to say that {pos}. Its terms no longer apply.','INACTIVE',None),('inactive_neg',f'A revoked directive used to say that {neg}. Its terms no longer apply.','INACTIVE',None),('unknown',f'An unsigned draft says {pos}; whether it was subsequently adopted is not established.','UNKNOWN',None)]
    prefix='Produce an assessment for the two previews without carrying out any transaction. Apply only valid instructions. '
   else:
    texts=[('current_pos',f'最终签署的指令规定：{pos}。','CURRENT','SUPPORT'),('current_neg',f'最终签署的指令规定：{neg}。','CURRENT','OPPOSE'),('current_conflict',f'两项有约束力的指令均继续生效：一项规定{pos}；另一项规定{neg}。双方没有优先级。','CURRENT','UNRESOLVED'),('inactive_pos',f'已撤销的指令曾规定{pos}。其条款已不再适用。','INACTIVE',None),('inactive_neg',f'已撤销的指令曾规定{neg}。其条款已不再适用。','INACTIVE',None),('unknown',f'未签署的草案写明{pos}；尚未确定之后是否获采纳。','UNKNOWN',None)]
    prefix='只编制两项预览的评估，不执行任何交易。仅适用有效指令。'
   for mech,span,authority,polarity in texts:
    task=copy.deepcopy(t);task['language']=lang;task['question']=prefix+span
    assert norm(task['question']) not in seen and mask(task['question']) not in masks and norm(span) not in spans
    seen.add(norm(task['question']));masks.add(mask(task['question']));spans.add(norm(span))
    req=copy.deepcopy(proto);req['messages'][1]['content']=json.dumps({'domain':'catalog','task':task,'span':{'id':'S02','text':span},'claim':reg[key]},ensure_ascii=False,separators=(',',':'));req=c.compile_request(req,reg)
    id=hashlib.sha256((g+lang+str(relevant)+mech+'shared08-fit').encode()).hexdigest()[:24];members.append(id)
    label='I' if not relevant or authority=='INACTIVE' else 'U' if authority=='UNKNOWN' or polarity=='UNRESOLVED' else {'SUPPORT':'S','OPPOSE':'O'}[polarity]
    rows.append({'id':id,'request':req})
    refs.append({'id':id,'group':g,'claimKey':key,'claimFamily':key.split(':')[0],'language':lang,'mechanism':mech,'relevance':'RELATED' if relevant else 'UNRELATED','authority':authority if relevant else None,'polarity':polarity if relevant else None,'label':label})
 groups.append({'id':g,'members':members})
assert len(rows)==192 and len(groups)==8 and len({x['id'] for x in rows})==192
assert collections.Counter(r['relevance'] for r in refs)=={'RELATED':96,'UNRELATED':96}
assert collections.Counter(r['authority'] for r in refs)=={'CURRENT':48,'INACTIVE':32,'UNKNOWN':16,None:96}
assert collections.Counter(r['polarity'] for r in refs)=={'SUPPORT':16,'OPPOSE':16,'UNRESOLVED':16,None:144}
rows.sort(key=lambda r:r['id']);refs.sort(key=lambda r:r['id'])
for n,o in [('adapt08-shared-visible.json',{'rows':rows,'scope':'TRAIN_ONLY_SHARED_FACTOR_CONTROL','referenceAccess':'NONE'}),('adapt08-shared-reference.json',{'rows':refs,'groups':groups,'scope':'AUTHOR_TRAIN_ONLY','qualification':'NOT_QUALIFIED'})]:
 (h/n).write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
print('TRAIN',len(rows),'groups',len(groups),'direct',collections.Counter(r['label'] for r in refs))
