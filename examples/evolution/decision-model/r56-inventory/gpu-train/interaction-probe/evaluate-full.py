import pathlib,sys,json,hashlib,itertools
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'coherent-head'))
sys.path.insert(0,str(root.parent/'postfit'))
sys.path.insert(0,str(root.parent/'contrast'))
from structured import STATES,FIELDS
from metrics import score
from contrast_metrics import compare
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    import torch
    from safetensors.torch import load_file
    torch.set_num_threads(2)
    out=P(sys.argv[1]);fit=json.loads((out/'fit/summary.json').read_bytes())
    cap=json.loads((out/'eval-capture.json').read_bytes());f=out/'eval-features.safetensors'
    assert cap['status']=='EVAL_FEATURES_COMPLETE' and cap['rows']==128 and sha(f)==cap['featureSHA256']
    assert cap['parentSHA256']=='57e1a314988e08161f1a9de5b4456e474321cad67b1b934e7eef1aa9d1513bdc'
    d=load_file(str(f),device='cpu');x=d['features'];assert x.shape==(128,2048) and bool(torch.isfinite(x).all())
    st=torch.tensor(STATES,dtype=torch.float32);pair=torch.stack([st[:,i]*st[:,j] for i,j in itertools.combinations(range(1,7),2)],dim=1)
    panels=[('dev','postfit/diagnostic.json','9b7b9cb07f27ea62f78a9289059c8340f27baedb23c7dbf545f2b04fe27107d6'),('contrast','contrast/panel.json','9a06efef5853882805792bd9290e670bd9fcf3802dd1bd9041b32158d0f7ec7d')]
    results={}
    for name in ('unary','pairwise'):
        p=out/'fit'/f'{name}.safetensors';assert sha(p)==fit[name]['headSHA256'];a=load_file(str(p),device='cpu')
        assert fit[name]['updates']==128
        with torch.inference_mode():
            z=(x@a['unary.weight'].T+a['unary.bias'])@st.T
            if name=='pairwise':z=z+(x@a['interaction.weight'].T+a['interaction.bias'])@pair.T
            assert bool(torch.isfinite(z).all())
            pred=st[z.argmax(1)].tolist()
        for k,(panel,rel,h) in enumerate(panels):
            p=root.parent/rel;assert sha(p)==h;rows=json.loads(p.read_bytes())['rows']
            assert cap['ids'][k*64:(k+1)*64]==[panel+':'+r['id'] for r in rows]
            q={r['id']:{'ask':bool(b[0]),'focus':[v for v,t in zip(FIELDS,b[1:]) if t]} for r,b in zip(rows,pred[k*64:(k+1)*64])}
            m=score(rows,q);r={'metrics':m,'panelSHA256':h,'headSHA256':fit[name]['headSHA256'],'evalFeatureSHA256':sha(f),'scope':'EXPOSED_AUTHOR_DEV_NOT_INDEPENDENT'}
            if panel=='contrast':r['contrastMetrics']=compare(rows,q)
            fp=out/f'{name}-{panel}.json';fp.write_text(json.dumps(r,indent=2))
            results[f'{name}/{panel}']={'exact':m['counts']['exact'],'falseAsk':m['counts']['false_ask'],'askCorrect':m['counts']['ask_correct'],'F1':m['focus_micro_f1'],'multi':m['slices']['multi'],'allFour':r.get('contrastMetrics',{}).get('all_four_exact'),'resultSHA256':sha(fp)}
    with (out/'summary.json').open('x') as f:json.dump(results,f,indent=2)
    print(json.dumps(results),flush=True)
if __name__=='__main__':main()
