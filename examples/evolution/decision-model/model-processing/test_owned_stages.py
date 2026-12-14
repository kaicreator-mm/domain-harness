import json,pathlib,signal,socket,sys,tempfile,time,unittest
from owned_stages import run_owned_stages,absolute_deadline
from test_staged_transport import request
HERE=pathlib.Path(__file__).resolve().parent
class Lifecycle(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.out=pathlib.Path(self.temp.name)/"run"
  with socket.socket() as s:s.bind(("127.0.0.1",0));self.port=s.getsockname()[1]
 def tearDown(self):self.temp.cleanup()
 def run_case(self,mode="normal",guard=lambda _:request(),work=2):
  return run_owned_stages([sys.executable,str(HERE/"e66_http_fixture.py"),str(self.port),mode],self.port,{"bos":2,"autoBos":True},32,self.out,8,10,work,request(),guard)
 def test_two_stage_owned_child_reaped(self):
  r=self.run_case();self.assertEqual(r["status"],"STAGES_TRANSPORT_COMPLETE");self.assertEqual(r["generationAttempts"],2);self.assertTrue(r["cleanup"]["reaped"]);self.assertEqual(r["stageResponses"],2)
 def test_controller_stop_no_draft(self):
  r=self.run_case(guard=lambda _:None);self.assertEqual(r["status"],"STOPPED_BY_CONTROLLER");self.assertEqual(r["generationAttempts"],1);self.assertFalse((self.out/"stages/DRAFT").exists());self.assertTrue(r["cleanup"]["reaped"])
 def test_controller_error_preserves_first_stage(self):
  def reject(_):raise ValueError("guard rejection")
  r=self.run_case(guard=reject);self.assertEqual(r["status"],"BLOCKED");self.assertEqual(r["generationAttempts"],1);self.assertTrue((self.out/"stages/PROPOSE/receipt.json").is_file());self.assertTrue(r["cleanup"]["reaped"])
 def test_trickle_absolute_deadline(self):
  start=time.monotonic();r=self.run_case(mode="trickle",work=.65);elapsed=time.monotonic()-start
  self.assertIn("ABSOLUTE_WORK_DEADLINE",r["error"]);self.assertEqual(r["generationAttempts"],1);self.assertLess(elapsed,2);self.assertTrue(r["cleanup"]["reaped"]);self.assertTrue((self.out/"stages/PROPOSE/attempt.json").exists())
 def test_readiness_consumes_same_budget(self):
  r=self.run_case(mode="no-ready",work=.3);self.assertIn("ABSOLUTE_WORK_DEADLINE",r["error"]);self.assertEqual(r["generationAttempts"],0);self.assertTrue(r["cleanup"]["reaped"])
 def test_guard_consumes_same_budget(self):
  def delayed(_):time.sleep(3);return request()
  r=self.run_case(guard=delayed,work=.65);self.assertIn("ABSOLUTE_WORK_DEADLINE",r["error"]);self.assertEqual(r["generationAttempts"],1);self.assertTrue(r["cleanup"]["reaped"])
 def test_child_ignores_term(self):
  r=self.run_case(mode="ignore-term",guard=lambda _:None);self.assertTrue(r["cleanup"]["escalated"]);self.assertTrue(r["cleanup"]["reaped"])
 def test_existing_timer_not_replaced(self):
  old=signal.getsignal(signal.SIGALRM);signal.signal(signal.SIGALRM,lambda *_:None);signal.setitimer(signal.ITIMER_REAL,5)
  try:
   with self.assertRaisesRegex(ValueError,"EXISTING_TIMER"):
    with absolute_deadline(1):pass
   self.assertGreater(signal.getitimer(signal.ITIMER_REAL)[0],0)
  finally:signal.setitimer(signal.ITIMER_REAL,0);signal.signal(signal.SIGALRM,old)
 def test_handler_restored(self):
  old=signal.getsignal(signal.SIGALRM)
  with absolute_deadline(.5):pass
  self.assertEqual(signal.getsignal(signal.SIGALRM),old);self.assertEqual(signal.getitimer(signal.ITIMER_REAL),(0.,0.))
if __name__=="__main__":unittest.main(verbosity=2)
