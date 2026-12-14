"""Coherent 64-state intent distribution (one ask state, 63 nonempty sets).
No fitted thresholds, no claim of calibration. Seven logit scores are additive."""
import itertools,math
FIELDS=tuple(['tenant_scope','service_identity','quote_amount','inspection_status','rule_source','rule_validity'])
STATES=((1,0,0,0,0,0,0),)+tuple((0,)+b for b in itertools.product((0,1),repeat=6) if any(b))
def decode(z):
    if len(z)!=7 or not all(math.isfinite(v) for v in z):return None
    # Ties prefer ask; otherwise fixed enumerated state order.
    s=max(STATES,key=lambda b:sum(a*v for a,v in zip(b,z)))
    return {'ask':bool(s[0]),'focus':[f for f,v in zip(FIELDS,s[1:]) if v]}
def joint_nll(torch,logits,labels):
    """Normalize scores across valid states only, differentiable in seven logits."""
    if logits.ndim!=2 or logits.shape!=labels.shape or logits.shape[1]!=7:raise ValueError('SHAPE')
    if not bool(((labels==0)|(labels==1)).all()) or not bool((labels[:,0].bool()==~labels[:,1:].bool().any(1)).all()):raise ValueError('INVALID_TARGET')
    states=torch.tensor(STATES,device=logits.device,dtype=logits.dtype)
    return (torch.logsumexp(logits@states.T,dim=-1)-(logits*labels).sum(-1)).mean()
