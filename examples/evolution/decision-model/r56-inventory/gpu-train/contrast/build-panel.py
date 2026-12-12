import pathlib,json,hashlib,sys,unicodedata
from collections import defaultdict
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'postfit'))
from metrics import normalize
def norm(s):return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())
def build():
    rows=[];groups=defaultdict(set);seen=set()
    src=root/'contrast.tsv'
    for line in src.read_text().splitlines():
        if not line or line.startswith('#'):continue
        cid,sl,v,focus,en,zh=line.split('|')
        assert v in ('a','b') and v not in groups[cid];groups[cid].add(v)
        t=normalize({'ask':focus=='ASK','focus':[] if focus=='ASK' else focus.split(',')})
        assert t is not None
        for l,q in [('en',en),('zh',zh)]:
            assert norm(q) not in seen;seen.add(norm(q))
            rows.append({'id':f'{cid}-{v}-{l}','contrast':cid,'variant':v,'group':f'{cid}-{v}','lang':l,'slice':sl,'question':q,'target':t})
    assert len(rows)==64 and len(groups)==16 and all(v=={'a','b'} for v in groups.values())
    assert all(next(r['target'] for r in rows if r['contrast']==g and r['variant']=='a')!=next(r['target'] for r in rows if r['contrast']==g and r['variant']=='b') for g in groups)
    return {'schema':'dh-r56-matched-contrast-author-diagnostic/v1','scope':'AUTHOR_FRESH_CONTRAST_NOT_INDEPENDENT','sourceSHA256':hashlib.sha256(src.read_bytes()).hexdigest(),'rows':rows}
if __name__=='__main__':
    x=build();p=P(sys.argv[1])
    with p.open('x') as f:json.dump(x,f,ensure_ascii=False,indent=2);f.write('\n')
    print('CONTRAST_PANEL',len(x['rows']),hashlib.sha256(p.read_bytes()).hexdigest())
