"""Single persistent campaign. Sequential independent arms; no evaluation.
Ordinary failed child exits retained and skipped. Unknown cost charged entire
reservation. Stop on global integrity failure or unreleased GPU.
"""
import sys,pathlib,json,time,subprocess,os,math,signal,hashlib
P=pathlib.Path;root=P(__file__).resolve().parent;sys.path.insert(0,str(root.parent))
from train import need,sha,save,verify_model
def gpu_idle():
    rows=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.used,memory.total','--format=csv,noheader,nounits'],text=True,timeout=10).strip().splitlines()
    return len(rows)==1 and 'V100' in rows[0] and int(rows[0].split(',')[1])<100 and int(rows[0].split(',')[2])==16384
def main():
    need(len(sys.argv)==2,'ARGS campaign path')
    out=P(sys.argv[1]);plan=json.loads((root/'plan.json').read_bytes());need(not out.exists(),'CAMPAIGN_ALREADY_EXISTS')
    prior=P.home()/'.cache/domain-harness/v01110/r56-inventory-factorized01'
    need((prior/'state').read_text().strip()=='FACTORIZED_AUTHOR_DIAGNOSTIC_COMPLETE_NO_PROMOTION','PRIOR_NOT_TERMINAL')
    receipt=prior/'mlp-head/receipt.json';need(sha(receipt)==plan['historical_receipt_sha256'],'HISTORY_PIN')
    historical=json.loads(receipt.read_bytes())['cumulativeTrainingSeconds'];need(historical==plan['historical_training_seconds'],'HISTORY_COST')
    need(sha(P(sys.prefix)/'requirements.lock')==plan['environment_lock_sha256'],'ENV_PIN')
    model=P.home()/'.cache/domain-harness/v01110/r56-cpm2-fp16-42433e90'
    verify_model(model,model.with_suffix('.manifest.json'),plan['model_manifest_sha256'])
    out.mkdir(mode=0o700,parents=True)
    ledger={'status':'PREPARING','historicalActualSeconds':historical,'newObservedSeconds':0.,'chargedSeconds':historical,'budgetSeconds':28800,'planSHA256':sha(root/'plan.json'),'stages':[],'evaluation':'DEFERRED','qualification':'NOT_QUALIFIED'}
    save(out/'campaign.json',ledger)
    def store():save(out/'campaign.json',ledger)
    try:
        subprocess.run([sys.executable,'-B',str(root/'build-corpus.py'),str(out/'corpus')],check=True,timeout=120)
        corpus=out/'corpus/train.jsonl';need(sha(corpus)=='9691c85612ae141714e1569ce5c1cc47b836c74bb44dc1026bfb0ebde9e57bbf','CORPUS_PIN')
        ledger['corpusSHA256']=sha(corpus);ledger['status']='RUNNING';store()
        for stage in plan['stages']:
            need(sha(corpus)==ledger['corpusSHA256'],'GLOBAL_CORPUS_DRIFT')
            verify_model(model,model.with_suffix('.manifest.json'),plan['model_manifest_sha256'])
            remaining=28800-ledger['chargedSeconds']
            if remaining<10:break
            # Never preempt another process or hold the GPU while waiting.
            if not gpu_idle():ledger['status']='HOLD_GPU_BUSY_OR_UNRELEASED';store();return 1
            cap=min(float(stage['cap']),remaining);name=stage['id'];d=out/name
            event={'stage':name,'status':'CLAIMED','capSeconds':cap,'actualSeconds':None}
            ledger['stages'].append(event);store()
            # Child independent; no evaluator or successor adapter involved.
            with (out/(name+'.log')).open('wb') as log:
                result=subprocess.run(['timeout','--signal=TERM','--kill-after=30s',str(math.ceil(cap+1800))+'s',sys.executable,'-B',str(root/'train-arm.py'),name,str(cap),str(corpus),str(d)],stdout=log,stderr=subprocess.STDOUT)
            event['exitCode']=result.returncode
            actual=None;rec=None
            if (d/'receipt.json').is_file():
                try:
                    rec=json.loads((d/'receipt.json').read_bytes());v=rec['actualTrainingSeconds']
                    need(isinstance(v,(float,int)) and math.isfinite(v) and v>=0,'COST_INVALID');actual=float(v)
                    event['receiptSHA256']=sha(d/'receipt.json')
                except (ValueError,KeyError,TypeError):rec=None;actual=None
            event['actualSeconds']=actual
            if actual is not None:ledger['newObservedSeconds']+=actual
            good=result.returncode==0 and rec is not None and rec.get('status')=='COMPLETE' and actual<=cap
            # Failed/partial work is not forgotten. Charge at least reservation;
            # if receipt shows overrun, stop the campaign and retain actual cost.
            charge=actual if good else max(cap,actual or 0.)
            ledger['chargedSeconds']+=charge
            event.update(status='COMPLETE' if good else 'SKIPPED_FAILED_NO_RETRY',chargedSeconds=charge,updates=rec.get('updates') if rec else None)
            if rec and rec.get('error'):event['error']=rec['error']
            store()
            if ledger['chargedSeconds']>28800:ledger['status']='HOLD_BUDGET_OVERRUN';store();return 1
            # Device release must be confirmed; ordinary arm failure is skippable.
            for _ in range(6):
                if gpu_idle():break
                time.sleep(2)
            else:ledger['status']='HOLD_GPU_BUSY_OR_UNRELEASED';store();return 1
            # Integrity-related error not skippable, as it invalidates all arms.
            if rec and any(x in rec.get('error','') for x in ('CORPUS_PIN','MODEL_FILE','MODEL_MANIFEST','TOKEN_PREFIX','TARGET','MODEL_ARCH','MEMORY_HEADROOM','BUDGET_OVERRUN','GPU_BUSY','SM70')):
                ledger['status']='HOLD_GLOBAL_INTEGRITY_OR_RESOURCE';store();return 1
        ledger['status']='QUEUE_TERMINAL';ledger['remainingChargedBudgetSeconds']=max(0.,28800-ledger['chargedSeconds']);ledger['actualObservedTotalSeconds']=historical+ledger['newObservedSeconds'];store()
        print(json.dumps(ledger),flush=True);return 0
    except BaseException as e:
        ledger.update(status='HOLD_SUPERVISOR',error=type(e).__name__+': '+str(e));store();raise
if __name__=='__main__':
    signal.signal(signal.SIGTERM,lambda *_:(_ for _ in ()).throw(KeyboardInterrupt('TERMINATION')))
    sys.exit(main())
