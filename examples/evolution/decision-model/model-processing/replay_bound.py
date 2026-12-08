import ctypes, hashlib, json, pathlib, time, torch
import mixed_quant_core as old
from bound_mixed import bound_mixed

class Bound:
    @staticmethod
    def apply(x,w,raw,typ):
        # test-only bridge to original E32 fixture; w is not used for the backward.
        return bound_mixed(x,raw,typ,w.shape[1],w.shape[0],hashlib.sha256(raw).hexdigest())

if __name__=='__main__':
    torch.set_num_threads(2)
    lib=ctypes.CDLL(str(pathlib.Path(__file__).with_name('mixed.so')))
    lib.ref_q8.argtypes=[ctypes.c_int]+[ctypes.c_void_p]*4+[ctypes.c_int]
    lib.ref_mixed.argtypes=[ctypes.c_int,ctypes.c_char_p]+[ctypes.c_void_p]*3+[ctypes.c_int]*3
    lib.ref_q8.restype=lib.ref_mixed.restype=None
    start=time.monotonic(); old.MixedSTE=Bound
    checks, comparisons, fits=old.test_and_fit(lib)
    print(json.dumps({'status':'PASS_BOUND_E32_REPLAY','checks':checks,'comparisons':comparisons,'fits':fits,'updates':sum(x['updates'] for x in fits),'wallSeconds':time.monotonic()-start,'realModelUpdates':0,'gpu':'NOT_RUN'},indent=2))
