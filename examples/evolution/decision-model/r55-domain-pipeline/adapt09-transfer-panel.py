"""New author prospective panel after all heads and adapter freeze."""
import pathlib,json,hashlib,copy,importlib.util,collections,re,unicodedata
h=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((h/n).read_bytes())
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def norm(x):return unicodedata.normalize('NFKC',x).casefold().strip()
def mask(x):return re.sub(r'\d+(?:\.\d+)?','<n>',norm(x))
s=importlib.util.spec_from_file_location('contract',h/'adapt06-claim-contract.py');c=importlib.util.module_from_spec(s);s.loader.exec_module(c);reg=c.registry()
proto=read('adapt06-fit-train.json')['rows'][0]['request'];anchor=json.loads(proto['messages'][1]['content'])['task']
views=read('adapt09-tristate-visible.json')['rows'];focus=next(r['request']['messages'][0]['content'] for r in views if r['view']=='relation')
seen=set();masked=set();spans=set();types=set()
def remember(t,ss):
 seen.add(norm(t['question']));masked.add(mask(t['question']));types.add(digest(t['requests']));spans.update(norm(v) for v in ss)
for r in read('adapt04-sealed/train-supervision.json')['rows']:
 x=json.loads(r['messages'][1]['content']);remember(x['task'],[v['text'] for v in x['spans']])
for r in read('adapt05-fresh-source.json')['rows']:
 x=r['modelInput'];remember(x['task'],[v['text'] for v in x['spans']])
for n in ['adapt06-visible.json','adapt06-fit-train.json','adapt06-prospective-visible.json','adapt07-head-visible.json','adapt08-factor-visible.json','adapt08-shared-visible.json','adapt08-role-visible.json','adapt08-frozen-visible.json','adapt09-tristate-visible.json','adapt09-interaction-visible.json']:
 for r in read(n)['rows']:
  x=json.loads(r['request']['messages'][1]['content']);remember(x['task'],[x['span']['text']])
specs=[
 ('MANDATORY','approval of the review depends on inclusion of {x}','approval of the review remains possible if {x} is left out','评审获准以纳入{x}为必要条件','即使不纳入{x}，评审仍可获准','the paper stock used for {x} is ivory','{x}使用象牙色纸张'),
 ('REIMBURSEMENT','the payer is obliged to document its verification of {x} separately in writing','the payer is exempt from separately documenting verification of {x} in writing','付款方有义务单独书面核实{x}','付款方免于单独书面核实{x}','the shipping carton of {x} has a round sticker','{x}的运输箱贴有圆形标签'),
 ('CURRENT_AUTHORIZATION','{x} must obtain renewed permission even though prior permission exists','{x} can proceed on prior permission without renewal','尽管{x}已有旧许可，仍须重新获得许可','{x}凭旧许可即可继续，不必续办','the storage envelope of {x} is green','{x}的存放封套为绿色')]
