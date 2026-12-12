"""Verify matched native output-head adapter reload; training-only metrics."""
import pathlib,sys,importlib.util,json
import numpy as np
H=pathlib.Path(__file__).resolve().parent
sp=importlib.util.spec_from_file_location('fit',H/'adapt06-fit.py');f=importlib.util.module_from_spec(sp);sp.loader.exec_module(f)
base=pathlib.Path(sys.argv[1]);fit=pathlib.Path(sys.argv[2]);v=base.parent
h,z,y,w,l=f.load(base)
r={'schema':'dh-r55-adapt06-native-matched-fit/v1','scope':'TRAIN_ONLY_TECHNICAL','base':f.stats(z[:,f.ids],y,w),'baseCaptureReceiptSHA256':f.rt.sha(base/'receipt.json'),'arms':{},'evaluationLabelsRead':False,'qualification':'NOT_QUALIFIED'}
for arm in ['zero','ordinary','cost']:
 d=v/('r55-adapt06-fit-reload-'+arm+'-01');hh,zz,yy,ww,ll=f.load(d)
 assert np.array_equal(y,yy) and np.array_equal(w,ww) and l==ll
 assert f.rt.sha(d/'tokens.tsv')==f.rt.sha(base/'tokens.tsv')
 assert np.array_equal(h,hh),'HIDDEN_DRIFT'
 src='ordinary' if arm=='zero' else arm
 fr=json.loads((fit/src/'fit.json').read_bytes());s=json.loads((d/'start.json').read_bytes())
 assert fr['captureReceiptSHA256']==r['baseCaptureReceiptSHA256'] and fr['updates']==12
 assert s['adapterSHA256']==fr['adapterSHA256']==f.rt.sha(fit/src/'adapter.gguf')
 assert f.rt.sha(fit/src/'weights.npz')==fr['weightsSHA256']
 a=np.load(fit/src/'weights.npz');A,B=a['A'],a['B'];assert A.shape==(4,2048) and B.shape==(130560,4)
 non=np.ones(130560,dtype=bool);non[f.ids]=False;assert not np.any(B[non])
 actual=zz[:,f.ids]-z[:,f.ids]
 pred=(h@A.T)@B[f.ids].T if arm!='zero' else np.zeros_like(actual)
 err=actual-pred;expectedMax=float(np.abs(pred).max());delta=float(np.abs(actual).max())
 other=float(np.max(np.abs(zz[:,non]-z[:,non])))
 rms=float(np.sqrt(np.mean(err.astype(np.float64)**2)))
 if arm=='zero':
  assert np.array_equal(z,zz),'ZERO_SCALE_DRIFT'
  cosine=None
 else:
  assert delta>.01 and float(np.abs(err).max())<max(.08,.02*expectedMax) and other<.08,'NATIVE_PARITY'
  cosine=float(np.dot(actual.ravel().astype(np.float64),pred.ravel().astype(np.float64))/(np.linalg.norm(actual.astype(np.float64))*np.linalg.norm(pred.astype(np.float64))))
  assert cosine>.999,'NATIVE_DELTA_DIRECTION'
 metric=f.stats(zz[:,f.ids],y,w)
 if arm!='zero':
  obj=fr['objective'];assert metric[obj]<r['base'][obj]
 rec=json.loads((d/'receipt.json').read_bytes())
 r['arms'][arm]={'captureReceiptSHA256':f.rt.sha(d/'receipt.json'),'fitReceiptSHA256':f.rt.sha(fit/src/'fit.json'),'adapterSHA256':s['adapterSHA256'],'metrics':metric,'fullVocabularyCE':f.fullce(zz,y),'hiddenExact':True,'zeroExact':bool(np.array_equal(z,zz)) if arm=='zero' else None,'deltaMaxAbs':delta,'predictedDeltaMaxAbs':expectedMax,'deltaErrorRMS':rms,'deltaErrorMaxAbs':float(np.abs(err).max()),'deltaCosine':cosine,'nonLabelDeltaMaxAbs':other,'gpuSeconds':rec['gpuSeconds'],'peakMiB':rec['peakMiB'],'finalMiB':rec['final']['usedMiB']}
 print(arm,json.dumps(r['arms'][arm]),flush=True)
r['status']='TECH_PASS_SCOPED_TRAIN_ONLY'
r['limits']='Identical 96 new author-constructed training coordinates, balanced four labels, same seed/rank/updates. Conditional CE versus conditional CE plus illustrative expected cost. No independent evaluation or business qualification. Only output-head A and four rows of B updated.'
f.rt.save(fit/'native-reload-assessment.json',r)
