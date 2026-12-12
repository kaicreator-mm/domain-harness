"""Neutral assistant-only token contract. Native tokenization must be supplied separately.
Fixture tests are not native tokenizer or model evidence.
"""
import hashlib
import json

VOCAB = 130560
MAX_SEQUENCE = 256
MAX_TARGETS = 96


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':')).encode()).hexdigest()


# Frozen neutral phrases; no domain or evaluation labels. Calibration excluded from fit.
ROWS = [
    dict(id='T01', family='color', split='train', user='Repeat exactly: Amber.', answer='Amber.'),
    dict(id='T02', family='shape', split='train', user='Repeat exactly: Circle.', answer='Circle.'),
    dict(id='T03', family='letter', split='train', user='Repeat exactly: Beta.', answer='Beta.'),
    dict(id='T04', family='count', split='train', user='Repeat exactly: Seven.', answer='Seven.'),
    dict(id='C01', family='weather', split='cal', user='Repeat exactly: Cloud.', answer='Cloud.'),
    dict(id='C02', family='object', split='cal', user='Repeat exactly: Lantern.', answer='Lantern.'),
]


def compile_rows(rows, native_rows, eog_ids):
    """Validate native prompt/full token IDs and create shifted assistant-only positions.
    eog_ids must come from llama_vocab_is_eog on the exact model, not guessed IDs.
    This function does not authenticate the supplied native evidence.
    """
    require(isinstance(rows, list) and 0 < len(rows) <= 6, 'ROW_COUNT')
    require(isinstance(native_rows, dict) and len(native_rows) == len(rows), 'NATIVE_COUNT')
    require(isinstance(eog_ids, set) and bool(eog_ids) and all(type(i) is int and 0 <= i < VOCAB for i in eog_ids), 'EOG_SET')
    ids, families, prompts, sequences, out = set(), {}, set(), set(), []
    total = 0
    for row in rows:
        require(set(row) == {'id', 'family', 'split', 'user', 'answer'}, 'ROW_FIELDS')
        rid, family, split = row['id'], row['family'], row['split']
        require(all(isinstance(x, str) and x.strip() for x in (rid, family, row['user'], row['answer'])), 'ROW_VALUE')
        require(split in ('train', 'cal'), 'SPLIT')
        require(rid not in ids and rid in native_rows, 'ROW_ID')
        require(family not in families or families[family] == split, 'FAMILY_LEAK')
        ids.add(rid); families[family] = split
        n = native_rows[rid]
        require(set(n) == {'prompt', 'full'}, 'NATIVE_FIELDS')
        p, f = n['prompt'], n['full']
        require(all(isinstance(a, list) and all(type(i) is int and 0 <= i < VOCAB for i in a) for a in (p, f)), 'TOKEN_IDS')
        require(0 < len(p) < len(f)-1 and len(f) <= MAX_SEQUENCE, 'SEQUENCE_BUDGET')
        require(f[:len(p)] == p, 'PREFIX')
        require(f[-1] in eog_ids and not any(i in eog_ids for i in f[len(p):-1]), 'ASSISTANT_EOG')
        require(tuple(p) not in prompts and tuple(f) not in sequences, 'DUPLICATE_TOKEN_SEQUENCE')
        prompts.add(tuple(p)); sequences.add(tuple(f))
        targets = [{'position': j-1, 'target': f[j]} for j in range(len(p), len(f))]
        total += len(targets)
        require(total <= MAX_TARGETS, 'TARGET_BUDGET')
        out.append(dict(id=rid, family=family, split=split, promptTokens=len(p),
                        fullTokens=len(f), input=f[:-1], targets=targets))
    require(set(native_rows) == ids and {x['split'] for x in out} == {'train', 'cal'}, 'SPLIT_COVERAGE')
    return dict(schema='dh-neutral-compiled/v1', sourceDigest=digest(rows), rows=out,
                targetCount=total, trainIds=[x['id'] for x in out if x['split']=='train'],
                calIds=[x['id'] for x in out if x['split']=='cal'])


def self_test():
    import copy
    # Synthetic IDs for contract testing only. No claim about actual MiniCPM tokens.
    n = {r['id']: {'prompt': [10, 20+i], 'full': [10, 20+i, 40+i, 1]} for i, r in enumerate(ROWS)}
    checks = []
    def check(name, ok):
        require(ok, name); checks.append(name)
    def reject(name, change, reason):
        rows, ns, es = copy.deepcopy(ROWS), copy.deepcopy(n), {1}
        change(rows, ns, es)
        try:
            compile_rows(rows, ns, es)
        except ValueError as e:
            check(name, str(e)==reason)
        else:
            raise ValueError(name)
    a = compile_rows(ROWS, n, {1})
    check('4 train / 2 cal', len(a['trainIds'])==4 and len(a['calIds'])==2)
    check('assistant shifted positions', a['rows'][0]['targets']==[{'position':1,'target':40},{'position':2,'target':1}])
    check('prompt not supervised', all(t['position'] >= r['promptTokens']-1 for r in a['rows'] for t in r['targets']))
    check('last EOG supervised', all(r['targets'][-1]['target']==1 for r in a['rows']))
    check('deterministic', digest(a)==digest(compile_rows(ROWS,n,{1})))
    reject('family cross split', lambda r,n,e:r[4].update(family=r[0]['family']), 'FAMILY_LEAK')
    reject('duplicate id', lambda r,n,e:r[1].update(id=r[0]['id']), 'ROW_ID')
    reject('foreign split', lambda r,n,e:r[0].update(split='test'), 'SPLIT')
    reject('prefix mismatch', lambda r,n,e:n['T01']['full'].__setitem__(0,99), 'PREFIX')
    reject('missing EOG', lambda r,n,e:n['T01']['full'].__setitem__(-1,99), 'ASSISTANT_EOG')
    reject('early EOG', lambda r,n,e:n['T01']['full'].__setitem__(-2,1), 'ASSISTANT_EOG')
    reject('invalid token', lambda r,n,e:n['T01']['full'].__setitem__(-2,VOCAB), 'TOKEN_IDS')
    reject('boolean token', lambda r,n,e:n['T01']['full'].__setitem__(-2,True), 'TOKEN_IDS')
    reject('sequence too long', lambda r,n,e:n['T01']['full'].extend([1]*256), 'SEQUENCE_BUDGET')
    reject('missing native row', lambda r,n,e:n.pop('T01'), 'NATIVE_COUNT')
    reject('duplicate prompt', lambda r,n,e:n.update(T02=copy.deepcopy(n['T01'])), 'DUPLICATE_TOKEN_SEQUENCE')
    reject('missing EOG set', lambda r,n,e:e.clear(), 'EOG_SET')
    reject('no cal', lambda r,n,e:[x.update(split='train') for x in r], 'SPLIT_COVERAGE')
    reject('extra row field', lambda r,n,e:r[0].update(expected='x'), 'ROW_FIELDS')
    return {'status':'PASS_FIXTURE_ONLY','checks':checks,'sourceRows':ROWS,'sourceDigest':digest(ROWS),
            'fixtureCompiledDigest':digest(a),'nativeTokenizerCalls':0,'nativeCaptureRows':0,'fitUpdates':0}


if __name__ == '__main__':
    print(json.dumps(self_test(), ensure_ascii=False, indent=2))
