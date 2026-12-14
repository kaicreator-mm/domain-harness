"""Evaluate unchanged fitted heads on paired native original/framed features."""
import pathlib,sys,json,math,hashlib,importlib.util,itertools
P=pathlib.Path;root=P(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(v,msg):
 if not v:raise ValueError(msg)
def module(p):
 spec=importlib.util.spec_from_file_location('domain_metrics',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def main():
 import torch
 from safetensors.torch import load_file
 torch.set_num_threads(2);out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
 inv=base/'r56-inventory-pooling01/results';rep=base/'r56-gpu-train-77c3fee24ba5/repair-fusion';card=base/'r56-gpu-train-eb6d99b2c876/results'
 panels=[('inventory-dev','postfit/diagnostic.json','9b7b9cb07f27ea62f78a9289059c8340f27baedb23c7dbf545f2b04fe27107d6'),('inventory-contrast','contrast/panel.json','9a06efef5853882805792bd9290e670bd9fcf3802dd1bd9041b32158d0f7ec7d'),('repair-dev','repair-transfer/dev.json','f9e3a80a2af195170baff1459a9432761c4c5b868c4742cf6af77fa83537725c')]
 heads={'inventory':[('last',inv/'last.safetensors','d0bf647397ff6eba1c824587920bbc25ffd48f7271f9505f2a8e2a7d9456cf77'),('fusion',inv/'fusion.safetensors','69f02b19ba3ccde391da1acd305bb8b64801086fb21258361e45ea4d034938bc')],'repair':[('last',rep/'last.safetensors','6c58a3725646418998de4d9967fce67393518e9e3fb3e17a579039b534ff316e'),('fusion',rep/'fusion.safetensors','c5f9608fc4e8eb6cb3e23eeacbfac2e6d10871e1381213ee0127178c63e798e2'),('cardinality',card/'full-cardinality.safetensors','35c6913decd820e60c9b9bf6c838ff4ed385e15117343ebfc58a00874b1ef3b5')]}
 st=torch.tensor([(1,0,0,0,0,0,0)]+[(0,)+b for b in itertools.product((0,1),repeat=6) if any(b)],dtype=torch.float32);counts=st[:,1:].sum(1).long()
 result={}
 for panel,rel,pin in panels:
    d=panel.split('-')[0];p=root.parent/rel;need(sha(p)==pin,'PANEL');rr=json.loads(p.read_bytes())['rows']
    met=module(root.parent/('postfit/metrics.py' if d=='inventory' else 'repair-transfer/metrics.py'));z={}
    for variant in ('original','framed'):
        stem=out/'features'/(panel+'-'+variant);f=stem.with_suffix('.safetensors');r=json.loads(stem.with_suffix('.json').read_bytes())
        q=[v['question'] if variant=='original' else ('Request:\n' if v['lang']=='en' else '请求：\n')+v['question']+'\n' for v in rr]
        h=hashlib.sha256(json.dumps(q,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        need(r['sourceSHA256']==pin and r['featureSHA256']==sha(f) and r['questionSHA256']==h and r['ids']==[v['id'] for v in rr] and r['parentSHA256']=='57e1a314988e08161f1a9de5b4456e474321cad67b1b934e7eef1aa9d1513bdc','CAPTURE_PIN')
        z[variant]=load_file(str(f));need(all(v.shape==(64,2048) and bool(torch.isfinite(v).all()) for v in z[variant].values()),'FEATURE')
    for name,head,h in heads[d]:
        need(sha(head)==h,'HEAD');s=load_file(str(head));pred={};metrics={}
        for variant in ('original','framed'):
            v=z[variant];x=v['features'] if name=='last' else torch.cat((v['features'],v['userMean']),1)/math.sqrt(2)
            with torch.inference_mode():
                if name=='cardinality':
                    energy=torch.nn.functional.linear(x,s['unary.weight'],s['unary.bias'])@st.T+torch.nn.functional.linear(x,s['card.weight'],s['card.bias'])[:,counts]
                else:energy=torch.nn.functional.linear(x,s['weight'],s['bias'])@st.T
                need(bool(torch.isfinite(energy).all()),'ENERGY');b=st[energy.argmax(1)].tolist()
            pred[variant]={r['id']:{'ask':bool(t[0]),'focus':[f for f,a in zip(met.FIELDS,t[1:]) if a]} for r,t in zip(rr,b)}
            metrics[variant]=met.score(rr,pred[variant])
        a,b=[{v['id']:v for v in metrics[k]['detail']} for k in ('original','framed')]
        m={'originalExact':metrics['original']['counts']['exact'],'framedExact':metrics['framed']['counts']['exact'],'unchanged':sum(a[k]['prediction']==b[k]['prediction'] for k in a),'gained':sum(not a[k]['exact'] and b[k]['exact'] for k in a),'lost':sum(a[k]['exact'] and not b[k]['exact'] for k in a),'originalF1':metrics['original']['focus_micro_f1'],'framedF1':metrics['framed']['focus_micro_f1'],'headSHA256':h}
        dest=out/(panel+'-'+name+'.json');dest.write_text(json.dumps({'scope':'FORMAT_PERTURBATION_OF_EXPOSED_AUTHOR_PANEL','summary':m,'metrics':metrics},indent=2))
        result[panel+'/'+name]=dict(m,resultSHA256=sha(dest))
 (out/'summary.json').write_text(json.dumps(result,indent=2));print(json.dumps(result),flush=True)
if __name__=='__main__':main()
