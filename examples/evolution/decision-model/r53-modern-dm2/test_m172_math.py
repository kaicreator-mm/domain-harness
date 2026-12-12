import unittest
import numpy as np
from m172_math import make_directions,merge_factors
class Merge(unittest.TestCase):
    def test_seed(self):
        a,b=make_directions();c,d=make_directions();np.testing.assert_array_equal(a,c);np.testing.assert_array_equal(b,d)
    def test_zero(self):
        a,b=make_directions();x,y=merge_factors(a,b,[0]*4);self.assertEqual(x.shape,(4,4096));self.assertFalse(y.any())
    def test_signed_merge(self):
        a,b=make_directions();s=np.array([-.5,1,0,-1],dtype=np.float32);x,y=merge_factors(a,b,s);h=np.random.default_rng(8).normal(size=(9,4096)).astype(np.float32)
        separate=sum((h@a[i:i+1].T)@b[:,i:i+1].T*s[i] for i in range(4));merged=(h@x.T)@y.T
        np.testing.assert_allclose(merged,separate,rtol=1e-4,atol=1e-6);self.assertGreater(np.linalg.norm(merged),0)
        print('MERGE_MAX_ABS_ERROR='+str(float(np.max(np.abs(merged-separate)))))
    def test_invalid_shape(self):
        a,b=make_directions()
        with self.assertRaises(ValueError):merge_factors(a,b,[1,0])
    def test_invalid_values(self):
        a,b=make_directions()
        for c in ([float('nan'),0,0,0],[5,0,0,0]):
            with self.assertRaises(ValueError):merge_factors(a,b,c)
if __name__=='__main__':unittest.main(verbosity=2)
