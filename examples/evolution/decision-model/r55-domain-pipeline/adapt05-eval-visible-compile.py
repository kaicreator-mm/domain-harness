"""Compile fresh source only. No reference file accepted or read."""
import pathlib,json,hashlib,sys
h=pathlib.Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
source=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2])
assert sha(source)=='0f9198fd70146d656da8dc19b7de07f8d1fc13e4779829520ab51a55d92b22a6'
p=json.loads(source.read_bytes());assert len(p['rows'])==48
# Reuse exact ADAPT05 atomic prompt contract; no target labels in request.
train=json.loads((h/'adapt05-atomic-inputs.json').read_bytes())['rows']
proto=next(x['request'] for x in train if x['kind']=='atomic')
rows=[]
for r in p['rows']:
 m=r['modelInput'];assert len(m['claims'])==10
 for j,s in enumerate(m['spans']):
  for i,c in enumerate(m['claims']):
   atomic={'domain':m['domain'],'task':m['task'],'span':s,'claim':c}
   req={**proto,'messages':[proto['messages'][0],{'role':'user','content':json.dumps(atomic,ensure_ascii=False,separators=(',',':'))}]}
   rows.append({'id':r['id']+f':{j}:{i}','sourceId':r['id'],'taskDigest':r['taskDigest'],'spanIndex':j,'claimIndex':i,'spanId':s['id'],'claimKey':c['claimKey'],'request':req})
assert len(rows)==1850 and len({r['id'] for r in rows})==1850
out.write_text(json.dumps({'schema':'dh-r55-adapt05-fresh-visible-atomic/v1','sourceSHA256':sha(source),'rows':rows,'referenceAccess':'NONE','dispatchAuthorized':False},ensure_ascii=False,indent=2)+'\n')
print('VISIBLE',len(rows),sha(out))
