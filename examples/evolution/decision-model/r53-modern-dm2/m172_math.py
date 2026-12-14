"""Fixed internal rank-one directions and coefficient merge, independent of GGUF I/O."""
import numpy as np

def make_directions():
    rng=np.random.default_rng(172)
    A=(rng.standard_normal((4,4096))/64).astype(np.float32)
    B=(rng.standard_normal((2048,4))*.05).astype(np.float32)
    return A,B

def merge_factors(A,B,scales):
    A=np.asarray(A,dtype=np.float32); B=np.asarray(B,dtype=np.float32)
    c=np.asarray(scales,dtype=np.float32)
    if A.shape!=(4,4096) or B.shape!=(2048,4) or c.shape!=(4,):
        raise ValueError("FACTOR_SHAPE")
    if not all(np.isfinite(t).all() for t in (A,B,c)) or np.any(np.abs(c)>4):
        raise ValueError("FACTOR_VALUES")
    return np.ascontiguousarray(A),np.ascontiguousarray(B*c)
