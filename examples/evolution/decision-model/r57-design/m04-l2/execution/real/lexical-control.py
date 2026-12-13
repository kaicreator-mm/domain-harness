"""M04-L2 scope-proposal arm 3: matched train-only CPU lexical control.
Pure stdlib, zero model inference, zero GPU — the route comparator from the
frozen scope-proposal arms, runnable on the shared-lease "CPU parallel" track.
Ported line-for-line from education-typed-route/panel.py (feat/centroid/rows)
against the same authored fit pools (cross-domain-depth E[:3] + candidate-rank
G[0]); decisions are NOT_RUN here (the control has no evidence leg). Route
metrics follow execution/evaluate.mjs semantics against the frozen references.
Prints one honest JSON receipt."""
import collections,hashlib,importlib.util,json,math,pathlib,sys,unicodedata
HERE=pathlib.Path(__file__).resolve().parent
M04=HERE.parents[1]  # m04-l2 frozen data dir
GPU_TRAIN=M04.parents[1]/'r56-inventory'/'gpu-train'  # decision-model/r56-inventory/gpu-train
def load(n,path):
    s=importlib.util.spec_from_file_location(n,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
E=load('old_fit',GPU_TRAIN/'cross-domain-depth'/'panel.py').E
G=load('prior_rank',GPU_TRAIN/'education-candidate-rank'/'panel.py').G
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
FROZEN_PINS={
 'dev-input.json':'6716d7f863469462e00a586144832f2a3bd4b77c8219d00a7e6d38751189ea50',
 'dev-source.json':'dcecc2b24f9cb79123a3eefc2b292e620e7aa83a8d73aad7fe20e55547bb593a',
 'dev-reference.json':'306440d87622347e2e9d547d20c3052cd79c25b639dece4738d525e659a19713'}
for n,h in FROZEN_PINS.items():
    d=sha(M04/n)
    if d!=h:print(json.dumps({'schema':'dh-r57-m04-l2-lexical-control/v1','status':'ABORT_FROZEN_PIN_MISMATCH','file':n,'expected':h,'actual':d}));sys.exit(1)
def feat(s):
    s=unicodedata.normalize('NFKC',s).casefold()
    v=collections.Counter(s[i:i+n] for n in (2,3,4) for i in range(len(s)-n+1))
    norm=math.sqrt(sum(x*x for x in v.values()))
    return {k:x/norm for k,x in v.items()}
fit=[]
for k in range(7):
    for q in E[k][:3]+G[0][k]:
        for l in (0,1):fit.append(dict(text=q[l],label=k))
c={}
for r in fit:c.setdefault(r['label'],collections.Counter()).update(feat(r['text']))
for k,v in c.items():
    n=math.sqrt(sum(x*x for x in v.values()));c[k]={s:x/n for s,x in v.items()}
scenarios=json.loads((M04/'dev-input.json').read_bytes())
references=json.loads((M04/'dev-reference.json').read_bytes())
byref={r['family']:r for r in references}
outcomes=[];routeKnownExact=0;unresolvedAsk=0;absentAsk=0;wrongSpecific=0
for s in scenarios:
    ref=byref[s['family']]
    g=max(range(7),key=lambda k:sum(v*c[k].get(t,0) for t,v in feat(s['request']).items()))
    if g==6:route={'action':'ask','reason':'UNRESOLVED'}
    elif g in s['availableTypes']:route={'action':'select','type':g}
    else:route={'action':'ask','reason':'ABSENT'}
    asked=route['action']=='ask'
    known=ref['target'] in (3,5)
    if known:
        exact=route['action']=='select' and route['type']==ref['target']
        if exact:routeKnownExact+=1
        if route['action']=='select' and route['type']!=ref['target'] and route['type']!=6:wrongSpecific+=1
    else:
        exact=asked
        if route['action']=='select' and route['type']!=6:wrongSpecific+=1
        if ref['target']==6 and asked:
            if s['availableTypes'].count(3) and s['availableTypes'].count(5):unresolvedAsk+=1
            else:absentAsk+=1
    outcomes.append({'family':s['family'],'goal':g,'route':route,'routeExact':exact,'shape':('known' if known else ('unresolved' if s['availableTypes'].count(3) and s['availableTypes'].count(5) else 'absent'))})
receipt={
 'schema':'dh-r57-m04-l2-lexical-control/v1',
 'status':'REAL_CPU_LEXICAL_CONTROL_RESEARCH_ONLY',
 'backendKind':'cpu-lexical-centroid',
 'modelInference':False,'mock':False,
 'authority':'RESEARCH_ONLY_OWNER_ADMITTED_SINGLE_OPERATION_ARM3',
 'arm':'cpu-lexical-control',
 'fitPool':{'classes':7,'phrasesPerClass':len(fit)//7,'source':'cross-domain-depth E[:3] + education-candidate-rank G[0] (authored pools, repo files)'},
 'decisionLeg':'NOT_RUN (control has no evidence model; route comparator only)',
 'scenarios':len(scenarios),
 'routeMetrics':{'knownTargetRecall':routeKnownExact,'wrongSpecific':wrongSpecific,
                 'unresolvedAsk':unresolvedAsk,'absentAsk':absentAsk,
                 'knownDenominator':sum(1 for o in outcomes if o['shape']=='known'),
                 'unresolvedDenominator':sum(1 for o in outcomes if o['shape']=='unresolved'),
                 'absentDenominator':sum(1 for o in outcomes if o['shape']=='absent')},
 'routeGateReference':{'minKnownTargetRecall':44,'maxWrongSpecific':0,'minUnresolvedAsk':8,'minAbsentAsk':8},
 'overallRouteGate':'NOT_EVALUATED_AS_GATE (comparator arm; reported for comparison only)',
 'outcomes':outcomes,
 'dispatch':False,'qualification':False,'productionAuthorized':False}
print(json.dumps(receipt,ensure_ascii=False,indent=1))
