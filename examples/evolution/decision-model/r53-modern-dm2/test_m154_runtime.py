import unittest
import m154_runtime as m
class Test(unittest.TestCase):
 def valid(self):
  return "load_tensors: offloaded 29/29 layers to GPU\nload_tensors: CUDA0 model buffer size = 8700.00 MiB\nllama_kv_cache: CUDA0 KV buffer size = 112.00 MiB\n"
 def test_all(self):
  x=m.analyze_log(self.valid());self.assertTrue(x["fullGpuWeights"])
 def test_host_weight(self):
  with self.assertRaises(ValueError):m.analyze_log(self.valid()+"load_tensors: CPU_Mapped model buffer size = 4.00 MiB\n")
 def test_incomplete_layers(self):
  with self.assertRaises(ValueError):m.analyze_log(self.valid().replace("29/29","28/29"))
 def test_small_weights(self):
  with self.assertRaises(ValueError):m.analyze_log(self.valid().replace("8700.00","50.00"))
 def test_host_kv(self):
  with self.assertRaises(ValueError):m.analyze_log(self.valid().replace("CUDA0 KV","CPU KV"))
 def test_driver_reserved_headroom(self):
  self.assertEqual(m.headroom({"totalMiB":16384,"freeMiB":15833,"usedMiB":0},15000),833)
  self.assertEqual(m.headroom({"totalMiB":16384,"freeMiB":15800,"usedMiB":50},14000),1850)
 def test_trace_logging(self):
  a=m.args_for(9999);self.assertEqual(a[a.index("--log-verbosity")+1],"4")
 def test_flags(self):
  a=m.args_for(9999)
  for k,v in [("--fit","off"),("--gpu-layers","all"),("--device","CUDA0"),("--ctx-size","4096"),("--parallel","1"),("--load-mode","none"),("--lazy-mode","off"),("--host","127.0.0.1")]:
   self.assertEqual(a[a.index(k)+1],v)
  self.assertEqual(a[a.index("--override-tensor")+1],r"^token_embd\.weight$=CUDA0")
if __name__=="__main__":unittest.main(verbosity=2)
