"""Train-only contrastive enrichment with retention. No diagnostic labels read."""
import pathlib,json,random,runpy,sys,hashlib,unicodedata,itertools
P=pathlib.Path;ROOT=P(__file__).resolve().parent
src=runpy.run_path(str(ROOT.parent/'overnight/build-corpus.py'))
F=src['F'];C=src['CLAUSES'];CTX=src['CONTEXT']
def norm(s):return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())
def main():
    old=P(sys.argv[1]);out=P(sys.argv[2])
    assert hashlib.sha256(old.read_bytes()).hexdigest()=='9691c85612ae141714e1569ce5c1cc47b836c74bb44dc1026bfb0ebde9e57bbf'
    source=[json.loads(l) for l in old.read_text().splitlines()]
    groups={}
    for r in source:groups.setdefault(r['family'],[]).append(r)
    rng=random.Random(5612);keys=sorted(groups);rng.shuffle(keys)
    retain=[r for k in keys[:600] for r in groups[k]]
    seen={norm(r['question']) for r in source};rows=[];g=0
    # Every exclusion explicitly excludes a requested field, not an inventory fact.
    patterns=[
      ('Exclude the question of {neg}. Instead, report {pos}.','排除关于{neg}的问题，改为报告{pos}。'),
      ('Do not answer {neg}; the information I need is {pos}.','不要回答{neg}；我需要的信息是{pos}。'),
      ('The request does not cover {neg}. It covers {pos}.','本次询问不涉及{neg}，涉及的是{pos}。'),
      ('Please leave {neg} out of the answer, and address {pos}.','答复中请省略{neg}，并说明{pos}。')]
    def add(q,idx,kind):
        nonlocal g
        k=[norm(x) for x in q]
        if len(set(k))!=2 or any(x in seen for x in k):return False
        seen.update(k);g+=1
        for lang,t in zip(('en','zh'),q):
            rows.append({'id':f'stability-{g:05d}-{lang}','family':f'stability-{g:05d}','lang':lang,'question':t,'target':{'ask':not idx,'focus':[f for i,f in enumerate(F) if i in idx]},'kind':kind})
        return True
    # Cross all ordered excluded/requested pairs, bilingual grouped examples.
    for neg,pos in itertools.permutations(range(6),2):
        for _ in range(12):
            for attempt in range(100):
                a=rng.choice(C[neg]);b=rng.choice(C[pos]);f=rng.choice(patterns);c=rng.choice(CTX)
                if add([c[i]+(' — ' if i==0 else '：')+f[i].format(neg=a[i],pos=b[i]) for i in range(2)],{pos},'negation'):break
            else:raise RuntimeError('DUPLICATE_EXHAUSTED')
    # Explicitly request all listed dimensions; quantity/shortfall co-occurrence
    # and full-vs-partial-vs-gap combinations get additional representation.
    masks=[x for n in (2,3,4) for x in itertools.combinations(range(6),n)]
    for idx in masks:
        n=16 if 1 in idx and 2 in idx else 8
        for _ in range(n):
            for attempt in range(100):
                order=list(idx);rng.shuffle(order);cl=[rng.choice(C[i]) for i in order];c=rng.choice(CTX)
                q=[c[0]+', address each of these separately: '+'; also '.join(x[0] for x in cl)+'.',c[1]+'，请逐项分别说明：'+'；另需'.join(x[1] for x in cl)+'。']
                if add(q,set(idx),'multi'):break
            else:raise RuntimeError('DUPLICATE_EXHAUSTED')
    # Pair contrast: quantity that can be delivered vs outstanding amount,
    # with shared context but distinct explicit request labels.
    for a,b in [(0,1),(0,2),(1,2),(2,1)]:
        for _ in range(40):
            for attempt in range(100):
                c=rng.choice(CTX);x=rng.choice(C[a]);y=rng.choice(C[b])
                q=[c[0]+', '+x[0]+' is not my requested field. Specify '+y[0]+'.',c[1]+'，'+x[1]+'不是所需字段，请明确'+y[1]+'。']
                if add(q,{b},'quantity_contrast'):break
            else:raise RuntimeError('DUPLICATE_EXHAUSTED')
    allrows=[dict(r,kind='retention') for r in retain]+rows
    rng.shuffle(allrows)
    assert len({norm(r['question']) for r in allrows})==len(allrows)
    assert len({r['id'] for r in allrows})==len(allrows)
    raw=''.join(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n' for r in allrows).encode()
    out.write_bytes(raw)
    from collections import Counter
    print(json.dumps({'rows':len(allrows),'newGroups':g,'retentionGroups':600,'kinds':Counter(r['kind'] for r in allrows),'sha256':hashlib.sha256(raw).hexdigest(),'scope':'AUTHOR_COMPOSITIONAL_TRAIN_ONLY'}))
if __name__=='__main__':main()
