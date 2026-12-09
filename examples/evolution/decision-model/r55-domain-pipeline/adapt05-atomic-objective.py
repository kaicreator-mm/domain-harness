"""Model-independent label objective, standard library reference implementation.

Inputs are four label logits, not full-vocabulary logits. Caller must bind exact
native token IDs and freeze the output contract. No implicit business cost.
"""
import math
LABELS=('S','O','I','U')
def objective(logits,target,weight=1.,cost_row=None,risk_lambda=0.):
 if len(logits)!=4 or any(not math.isfinite(v) for v in logits) or target not in LABELS:raise ValueError('LABEL_LOGITS')
 if not math.isfinite(weight) or weight<=0 or not math.isfinite(risk_lambda) or risk_lambda<0:raise ValueError('WEIGHT')
 if cost_row is None:
  if risk_lambda:raise ValueError('EXPLICIT_COST_REQUIRED')
  cost_row=(0.,)*4
 if len(cost_row)!=4 or any(not math.isfinite(x) or x<0 for x in cost_row) or cost_row[LABELS.index(target)]!=0:raise ValueError('COST_ROW')
 i=LABELS.index(target);m=max(logits);z=[math.exp(x-m) for x in logits];total=sum(z);p=[x/total for x in z]
 ce=math.log(total)+m-logits[i];risk=sum(x*y for x,y in zip(p,cost_row))
 grad=[weight*(v-(j==i)+risk_lambda*v*(cost_row[j]-risk)) for j,v in enumerate(p)]
 return {'loss':weight*(ce+risk_lambda*risk),'weightedCE':weight*ce,'expectedCost':risk,'probabilities':p,'gradient':grad}
def full_vocab_contract(label_ids,vocab_size):
 if set(label_ids)!=set(LABELS) or len(set(label_ids.values()))!=4 or any(type(v)!=int or not 0<=v<vocab_size for v in label_ids.values()):raise ValueError('TOKEN_MAP')
 return [label_ids[k] for k in LABELS]
