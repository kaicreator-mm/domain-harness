"""Bounded consolidation of existing model bytes and allowlisted metadata. No training or data admission."""
import collections
import gzip
import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path

BASE = '5d2cb7d4452f3478b8db54f1bf434184e7c795a8'
D = 'examples/evolution/decision-model/'
V = 'examples/evolution/v01111/dm1/'
R = 'docs/product/v0.11.11/'
OUT = 'docs/engineering/DomainHarness_EVOLUTION_ASSETS.json'
# Run from repository root; resolve Git objects at exact baseline, never inspect mixed archives.
assert (Path.cwd() / '.git').exists()
def git(*args):
    return subprocess.check_output(['git', *args], timeout=15)
def digest(b):
    return hashlib.sha256(b).hexdigest()
pins = {}
def pin(path):
    if path not in pins:
        # Object identity only. No file body fetched for metadata-only historical locators.
        b = git('rev-parse', BASE + ':' + path).decode().strip()
        assert len(b) == 40, path
        pins[path] = {'head': BASE, 'path': path, 'blob': b}
    return pins[path]
def blob(path, cap=4*1024*1024):
    p = pin(path)
    size = int(git('cat-file', '-s', p['blob']))
    assert 0 < size <= cap, (path, size)
    b = git('show', BASE + ':' + path)
    assert len(b) == size
    return b
def read(path):
    return json.loads(blob(path))
def select(obj, keys):
    return {k: obj[k] for k in keys if k in obj}

pool_path = V+'pool/manifest.json'
pool_raw = blob(pool_path)
pool = json.loads(pool_raw)
registry_path = V+'adaptive/derivation/registry.json'
registry = read(registry_path)
assert digest(pool_raw) == registry['basePoolManifestSha256']
assert len(pool['entries']) == 58 and len(registry['entries']) == 2
assert len(pool['originalUnrecovered']) == 2
# Only the already-delivered data-only R2 portable weight bundle, not the historical archives.
import base64
parts = []
for p in pool['bundle']['parts']:
    b = blob(V+'pool/'+p['name']).strip()
    assert digest(b) == p['sha256']
    parts.append(b)
compressed = base64.b64decode(b''.join(parts), validate=True)
assert len(compressed) == pool['bundle']['compressedBytes']
assert digest(compressed) == pool['bundle']['compressedSha256']
with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as f:
    raw = f.read(2*1024*1024+1)
assert len(raw) <= 2*1024*1024 and len(raw) == pool['bundle']['rawBytes']
assert digest(raw) == pool['bundle']['rawSha256']
weights = json.loads(raw)
assert len(weights) == 58
skills = read(R+'r4/z02/component-skill-index.json')
skill = {x['symbol']: {'skillId':x['skillId'],'package':x['package'],'installedPath':x['installedPath'],'sha256':x['sha256']} for x in skills['entries']}
assert len(skill)==115
mapping = {'linear':'createLinearModelElement','logistic':'createLinearModelElement','tree':'createDecisionTreeModelElement','rf':'createRandomForestModelElement','gbdt':'createGBDTModelElement','mlp':'createMLPModelElement'}
def model_factory(i):
    schema=i['schema']
    if schema=='dm1-b-exposed-duration-cap-tree/v1':
        return 'createCartPolicyModelElement','tabularRuntimeSha256'
    if schema=='dm1-set-ranking/v1':
        return ('createSetMLPModelElement' if i['architecture']=='mlp' else 'createDeepSetsModelElement'),'relationalRuntimeSha256'
    if schema=='dm1-topology-dependency/v1':
        return 'createGNNModelElement','relationalRuntimeSha256'
    if schema=='dm1-temporal-risk/v1':
        return ('createGRUModelElement' if i['architecture']=='gru' else 'createTCNModelElement'),'temporalRuntimeSha256'
    return mapping[i['architecture']],'tabularRuntimeSha256'
