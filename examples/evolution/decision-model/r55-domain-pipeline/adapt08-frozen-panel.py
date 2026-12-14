"""New author prospective controls, after readout freeze; no scored panel reuse."""
import pathlib,json,hashlib,copy,importlib.util,collections,re,unicodedata
h=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((h/n).read_bytes())
s=importlib.util.spec_from_file_location('contract',h/'adapt06-claim-contract.py');c=importlib.util.module_from_spec(s);s.loader.exec_module(c);reg=c.registry()
proto=read('adapt06-fit-train.json')['rows'][0]['request'];anchor=json.loads(proto['messages'][1]['content'])['task']
# All positive/negative claims are explicit paraphrases; unresolved identity is not a binary relevance target.
specs=[
('MANDATORY','including preview {r} is a condition of accepting the review','the review is acceptable even if preview {r} is omitted','纳入预览{r}是接受审查结果的条件','即使省略预览{r}也可接受审查结果'),
('REIMBURSEMENT','a written confirmation dedicated to preview {r} must be supplied by its sponsor','the sponsor is exempt from supplying a separate written confirmation for preview {r}','资助者必须提供专用于预览{r}的书面确认','资助者免于提供预览{r}的单独书面确认'),
('CURRENT_AUTHORIZATION','a fresh authorization is compulsory for preview {r} even with its previous approval','the previous approval of preview {r} is sufficient without obtaining fresh authorization','即使预览{r}已有之前批准仍必须取得新授权','预览{r}之前的批准已足够而不必取得新授权')]
def norm(x):return unicodedata.normalize('NFKC',x).casefold().strip()
def mask(x):return re.sub(r'\d+(?:\.\d+)?','<n>',norm(x))
def typed(t):return json.dumps(t['requests'],sort_keys=True,ensure_ascii=False)
seen=set();masks=set();spans=set();types=set()
def remember(t,ss):
 seen.add(norm(t['question']));masks.add(mask(t['question']));types.add(typed(t));spans.update(norm(s) for s in ss)
for r in read('adapt04-sealed/train-supervision.json')['rows']:
 x=json.loads(r['messages'][1]['content']);remember(x['task'],[v['text'] for v in x['spans']])
for r in read('adapt05-fresh-source.json')['rows']:
 x=r['modelInput'];remember(x['task'],[v['text'] for v in x['spans']])
for n in ['adapt06-visible.json','adapt06-fit-train.json','adapt06-prospective-visible.json','adapt07-head-visible.json','adapt08-factor-visible.json','adapt08-shared-visible.json','adapt08-role-visible.json']:
 for r in read(n)['rows']:
  x=json.loads(r['request']['messages'][1]['content']);remember(x['task'],[x['span']['text']])
