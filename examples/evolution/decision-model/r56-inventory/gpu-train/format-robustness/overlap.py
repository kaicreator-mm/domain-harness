"""Read existing exact result objects; quantify complementary error, no routing fit."""
import pathlib,sys,json,hashlib
P=pathlib.Path
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 base=P.home()/'.cache/domain-harness/v01110'
 inv=base/'r56-inventory-pooling01/results';rep=base/'r56-gpu-train-77c3fee24ba5/repair-fusion';card=base/'r56-gpu-train-eb6d99b2c876/results'
 pairs=[('inventory-dev',inv/'last-dev.json','0cdaa63a12c2b77d17b8b9f146b49cadd4326e1cd2dbca342118138f9aa20f9c',inv/'fusion-dev.json','abdf5b1adfaa8ffe31cc6d3098a4bd9545bb1b6d09481d7b086499acbb0e1411'),('inventory-contrast',inv/'last-contrast.json','6f74cac5cd1c95265a7bf45fd9e88b0631c9f2a6712b7915db38c64996cfef85',inv/'fusion-contrast.json','414f7b31dc96bf69bd5f8637acc8fb9a785ca55e35de433fa47b94dfc7ff58fd'),('repair-dev',rep/'fusion-dev.json','9976fc97c5e981896c81bcb994e3d5b3ea49f23e6ad779b40e3630d91a129f50',card/'full-cardinality-result.json','8d996fac077c165723facad6b3476065daa486d3fc74bef302a919d46e1182a3')]
 result={}
 for name,p,h,q,j in pairs:
    assert sha(p)==h and sha(q)==j
    a,b=[{r['id']:r for r in json.loads(x.read_bytes())['metrics']['detail']} for x in (p,q)]
    assert a.keys()==b.keys() and all(a[k]['target']==b[k]['target'] for k in a)
    both=sum(a[k]['exact'] and b[k]['exact'] for k in a);first=sum(a[k]['exact'] and not b[k]['exact'] for k in a);second=sum(not a[k]['exact'] and b[k]['exact'] for k in a)
    result[name]={'rows':len(a),'bothCorrect':both,'firstOnly':first,'secondOnly':second,'neither':len(a)-both-first-second,'oracleUpperBound':both+first+second,'samePrediction':sum(a[k]['prediction']==b[k]['prediction'] for k in a),'resultSHA256':[h,j]}
 out=P(sys.argv[1]);out.write_text(json.dumps({'scope':'EXPOSED_AUTHOR_DIAGNOSTIC_NO_ROUTER_OR_SELECTION','results':result},indent=2));print(json.dumps(result))
if __name__=='__main__':main()