r2=R+'r2/me04/acceptance.json'; ac02=R+'r3/ac02/acceptance.json';ac03=R+'r3/ac03/acceptance.json';ac04=R+'r3/ac04/acceptance.json';ac05=R+'r3/ac05/preflight.json'
r2proof=read(r2);a2=read(ac02);a3=read(ac03);a4=read(ac04);a5=read(ac05)
assert a5['actual']['availableAssets']==60 and a5['actual']['historicalNativeCalls']==58 and a5['actual']['newDerivedAssetsConsumed']==2
historical_proof=pin(R+'r2/me00/scoped-closeout.json')
runtime_refs={k:pin(v) for k,v in [('tabularRuntimeSha256','packages/ext-model/src/specialized/tabular/index.ts'),('relationalRuntimeSha256','packages/ext-model/src/specialized/relational/index.ts'),('temporalRuntimeSha256','packages/ext-model/src/specialized/temporal/index.ts')]}
models=[]
for row in pool['entries']:
    i=row['identity']; key=i['artifactSha256']; b=weights[key].encode()
    assert digest(b)==key and len(b)==row['bytes']
    factory,runtime=model_factory(i)
    # Preserve exact known input fixture contract; no guessed mapping from numeric dimension.
    schema=i['schema']; scope=i['scope']
    projection={'schema':schema,'featureWidth':row.get('featureWidth'),'fixtureShape':('vector' if isinstance(row['input'],list) else sorted(row['input'])),'state':'REQUIRES_EXACT_RECIPE_PROJECTION','historicalRecipeSource':row['source'],'noInferredBusinessProjection':True}
    if scope=='r5.1.dm1.tabular-risk/v1' and schema=='dm1-tabular-model/v1' and row.get('featureWidth')==4:
        projection.update({'knownExample':'R2 tabular-risk consumer uses temperature,vibration,load,age for its exact selected historical model. Other recipe identities must verify their own feature ordering.','consumer':pin(V+'domains/evaluate.mjs')})
    elif schema in ['dm1-set-ranking/v1','dm1-temporal-risk/v1','dm1-topology-dependency/v1']:
        projection.update({'consumer':pin(V+'domains/evaluate.mjs'),'knownExample':'Use actual schema, ordered history or eligible candidate/graph structure as in the pinned consumer, and exact recipe.'})
    elif scope=='r5.2.dm1.queue-allocation/v1':
        projection.update({'consumer':pin(V+'domains/queue-eval.mjs'),'fitReceipt':pin(V+'domains/queue/fit-receipt.json'),'state':'COMPATIBLE_QUEUE_REPLACEMENT_ONLY'})
    models.append({'identity':i,'provenance':row['provenance'],'storage':{'kind':'R2_PORTABLE_DATA_ONLY_BUNDLE','manifest':pin(pool_path),'key':key,'bytes':row['bytes']},'source':row['source'],'projection':projection,'factory':skill[factory],'runtime':{'hashFunction':skill[runtime],'source':runtime_refs[runtime]},'roleEligibility':'TECHNICAL_EXPLORATORY_ONLY_UNLESS_EXACT_SCOPE_EVIDENCE','technicalReloadEvidence':pin(ac05),'priorRecovery':historical_proof,'actualConsumer':pin(V+'pool/verify-pool.mjs'),'adopted':False,'productionQualified':False})
for row in registry['entries']:
    i=row['identity']; path=V+'adaptive/derivation/'+row['artifact']; b=blob(path)
    assert digest(b)==i['artifactSha256']
    f,runtime=model_factory(i)
    cand=row['registration']['value']['candidates'][0]['value'];assert cand['identity']==i
    proj=next(p for p in row['profile']['value']['projections'] if p['id']==cand['projectionId'])
    features=['temperature','vibration','temperature*load','age*vibration'] if 'tabular-risk' in i['scope'] else ['last.signal','mean(history.signal)','mean(prior.signal>.65)','last.load']
    models.append({'identity':i,'provenance':'R3_ACTUAL_EXTERNAL_DERIVED','storage':{'kind':'DATA_ONLY_JSON','asset':pin(path),'bytes':len(b)},'source':pin(registry_path),'projection':{'schema':i['schema'],'featureWidth':row['featureWidth'],'featureOrder':features,'projectionId':proj['id'],'projectionSha256':proj['revisionSha256'],'consumer':pin(V+'adaptive/derivation/derive.mjs')},'factory':skill[f],'runtime':{'hashFunction':skill[runtime],'source':runtime_refs[runtime]},'recipe':{'ref':row['recipeRef'],'fitKey':row['fitKey'],'datasetSha256':row['datasetSha256'],'trainer':pin(V+'adaptive/derivation/trainer.mjs'),'freeze':pin(V+'adaptive/derivation/freeze.json')},'calibration':cand['calibration'],'roleEligibility':row['eligibility'],'profileRef':row['profile']['ref'],'registrationRef':row['registration']['ref'],'technicalReloadEvidence':pin(ac05),'evidence':[pin(ac02),pin(ac03),pin(ac04)],'actualConsumer':pin(V+'adaptive/derivation/derive.mjs'),'adopted':False,'productionQualified':False})