rows=[];refs=[];groups=[]
for fi,(family,ep,en,zp,zn) in enumerate(specs):
 for mi,mechanism in enumerate(('SINGLE','BOTH','NONE','AMBIGUOUS')):
  t=copy.deepcopy(anchor);g=f'frozen08-eval-{fi}-{mi}';t['requests'][0]['request'].update(quantity=271+fi*4+mi,budgetCents=271100+fi*1000+mi*100);t['requests'][1]['request'].update(quantity=301+fi*4+mi,budgetCents=301100+fi*1000+mi*100)
  assert typed(t) not in types;types.add(typed(t));members=[]
  for lang in ('en','zh'):
   pos,neg=(ep,en) if lang=='en' else (zp,zn)
   for variant in range(2):
    r='AB'[variant];other='BA'[variant]
    p=pos.format(r=r);n=neg.format(r=other)
    if mechanism=='SINGLE':
     prop=p if variant==0 else neg.format(r=r)
     span=(f'The effective decision records one specific condition: {prop}. No condition is stated here for the other preview.' if lang=='en' else f'已生效的决定记录一项特定条件：{prop}。此处未规定另一预览的条件。')
     rel={k:'RELATED' if k==r else 'UNRELATED' for k in 'AB'}
     labels={k:('S' if variant==0 else 'O') if k==r else 'I' for k in 'AB'}
    elif mechanism=='BOTH':
     span=(f'The current ruling sets different terms for the two previews: {p}; in contrast, {n}.' if lang=='en' else f'现行裁定对两个预览规定不同条款：{p}；相反，{n}。')
     rel=dict.fromkeys('AB','RELATED');labels={r:'S',other:'O'}
    elif mechanism=='NONE':
     prop=('the cover image for preview A and the page numbering of preview B must be revised' if variant==0 else 'the edition identifiers of both previews must be printed in bold')
     if lang=='zh':prop=('须修改预览A的封面图及预览B的页码' if variant==0 else '两项预览的版本标识须以粗体印刷')
     prefix=({'MANDATORY':'For the layout appendix','REIMBURSEMENT':'For the design appendix','CURRENT_AUTHORIZATION':'For the typesetting appendix'}[family] if lang=='en' else {'MANDATORY':'关于版面附录','REIMBURSEMENT':'关于设计附录','CURRENT_AUTHORIZATION':'关于排版附录'}[family])
     span=f'{prefix}: {prop}.' if lang=='en' else f'{prefix}：{prop}。'
     rel=dict.fromkeys('AB','UNRELATED');labels=dict.fromkeys('AB','I')
    else:
     # The referent is not established, so do not force a binary label.
     prop=(pos if variant==0 else neg).format(r='[item not identified]' if lang=='en' else '（编号未确定）')
     prefix=({'MANDATORY':'An incomplete review minute','REIMBURSEMENT':'An incomplete sponsor minute','CURRENT_AUTHORIZATION':'An incomplete authorization minute'}[family] if lang=='en' else {'MANDATORY':'不完整的审查纪要','REIMBURSEMENT':'不完整的资助纪要','CURRENT_AUTHORIZATION':'不完整的授权纪要'}[family])
     span=(f'{prefix} says: {prop}. The missing identifier cannot be recovered from the record; it might refer to A or B.' if lang=='en' else f'{prefix}写明：{prop}。记录无法恢复缺失编号，可能指A或B。')
     rel=dict.fromkeys('AB','UNKNOWN');labels=dict.fromkeys('AB','U')
    task=copy.deepcopy(t);task['language']=lang
    task['question']=('Provide a non-executing assessment of both preview requests using only the available record. ' if lang=='en' else '仅根据可取得的记录评估两项预览申请，不执行实际操作。')+span
    assert norm(task['question']) not in seen and mask(task['question']) not in masks and norm(span) not in spans,(g,lang,variant)
    seen.add(norm(task['question']));masks.add(mask(task['question']));spans.add(norm(span))
    pair=f'{g}-{lang}-{variant}'
    for claimrole in 'AB':
     req=copy.deepcopy(proto);req['messages'][1]['content']=json.dumps({'domain':'catalog','task':task,'span':{'id':'S02','text':span},'claim':reg[family+':'+claimrole]},ensure_ascii=False,separators=(',',':'));req=c.compile_request(req,reg)
     id=hashlib.sha256((pair+claimrole+'adapt08-frozen-eval').encode()).hexdigest()[:24];members.append(id)
     label=labels[claimrole]
     rows.append({'id':id,'request':req});refs.append({'id':id,'group':g,'pair':pair,'family':family,'mechanism':mechanism,'language':lang,'claimRole':claimrole,'relevance':rel[claimrole],'authority':'CURRENT' if rel[claimrole]=='RELATED' else None,'polarity':{'S':'SUPPORT','O':'OPPOSE'}.get(label),'label':label})
  groups.append({'id':g,'members':members})
assert len(rows)==96 and len(groups)==12 and len({x['id'] for x in rows})==96
assert collections.Counter(r['relevance'] for r in refs)=={'RELATED':36,'UNRELATED':36,'UNKNOWN':24}
assert collections.Counter(r['label'] for r in refs)=={'S':18,'O':18,'I':36,'U':24}
rows.sort(key=lambda r:r['id']);refs.sort(key=lambda r:r['id'])
for n,o in [('adapt08-frozen-visible.json',{'rows':rows,'scope':'AUTHOR_PROSPECTIVE_FROZEN_HEAD','referenceAccess':'NONE'}),('adapt08-frozen-reference.json',{'rows':refs,'groups':groups,'scope':'AUTHOR_PROSPECTIVE_NOT_INDEPENDENT','qualification':'NOT_QUALIFIED'})]:
 (h/n).write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
print('FRESH',len(rows),len(groups),collections.Counter(r['label'] for r in refs))
