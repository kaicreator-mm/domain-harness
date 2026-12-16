"""Project R4 metadata, not payloads. No file locators are dereferenced except the catalog and explicit public metadata/example paths."""
import hashlib,json,subprocess,sys
from pathlib import Path
BASE='786b3d78bd591221c809c75d13521e595c5320d7'
CAT='docs/engineering/DomainHarness_EVOLUTION_ASSETS.json'
D=Path('consumer-kit/assets')
def git(*args):return subprocess.check_output(['git',*args],timeout=20)
def exact(path):
 b=git('show',BASE+':'+path)
 return {'head':BASE,'path':path,'blob':git('rev-parse',BASE+':'+path).decode().strip(),'sha256':hashlib.sha256(b).hexdigest()}
def pin(p):
 return {k:p[k] for k in ('head','path','blob','sha256') if k in p}
source=exact(CAT);assert source['sha256']=='d44f132f28727c5d4ef20aa90a1142b3c8061eb782a3162e19dd9ca72e90156c'
c=json.loads(git('show',BASE+':'+CAT))
rows=[]
def row(id,revision,kind,scope,source,details,state='METADATA_ONLY',purposes=['metadata'],receipt=None,qualification='UNASSESSED',evidence=(),refs=(),limits=('Metadata discovery only; separate host authorization and source/license verification required.',),reason=None):
 a={'id':id,'revision':revision,'kind':kind,'scope':scope,'source':pin(source),'license':{'status':'UNVERIFIED','identifier':None},'access':{'state':state,'purposes':purposes,'receipt':pin(receipt) if receipt else None},'qualification':{'state':qualification,'evidence':[pin(x) for x in evidence],'limitations':list(limits)},'references':[pin(x) for x in refs],'details':details}
 if reason:a['access']['reason']=reason
 rows.append(a)
for m in c['models']:
 i=m['identity'];assert not m['adopted'] and not m['productionQualified']
 row(i['id'],i['revision'],'model',i['scope'],source,{'architecture':i['architecture'],'schema':i['schema'],'recipe':i['recipe'],'artifactSha256':i['artifactSha256'],'runtimeSha256':i['runtimeSha256'],'projection':m['projection'].get('state','EXACT_CATALOG_PROJECTION_REQUIRED'),'role':m['roleEligibility'],'provenance':m['provenance']},state='TECHNICAL_REPLAY_REFERENCE',purposes=['metadata','technical-replay'],receipt=m['technicalReloadEvidence'],qualification='TECHNICAL_ONLY',evidence=[m['technicalReloadEvidence']],refs=[m['actualConsumer']],limits=['Exact existing R4 technical replay only; no automatic projection, fit, redistribution, or production adoption. Read the original catalog entry for complete storage/projection identity.'])
for n,m in enumerate(c['originalHolds']):
 row('original-model-hold-'+str(n+1),'1','evidence',m['scope'],source,{'result':'HOLD','tier':'DIRECT_RECEIPT','denominator':None,'claim':'Original unrecovered '+m['artifactSha256']+'; distinct compatible replacement '+m['replacement']},state='HOLD',qualification='HISTORICAL_HOLD',refs=[m['source']],limits=['Replacement is not recovery of original identity. No original consumption.'])
for m in c['datasets']['historicalR55']['planScopes']:
 row('r55-plan-'+m['domain'],'1','dataset',m['scopeId'],m['metadataPin'],{'split':'unknown','familyNamespace':m['scopeId'],'familyIsolation':'UNESTABLISHED','exposure':'NOT_ESTABLISHED','contractDigest':m['contractDigest']},reason=m['status'],limits=['Historical scope plan, not admitted dataset; counts do not establish payload or qualification.'])
for p in c['datasets']['publicSimulatorProtocols']:
 loc=p.get('freeze',p.get('source'));assert loc
 row(p['id'],'1','dataset','public-simulator-research/v1',loc,{'split':'mixed','familyNamespace':p['id'],'familyIsolation':'UNESTABLISHED','exposure':'EXPOSED','contractDigest':None},qualification='RESEARCH_ONLY',limits=['Historical simulator protocol/previously exposed evidence only; never new blind evaluation or a payload grant.'])