assert len(models)==60 and len({m['identity']['id'] for m in models})==60 and len({m['identity']['artifactSha256'] for m in models})==60
models.sort(key=lambda m:(m['identity']['scope'],m['identity']['id']))
missing=[]
for r in pool['originalUnrecovered']:
    assert r['artifactSha256'] not in weights
    replacement=next(m for m in models if m['identity']['artifactSha256']==r['replacement'])
    assert replacement['provenance']=='NEW_COMPATIBLE_REPLACEMENT'
    missing.append({**r,'replacementId':replacement['identity']['id'],'source':pin(pool_path),'mayConsumeOriginal':False})
# Metadata-only dataset lineage; never load the underlying source datasets, reference inputs or labels.
reuse_path=D+'r59-final-convergence/existing-data-first-reuse-batch.json'
reuse=read(reuse_path); hist=reuse['historicalPool']
cross_path=D+'r58-design/l01-registered-scope-and-fit-crosswalk.json'
cross=read(cross_path)
assert len(cross['r55ScopePlans'])==12 and hist['recorded']['filledTrainSlots']==36000 and hist['recorded']['trainFamilies']==18000
data_plans=[{**select(x,['domain','scopeId','status','actualFit','admission','contractDigest']),'metadataPin':pin(x['path']),'historicalPointer':select(x,['path','blob','head','claim']),'access':'METADATA_ONLY_NOT_AUTOMATIC_ADMISSION'} for x in cross['r55ScopePlans']]
data_batches=[{'metadata':pin(x['path']),'historicalPointer':x,'access':'METADATA_ONLY','purpose':'train reservation' if 'reservation' in x['path'] else 'candidate delivery','admission':'NOT_INFERRED'} for x in hist['locators']]
assert len(data_batches)==8
grant_path=D+'r58-design/a02-actual-admission-decision.json';grant=read(grant_path)
g=grant['decision'];assert g['allowed'] and not g['fitAuthorized'] and not g['redistributionAuthorized']
grant_registry=read(D+'r58-design/a02-registry.json'); assert len(grant_registry['assets'])==1
grant_asset=grant_registry['assets'][0]
source_only_path=D+'r56-design/inventory-source-only-proposal.json';source_only=read(source_only_path)
source_only_refs=[{'historical':x,'currentIdentity':pin(x['path']),'access':'SOURCE_LINEAGE_METADATA_ONLY'} for x in source_only['files']]
assert len(source_only_refs)==6
datasets={'historicalR55':{'recorded':hist['recorded'],'recordedManifestCounts':hist['actualManifestMetadata'],'planScopes':data_plans,'batchMetadata':data_batches,'archiveLocator':hist['archiveIndex'],'scopeReuseDisposition':[select(x,['id','scope','state','admittedNewRows','eligibleUnusedRows','measuredGap','grant']) for x in reuse['rows']],'source':pin(reuse_path),'reusePolicy':pin(D+'r59-final-convergence/existing-data-first-activation.json'),'limitations':'Counts inherited; candidate rows, filled train slots, replay rows and target are not additive. No inferred blanket train/test reuse or distinct count.'},
'exactVerificationOnlyGrant':{'identity':select(grant_asset,['assetId','version','sourceTree','path','blob','bytes','sha256','scopeId','contractDigest','split','purpose','familyNamespace','lineage']),'decision':g,'registry':pin(D+'r58-design/a02-registry.json'),'receipt':pin(grant_path),'dataReadThisTask':False,'fitAuthorized':False},
'inventorySourceOnly':{'historicalStatus':source_only['status'],'source':pin(source_only_path),'files':source_only_refs,'access':'METADATA_ONLY; NO_PAYLOAD'},
'publicSimulatorProtocols':[
 {'id':'R2-FOUR-SCOPE-PLUS-QUEUE','source':pin(V+'domains/evaluate.mjs'),'generator':pin(V+'adaptive/composition/generator.mjs'),'evidence':pin(r2),'historicalCounts':r2proof['counts'],'splitBoundary':'R2 original public train/dev/future groups; reuse frozen evidence not new blind'},
 {'id':'R3-COMPOSITION','freeze':pin(V+'adaptive/composition/freeze.json'),'splits':read(V+'adaptive/composition/freeze.json')['splits'],'source':pin(V+'adaptive/composition/generator.mjs'),'access':'PUBLIC_SIMULATOR_RESEARCH'},
 {'id':'R3-DERIVATION','freeze':pin(V+'adaptive/derivation/freeze.json'),'splits':read(V+'adaptive/derivation/freeze.json')['splits'],'historicalCounts':a2['actual'],'evidence':pin(ac02),'access':'PUBLIC_SIMULATOR_RESEARCH; future group was not read during AC02/03'},
 {'id':'R3-FIVE-SCOPE-FUTURE','freeze':pin(V+'adaptive/validation/freeze.json'),'splits':read(V+'adaptive/validation/freeze.json')['splits'],'historicalCounts':a4['actual'],'evidence':pin(ac04),'additionalRepairFreeze':pin(V+'adaptive/validation/repair-freeze.json'),'additionalRepairSplit':read(V+'adaptive/validation/repair-freeze.json')['split'],'access':'PUBLIC_SIMULATOR_ALREADY_EXPOSED; retain initial HOLD and one-shot confirmation; not new blind'},
 {'id':'R2-QUEUE-REPLACEMENTS','source':pin(D+'r5_1-generation-core/make_fixtures.py'),'fit':pin(V+'domains/queue/fit-receipt.json'),'consumer':pin(V+'domains/queue-eval.mjs'),'access':'PUBLIC_SIMULATOR_RESEARCH; original two identities not recovered'}]}
