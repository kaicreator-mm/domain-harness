"""Separate author synthetic repair intent pilot, no historical reference access."""
import pathlib,json,random,itertools,hashlib,unicodedata
P=pathlib.Path;root=P(__file__).resolve().parent
F=('tenant_scope','service_identity','quote_amount','inspection_status','rule_source','rule_validity')
C=[
 [('which workshop owns the request','请求属于哪个维修点'),('the responsible tenant','所属租户'),('the shop identity','维修点身份')],
 [('the requested service category','所请求的服务类别'),('which service is involved','涉及哪种服务'),('the named repair service','指定维修服务')],
 [('the submitted quote amount','已提交的报价金额'),('the monetary figure in the quote','报价中的金额数字'),('the proposed price','拟定价格')],
 [('whether inspection evidence is ready','检查证据是否已齐备'),('the inspection readiness status','检查准备状态'),('whether inspection is still pending','检查是否仍待完成')],
 [('the rule source and revision','规则来源及版本'),('the governing document identifier and version','适用文档编号和版本'),('the reference provenance and revision','参考依据出处及修订版本')],
 [('the applicable rule validity date','适用规则的有效日期'),('whether the reference is valid on the stated day','依据在指定日期是否有效'),('the effective period of the rule','规则生效期间')]
]
CTX=[('For the '+x+' intake worksheet','在'+y+'受理工作表中') for x,y in [('morning','上午'),('afternoon','下午'),('desk','柜台'),('handoff','交接'),('review','复核'),('archive','归档'),('customer-service','客服'),('internal','内部'),('shift','班次'),('draft','草稿')]]
ASK=[('Clarify the unspecified field','澄清未指定的字段'),('Tell me the missing detail, but I cannot identify it','告诉我缺失的细节，不过我无法指明是什么'),('Confirm that item we mentioned; no item is named','确认前面提到的事项；没有指出具体事项')]
def norm(x):return ' '.join(unicodedata.normalize('NFKC',x).casefold().split())
def build():
 rng=random.Random(561212);rows=[];seen=set();g=0
 def add(q,idx,sl):
    nonlocal g
    k=[norm(x) for x in q]
    if len(set(k))!=2 or any(x in seen for x in k):return False
    seen.update(k);g+=1
    for i,l in enumerate(('en','zh')):
      rows.append(dict(id=f'r56-repair-train-{g:04d}-{l}',group=f'r56-repair-train-{g:04d}',lang=l,slice=sl,question=q[i],target={'ask':not idx,'focus':[v for j,v in enumerate(F) if j in idx]}))
    return True
 def gen(idx,kind):
    for _ in range(200):
      c=rng.choice(CTX);order=list(idx);rng.shuffle(order);cl=[rng.choice(C[i]) for i in order]
      if not idx:
        a=rng.choice(ASK);q=[c[0]+', '+a[0]+'.',c[1]+'，'+a[1]+'。']
      elif kind=='negation':
        neg=rng.choice([i for i in range(6) if i not in idx]);a=rng.choice(C[neg])
        q=[c[0]+', omit '+a[0]+'; report '+' and '.join(x[0] for x in cl)+'.',c[1]+'，省略'+a[1]+'；报告'+'及'.join(x[1] for x in cl)+'。']
      else:q=[c[0]+', record '+' and '.join(x[0] for x in cl)+'.',c[1]+'，记录'+'及'.join(x[1] for x in cl)+'。']
      if add(q,idx,kind):return
    raise ValueError('DUPLICATE_POOL')
 for _ in range(16):gen(set(),'ask')
 for i in range(6):
    for _ in range(8):gen({i},'single')
    for _ in range(8):gen({i},'negation')
 for i in itertools.combinations(range(6),2):
    for _ in range(6):gen(set(i),'multi')
 for i in itertools.combinations(range(6),3):
    for _ in range(2):gen(set(i),'multi')
 for i in itertools.combinations(range(6),4):
    gen(set(i),'multi')
 assert g==257
 # Retain all 257 paired families, shuffle family blocks not individual rows.
 pairs=[rows[i:i+2] for i in range(0,len(rows),2)];rng.shuffle(pairs)
 return [r for pair in pairs for r in pair]
def main():
 rows=build()
 raw=''.join(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n' for r in rows).encode()
 (root/'train.jsonl').write_bytes(raw)
 panel=[]
 for line in (root/'dev.tsv').read_text().splitlines():
    if not line or line.startswith('#'):continue
    gid,sl,fs,en,zh=line.split('|');f=[] if fs=='ASK' else fs.split(',')
    assert set(f)<=set(F) and len(f)==len(set(f))
    for lang,q in [('en',en),('zh',zh)]:
      panel.append(dict(id=gid+'-'+lang,group=gid,lang=lang,slice=sl,question=q,target={'ask':not f,'focus':[v for v in F if v in f]}))
 assert len(panel)==64 and len({r['group'] for r in panel})==32
 assert len({norm(r['question']) for r in rows+panel})==len(rows)+64
 (root/'dev.json').write_text(json.dumps({'scope':'FRESH_AUTHOR_REPAIR_DIAGNOSTIC_NOT_INDEPENDENT','rows':panel},ensure_ascii=False,indent=2)+'\n')
 print('TRAIN',len(rows),hashlib.sha256(raw).hexdigest(),'DEV',len(panel),hashlib.sha256((root/'dev.json').read_bytes()).hexdigest())
if __name__=='__main__':main()
