import json,pathlib,sys,torch
from tokenizers import Tokenizer
from train_entry import encode_row,collate,continuation_loss,require_formal_release,sha
base=pathlib.Path(sys.argv[1]);rowsfile=pathlib.Path(__file__).with_name("m113-compact-train.json")
assert sha(rowsfile.read_bytes())=="cf4f5c52e775ccc63a82881082980eadab9a4d44fff07ee274f107e4cf190254"
assert sha((base/"tokenizer.json").read_bytes())=="18e309ad7f9c60037eaf26aca401a96128187cad2bdfa01a508dca7526bf6300"
tok=Tokenizer.from_file(str(base/"tokenizer.json"));rows=json.loads(rowsfile.read_bytes())
encoded=[encode_row(tok,r,1024) for r in rows]
assert len(encoded)==120
for x in encoded:
 assert x["labels"][:x["promptTokens"]]==[-100]*x["promptTokens"]
 assert x["labels"][x["promptTokens"]:]==x["input_ids"][x["promptTokens"]:]
b=collate(encoded[:4],0)
assert b["labels"].shape==b["input_ids"].shape==b["attention_mask"].shape
assert torch.all(b["labels"][b["attention_mask"]==0]==-100)
try:encode_row(tok,rows[0],1)
except ValueError:pass
else:raise AssertionError("oversize silently truncated")
try:require_formal_release()
except RuntimeError as e:assert "FORMAL_FIT_BLOCKED" in str(e)
else:raise AssertionError("formal release open")
# Tiny synthetic logits test only; no actual pretrained model fit.
z=torch.randn(1,4,5,requires_grad=True);labels=torch.tensor([[-100,-100,2,3]])
loss=continuation_loss(z,labels);loss.backward()
assert torch.isfinite(loss) and torch.isfinite(z.grad).all() and not z.grad[0,0].any() and not z.grad[0,3].any()
print(json.dumps({"status":"PASS_TECHNICAL_TRAIN_ENTRY","rows":120,"promptTokens":sum(x["promptTokens"] for x in encoded),"targetTokens":sum(x["targetTokens"] for x in encoded),"maxSequence":max(len(x["input_ids"]) for x in encoded),"oversizeRejected":True,"formalBlocked":True,"paddingMasked":True,"causalShiftGradient":True,"torch":torch.__version__,"formalFit":0,"modelTraining":0,"referenceAccess":"NONE"}))
