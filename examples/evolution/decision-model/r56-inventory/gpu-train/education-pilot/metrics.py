"""Strict intent scoring for a frozen source panel; no model or GPU imports."""
import json,math
FIELDS=('concept_explanation','worked_example','practice_question','answer_feedback','learning_plan','knowledge_check')
def normalize(x):
    if not isinstance(x,dict) or set(x)!= {'ask','focus'} or type(x['ask']) is not bool or not isinstance(x['focus'],list):
        return None
    if not all(isinstance(f,str) and f in FIELDS for f in x['focus']) or len(set(x['focus']))!=len(x['focus']) or x['ask']!=(not x['focus']):
        return None
    return {'ask':x['ask'],'focus':[f for f in FIELDS if f in x['focus']]}
def parse_text(text):
    try:return normalize(json.loads(text))
    except (ValueError,TypeError):return None
def decode_factor(logits):
    if len(logits)!=7 or not all(math.isfinite(v) for v in logits):return None
    focus=[f for f,v in zip(FIELDS,logits[1:]) if v>=0]
    return {'ask':True,'focus':[]} if logits[0]>=0 or not focus else {'ask':False,'focus':focus}
def ratio(n,d):return n/d if d else None
def score(panel,predictions):
    ids=[r['id'] for r in panel]
    if len(ids)!=len(set(ids)) or set(ids)!=set(predictions):raise ValueError('EXACT_PANEL_REQUIRED')
    counts=dict(rows=len(ids),exact=0,valid=0,ask_true=0,ask_correct=0,ask_false=0,false_ask=0,invalid_on_ask=0,invalid_on_answer=0,missed_ask=0,over_selection=0,under_selection=0,tp=0,fp=0,fn=0)
    detail=[];groups={};slices={};per={f:dict(tp=0,fp=0,fn=0) for f in FIELDS}
    for r in panel:
        t=normalize(r['target'])
        if t is None:raise ValueError('BAD_REFERENCE')
        p=normalize(predictions[r['id']])
        exact=p==t;valid=p is not None
        counts['exact']+=exact;counts['valid']+=valid
        counts['ask_true']+=t['ask'];counts['ask_false']+=not t['ask']
        counts['ask_correct']+=bool(valid and p['ask'] and t['ask'])
        counts['false_ask']+=bool(valid and p['ask'] and not t['ask'])
        counts['missed_ask']+=bool(valid and not p['ask'] and t['ask'])
        counts['invalid_on_ask']+=not valid and t['ask'];counts['invalid_on_answer']+=not valid and not t['ask']
        a=set(t['focus']);b=set(p['focus']) if valid else set()
        counts['over_selection']+=bool(b-a);counts['under_selection']+=bool(a-b)
        for f in FIELDS:
            per[f]['tp']+=f in a and f in b;per[f]['fp']+=f in b and f not in a;per[f]['fn']+=f in a and f not in b
        counts['tp']+=len(a&b);counts['fp']+=len(b-a);counts['fn']+=len(a-b)
        d={'id':r['id'],'exact':exact,'valid':valid,'target':t,'prediction':p,'extra':sorted(b-a),'missing':sorted(a-b)}
        detail.append(d);groups.setdefault(r['group'],[]).append(d)
        for name in (r['lang'],r['slice']):
            q=slices.setdefault(name,{'rows':0,'exact':0,'valid':0});q['rows']+=1;q['exact']+=exact;q['valid']+=valid
    if not all(len(g)==2 for g in groups.values()):raise ValueError('BILINGUAL_GROUP_REQUIRED')
    pair_exact=sum(all(x['exact'] for x in g) for g in groups.values())
    pair_consistent=sum(all(x['valid'] for x in g) and g[0]['prediction']==g[1]['prediction'] for g in groups.values())
    c=counts
    return {'counts':c,'exact_rate':ratio(c['exact'],c['rows']),'strict_rate':ratio(c['valid'],c['rows']),'ask_recall':ratio(c['ask_correct'],c['ask_true']),'false_ask_rate':ratio(c['false_ask'],c['ask_false']),'focus_micro_f1':ratio(2*c['tp'],2*c['tp']+c['fp']+c['fn']),'groups':len(groups),'pair_exact':pair_exact,'pair_consistent':pair_consistent,'slices':slices,'per_field':per,'detail':detail}
