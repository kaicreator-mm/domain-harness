"""Prospective bounded retention sampler; reuse exact train-only groups.
No diagnostic labels, no model inference, no automatic training dispatch."""
import hashlib,json,pathlib,sys,random,collections,unicodedata
P=pathlib.Path
ORIG='9691c85612ae141714e1569ce5c1cc47b836c74bb44dc1026bfb0ebde9e57bbf'
TARGET='bd8c27f83dae4e7cd86c3ed9d5fd5479a1d5ed400acb69afd11c49d37ec90106'
# 64 bilingual groups per block, 16 blocks. Preserve original approximate
# cardinality profile; targeted examples replace, not add to, existing quotas.
QUOTA={0:5,1:17,2:19,3:14,4:6,5:2,6:1}
NEW={(1,'negation'):4,(1,'quantity_contrast'):2,(2,'multi'):7,(3,'multi'):5,(4,'multi'):3}
F=('availability','partial_quantity','shortfall','reservation_authority','stock_evidence','policy_evidence')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def norm(s):return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())
def load(p,expected):
    if sha(p)!=expected:raise ValueError('SOURCE_PIN')
    g=collections.defaultdict(list)
    for line in p.read_text().splitlines():
        r=json.loads(line);z=r['target']
        if type(z['ask']) is not bool or z['ask']!=(not z['focus']) or not set(z['focus'])<=set(F) or len(z['focus'])!=len(set(z['focus'])):raise ValueError('LABEL')
        g[r['family']].append(r)
    for k,rs in g.items():
        if len(rs)!=2 or {r['lang'] for r in rs}!={'en','zh'} or rs[0]['target']!=rs[1]['target']:raise ValueError('FAMILY')
    return g
def build(orig,target):
    a,b=load(orig,ORIG),load(target,TARGET)
    # Original groups used for retention; remove duplicates already represented
    # in the targeted pack. Use only genuinely new groups from targeted source.
    used_original=set(b)&set(a)
    old=collections.defaultdict(list);new=collections.defaultdict(list)
    for k,rs in a.items():
        if k not in used_original:old[len(rs[0]['target']['focus'])].append(rs)
    for k,rs in b.items():
        if k not in a:new[(len(rs[0]['target']['focus']),rs[0]['kind'])].append(rs)
    rng=random.Random(561201)
    for pool in (old,new):
        for k in sorted(pool):rng.shuffle(pool[k])
    out=[];manifest=[]
    for block in range(16):
        selected=[]
        for n,q in QUOTA.items():
            left=q
            for (card,kind),count in NEW.items():
                if card==n:
                    if len(new[(card,kind)])<count:raise ValueError('NEW_POOL')
                    selected.extend((r,'targeted') for r in new[(card,kind)][:count]);del new[(card,kind)][:count];left-=count
            if len(old[n])<left:raise ValueError('RETENTION_POOL')
            selected.extend((r,'retention') for r in old[n][:left]);del old[n][:left]
        rng.shuffle(selected)
        for group,source in selected:
            pair=group[:];rng.shuffle(pair)
            for r in pair:out.append(dict(r,block=block,replaySource=source))
        manifest.append({'block':block,'groups':64,'targetedGroups':sum(src=='targeted' for _,src in selected),'cardinalityGroups':dict(QUOTA)})
    if len(out)!=2048 or len({r['id'] for r in out})!=2048 or len({norm(r['question']) for r in out})!=2048:raise ValueError('ROW_UNIQUENESS')
    for i in range(0,len(out),2):
        if out[i]['family']!=out[i+1]['family']:raise ValueError('PAIR_ORDER')
    return out,manifest
def main():
    a,b,out=map(P,sys.argv[1:])
    rows,blocks=build(a,b)
    raw=''.join(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n' for r in rows).encode()
    with out.open('xb') as f:f.write(raw)
    print(json.dumps({'rows':len(rows),'groups':len(rows)//2,'sha256':hashlib.sha256(raw).hexdigest(),'cardinality':dict(sorted(collections.Counter(len(r['target']['focus']) for r in rows).items())),'source':dict(collections.Counter(r['replaySource'] for r in rows)),'blocks':blocks,'scope':'PROSPECTIVE_TRAIN_ONLY_NOT_DISPATCHED'}))
if __name__=='__main__':main()