g=c['datasets']['exactVerificationOnlyGrant'];i=g['identity'];assert g['decision']['fitAuthorized'] is False and g['decision']['redistributionAuthorized'] is False and g['dataReadThisTask'] is False
row(i['assetId'],i['version'],'dataset',i['scopeId'],{'head':i['version'],'path':i['path'],'blob':i['blob'],'sha256':i['sha256']},{'split':'train','familyNamespace':i['familyNamespace'],'familyIsolation':'UNESTABLISHED','exposure':'NOT_ESTABLISHED','contractDigest':i['contractDigest']},state='HISTORICAL_VERIFICATION_ONLY',purposes=['metadata','train-only-reuse-verification'],receipt=g['receipt'],qualification='RESEARCH_ONLY',refs=[g['registry']],limits=['Historical receipt is verification-only, not new authority, fit, payload access, redistribution or blind use. No data read.'])
# Source-only lineage stays six distinct metadata locators; no raw data access.
for n,p in enumerate(c['datasets']['inventorySourceOnly']['files']):
 row('inventory-source-'+str(n+1),'1','evidence','r55-inventory-source-lineage/v1',p['currentIdentity'],{'result':'UNKNOWN','tier':'METADATA_ONLY','denominator':None,'claim':'SOURCE_ONLY; '+p['access']},limits=['Proposed, not authorized or executed. Metadata locator only.'])
row('example-quote-knowledge','1','knowledge','example-quote/v1',exact('examples/domain-app/v01111-final/sdk-only.mjs'),{'schema':'quote-fixture/v1','revision':'1','factAuthority':'Visible synthetic example price; real domain must supply authoritative catalog.'})
row('example-derivation-recipe','1','recipe','r3-derivation/v1',exact('examples/evolution/v01111/dm1/adaptive/derivation/freeze.json'),{'recipeId':'R3-DERIVATION','schema':'frozen-public-simulator-protocol','externalTraining':True,'recipeRevision':'1'},qualification='RESEARCH_ONLY')
row('example-native-solver','1','tool','resource-schedule/v1',exact('examples/domain-app/v01111-final/solver.mjs'),{'package':'@kaicreator/dh-ext-solver','symbol':'solveResourceSchedule','contract':'Public root, domain-owned constraints and independent result verification','effect':'PURE'},qualification='TECHNICAL_ONLY')
row('example-a01-receipt','1','evidence','sdk-distribution/v1',exact('docs/product/v0.11.11/r5/a01/acceptance.json'),{'result':'PASS','tier':'DIRECT_RECEIPT','denominator':13,'claim':'13 exact package identities and three clean consumer profiles; no registry publication.'},qualification='TECHNICAL_ONLY')
row('example-experience','1','experience','v011x-methods/v1',exact('docs/product/v0.11.11/r4/z05/method-cards.json'),{'attempt':'M02-SPLIT-AND-REUSE','result':'Scoped method synthesis','lesson':'Reuse existing datasets with exact family/split and purpose, do not add counts or claim blind evaluation.','tier':'SOURCE_REPORTED'},qualification='RESEARCH_ONLY')
result={'schema':'dh-domain-assets/v1','sourceCatalog':source,'assets':rows}
assert len(rows)==91 and len({(a['id'],a['revision'],a['scope']) for a in rows})==len(rows)
out=json.dumps(result,indent=2,ensure_ascii=False)+'\n'
p=D/'reference-catalog.json'
if sys.argv[1:]==['--write']:p.write_text(out)
elif sys.argv[1:]==['--check']:assert p.read_text()==out,'STALE_REFERENCE_CATALOG'
else:raise SystemExit('use --write or --check')
print('REFERENCE_CATALOG_PASS',len(rows))
