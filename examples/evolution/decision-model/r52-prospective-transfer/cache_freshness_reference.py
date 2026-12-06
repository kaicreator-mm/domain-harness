"""Prospective new domain for D1-11 preparation under R5.2, not formal fit admission.
Cache freshness/refresh decision, not queue allocation or maintenance failure.
Generate and seal independent-by-family synthetic references before any training.
"""
import argparse, collections, hashlib, json, math, random, shutil, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'r5_1-generation-core'))
from domain_pack import prepare, check_rows, registration, sha, write, digest
from generate import validate, project

SCOPE='r5.2.dm1.cache-freshness/v1'
FIELDS=['age','updateRate','readDemand','refreshExpense']
FLAGS={'force':'invalidated','available':'originAvailable'}
ACTIONS={'continue':'SERVE_CACHE','intervene':'REFRESH','ask':'DEFER'}
SPLITS={'train':(521170,48),'cal':(521171,16),'dev':(521172,16),'original':(521173,16),'range':(521174,16),'mechanism':(521175,16)}
REG={'schema':'r52-tabular-cost-registration/v1','scopeId':SCOPE,'contract':{'fields':FIELDS,'flags':FLAGS,'actions':ACTIONS,'costs':{'adverse':12,'intervene':2,'ask':4}},'recipes':['tree-cost','linear-cost'],'lossCap':12,'law':'Stale probability = 1-exp(-k*age*(0.2+2*updateRate)); stale loss 2+10*readDemand; REFRESH cost 0.5+3*refreshExpense; DEFER cost 2.5+2*readDemand. k=2.0 original, k=3.2 mechanism shift. Range shift changes visible features only. Native invalidated cache cannot be served; origin unavailable forbids refresh. Sample shared stale event from separate outcome RNG.','sourceDescription':'Fresh synthetic cache freshness with family correlated features; no real cache logs or product claims.','controls':['native-freshness','linear-cost-48']}
POLICY={'schema':'dh-r52-d1-11-prospective/v1','scopeId':SCOPE,'status':'PREPARATION_ONLY_FORMAL_D1_10_PREREQUISITE_OPEN','registrationProducer':'D1-03','implementationProducer':'D1-04','referenceProducer':'D1-05','consumer':'D1-11','dependsOn':['D1-10','D1-03/04/05 scoped evidence'],'priorScope':'r5.1.dm1.tabular-risk/v1','decisionPatterns':['DP02','DP08'],'trainingModes':['TM02','TM05'],'hypothesis':'Expected cache staleness penalty trades off against refresh resource cost and defer service cost. Different decision mechanism from queue capacity and binary equipment risk. Native legality and deterministic control retained.','seeds':{k:v[0] for k,v in SPLITS.items()},'families':{k:v[1] for k,v in SPLITS.items()},'variantsPerFamily':5,'trainingSizes':[24,48],'recipes':['tree-cost','linear-cost'],'controls':{'native-freshness':'Fixed engineering heuristic p=min(1,age*(0.25+1.5*updateRate)), stale cost p*(2+10*readDemand), other costs exact.','linear-cost-48':'Train-only direct action-cost regression, 48 families; compare on dev, choose strongest feasible control before heldout; no tuning.'},'thresholds':{'hardViolations':0,'necessaryNonDeferCoverage':0.9,'minAbsoluteExpectedGain':0.05,'minRelativeExpectedGain':0.05,'familyBootstrapLowerExclusive':0,'bootstrapSamples':10000,'bootstrapSeed':123},'calibration':'No learned score offset or hyperparameter sweep; use cal for frozen feasibility diagnostics, dev for strongest feasible baseline selection; freeze before research evaluation.','sourceAuthority':'SYNTHETIC_INTERNAL_RESEARCH_ONLY','originalWitnessCrosswalk':'ADDITIVE_NO_ORIGINAL_WITNESS_SUBSTITUTION','heldoutRule':'Train stage reads only train-export, registration and manifest; do not consume cal/dev/research to fit. Freeze actual candidate and baseline before evaluating research strata.','limits':['No formal fit until D1-10 and scoped registration/implementation/reference requirements satisfied.','No product Q or adoption.','No reclassification of old queue scope, no duplicate historical experiment.','Only this novel scope is prepared, not full D1-11 closure.']}
def mask(v):
    if v['invalidated']:return ['REFRESH' if v['originAvailable'] else 'DEFER']
    return ['SERVE_CACHE']+(['REFRESH'] if v['originAvailable'] else [])+['DEFER']
def law(v,split):
    p=1-math.exp(-(3.2 if split=='mechanism' else 2.0)*v['age']*(.2+2*v['updateRate']))
    return p,2+10*v['readDemand'],.5+3*v['refreshExpense'],2.5+2*v['readDemand']