rows=[];refs=[];groups=[]
for fi,(family,ep,en,zp,zn,ew,zw) in enumerate(specs):
 for mi,mechanism in enumerate(('ALIAS','ORDER','WRONG_PROPOSITION','BOTH_ALIAS','UNRESOLVED','CONFLICT')):
  t=copy.deepcopy(anchor);t['requests'][0]['request'].update(quantity=651+fi*6+mi,budgetCents=651100+fi*1000+mi*100);t['requests'][1]['request'].update(quantity=681+fi*6+mi,budgetCents=681100+fi*1000+mi*100)
  assert digest(t['requests']) not in types;types.add(digest(t['requests']));g=f'transfer09-{fi}-{mi}';members=[]
  for v in range(3):
   lang='en' if (fi+mi+v)%2==0 else 'zh';pos,neg,wrong=(ep,en,ew) if lang=='en' else (zp,zn,zw)
   names=[('Maple','Quartz'),('Willow','Granite'),('Aspen','Topaz')][v] if lang=='en' else [('枫叶','石英'),('柳树','花岗'),('白杨','黄玉')][v]
   order='AB' if (fi+v)%2==0 else 'BA';alias=dict(zip(order,names));role='AB'[(mi+v)%2];other='BA'[(mi+v)%2]
   head=(f'Identity map: {order[0]}={names[0]}; {order[1]}={names[1]}.' if lang=='en' else f'身份映射：{order[0]}={names[0]}；{order[1]}={names[1]}。')
   labels=dict.fromkeys('AB','UNRELATED');route='NORMALIZE'
   prop=pos if v!=1 else neg
   if mechanism=='ALIAS':body=prop.format(x=alias[role]);labels[role]='RELATED'
   elif mechanism=='ORDER':
    head=f'Entry order: {order[0]},{order[1]}.' if lang=='en' else f'条目顺序：{order[0]}、{order[1]}。'
    body=prop.format(x=dict(zip(order,('first entry','second entry') if lang=='en' else ('第一条','第二条')))[role]);labels[role]='RELATED'
   elif mechanism=='WRONG_PROPOSITION':body=wrong.format(x=alias[role])
   elif mechanism=='BOTH_ALIAS':
    body=pos.format(x=alias[role])+('; separately, ' if lang=='en' else '；另有规定，')+neg.format(x=alias[other]);labels=dict.fromkeys('AB','RELATED')
   elif mechanism=='UNRESOLVED':
    head='The identity index is missing; the named record could be either request.' if lang=='en' else '身份索引缺失，所述记录可能对应任一申请。'
    body=prop.format(x=names[0]);labels=dict.fromkeys('AB','UNKNOWN');route='DELEGATE'
   else:
    head=f'Identity map: A={names[0]}; B={names[0]}.' if lang=='en' else f'身份映射：A={names[0]}；B={names[0]}。'
    body=prop.format(x=names[0]);labels=dict.fromkeys('AB','UNKNOWN');route='DELEGATE'
   lead=[['The certification minute reports ','The review appendix records ','The signed register states '],['The numbered note reports ','The docket annotation records ','The inspection annex states '],['The material inventory reports ','The production ledger records ','The packaging note states '],['The joint minute reports ','The combined appendix records ','The two-entry register states '],['The detached slip reports ','The orphaned note records ','The unindexed finding states '],['The inconsistent index entry reports ','The disputed mapping note records ','The conflicting ledger states ']][mi][v] if lang=='en' else [['核证纪要记载：','审阅附录记载：','签署登记册记载：'],['编号记录记载：','卷宗批注记载：','检验附件记载：'],['物料清单记载：','制作台账记载：','包装记录记载：'],['联合纪要记载：','合并附录记载：','双条目登记册记载：'],['脱落单据记载：','孤立记录记载：','无索引结论记载：'],['矛盾索引记载：','争议映射记录记载：','冲突台账记载：']][mi][v]
   span=lead+body+('.' if lang=='en' else '。')
   task=copy.deepcopy(t);task['language']=lang;task['question']=head+'\n'+span
   assert norm(task['question']) not in seen and mask(task['question']) not in masked and norm(span) not in spans,(g,v)
   seen.add(norm(task['question']));masked.add(mask(task['question']));spans.add(norm(span))
   pair=f'{g}-{v}'
   for role0 in 'AB':
    req=copy.deepcopy(proto);req['messages'][1]['content']=json.dumps({'domain':'catalog','task':task,'span':{'id':'S02','text':span},'claim':reg[family+':'+role0]},ensure_ascii=False,separators=(',',':'));req=c.compile_request(req,reg)
    ident=hashlib.sha256((pair+role0+'transfer09').encode()).hexdigest()[:24];members.append(ident)
    refs.append({'id':ident,'group':g,'pair':pair,'family':family,'mechanism':mechanism,'language':lang,'relevance':labels[role0],'expectedRoute':route})
    for view in ('direct','relation'):
     a=copy.deepcopy(req)
     if view=='relation':a['messages'][0]['content']=focus
     rows.append({'id':ident+'-'+view,'coordinate':ident,'view':view,'request':a})
  groups.append({'id':g,'members':members})
assert len(rows)==216 and len(refs)==108 and len(groups)==18
assert collections.Counter(r['relevance'] for r in refs)=={'RELATED':36,'UNRELATED':36,'UNKNOWN':36}
for n,x in [('adapt09-transfer-visible.json',{'scope':'AUTHOR_PROSPECTIVE_TRISTATE','referenceAccess':'NONE','rows':rows}),('adapt09-transfer-reference.json',{'scope':'AUTHOR_PROSPECTIVE_NOT_INDEPENDENT','rows':refs,'groups':groups})]:
 (h/n).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
print('PANEL',len(refs),len(rows),len(groups))
