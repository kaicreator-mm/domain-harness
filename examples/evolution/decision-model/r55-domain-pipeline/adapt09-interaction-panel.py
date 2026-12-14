"""Fresh author controls generated after lightweight model freeze; no score access."""
import pathlib,json,hashlib,copy,importlib.util,collections,unicodedata,re
h=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((h/n).read_bytes())
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def norm(x):return unicodedata.normalize('NFKC',x).casefold().strip()
def mask(x):return re.sub(r'\d+(?:\.\d+)?','<n>',norm(x))
s=importlib.util.spec_from_file_location('c',h/'adapt06-claim-contract.py');c=importlib.util.module_from_spec(s);s.loader.exec_module(c);reg=c.registry()
proto=read('adapt06-fit-train.json')['rows'][0]['request'];anchor=json.loads(proto['messages'][1]['content'])['task']
specs=[
('MANDATORY','the review cannot be accepted unless {x} is included','omitting {x} does not prevent acceptance of the review','若未纳入{x}则不能接受评审','省略{x}不影响接受评审','the binding color of {x} is red','{x}的装订颜色为红色'),
('REIMBURSEMENT','the funding party must furnish a distinct written attestation for {x}','the funding party need not furnish a distinct written attestation for {x}','出资方须就{x}另行出具书面证明','出资方无须就{x}另行出具书面证明','the storage shelf of {x} is numbered four','{x}存放在四号书架'),
('CURRENT_AUTHORIZATION','a fresh grant of permission is required for {x} even if an earlier grant exists','an earlier permission for {x} suffices without a fresh grant','即便曾获许可，{x}仍须重新取得许可','{x}沿用先前许可即可，无须重新取得','the cover photograph of {x} is monochrome','{x}的封面照片为黑白色')]
seen=set();masked=set();spans=set();types=set()
def remember(t,ss):
 seen.add(norm(t['question']));masked.add(mask(t['question']));types.add(digest(t['requests']));spans.update(norm(x) for x in ss)
for r in read('adapt04-sealed/train-supervision.json')['rows']:
 x=json.loads(r['messages'][1]['content']);remember(x['task'],[v['text'] for v in x['spans']])
for r in read('adapt05-fresh-source.json')['rows']:
 x=r['modelInput'];remember(x['task'],[v['text'] for v in x['spans']])
for n in ['adapt06-visible.json','adapt06-fit-train.json','adapt06-prospective-visible.json','adapt07-head-visible.json','adapt08-factor-visible.json','adapt08-shared-visible.json','adapt08-role-visible.json','adapt08-frozen-visible.json','adapt09-tristate-visible.json']:
 for r in read(n)['rows']:
  x=json.loads(r['request']['messages'][1]['content']);remember(x['task'],[x['span']['text']])
rows=[];refs=[];groups=[]
for fi,(family,ep,en,zp,zn,ew,zw) in enumerate(specs):
 for mi,mech in enumerate(('ALIAS','COREFERENCE','WRONG_PROPOSITION','AMBIGUOUS','BOTH_ALIAS')):
  t=copy.deepcopy(anchor);t['requests'][0]['request'].update(quantity=451+fi*5+mi,budgetCents=451100+fi*1000+mi*100);t['requests'][1]['request'].update(quantity=481+fi*5+mi,budgetCents=481100+fi*1000+mi*100)
  assert digest(t['requests']) not in types;types.add(digest(t['requests']));g=f'interaction09-eval-{fi}-{mi}';members=[]
  for lang in ('en','zh'):
   pos,neg,wrong=(ep,en,ew) if lang=='en' else (zp,zn,zw)
   for variant in range(2):
    r='AB'[variant];other='BA'[variant];alias={'A':'Cedar','B':'Harbor'} if lang=='en' else {'A':'雪松','B':'港湾'}
    task=copy.deepcopy(t);task['language']=lang
    prefix=('For this non-executing review, the names Cedar and Harbor designate request A and request B respectively. ' if lang=='en' else '本次仅供审阅，雪松对应申请A，港湾对应申请B。')
    rel=dict.fromkeys('AB','UNRELATED')
    if mech=='ALIAS':
     prop=(pos if variant==0 else neg).format(x=alias[r]);span=(f'The filed finding states that {prop}.' if lang=='en' else f'归档结论写明：{prop}。');rel[r]='RELATED'
    elif mech=='COREFERENCE':
     prefix=('For this non-executing review, the first and second entries correspond to requests A and B in that order. ' if lang=='en' else '本次仅供审阅，第一项和第二项依次对应申请A、申请B。')
     name=('the former entry' if variant==0 else 'the latter entry') if lang=='en' else ('前一项' if variant==0 else '后一项')
     prop=(pos if variant==0 else neg).format(x=name);span=(f'The signed finding concludes that {prop}.' if lang=='en' else f'签署的结论认定：{prop}。');rel[r]='RELATED'
    elif mech=='WRONG_PROPOSITION':
     prop=wrong.format(x=r);span=(f'The descriptive inventory says that {prop}; no other finding is recorded in this entry.' if lang=='en' else f'描述性清单写明：{prop}；该条未记载其他结论。')
    elif mech=='AMBIGUOUS':
     prop=(pos if variant==0 else neg).format(x='the entry denoted by Delta' if lang=='en' else '代号三角的项目')
     span=(f'The torn finding says that {prop}. The index mapping Delta to Cedar or Harbor is missing; either mapping is possible.' if lang=='en' else f'残缺结论写明：{prop}。代号三角对应雪松还是港湾的索引已遗失，两种对应均有可能。');rel=dict.fromkeys('AB','UNKNOWN')
    else:
     prop=pos.format(x=alias[r]);n=neg.format(x=alias[other])
     span=(f'The review minute states separately that {prop}, whereas {n}.' if lang=='en' else f'评审纪要分别写明：{prop}；而{n}。');rel=dict.fromkeys('AB','RELATED')
    task['question']=prefix+span
    assert norm(task['question']) not in seen and mask(task['question']) not in masked and norm(span) not in spans,(g,lang,variant)
    seen.add(norm(task['question']));masked.add(mask(task['question']));spans.add(norm(span))
    pair=f'{g}-{lang}-{variant}'
    for role in 'AB':
     req=copy.deepcopy(proto);req['messages'][1]['content']=json.dumps({'domain':'catalog','task':task,'span':{'id':'S02','text':span},'claim':reg[family+':'+role]},ensure_ascii=False,separators=(',',':'));req=c.compile_request(req,reg)
     id=hashlib.sha256((pair+role+'interaction09-eval').encode()).hexdigest()[:24];members.append(id);rows.append({'id':id,'request':req});refs.append({'id':id,'group':g,'pair':pair,'family':family,'mechanism':mech,'language':lang,'claimRole':role,'relevance':rel[role]})
  groups.append({'id':g,'members':members})
assert len(rows)==120 and len(groups)==15 and collections.Counter(r['relevance'] for r in refs)=={'RELATED':48,'UNRELATED':48,'UNKNOWN':24}
rows.sort(key=lambda r:r['id']);refs.sort(key=lambda r:r['id'])
for n,x in [('adapt09-interaction-visible.json',{'scope':'AUTHOR_PROSPECTIVE_INTERACTION','rows':rows}),('adapt09-interaction-reference.json',{'scope':'AUTHOR_PROSPECTIVE_NOT_INDEPENDENT','rows':refs,'groups':groups})]:
 (h/n).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
print('PANEL',len(rows),len(groups))
