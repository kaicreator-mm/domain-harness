#!/usr/bin/env python3
"""Independent fixture consistency/reference arithmetic only; never imports SDK, solver, model or product outputs."""
import json, pathlib, itertools, collections
p=pathlib.Path(__file__).resolve().parent
i=json.loads((p/'inputs.json').read_text()); e=json.loads((p/'expected.json').read_text()); l=e['labels']
assert i['baseHead']==e['baseHead']
cat=i['catalog']; assert sum(int(n)*(1 if k%2==0 else 3) for k,n in enumerate(cat['isbn']))%10==0
for o in cat['orders']:
    v=cat['referencePriceCents']*o['quantity']; exp=l['catalog'][o['id']]
    assert exp==({'status':'COMPLETE','totalCents':v} if v<=o['budgetCents'] else {'status':'REJECT','reason':'BOOK_OVER_BUDGET'})
    assert l['catalog']['defect'+o['id']]=={'status':'COMPLETE','totalCents':cat['defectivePriceCents']*o['quantity']}
for o in cat['solidification']:
    a=o['priceCents']*o['initialQty']; b=o['priceCents']*o['revisedQty']
    assert l['catalog']['solidification'][o['id']]==dict(initialTotal=a,revisedTotal=b,increase=b-a,remainingBudget=o['budgetCents']-b,withinBudget=b<=o['budgetCents'])
# Independent enumerator: enumerate orderings on each machine (2!^3), then earliest
# legal starts on combined precedence graph. No production solver or SDK validator.
ts={t['id']:t for t in i['workshop']['tasks']}
machines=sorted({t['machine'] for t in ts.values()})
def optimum(pol):
    best=None
    for orders in itertools.product(*(list(itertools.permutations([k for k,t in ts.items() if t['machine']==m])) for m in machines)):
        deps={k:set(t['after']) for k,t in ts.items()}
        for order in orders:
            for a,b in zip(order,order[1:]): deps[b].add(a)
        end={}
        while len(end)<len(ts):
            ready=[k for k in ts if k not in end and deps[k]<=end.keys()]
            if not ready: break
            for k in ready:
                t=ts[k]; start=max([end[a] for a in deps[k]] or [0]); closed=set(pol['closed'].get(t['machine'],[]))
                while any(x in closed for x in range(start,start+t['duration'])): start+=1
                end[k]=start+t['duration']
        if len(end)==len(ts) and max(end.values())<=pol['horizon']:
            best=max(end.values()) if best is None else min(best,max(end.values()))
    return best
for pol in i['workshop']['policies']: assert optimum(pol)==l['workshop'][pol['id']]
assert len(i['transport']['cli']['stdin'].encode())==i['transport']['cli']['exactBytes']==11
assert len(i['transport']['http']['responseBody'].encode())==i['transport']['http']['responseLimit']==7
choices={c['id'] for c in i['decisionDefinition']['candidates']}
families=collections.defaultdict(set); counts=collections.Counter()
for group,targets in [(i['semanticCases'],l['semanticCases']),(i['v6']['rows'],l['v6'])]:
    assert len(group)==len(targets)==len({r['id'] for r in group})
    for r in group:
        assert set(r['semanticInput'])=={'utterance','priorVisibleMessages','workflowState'}
        assert targets[r['id']] in choices
        families[r['family']].add(r['split']); counts[r['split']]+=1
assert all(len(s)==1 for s in families.values())
assert counts=={'acceptance-only':5,'train':12,'calibration':4,'heldout':6}
for f in {r['family'] for r in i['v6']['rows']}:
    rows=[r for r in i['v6']['rows'] if r['family']==f]
    assert len(rows)==2 and rows[0]['semanticInput']['utterance']==rows[1]['semanticInput']['utterance']
    assert l['v6'][rows[0]['id']]!=l['v6'][rows[1]['id']]
assert set(l['professional'].values())<={x['id'] for x in i['professional']['corpus']}
ids=[x['id'] for xs in e['predicates'].values() for x in xs]; assert len(ids)==len(set(ids))
print(json.dumps({'status':'INDEPENDENT_REFERENCE_SELF_CHECK_PASS','businessArithmetic':'PASS','workshopOptima':l['workshop'],'splitCounts':dict(counts),'predicateCount':len(ids),'productExecution':'NOT_RUN'},sort_keys=True))
