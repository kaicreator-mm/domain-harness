"""Structural verification of independent Cal reference; no semantic relabeling."""
import pathlib,json,hashlib,collections
h=pathlib.Path(__file__).resolve().parent
def load(n):return json.loads((h/n).read_bytes())
def sha(n):return hashlib.sha256((h/n).read_bytes()).hexdigest()
s=load('adapt10-cal-source.json');d=load('adapt10-independent-source-delivery.json');p=load('adapt10-cal-protocol.json')
for n,z in p['sourceAndHeadPins'].items():assert sha(n)==z,n
r=load('adapt10-cal-sealed/reference.json');m=load('adapt10-cal-sealed/manifest.json')
assert m['outputLabel']=='DH_V01110_R5_5_ADAPT10_INDEPENDENT_SOURCE_REFERENCE_SEAL'
assert m['verdict']=='ACCEPT_SCOPED_SOURCE_ONLY' and not m['holdList']
assert r['split']==m['split']==s['split']=='cal'
assert r['sourceSHA256']==m['sourceSHA256']==sha('adapt10-cal-source.json')==d['sourcePacks']['cal']['sourceSHA256']
assert m['sourceZipSHA256']==d['sourcePacks']['cal']['zipSHA256']
assert m['files']['reference.json']=={'bytes':(h/'adapt10-cal-sealed/reference.json').stat().st_size,'sha256':sha('adapt10-cal-sealed/reference.json')}
assert len(s['rows'])==len(r['rows'])==36 and len(s['groups'])==12
counts={k:collections.Counter() for k in ('proposition','binding','relevance','dispositions')};groups=collections.Counter();bykind=collections.defaultdict(collections.Counter);ids=[]
for a,b in zip(s['rows'],r['rows']):
 assert a['sourceId']==b['sourceId'] and a['sourceDigest']==b['sourceDigest']
 assert a['sourceDigest']==hashlib.sha256(json.dumps({'task':a['task'],'span':a['span']},sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
 assert b['disposition']=='ACCEPT_SOURCE' and b['reason'].strip() and len(a['coordinates'])==len(b['coordinates'])==6
 counts['dispositions'][b['disposition']]+=1
 for c,e in zip(a['coordinates'],b['coordinates']):
  assert c['id']==e['id'] and e['reason'].strip()
  pp,bb,rr=e['proposition'],e['binding'],e['relevance']
  assert pp in ('MATCH','OTHER','UNKNOWN') and rr in ('RELATED','UNRELATED','UNKNOWN')
  assert (bb==rr and bb is not None) if pp=='MATCH' else (bb is None and rr==('UNRELATED' if pp=='OTHER' else 'UNKNOWN'))
  ids.append(c['id']);groups[a['group']]+=1;bykind[c['claim']['kind']][rr]+=1
  for k,v in [('proposition',pp),('binding',bb if bb is not None else 'null'),('relevance',rr)]:counts[k][v]+=1
assert len(ids)==len(set(ids))==216 and ids==[x['id'] for x in load('adapt10-cal-visible.json')['rows']]
for k,v in counts.items():assert v=={a:b for a,b in m['counts'][k].items() if b},k
assert groups==m['groupCoverage'] and bykind==m['counts']['byClaimKind']
assert m['counts']['sourceRows']==36 and m['counts']['coordinateCount']==216 and m['counts']['groups']==12
print(json.dumps({'status':'ACCEPT_SCOPED_SOURCE_ONLY_STRUCTURALLY_VERIFIED','referenceSHA256':sha('adapt10-cal-sealed/reference.json'),'manifestSHA256':sha('adapt10-cal-sealed/manifest.json'),'sourceSHA256':r['sourceSHA256'],'rows':36,'coordinates':216,'groups':12,'counts':{k:dict(v) for k,v in counts.items()},'reviewerVerdict':m['verdict'],'limits':'Independent reviewer attestation and structural verification; source authorship not independent. No semantic relabeling or deployment qualification.'},indent=2))
