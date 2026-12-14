"""Bounded training entry primitives. Formal domain fit is deliberately fail closed.
No reference/heldout reader. LR03D must supply independently pinned affected train export;
LR04A must justify and freeze recipe before a subsequent commit enables formal training.
"""
import argparse,hashlib,json,pathlib,sys
FORMAL_RELEASE=None
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def sha(b):return hashlib.sha256(b).hexdigest()
def encode_row(tok,row,max_tokens):
 if row["stage"] not in ("PROPOSE","ADVISE") or row["stage"]!=row["prompt"]["stage"]:raise ValueError("stage")
 # No row/family/reference IDs in the learned text. Exact output-only supervision.
 prompt="Return one JSON object.\nInput: "+canonical(row["prompt"])+"\nOutput:\n"
 target=canonical(row["completion"])
 a=tok.encode(prompt,add_special_tokens=False).ids;b=tok.encode(target,add_special_tokens=False).ids
 if not a or not b or len(a)+len(b)>max_tokens:raise ValueError("empty or oversize; no truncation")
 return {"input_ids":a+b,"labels":[-100]*len(a)+b,"promptTokens":len(a),"targetTokens":len(b)}
def collate(rows,pad_id):
 import torch
 if not rows:raise ValueError("empty batch")
 n=max(len(r["input_ids"]) for r in rows)
 return {"input_ids":torch.tensor([r["input_ids"]+[pad_id]*(n-len(r["input_ids"])) for r in rows],dtype=torch.long),"attention_mask":torch.tensor([[1]*len(r["input_ids"])+[0]*(n-len(r["input_ids"])) for r in rows],dtype=torch.long),"labels":torch.tensor([r["labels"]+[-100]*(n-len(r["labels"])) for r in rows],dtype=torch.long)}
def continuation_loss(logits,labels):
 import torch
 z=logits[:,:-1,:].contiguous().float();y=labels[:,1:].contiguous()
 if not (y!=-100).any():raise ValueError("no target")
 return torch.nn.functional.cross_entropy(z.reshape(-1,z.shape[-1]),y.reshape(-1),ignore_index=-100)
def require_formal_release():
 if FORMAL_RELEASE is None:raise RuntimeError("FORMAL_FIT_BLOCKED_PENDING_LR03D_LR03I_LR04A_FROZEN_RECIPE")
 return FORMAL_RELEASE
def main():
 a=argparse.ArgumentParser();a.add_argument("--formal",action="store_true");args=a.parse_args()
 if args.formal:require_formal_release()
 else:print(json.dumps({"status":"TECHNICAL_TRAIN_ENTRY_ONLY","formalRelease":None}))
if __name__=="__main__":main()
