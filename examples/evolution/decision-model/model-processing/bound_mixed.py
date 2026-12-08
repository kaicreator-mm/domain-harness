"""Immutable packed-weight binding for CPU reference STE; not native kernel parity."""
import hashlib
import json
import math
import resource
import time
import numpy as np
import torch
from cpu_quant_adapter import decode, fixture_bytes, LAYOUT, require
from mixed_quant_core import mixed_dot, q8

MAX_ELEMENTS = 32_000_000
MAX_OUTPUT_ELEMENTS = 1_000_000


def validate_input(x, width, typ, out):
    require(isinstance(x, torch.Tensor) and x.device.type == 'cpu' and x.dtype == torch.float32 and x.ndim == 2, 'CPU_INPUT')
    require(0 < x.shape[0] <= 256 and x.shape[1] == width and x.shape[0] * out <= MAX_OUTPUT_ELEMENTS, 'INPUT_SHAPE')
    arr = x.detach().contiguous().numpy()
    require(np.isfinite(arr).all(), 'INPUT_NONFINITE')
    n = LAYOUT[typ][0]
    peak = np.abs(arr.reshape(-1, n)).max(1)
    # Bound reciprocal before legacy quantizer arithmetic. Reject rather than silently saturate.
    nonzero = peak[peak != 0]
    require(np.all(nonzero >= np.float32(127 / np.finfo(np.float32).max) * np.float32(2)), 'Q8_RECIPROCAL_RANGE')
    if typ == 2:
        scale = peak / np.float32(127)
        require(np.all(scale <= np.finfo(np.float16).max), 'Q8_FP16_OVERFLOW')
        require(np.all((peak == 0) | (scale >= np.float32(2**-24))), 'Q8_FP16_UNDERFLOW')
    return arr


class _BoundSTE(torch.autograd.Function):
    @staticmethod
    def forward(ctx, x, raw, typ, width, out):
        arr = validate_input(x, width, typ, out)
        # Decode from the same immutable bytes in forward; never trust caller-supplied FP32 weights.
        weight = torch.from_numpy(decode(raw, typ, width, out))
        ctx.save_for_backward(weight)
        return torch.from_numpy(mixed_dot(raw, typ, arr))

    @staticmethod
    def backward(ctx, grad):
        weight, = ctx.saved_tensors
        require(bool(torch.isfinite(grad).all()), 'GRAD_NONFINITE')
        dx = grad @ weight
        require(bool(torch.isfinite(dx).all()), 'GRAD_OVERFLOW')
        return dx, None, None, None, None


def bound_mixed(x, raw, typ, width, out, expected_sha256):
    require(type(raw) is bytes, 'IMMUTABLE_PACKED_BYTES')
    require(type(typ) is int and typ in LAYOUT, 'QUANT_TYPE')
    n, size, _ = LAYOUT[typ]
    require(type(width) is type(out) is int and 0 < width <= 65536 and 0 < out <= 262144 and width % n == 0 and width * out <= MAX_ELEMENTS, 'WEIGHT_SHAPE')
    require(len(raw) == width * out // n * size, 'PACKED_SIZE')
    require(hashlib.sha256(raw).hexdigest() == expected_sha256, 'PACKED_SHA_MISMATCH')
    return _BoundSTE.apply(x, raw, typ, width, out)


def self_test():
    torch.set_num_threads(2)
    start = time.monotonic()
    checks, results = [], []
    def check(name, ok):
        require(bool(ok), name); checks.append(name)
    def reject(name, fn, reason):
        try: fn()
        except ValueError as e: check(name, str(e) == reason)
        else: raise ValueError(name)
    for typ, (n, _, label) in LAYOUT.items():
        width, out = n*2, 17
        raw = fixture_bytes(typ, width, out, 330+typ)
        digest = hashlib.sha256(raw).hexdigest()
        g = torch.Generator().manual_seed(330+typ)
        x = torch.randn(5, width, generator=g, requires_grad=True)
        def run(x=x, raw=raw, typ=typ, width=width, out=out, digest=digest):
            return bound_mixed(x, raw, typ, width, out, digest)
        y = run(); ref = mixed_dot(raw, typ, x.detach().numpy())
        check(label+' exact mixed forward', np.array_equal(y.detach().numpy(),ref))
        grad = torch.randn(y.shape, generator=g); y.backward(grad)
        w = torch.from_numpy(decode(raw,typ,width,out)); expected = grad@w
        err = float((x.grad-expected).abs().max()); check(label+' exact surrogate backward',err==0)
        check(label+' zero activation',torch.count_nonzero(run(torch.zeros_like(x)))==0)
        reject(label+' corrupt packed identity',lambda:run(raw=bytes([raw[0]^1])+raw[1:]),'PACKED_SHA_MISMATCH')
        reject(label+' mutable bytes',lambda:run(raw=bytearray(raw)),'IMMUTABLE_PACKED_BYTES')
        reject(label+' truncated bytes',lambda:run(raw=raw[:-1]),'PACKED_SIZE')
        reject(label+' wrong rows',lambda:run(out=out+1),'PACKED_SIZE')
        reject(label+' rank one',lambda:run(x=x[0]),'CPU_INPUT')
        reject(label+' wrong dtype',lambda:run(x=x.double()),'CPU_INPUT')
        reject(label+' bad width',lambda:run(x=x[:,:-1]),'INPUT_SHAPE')
        reject(label+' nonfinite',lambda:run(x=torch.full_like(x,float('inf'))),'INPUT_NONFINITE')
        reject(label+' tiny nonzero',lambda:run(x=torch.full_like(x,1e-40)),'Q8_RECIPROCAL_RANGE')
        reject(label+' excessive batch',lambda:run(x=torch.zeros(257,width)),'INPUT_SHAPE')
        bad=bytearray(raw); off=208 if typ==14 else 0; bad[off:off+2]=b'\x00\x7e';bad=bytes(bad)
        reject(label+' NaN packed scale',lambda:run(raw=bad,digest=hashlib.sha256(bad).hexdigest()),'NONFINITE_WEIGHT')
        if typ==2:
            reject(label+' FP16 scale overflow',lambda:run(x=torch.full_like(x,1e8)),'Q8_FP16_OVERFLOW')
            reject(label+' FP16 scale underflow',lambda:run(x=torch.full_like(x,1e-7)),'Q8_FP16_UNDERFLOW')
        results.append({'weight':label,'outputs':y.numel(),'forwardMaxError':float(np.max(np.abs(y.detach().numpy()-ref))),'surrogateGradientMaxError':err,'packedSHA256':digest})
    return {'status':'PASS_CPU_BOUND_REFERENCE_ONLY','checks':checks,'results':results,'wallSeconds':time.monotonic()-start,'peakRSSMiB':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,'torch':torch.__version__,'gpu':'NOT_RUN','realModelUpdates':0,'nativeParity':'NOT_RUN'}


if __name__=='__main__':print(json.dumps(self_test(),indent=2))
