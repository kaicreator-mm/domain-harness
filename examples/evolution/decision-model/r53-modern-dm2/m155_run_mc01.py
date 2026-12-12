"""MC01 controlled dispatch with contiguous prior receipts; no budget reset on retry."""
import argparse,pathlib
import m154_runtime as rt
from m155_run_mc03 import budget
from m154_mc03 import require
def run(acq,build,prior,out,attempt,remaining):
 records=[rt.read(p) for p in prior];budget(records,attempt,remaining)
 require(all(r.get("schema")=="dh-m154-mc01-technical/v1" and r.get("status")=="TECH_NOT_PASS_REVIEW_BUDGET" for r in records),"PRIOR_TECH_TERMINAL_REQUIRED")
 require(attempt<=2,"RESERVE_ONE_GPU_ATTEMPT_FOR_MC03")
 return rt.validate(acq,build,out,attempt,remaining)
if __name__=="__main__":
 p=argparse.ArgumentParser()
 for k in ("acquisition-receipt","build-receipt","out"):p.add_argument("--"+k,type=pathlib.Path,required=True)
 p.add_argument("--prior-receipt",type=pathlib.Path,action="append",default=[]);p.add_argument("--attempt",type=int,required=True);p.add_argument("--remaining-gpu-seconds",type=int,required=True);a=p.parse_args()
 raise SystemExit(run(a.acquisition_receipt,a.build_receipt,a.prior_receipt,a.out,a.attempt,a.remaining_gpu_seconds))
