"""Build/verify the research execution lock from public pre-test evidence only.
Requires gh auth with read access. Never fetches any held-out row content."""
import argparse,base64,concurrent.futures,hashlib,json,math,subprocess
from pathlib import Path
R="kaicreator-mm/domain-harness"
HEAD="6568a54476c8656e803e8d0bab41f47c2c48977b"
TREE="ba296deb163d2460f70c7d724fd0adb5a01e9563"
REF="67ad5ffb3c2f1fc647b44db0f51f9bb5fee54f51"
P="examples/evolution/decision-model/"
TRAIN=P+"r5_1-training/"
MD="87bd12bd4846fde8b221e217e151009abb0083e4cbe37717667f33a9767a60ec"
TD="d7c2af2643ea2042053f1fc3f38c7c25802d640c41ab9d35a348399b476b7770"
GRID=[-.4,-.2,0,.2,.4]
SPECS=[
 ("tabular-risk","tabular-extended","3bafa41dc019d5b7df20f0d2ae2ac69697e4b9c3","3387240968a9e4e7a2fe1dbde821d6b2f08ba4a82731c1cb08ae91d34ef22f18",7448802669,20,10,14400),
 ("set-ranking","set","4c615edb5759bb0a32fb97332ec842f40ce801e0","b088c887859587f5dd0e08b7697174036653e88f28185b6278433f00a3925212",7448746333,6,8,9478),
 ("temporal-risk","temporal","eea4a2c558d703759e5ffddcb8fc0fd05f63cc07","73d63f49d0afa211f12ea5fe99b1223f3282b0b7acf3693e5a43450310253f28",7449035950,4,22,16640),
 ("topology-dependency","topology","84a6a902f348f3f8a52b6dbd0d518032c002010c","3da2d54a8f56820f3cf046605d002c5bc698ac891b9fef7a3025746d85078a6c",7449277296,2,8,8000)]
FIRST="73e952ebc0705fdb3d1472095900bd8700a57981"
FIRST_REPORT="9cf5f9894e8906706f2cca8dd9f6773f539ad1093fc9449c734bcf7d88bf5703"
CUM="e1c27df90cf4a12105e9ef74e5186bef987b43675875f38d3bf4b0a87d0b91ab"
def req(v,m):
    if not v:raise ValueError(m)
def api(p):
    import time
    for i in range(3):
        try:return json.loads(subprocess.check_output(["gh","api","repos/"+R+"/"+p],timeout=45))
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
            if i==2:raise
            time.sleep(i+1)
# Known report/control blobs are read directly; tree metadata is only used for source paths.
TREE_CACHE={}
TREE_LOCK=__import__("threading").Lock()
def lookup(ref,path):
    with TREE_LOCK:
        if ref not in TREE_CACHE:
            q=api("git/trees/"+ref+"?recursive=1");req(not q.get("truncated"),"tree truncated")
            TREE_CACHE[ref]={x["path"]:x["sha"] for x in q["tree"] if x["type"]=="blob"}
        return TREE_CACHE[ref][path]