def rows(split):
    seed,n=SPLITS[split]; rng=random.Random(seed); outcome=random.Random(seed+100000)
    out=[]
    for f in range(n):
        centers=[rng.uniform(.12,.88) for _ in FIELDS]
        for i in range(5):
            vals=[max(0.,min(1.,x+rng.uniform(-.11,.11))) for x in centers]
            if split=='range':
                vals[0]=.75+.25*vals[0];vals[1]=.6+.4*vals[1]
            v=dict(zip(FIELDS,[round(x,8) for x in vals]))
            v.update(invalidated=i==0 and f%4==0,originAvailable=(i+f)%5!=0)
            p,stale,refresh,defer=law(v,split)
            cost={'SERVE_CACHE':p*stale,'REFRESH':refresh,'DEFER':defer}
            realized={'SERVE_CACHE':stale*int(outcome.random()<p),'REFRESH':refresh,'DEFER':defer}
            family=f'cache-{split}-{f:03d}'
            z={'id':f'{family}-{i}','family':family,'visible':v,'costs':{a:cost[a] for a in mask(v)}}
            if split!='train':z['realized']={a:realized[a] for a in mask(v)}
            out.append(z)
    return out
def main(root):
    root.mkdir(parents=True,exist_ok=False)
    write(root/'registration.json',REG);write(root/'stage-policy.json',POLICY)
    data={s:rows(s) for s in SPLITS}
    write(root/'train-export.json',{'schema':'r52-tabular-cost-train/v1','scopeId':SCOPE,'familyOrder':list(dict.fromkeys(z['family'] for z in data['train'])),'states':data['train']})
    for s in SPLITS:
        if s!='train':write(root/(s+'.json'),data[s])
    base=prepare(root);r=registration(root)
    ids=set();families=set();visible=set();counts={};checks=0
    for s,rr in data.items():
        a,b,c=check_rows(rr,r,SPLITS[s][1],s!='train')
        assert not(ids&a or families&b or visible&c)
        ids|=a;families|=b;visible|=c
        opt=collections.Counter();forced=0;available=0;required=0
        for z in rr:
            v=z['visible'];p,stale,refresh,defer=law(v,s)
            costs={'SERVE_CACHE':p*stale,'REFRESH':refresh,'DEFER':defer}
            assert set(z['costs'])==set(mask(v)) and all(abs(x-costs[k])<1e-12 for k,x in z['costs'].items())
            checks+=1
            if len(z['costs'])==1:forced+=1
            else:
                opt[min(z['costs'],key=z['costs'].get)]+=1
                required+=min(z['costs'].values())<z['costs']['DEFER']-1e-9
            available+=int(v['originAvailable'])
        assert forced>0 and required>0 and len(opt)>=2 and available<len(rr)
        counts[s]={'rows':len(rr),'families':len(b),'forced':forced,'available':available,'necessaryNonDefer':required,'residualOptima':dict(opt)}
    # Only actual training-consumption projection, no estimator fit.
    stage=root/'train-only'
    stage.mkdir()
    for f in ['registration.json','train-export.json','reference-manifest.json']:
        shutil.copyfile(root/f,stage/f)
    projected=[]
    for recipe in REG['recipes']:
        for n in (24,48):
            c=json.loads((root/f'config-{recipe}-{n}.json').read_text());rr,fields=validate(c)
            x,used,seal=project(c,stage,rr,fields,base['manifestSha256'])
            assert all(len(z['x'])==len(fields) for z in x)
            projected.append({'recipe':recipe,'families':n,'legalRows':len(x),'consumedDigest':used,'configSha256':sha(root/f'config-{recipe}-{n}.json')})
    assert set(p.name for p in stage.iterdir())=={'registration.json','train-export.json','reference-manifest.json'}
    formal={'schema':'dh-r52-cache-prospective-freeze/v1','scopeId':SCOPE,'status':'FRESH_REFERENCE_PREPARED_NOT_FORMAL_FIT_ADMITTED','policySha256':sha(root/'stage-policy.json'),'registrationSha256':sha(root/'registration.json'),'generatorSha256':sha(Path(__file__)),'baseManifestSha256':base['manifestSha256'],'calSha256':sha(root/'cal.json'),'splits':{s:{**counts[s],'sha256':sha(root/('train-export.json' if s=='train' else s+'.json'))} for s in SPLITS},'crossSplitOverlap':0,'lawChecks':checks,'projection':projected,'fits':0,'workflowCalls':0,'formalD1_11':'NOT_COMPLETE','qualification':'NOT_QUALIFIED','release':'NO'}
    write(root/'prospective-freeze.json',formal)
    print(json.dumps(formal,sort_keys=True))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('out',type=Path);main(p.parse_args().out)
