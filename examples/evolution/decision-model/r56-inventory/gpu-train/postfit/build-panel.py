"""New author diagnostic only; never claimed as independent test evidence."""
import sys,pathlib,json,hashlib,unicodedata
from metrics import FIELDS,normalize
P=pathlib.Path
def norm(s):return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())
def main():
    src=P(__file__).with_name('diagnostic.tsv');out=P(sys.argv[1]);rows=[];seen=set()
    for line in src.read_text().splitlines():
        if not line or line.startswith('#'):continue
        g,f,en,zh=line.split('|');focus=[] if f=='ASK' else f.split(',')
        target=normalize({'ask':f=='ASK','focus':focus})
        assert target is not None
        kind='ask' if f=='ASK' else 'negation' if g.startswith('negated-') else 'multi' if len(focus)>1 else 'single'
        for lang,q in [('en',en),('zh',zh)]:
            assert norm(q) not in seen;seen.add(norm(q))
            rows.append({'id':g+'-'+lang,'group':g,'lang':lang,'slice':kind,'question':q,'target':target})
    assert len(rows)==64 and len({r['group'] for r in rows})==32
    x={'schema':'dh-r56-postfit-author-diagnostic/v1','scope':'AUTHOR_DIAGNOSTIC_NOT_INDEPENDENT','source_sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'rows':rows}
    with out.open('x') as f:json.dump(x,f,ensure_ascii=False,indent=2);f.write('\n')
    print('PANEL',len(rows),hashlib.sha256(out.read_bytes()).hexdigest())
if __name__=='__main__':main()