def sha(b):return hashlib.sha256(b).hexdigest()
def gitsha(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()
def load(ref,path,expected=None):
    blob=lookup(ref,path);q=api("git/blobs/"+blob)
    b=base64.b64decode(q["content"]);req(gitsha(b)==blob,"Git blob mismatch: "+path)
    if expected is not None:req(sha(b)==expected,"SHA256 mismatch: "+path)
    return b,{"head":ref,"path":path,"blob":blob,"sha256":sha(b)}
def doc(ref,path,expected=None):
    b,pin=load(ref,path,expected);return json.loads(b),pin
def key(p):return (p["name"],p["families"])
def recipe_paths(scope,name,file):
    if scope=="tabular-risk":
        if int(name[-2:])<=6:return TRAIN+"trained-tabular-67ad5ffb/"+file,[TRAIN+"tabular_runtime.mjs",TRAIN+"tabular_workflow.mjs"],TRAIN+"trained-tabular-67ad5ffb/receipt.json"
        base=TRAIN+"extended-tabular/";prefix="extended"
    elif scope=="set-ranking":base=TRAIN+"set-ranking/";prefix="set"
    elif scope=="temporal-risk":base=TRAIN+"temporal-risk/";prefix="temporal"
    else:base=TRAIN+"topology-dependency/";prefix="graph"
    return base+"models/"+file,[base+prefix+"_runtime.mjs",base+prefix+"_workflow.mjs"],base+"models/receipt.json"
def freeze_panel(p,scope,scope_seal,scope_reg,control_assets,strong,source_report):
    n=p["families"];name=p["name"];dev=p["dev"];cal=p["cal"];asset=p["asset"]
    req(p["selectedOffset"] in GRID,"offset")
    req(p["checks"]["illegal"]==0 and p["checks"]["effects"]==0 and p["checks"]["count"]==p["checks"]["nativeCalls"],"hard checks")
    req(dev["n"]==cal["n"]==80,"split rows")
    req(len(p["calGrid"])==5 and sorted(x["offset"] for x in p["calGrid"])==GRID,"grid")
    feasible=[x for x in p["calGrid"] if x["coverage"]>=.9]
    req(p["calFeasible"]==bool(feasible),"cal feasible")
    # Reuse exact chosen calibration from independent report. Do not reselect on test.
    if feasible:
        selected=next(x for x in feasible if x["offset"]==p["selectedOffset"])
        req(selected["loss"]<=min(x["loss"] for x in feasible)+1e-9,"cal not minimum")
    common={"scope":scope,"name":name,"families":n,"kind":p["kind"],"selectedOffset":p["selectedOffset"],"calFeasible":p["calFeasible"],"devExpectedLoss":dev["expectedLoss"],"devCoverage":dev["necessaryNonASK"],"reportSha256":source_report}
    if p["kind"]=="control":
        req(control_assets[key(p)]==asset,"control asset mismatch: "+str(key(p)))
        return {**common,"controlAssetCanonicalSha256":sha(canon(asset)),"rows":asset["rows"]}
    req(n in (24,48) and p["calFeasible"] and dev["necessaryNonASK"]["rate"]>=.9,"candidate coverage")
    row=next(r for r in scope_reg["experimentDetails"] if r["experimentRowId"]==name)
    sr=next(r for r in scope_seal["recipes"] if r["id"]==name)
    for k in ("recipeDigest","coverageRowDigest"):req(asset[k]==row[k]==sr[k],"recipe identity "+k)
    for k in ("contractDigest","registrationDigest"):req(asset[k]==scope_reg[k]==scope_seal[k],"scope identity "+k)
    req(asset["scopeId"]==scope_reg["scopeId"] and asset["referenceSealDigest"]==MD and asset["thresholdPolicyDigest"]==TD and asset["trainExportSha256"]==scope_seal["trainExportSha256"] and asset["trainSplitDigest"]==scope_seal["splits"]["train"]["sha256"],"reference identity")
    objective=row["objective"];kind={"binary-outcome":"binaryOutcome","sampled-action-cost":"costRegression","pointwise-expected-cost":"candidateCosts","pairwise-ranking":"pairwise","expected-candidate-cost":"candidateCosts"}.get(objective)
    # Tabular registered cost objective names can differ; all nonbinary tabular recipes are costRegression.
    if scope=="tabular-risk" and objective!="binary-outcome":kind="costRegression"
    req(kind is not None and asset["rows"]==scope_seal["train"+str(n)+"Counts"][kind],"actual rows")
    path,runtime,receipt=recipe_paths(scope,name,asset["file"])
    gain=p["vsMatchedStrongDM0"];req(abs((strong[str(n)]["expectedLoss"]-dev["expectedLoss"])-gain["absolute"])<1e-9,"gain")
    positive=gain["absolute"]>=.05 and gain["relative"]>=.05 and gain["ci95"][0]>0
    req(p["positiveDevelopmentUtility"]==positive==False,"utility")
    return {**common,"route":row["concreteRoute"],"objective":objective,"recipeDigest":row["recipeDigest"],"coverageRowDigest":row["coverageRowDigest"],"registrationDigest":scope_reg["registrationDigest"],"contractDigest":scope_reg["contractDigest"],"candidateDigest":asset["candidateDigest"],"consumedDigest":asset["actualConsumedRowsDigest"],"rows":asset["rows"],"candidatePath":path,"runtimePaths":runtime,"receiptPath":receipt,"strongDM0":strong[str(n)],"developmentGain":gain}
def validate(lock):
    req(lock["schema"]=="D1-independent-research-lock/v1" and lock["candidateHead"]==HEAD and lock["candidateTree"]==TREE,"lock identity")
    req(lock["referenceHead"]==REF and lock["referenceManifestSha256"]==MD and lock["thresholdPolicyDigest"]==TD,"reference")
    req(lock["testPolicy"]=={"strata":["original","shape","mechanism"],"calibration":"LOCKED_FROM_CAL_ONLY","controlSelection":"LOCKED_FROM_DEV_ONLY","candidateRefit":False,"controlRefit":False,"testSelection":False,"productQ":False,"result":"AGGREGATE_ONLY","python":"3.14.4","node":"22.12.0"},"policy")
    scopes=lock["scopes"];req(len(scopes)==4 and {s["scope"] for s in scopes}=={x[0] for x in SPECS},"scopes")
    panels=[p for s in scopes for p in s["panels"]];c=[p for p in panels if p["kind"]=="candidate"];d=[p for p in panels if p["kind"]=="control"]
    req(len(c)==32 and len(d)==48 and len({p["candidateDigest"] for p in c})==32 and len({p["name"] for p in c})==16,"panel counts")
    req(len({(p["scope"],p["name"],p["families"]) for p in panels})==80,"duplicate panels")
    for s in scopes:
        req(set(s["researchSplits"])=={"original","shape","mechanism"} and all(x["rows"]==80 and x["families"]==16 for x in s["researchSplits"].values()),"strata")
        for p in s["panels"]:
            req(p["selectedOffset"] in GRID,"offset")
            if p["kind"]=="candidate":
                req(p["candidate"]["sha256"]==p["candidateDigest"] and p["candidate"]["head"]==HEAD,"candidate pin")
                req(p["strongDM0"]==s["strongDM0"][str(p["families"])],"control selection")
    req(sum(s["deduplicatedDevRuns"] for s in scopes)==48518,"runs")
    req(lock["plannedBaseResearchRuns"]==80*240,"planned runs")
def build():
    req(api("git/commits/"+HEAD)["tree"]["sha"]==TREE,"exact tree")
    manifest,mp=doc(REF,P+"r5_1-d1-05-independent/manifest.json",MD)
    threshold,tp=doc(REF,P+"r5_1-d1-05-independent/threshold.json")
    req(sha(canon(threshold))==TD and manifest["thresholdPolicyDigest"]==TD,"threshold")
    reg,rp=doc(HEAD,P+"r5_1-d1-03-scope-registration.json")
    dag,dp=doc(HEAD,"docs/product/DomainHarness_v0.11.10_TASK_DAG.json");req(dag["status"]=="ACTIVE_R5_1" and len(dag["nodes"])==68,"dag")
    cumulative,cp=doc(SPECS[-1][2],P+"r5_1-d1-05-topology-mediated/cumulative-report.json",CUM)
    req(cumulative["modelCount"]==32 and cumulative["recipeCount"]==16 and cumulative["positiveUtilityCount"]==0 and cumulative["coveragePass"]==32,"cumulative")
    first,first_report=doc(FIRST,P+"r5_1-d1-05-tabular-mediated/report.json",FIRST_REPORT)
    scopes=[];pins={};source_paths=set();expected_runtime={}
    for scope,di,ev,report_sha,comment,nc,nd,runs in SPECS:
        base=P+"r5_1-d1-05-"+di+"-mediated/"
        report,report_pin=doc(ev,base+"report.json",report_sha)
        ss=next(s for s in manifest["scopes"] if s["scopeId"]=="r5.1.dm1."+scope+"/v1");sr=next(s for s in reg["scopes"] if s["scopeId"]==ss["scopeId"])
        req(report["referenceHead"]==REF and report["referenceManifestSha256"]==MD and report["thresholdPolicyDigest"]==TD,"report identity")
        req(all(report["splitSHA256"][k]==ss["splits"][k]["sha256"] for k in ("cal","dev")),"split digests")
        ctlref=FIRST if scope=="tabular-risk" else ev;ctlbase=P+"r5_1-d1-05-tabular-mediated/" if scope=="tabular-risk" else base
        ctls,ctlpin=doc(ctlref,ctlbase+"control-assets.json",report["sourceSHA256"]["control-assets.json"])
        cm={key(x):x for x in ctls};req(len(cm)==len(ctls)==nd,"control count")
        panels=report["cumulativeCandidatePanels"]+[p for p in report["newPanels"] if p["kind"]=="control"] if scope=="tabular-risk" else report["panels"]
        req(len(panels)==nc+nd and len([p for p in panels if p["kind"]=="candidate"])==nc,"report count")
        strong=report["bestMatchedDM0"]
        pp=[freeze_panel(p,scope,ss,sr,cm,strong,report_sha) for p in panels]
        # Pin historical runner/summary code and exact control protocol; no refit.
        evsources=[]
        if scope=="tabular-risk":
            for f in ("controller_run.mjs","controller_summary.py"):
                _,pin=load(FIRST,ctlbase+f,report["sourceSHA256"][f]);evsources.append(pin)
            for f in ("extended_controller_run.mjs","repair_summary.py"):
                _,pin=load(ev,base+f,report["sourceSHA256"][f]);evsources.append(pin)
        else:
            for f in ("controller_run.mjs","controller_summary.py","control-protocol.json"):
                if f in report["sourceSHA256"]:
                    _,pin=load(ev,base+f,report["sourceSHA256"][f]);evsources.append(pin)
        for p in pp:
            if p["kind"]=="candidate":
                source_paths.update(p["runtimePaths"]+[p["receiptPath"]]);source_paths.add(p["candidatePath"])
                for path in p["runtimePaths"]:
                    rr=first if scope=="tabular-risk" and int(p["name"][-2:])<=6 else report
                    expected_runtime[path]=rr["sourceSHA256"].get(path.rsplit("/",1)[-1])
                rr=first if scope=="tabular-risk" and int(p["name"][-2:])<=6 else report
                expected_runtime[p["receiptPath"]]=rr["trainReceiptSha256"]
        research={k:{"sha256":ss["splits"]["research-"+k]["sha256"],"rows":ss["splits"]["research-"+k]["stats"]["rows"],"families":ss["splits"]["research-"+k]["stats"]["families"],"shape":ss["splits"]["research-"+k]["stats"]["shape"]} for k in ("original","shape","mechanism")}
        scopes.append({"scope":scope,"report":report_pin,"comment":comment,"controlAssets":ctlpin,"evaluationSources":evsources,"strongDM0":strong,"sdk":report["sdk"],"researchSplits":research,"deduplicatedDevRuns":runs,"panels":pp})
        print("REPORT_VERIFIED",scope,nc,nd,flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for pin in pool.map(lambda path:load(HEAD,path,expected_runtime.get(path))[1],sorted(source_paths)):pins[pin["path"]]=pin
    for s in scopes:
        for p in s["panels"]:
            if p["kind"]=="candidate":
                p["candidate"]=pins[p.pop("candidatePath")]
                p["runtime"]=[pins[x] for x in p.pop("runtimePaths")];p["trainingReceipt"]=pins[p.pop("receiptPath")]
    # Check each exact train receipt contains its model identity, and actual asset matches prior report.
    for s in scopes:
        for p in s["panels"]:
            if p["kind"]=="candidate":
                rpin=p["trainingReceipt"];rd=receipt_cache.get(rpin["path"])
                if rd is None:rd,_=doc(HEAD,rpin["path"],rpin["sha256"]);receipt_cache[rpin["path"]]=rd
                a=next(x for x in rd["assets"] if x["candidateDigest"]==p["candidateDigest"])
                req(a["recipeDigest"]==p["recipeDigest"] and a["actualConsumedRowsDigest"]==p["consumedDigest"] and a["families"]==p["families"],"receipt model")
                req(p["candidate"]["sha256"]==p["candidateDigest"],"model hash")
    lock={"schema":"D1-independent-research-lock/v1","status":"PRETEST_INPUTS_LOCKED_NOT_EXECUTED","candidateHead":HEAD,"candidateTree":TREE,"referenceHead":REF,"referenceManifestSha256":MD,"thresholdPolicyDigest":TD,"referenceManifest":mp,"threshold":tp,"registration":rp,"dag":dp,"cumulativeReport":cp,"firstTabularReport":first_report,"scopes":scopes,"testPolicy":{"strata":["original","shape","mechanism"],"calibration":"LOCKED_FROM_CAL_ONLY","controlSelection":"LOCKED_FROM_DEV_ONLY","candidateRefit":False,"controlRefit":False,"testSelection":False,"productQ":False,"result":"AGGREGATE_ONLY","python":"3.14.4","node":"22.12.0"},"plannedBaseResearchRuns":80*240,"limits":["only four additive scopes; original historical exact crosswalk/feedback obligations separate","no isolated incremental resource qualification from dev RSS","no test accessed or run, no quality or adoption","invariance extra replays counted separately"]}
    validate(lock);return lock
receipt_cache={}
def selftest(lock):
    import copy
    tests=[("duplicate panel",lambda x:x["scopes"][0]["panels"].append(x["scopes"][0]["panels"][0])),("wrong model digest",lambda x:x["scopes"][0]["panels"][0]["candidate"].update(sha256="0"*64)),("test tuning",lambda x:x["testPolicy"].update(testSelection=True)),("wrong offset",lambda x:x["scopes"][0]["panels"][0].update(selectedOffset=.7)),("wrong comparator",lambda x:x["scopes"][0]["panels"][0].update(strongDM0={"name":"other"})),("missing stratum",lambda x:x["scopes"][0]["researchSplits"].pop("shape"))]
    for name,mutate in tests:
        x=copy.deepcopy(lock);mutate(x)
        try:validate(x)
        except ValueError:continue
        raise AssertionError(name)
    return len(tests)
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--output",default="research-lock.json");a.add_argument("--verify");args=a.parse_args()
    x=build()
    if args.verify:req(json.loads(Path(args.verify).read_bytes())==x,"lock differs from exact evidence")
    n=selftest(x);Path(args.output).write_bytes(canon(x)+b"\n")
    print(json.dumps({"status":"PRETEST_INPUTS_LOCKED_NOT_EXECUTED","scopes":len(x["scopes"]),"candidatePanels":32,"controlPanels":48,"baseResearchRuns":19200,"selftests":n,"sha256":sha(Path(args.output).read_bytes())}),flush=True)
