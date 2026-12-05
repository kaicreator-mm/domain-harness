"""Verify actual sealed train schedule and slot-invariant differentiable objective."""
import json,pathlib,sys,torch
import family_contrast as f
rows=[json.loads(x) for x in pathlib.Path(sys.argv[1]).read_text().splitlines()]
assert len(rows)==126
for e in range(5):
 a=f.epoch_batches(rows,110,e);assert a==f.epoch_batches(rows,110,e)
 assert len(a)==63
 pairs=[(rows[i],rows[j]) for (i,j),v in a if v]
 assert pairs and all(f.eligible(x,y) for x,y in pairs)
 print(json.dumps({"epoch":e+1,"batches":len(a),"pairs":len(pairs),"domains":dict(__import__('collections').Counter(json.loads(x["state"])["decisionId"] for x,y in pairs))}))
x=torch.tensor([[0.,0.,0.],[0.,0.,0.]],requires_grad=True)
y=f.contrast(x,["a","b"],[["a","b","abstain"],["b","abstain","a"]]);assert y.item()==1;y.backward()
assert torch.equal(x.grad,torch.tensor([[-.5,.5,0.],[-.5,0.,.5]]))
z=torch.tensor([[3.,0.,0.],[3.,0.,0.]])
assert f.contrast(z,["a","b"],[["a","b","abstain"],["b","abstain","a"]]).item()==0
assert f.contrast(z[:,[1,0,2]],["a","b"],[["b","a","abstain"],["abstain","b","a"]]).item()==0
print("FAMILY_CONTRAST_SCHEDULE_AND_SLOT_GRADIENT_PASS")
