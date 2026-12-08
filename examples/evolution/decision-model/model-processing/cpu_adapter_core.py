"""CPU mathematical adapter core; synthetic tensors only, no native model dispatch."""
import hashlib
import io
import json
import math
import resource
import time
import torch
import torch.nn.functional as F


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def logits_delta(h, a, b):
    return (h @ a.T) @ b.T


def softcap(z, cap=None):
    if cap is None:
        return z
    require(math.isfinite(cap) and cap > 0, "CAP")
    return cap * torch.tanh(z / cap)


def full_ce(h, z, y, a, b, cap=None):
    require(h.ndim == z.ndim == a.ndim == b.ndim == 2, "DIMENSIONS")
    require(h.shape[0] == z.shape[0] == y.numel() and h.shape[1] == a.shape[1] and a.shape[0] == b.shape[1] and b.shape[0] == z.shape[1], "SHAPES")
    require(y.ndim == 1 and y.dtype == torch.int64 and bool(((y >= 0) & (y < z.shape[1])).all()), "LABELS")
    return F.cross_entropy(softcap(z + logits_delta(h, a, b), cap), y)


def rms(x, weight=None):
    y = x * torch.rsqrt(x.square().mean(-1, keepdim=True) + 1e-6)
    return y if weight is None else y * weight


def coupled_kv(raw, k_norm):
    # Gemma full layer: shared pre-normalization K projection, distinct branches.
    # No RoPE, attention, quantized native kernel, or complete block is claimed.
    return rms(raw, k_norm), rms(raw)


def fit_fixture(hidden, output, mode, cap=None, steps=12):
    g = torch.Generator().manual_seed(291 + hidden + output)
    h = torch.randn(10, hidden, generator=g) / math.sqrt(hidden)
    z = torch.randn(10, output, generator=g) * 0.3
    y = torch.arange(10, dtype=torch.long) * 7
    require(output > 70, "FIXTURE_OUTPUT")
    a = (torch.randn(4, hidden, generator=g) * 0.02).requires_grad_()
    b = torch.zeros(output, 4, requires_grad=True)
    a0, b0 = a.detach().clone(), b.detach().clone()
    frozen = [h.clone(), z.clone(), y.clone()]
    train = slice(0, 8)
    cal = slice(8, 10)
    def loss(rows):
        return full_ce(h[rows], z[rows], y[rows], a, b, cap)
    with torch.no_grad():
        initial = float(loss(train)); initial_cal = float(loss(cal))
        require(torch.equal(logits_delta(h, a, b), torch.zeros_like(z)), "ZERO_DELTA")
    opt = torch.optim.Adam([a, b], lr=0.04)
    curve = []
    for _ in range(steps):
        opt.zero_grad(set_to_none=True)
        l = loss(train); l.backward()
        require(all(bool(torch.isfinite(x.grad).all()) for x in (a, b)), "GRADIENT_FINITE")
        opt.step()
        with torch.no_grad(): curve.append(float(loss(train)))
    with torch.no_grad():
        require(curve[-1] < initial and not torch.equal(a, a0) and not torch.equal(b, b0), "FIT_NO_IMPROVEMENT")
        require(all(torch.equal(x, v) for x, v in zip((h, z, y), frozen)), "FROZEN_DRIFT")
        final_cal = float(loss(cal))
        f = io.BytesIO(); torch.save({"a": a.detach(), "b": b.detach()}, f); raw = f.getvalue()
        w = torch.load(io.BytesIO(raw), weights_only=True)
        parity = float((logits_delta(h, a, b) - logits_delta(h, w["a"], w["b"])).abs().max())
        require(parity == 0, "CHECKPOINT_RELOAD")
    return {"mode": mode, "hidden": hidden, "output": output, "rank": 4, "params": a.numel()+b.numel(), "updates": steps,
            "trainRows": 8, "calRows": 2, "initialCE": initial, "finalCE": curve[-1], "calBefore": initial_cal, "calAfter": final_cal,
            "curve": curve, "checkpointSHA256": hashlib.sha256(raw).hexdigest(), "checkpointBytes": len(raw), "reloadDeltaError": parity}


