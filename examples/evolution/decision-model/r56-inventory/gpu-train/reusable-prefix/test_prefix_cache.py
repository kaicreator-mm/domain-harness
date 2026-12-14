import json,torch
from transformers import LlamaConfig,LlamaModel
from prefix_cache import FrozenPrefix
torch.set_num_threads(2)
torch.manual_seed(56)
def make():
    c=LlamaConfig(vocab_size=64,hidden_size=32,intermediate_size=64,num_hidden_layers=4,num_attention_heads=4,num_key_value_heads=2,max_position_embeddings=32,attention_dropout=0.0)
    c._attn_implementation='eager'
    m=LlamaModel(c).eval()
    m.requires_grad_(False)
    for p in m.layers[2:].parameters():p.requires_grad_(True)
    return m
m=make()
initial={k:v.clone() for k,v in m.state_dict().items()}
ids=torch.randint(0,64,(4,12));mask=torch.ones_like(ids);mask[1,10:]=0;pos=torch.arange(12)[None,:].expand_as(ids)
params=[p for p in m.parameters() if p.requires_grad]
target=torch.randn(4,12,32)
cache=FrozenPrefix(m,2,1<<20)
cache.capture('batch',ids,mask,pos)
cache.seal()
def fit(cached):
    m.load_state_dict(initial)
    # Reloading even frozen parameters invalidates previously captured versions.
    c=FrozenPrefix(m,2,1<<20) if cached else None
    if c:
        c.capture('batch',ids,mask,pos);c.seal()
    opt=torch.optim.AdamW(params,lr=1e-3)
    losses=[]
    for _ in range(3):
        opt.zero_grad(set_to_none=True)
        z=c.forward('batch',ids,mask,pos) if c else m(input_ids=ids,attention_mask=mask,position_ids=pos,use_cache=False).last_hidden_state
        loss=(z-target).square().mean()
        loss.backward();opt.step()
        losses.append(float(loss.detach()))
    if c:c.close()
    return losses,[p.detach().clone() for p in params]
a,x=fit(False);b,y=fit(True)
assert a==b and all(torch.equal(q,r) for q,r in zip(x,y))
checks=['three_step_loss_parity','three_step_parameter_parity','forward_bit_exact']
def rejects(fn,reason):
    try:fn()
    except ValueError as e:assert str(e)==reason,(e,reason)
    else:raise AssertionError(reason)
    checks.append(reason)
rejects(lambda:cache.forward('batch',ids,mask,pos),'PREFIX_MUTATED')
c=FrozenPrefix(m,2,1<<20)
rejects(lambda:c.forward('batch',ids,mask,pos),'CACHE_UNAVAILABLE')
c.capture('batch',ids,mask,pos)
rejects(lambda:c.capture('batch',ids,mask,pos),'CACHE_STATE')
c.seal()
rejects(lambda:c.forward('batch',ids.roll(1,0),mask,pos),'BATCH_DRIFT')
rejects(lambda:c.forward('missing',ids,mask,pos),'CACHE_UNAVAILABLE')
assert m.layers is c.layers and m.config.num_hidden_layers==4
checks.append('layout_restored')
c.close();assert c.bytes==0
rejects(lambda:c.forward('batch',ids,mask,pos),'CLOSED')
small=FrozenPrefix(m,2,1)
rejects(lambda:small.capture('batch',ids,mask,pos),'CACHE_BUDGET')
assert small.bytes==0 and not small.cache
m.layers[0].self_attn.q_proj.weight.requires_grad_(True)
rejects(lambda:FrozenPrefix(m,2,1<<20),'PREFIX_NOT_FROZEN')
m.layers[0].self_attn.q_proj.weight.requires_grad_(False)
m.train()
rejects(lambda:FrozenPrefix(m,2,1<<20),'EVAL_BACKBONE_REQUIRED')
print(json.dumps({'checks':checks,'count':len(checks),'nativeLosses':a,'cachedLosses':b,'scope':'SMALL_CPU_LLAMA_EXECUTION_FIXTURE_NO_DOMAIN_QUALITY'}))