# Existing DM0–DM3 tool and recipe portfolio. Keep historical dispositions and no implicit execution grants.
b01_path=D+'r58-design/b01-recipe-and-boundary.json';b01=read(b01_path)
l01_path=D+'r58-design/l01-recipe-and-production-handoff.json';l01=read(l01_path)
modern_path=D+'r53-modern-dm2/MODEL_RECIPE_CATALOG.json';modern=read(modern_path)
e05_path=D+'r58-design/e05-candidate-manifest-and-portfolio.json';e05=read(e05_path)
x01_path=D+'r58-design/x01-toolchain-and-legacy-handoff.json';x01=read(x01_path)
ledger_path=D+'r59-final-convergence/delivery-ledger.json';ledger=read(ledger_path);dm3=ledger['dm3Research']
dm0tools=[]
for name in ['air-compliance','evidence','portfolio-inspection','repair-water','route-learning','workshop-inventory']:
    stem=D+'r55-domain-pipeline/d0-'+name
    dm0tools.append({'id':name,'entry':pin(stem+'-extension.mjs' if name!='portfolio-inspection' else stem+'.mjs'),'qualification':'HISTORICAL_NATIVE_RESEARCH_ONLY','evidenceContract':pin(D+'r55-domain-pipeline/d0-extension-consumption-contract.md')})
# No read of private data artifacts; metadata references to historical model recipes and negative dispositions.
dm2recipes=[]
for r in l01['recipes']:
    dm2recipes.append({**select(r,['id','entryDirs','receipt','base','historicalEntry']),'source':pin(l01_path),'disposition':'HISTORICAL_FIT_EXPORT_RESEARCH_EVIDENCE_NOT_NEW_EXECUTION_ADMISSION'})
