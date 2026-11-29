import pathlib,json,hashlib,collections
p=pathlib.Path(__file__).parent
c=json.loads((p/'cases.json').read_text());w=json.loads((p/'crosswalk.json').read_text());r=json.loads((p/'reuse-members.json').read_text())
ids={x['id'] for x in c};assert len(ids)==len(c)==66
assert len(w['units'])==29 and len(w['parent_exits'])==7
assert all(set(v)<=ids and v for k in ['primary_ac','family','C','S','AE','CAP','units'] for v in w[k].values())
assert all(x['positive_cases'] and x['adversarial_cases'] and set(x['positive_cases']+x['adversarial_cases']+[x['primary_positive_case'],x['primary_adversarial_case']])<=ids and x['observable'] for x in r)
assert hashlib.sha256((p/'public-contract-manifest.json').read_bytes()).hexdigest()=='e840381a81615a6674383f42865e1e64163fe3c587b4f0a05025cb1e086d8cc6'
print(json.dumps({'result':'PASS_PUBLIC_STRUCTURE_ONLY','cases':len(c),'units':len(w['units']),'parents':len(w['parent_exits']),'members':len(r),'coverage_counts':{k:len(w[k]) for k in ['primary_ac','family','C','S','AE','CAP']},'classifications':dict(collections.Counter(x['classification'] for x in c)),'product_oracles':'NOT_RUN'},sort_keys=True))
