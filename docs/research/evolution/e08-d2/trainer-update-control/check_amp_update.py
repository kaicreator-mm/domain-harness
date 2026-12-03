"""Minimal AMP step accounting correction; test actual CUDA optimizer/scheduler behavior.
Does not train a domain model or modify the shared Laya installation."""
import hashlib, json, pathlib, shutil, torch
root=pathlib.Path(__file__).resolve().parent
vendor=root.parent/"vendor"
source=vendor/"laya"/"train.py"
old=source.read_text()
anchor="                if scaler is not None:\n                    scaler.step(optimizer)\n                    scaler.update()\n                else:\n                    optimizer.step()\n                scheduler.step()"
replacement="""                before_updates = actual_updates
                before_scale = scaler.get_scale() if scaler is not None else None
                if scaler is not None:
                    scaler.step(optimizer)
                    scaler.update()
                else:
                    optimizer.step()
                applied = actual_updates == before_updates + 1
                if applied:
                    scheduler.step()
                elif actual_updates != before_updates:
                    raise RuntimeError("unexpected optimizer update count")
                planned_updates += 1
                print(json.dumps({"event":"TRAIN_UPDATE","planned":planned_updates,
                    "actual":actual_updates,"applied":applied,
                    "scale_before":before_scale,"scale_after":scaler.get_scale() if scaler is not None else None,
                    "lr":[g["lr"] for g in optimizer.param_groups]}),flush=True)"""
init="    scaler = torch.amp.GradScaler(\"cuda\") if amp and device.type == \"cuda\" else None"
init_replacement=init+"""
    actual_updates = 0
    planned_updates = 0
    def _count_update(*args, **kwargs):
        nonlocal actual_updates
        actual_updates += 1
    optimizer.register_step_post_hook(_count_update)"""
assert old.count(anchor)==1 and old.count(init)==1
# Do not change the original vendor. Only the isolated DH copy.
target=root/"vendor-fixed"
assert not target.exists()
shutil.copytree(vendor,target)
fixed=old.replace(anchor,replacement).replace(init,init_replacement)
if "import json" not in fixed: fixed="import json\n"+fixed
(target/"laya"/"train.py").write_text(fixed)
# Actual positive/negative CUDA control exercising the same step-hook algorithm.
p=torch.nn.Parameter(torch.tensor([1.0],device="cuda"))
opt=torch.optim.AdamW([p],lr=.01,weight_decay=0)
sched=torch.optim.lr_scheduler.CosineAnnealingLR(opt,T_max=3)
scaler=torch.amp.GradScaler("cuda",init_scale=128.)
counts={"actual":0}
def hook(*args,**kwargs): counts["actual"]+=1
opt.register_step_post_hook(hook)
records=[]
for bad in [True,False,True,False]:
    opt.zero_grad(set_to_none=True)
    loss=(p*p).sum()
    scaler.scale(loss).backward()
    if bad:p.grad.fill_(float("inf"))
    scaler.unscale_(opt)
    torch.nn.utils.clip_grad_norm_([p],1.)
    before=counts["actual"]; before_lr=opt.param_groups[0]["lr"]; before_scale=scaler.get_scale(); before_p=p.detach().clone()
    scaler.step(opt);scaler.update()
    applied=counts["actual"]==before+1
    if applied:sched.step()
    else:assert counts["actual"]==before
    row={"injected_nonfinite":bad,"applied":applied,"actual":counts["actual"],"scale_before":before_scale,"scale_after":scaler.get_scale(),"lr_before":before_lr,"lr_after":opt.param_groups[0]["lr"],"weight_changed":not torch.equal(before_p,p)}
    assert applied==(not bad)
    assert row["weight_changed"]==applied
    assert (row["lr_before"]!=row["lr_after"])==applied
    records.append(row)
assert counts["actual"]==2 and sched.last_epoch==2 and torch.isfinite(p).all()
result={"status":"AMP_SCHEDULER_CONTROL_PASS","device":torch.cuda.get_device_name(0),"torch":torch.__version__,"records":records,"actual_updates":2,"planned_updates":4,"scheduler_steps":sched.last_epoch,"original_trainer_sha256":hashlib.sha256(old.encode()).hexdigest(),"fixed_trainer_sha256":hashlib.sha256(fixed.encode()).hexdigest(),"scope":"CUDA optimizer/scaler/scheduler control only; patched upstream full-model loop not yet qualified"}
(root/"control-result.json").write_text(json.dumps(result,indent=2)+"\n")
print(json.dumps(result),flush=True)