dm2engine={k:pin(D+'r53-modern-dm2/'+p) for k,p in modern['engine'].items()}
dm2cross=[select(x,['id','model','status','source','fit','comparison','actualUniqueNativeCalls','actualModelProposals','actualModelPostGenerations','limits']) for x in cross['historicalActualComparison']['arms']]
# Explicitly preserve historical negative outcomes, not derive current ability from plan.
tools={'DM0':{'priority':'PREFERRED_IF_COMPLETE; verify exact domain rules; native comparator does not establish real-world truth','publicSkills':[skill[x] for x in ['StandardWorkflowSession','BoundedExpressionElement','solveAssignment','solveResourceSchedule','matchDecisionRows','selectAdaptivePlan']],'historicalTools':dm0tools,'actualEvidence':pin(ac04),'futureAllRouteDM0Optimal':a4['actual']['futureAllRouteOptimal']},
'DM1':{'poolConsumer':pin(V+'pool/verify-pool.mjs'),'roles': [skill[x] for x in ['SpecializedModelElement','SpecializedModelRole','createOperatorRole','createPolicyRole','createStateEstimationRole','createSimulationRole','createEvaluationRole']],'registeredEntry':pin(D+'r5_1-generation-core/registered_entry.py'),'registeredWorkflow':pin(D+'r5_1-generation-core/registered_workflow.mjs'),'historicalRecipeBoundary':pin(b01_path),'legacyRoutes':[select(x,['scopeId','route','decision','entry','boundary']) for x in b01['legacyRoutes']],'adaptive':{'skills':[skill[x] for x in ['pinAdaptiveProfile','pinAdaptiveManifest','pinAdaptivePlan','selectAdaptivePlan','executeAdaptivePlan','pinAdaptiveFeedback','pinAdaptiveDerivation']],'composition':pin(V+'adaptive/composition/verify.mjs'),'derivation':pin(V+'adaptive/derivation/derive.mjs'),'trainer':pin(V+'adaptive/derivation/trainer.mjs'),'lifecycle':pin(V+'adaptive/evolution/verify.mjs'),'diagnosis':pin(V+'adaptive/evolution/diagnose.mjs'),'validation':pin(V+'adaptive/validation/verify.mjs'),'evidence':[pin(ac02),pin(ac03),pin(ac04),pin(ac05)]},'negativeBoundary':'No default learned deployment. Historical mixed graph, negative queue and no extra composition gain; strong mechanism-informed DM0 preferred when available.'},
'DM2':{'selectedResearchPortfolio':modern['researchPortfolio'],'pinnedHistoricalBase':select(modern,['model','modelSHA256','runtimeCommit']),'recipeCatalog':pin(modern_path),'recipes':modern['recipes'],'engineSource':dm2engine,'additionalRecipeHandoff':pin(l01_path),'fourHistoricalRecipes':dm2recipes,'registeredScopes':[select(x,['scopeId','contractDigest','source','state']) for x in cross['registeredScopes']],'scopePlans':data_plans,'historicalCompactArms':dm2cross,'authority':'Historical source/reproduction and fit evidence only; no new fit or universal model qualification. DM2 semantic encoding/classification, not DM3 generation.'},
'DM3':{'historicalPortfolio': [select(x,['purpose','scopeId','contractDigest','disposition','capabilityVerdict','acceptedItemReceiptDigest']) for x in e05['portfolio']],'portfolioSource':pin(e05_path),'latestRecordedDevelopment':select(dm3,['status','provider','model','sharedTrainCases','domains','actualHistoricalNativeRowsConsumedForDiagnosis','distinctNativeReasons','providerActualCases','actualProviderCaseExposures','providerDraftPublished','actualModelQuality','teacherBenefit','qualification','adoption','remaining']),'latestRecordedSource':pin(ledger_path),'deepseekScope':pin(D+'r59-final-convergence/dm3-deepseek-only-scope.json'),'diagnosticConsumer':pin(D+'r59-final-convergence/dm3-native-diagnosis-consumer.mjs'),'baseline':pin(D+'r59-final-convergence/dm3-native-report-baseline.mjs'),'advisoryConsumer':pin(D+'r59-final-convergence/dm3-catalog-context-consumer-dev.mjs'),'authority':'Historical development, no new provider calls, no general purpose qualification, no adoption; fallback native ASK when needed.'},
'common':{'source':pin(x01_path),'legacyRoleBoundaries':[select(x,['role','currentAuthority']) for x in x01['routes']],'admissionTools':[pin(D+'r58-design/a02_controller.py'),pin(D+'r58-design/a02_admission.py')],'modelAssetAuthority': 'Catalog discovery is not authorization. Exact source/role/projection/guard/currentness and purpose-specific data admission remain required.'}}
experience_paths=[D+'experience-synthesis/R5_6_MODEL_ENGINEERING.md',D+'r58-design/attempt-experience-backfill.json',D+'r58-design/experience-recovery-batch-39-final-verification.json',D+'r59-final-convergence/experience-raw-status-overlay-07.json',R+'r2/me04/acceptance.json',R+'r3/ac01/acceptance.json',ac02,ac03,ac04,R+'r4/z02/acceptance.json']
experience=[pin(x) for x in experience_paths]
counts=collections.Counter(m['identity']['scope'] for m in models)
arch={('linear' if m['identity']['architecture']=='logistic' else m['identity']['architecture']) for m in models}
assert len(counts)==11 and len(arch)==9
result={'schema':'dh-v011x-evolution-assets/v1','version':'0.11.11','baseHead':BASE,'status':'SCOPED_INDEX_VERIFIED_MODEL_BYTES_METADATA_ONLY_HISTORICAL_DATA','totals':{'availableModels':60,'recoveredOriginals':56,'compatibleReplacement':2,'actualDerived':2,'originalUnrecovered':2,'modelScopes':len(counts),'architectureFamilies':len(arch),'roleFamilies':5,'historicalDomainPlans':len(data_plans),'historicalBatchMetadata':len(data_batches),'sourceOnlyLocators':len(source_only_refs),'newFits':0,'protectedDataPayloadsRead':0,'productionAdopted':0},'modelScopeCounts':dict(sorted(counts.items())),'architectureFamilies':sorted(arch),'models':models,'originalHolds':missing,'datasets':datasets,'roleToolchains':tools,'experienceSources':experience,'sourcePins':sorted(pins.values(),key=lambda p:p['path']),'remaining':[{'issue':1923,'disposition':'FINAL_EXACT_CI_DEFERRED'},{'issue':1876,'disposition':'20_ORIGINAL_RESEARCH_ADOPTION_OBLIGATIONS'},{'issue':1887,'disposition':'INDEPENDENT_QUALIFICATION_HOLD'},{'issue':1499,'disposition':'SEPARATE_DIS_QUALIFICATION'}],'limitations':['R2 public weight bundle and R3 data-only model bytes reverified; no model inference rerun or new fit. Source references to historical data are metadata-only and do not grant access.','Legacy models without a current explicit projection are technical assets only; verify the exact recipe and consumer before use, never infer semantic features from width.','Historical receipts describe scope-bound claims; current exact Z03 does not establish real-world qualification or release. Model role/Skill links do not imply all models support all roles.','No historical archive, raw training or test labels opened; historical recorded counts are not additive, not a fresh independent audit. Z04 owns actual consumer task routing; Z05 owns comprehensive experience backfill.']}
content=json.dumps(result,indent=2,ensure_ascii=False)+'\n'
if sys.argv[1:] == ['--write']:
    Path(OUT).write_text(content)
elif sys.argv[1:] == ['--check']:
    assert Path(OUT).read_text()==content,'STALE_ASSET_INDEX'
else:
    raise SystemExit('expected --write or --check')
print(json.dumps({'status':'EVOLUTION_ASSETS_'+sys.argv[1][2:].upper()+'_PASS','models':len(models),'scopeCount':len(counts),'architectures':len(arch),'historicalBatches':len(data_batches),'plans':len(data_plans),'sourceOnly':len(source_only_refs),'pinnedSources':len(pins),'roles':list(tools),'holds':len(missing),'protectedDataReads':0,'newFits':0}))
