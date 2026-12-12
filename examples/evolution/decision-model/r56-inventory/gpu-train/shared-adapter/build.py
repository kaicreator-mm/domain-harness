import pathlib,json,hashlib,random,collections
P=pathlib.Path;root=P(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(x,s):
 if not x:raise ValueError(s)
def main():
 import sys
 inv,out=P(sys.argv[1]),P(sys.argv[2]);rep=root.parent/'repair-transfer/train.jsonl'
 need(sha(inv)=='2e1e79c2b3f16ed3e52f0c063f4f3b0257125710c3d9ae82926fe95e2c0345c5','INVENTORY')
 need(sha(rep)=='79f64451db215899b55c889c1fb7e927337937ab23147ed4f255b1359b68e48d','REPAIR')
 rows=[json.loads(l) for l in inv.read_text().splitlines()];r=[json.loads(l) for l in rep.read_text().splitlines()]
 need(len(rows)==2048 and len(r)==514,'ROWS')
 g=collections.defaultdict(list)
 for x in rows:g[x['family']].append(x)
 need(len(g)==1024 and all(len(v)==2 for v in g.values()),'GROUPS')
 bins=collections.defaultdict(list)
 for v in g.values():bins[len(v[0]['target']['focus'])].append(v)
 # Fixed proportional quotas, largest remainder; no evaluation access.
 rng=random.Random(561215);counts={k:len(v)*257//1024 for k,v in bins.items()}
 for k in sorted(bins,key=lambda k:(-(len(bins[k])*257%1024),k))[:257-sum(counts.values())]:counts[k]+=1
 pairs=[]
 for k,v in sorted(bins.items()):
    rng.shuffle(v);pairs.extend(v[:counts[k]])
 rng.shuffle(pairs)
 z=[]
 for i,v in enumerate(pairs):
    z.extend(dict(x,domain='inventory') for x in v)
    z.extend(dict(x,domain='repair') for x in r[2*i:2*i+2])
 need(len(z)==1028 and len({x['id'] for x in z})==1028,'MIX')
 out.write_text(''.join(json.dumps(x,ensure_ascii=False,separators=(',',':'))+'\n' for x in z))
 print(json.dumps({'sha':sha(out),'rows':len(z),'inventoryGroupCardinality':counts,'repairGroups':257}))
if __name__=='__main__':main()