def fit_coupled_fixture(steps=12):
    g = torch.Generator().manual_seed(2904)
    h = torch.randn(10, 3840, generator=g) / math.sqrt(3840)
    raw = torch.randn(10, 512, generator=g)
    weight = torch.rand(512, generator=g) + 0.5
    target = raw + (h @ torch.randn(4, 3840, generator=g).T) @ (torch.randn(512, 4, generator=g)*0.5).T
    tk, tv = coupled_kv(target, weight)
    a = (torch.randn(4, 3840, generator=g)*0.02).requires_grad_()
    b = torch.zeros(512, 4, requires_grad=True)
    def loss(rows):
        k, v = coupled_kv(raw[rows]+logits_delta(h[rows],a,b),weight)
        return F.mse_loss(k,tk[rows])+F.mse_loss(v,tv[rows])
    with torch.no_grad():
        initial=float(loss(slice(0,8))); cal0=float(loss(slice(8,10)))
    opt=torch.optim.Adam([a,b],lr=0.04)
    curve=[]
    for _ in range(steps):
        opt.zero_grad(set_to_none=True); loss(slice(0,8)).backward()
        require(all(bool(torch.isfinite(x.grad).all()) for x in (a,b)),"COUPLED_GRADIENT")
        opt.step()
        with torch.no_grad():curve.append(float(loss(slice(0,8))))
    with torch.no_grad():
        require(curve[-1]<initial,"COUPLED_FIT")
        cal1=float(loss(slice(8,10)))
        f=io.BytesIO();torch.save({"a":a.detach(),"b":b.detach()},f);raw_bytes=f.getvalue()
        w=torch.load(io.BytesIO(raw_bytes),weights_only=True)
        parity=float((logits_delta(h,a,b)-logits_delta(h,w["a"],w["b"])).abs().max())
        require(parity==0,"COUPLED_RELOAD")
    return {"mode":"GEMMA_COUPLED_KV_RMS_SYNTHETIC","hidden":3840,"output":512,"rank":4,"params":a.numel()+b.numel(),"updates":steps,
            "trainRows":8,"calRows":2,"initialMSE":initial,"finalMSE":curve[-1],"calBefore":cal0,"calAfter":cal1,"curve":curve,
            "checkpointSHA256":hashlib.sha256(raw_bytes).hexdigest(),"checkpointBytes":len(raw_bytes),"reloadDeltaError":parity}


def tests():
    checks = []
    def check(name, ok):
        require(ok, name); checks.append(name)
    g = torch.Generator().manual_seed(29)
    h = torch.randn(3, 5, dtype=torch.float64, generator=g)
    z = torch.randn(3, 7, dtype=torch.float64, generator=g)*12
    y = torch.tensor([0, 2, 5]); a = torch.randn(2, 5, dtype=torch.float64, generator=g).requires_grad_()
    b = torch.randn(7, 2, dtype=torch.float64, generator=g).requires_grad_()
    for cap in (None, 30.0):
        check("full CE gradcheck " + str(cap), torch.autograd.gradcheck(lambda a,b:full_ce(h,z,y,a,b,cap),(a,b),eps=1e-6,atol=1e-6,rtol=1e-4))
    x = torch.randn(2, 3, 4, dtype=torch.float64, generator=g).requires_grad_()
    k = torch.randn(4, dtype=torch.float64, generator=g)
    q, v = coupled_kv(x, k)
    gq = torch.autograd.grad(q.square().sum(), x, retain_graph=True)[0]
    gv = torch.autograd.grad((v * torch.arange(4, dtype=x.dtype)).sum(), x, retain_graph=True)[0]
    joint = torch.autograd.grad(q.square().sum() + (v * torch.arange(4, dtype=x.dtype)).sum(), x)[0]
    check("shared K/V gradient adds both paths", torch.allclose(joint,gq+gv,atol=1e-12,rtol=1e-10))
    check("coupled K/V gradcheck", torch.autograd.gradcheck(lambda x:coupled_kv(x,k),(x,),eps=1e-6,atol=1e-6,rtol=1e-4))
    check("distinct normalizations", not torch.equal(q,v))
    check("softcap saturation", bool((softcap(torch.tensor([-1000.,1000.]),30.).abs()<=30).all()))
    for name,fn,reason in [("bad cap",lambda:softcap(z,0),"CAP"),("shape mismatch",lambda:full_ce(h,z,y,a,b[:6]),"SHAPES"),("bad label",lambda:full_ce(h,z,torch.tensor([0,1,7]),a,b),"LABELS")]:
        try: fn()
        except ValueError as e: check(name,str(e)==reason)
        else: raise ValueError(name)
    return checks


def main():
    torch.set_num_threads(2)
    start = time.monotonic()
    checks = tests()
    rows = [fit_fixture(2048,130560,"MINICPM_HEAD_FULL_VOCAB_SYNTHETIC"),
            fit_fixture(3840,262144,"GEMMA_SOFTCAP_MATH_ONLY_NOT_OUTPUT_ADAPTER_ADMISSION",30.0),
            fit_coupled_fixture()]
    return {"status":"PASS_CPU_SYNTHETIC_ONLY", "torch":torch.__version__, "device":"cpu", "checks":checks, "fitRuns":rows,
            "actualOptimizerUpdates":sum(x["updates"] for x in rows), "wallSeconds":time.monotonic()-start,
            "peakRSSMiB":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,
            "nativeModelCalls":0,"realModelUpdates":0,"gpu":"NOT_RUN","qualification":"NOT_EVALUATED"}


if __name__ == "__main__":
    print(json.dumps(main(),indent=2))
