"""Actual local technical fixture, not a formal domain experiment."""
import hashlib
import json
import platform
import subprocess
import tempfile
from pathlib import Path
import numpy as np
import sklearn
from tabular_train import fit, expected, export


def main():
    rng = np.random.default_rng(123)
    x = rng.normal(size=(192, 4))
    y = (x[:, 0] + x[:, 1] * x[:, 2] > 0).astype(int)
    cost = np.abs(x[:, 0] + x[:, 1] * x[:, 2])
    rows, result = [], []
    for route in ("linear", "tree", "rf"):
        for objective, target in (("binary-outcome", y), ("cost-regression", cost)):
            c = {"route": route, "objective": objective, "features": ["a", "b", "c", "d"], "seed": 123}
            rows = [{"x": v.tolist(), "y": float(t)} for v,t in zip(x[:128], target[:128])]
            model, artifact = fit(c, rows)
            pred = np.asarray(expected(model, c, x[128:]))
            with tempfile.TemporaryDirectory() as temp:
                f, inputs = Path(temp)/"model.json", Path(temp)/"inputs.json"
                digest = export(artifact, f)
                inputs.write_text(json.dumps(x[128:].tolist()))
                cmd = ["node", str(Path(__file__).with_name("tabular_runtime.mjs")), str(f), digest, str(inputs)]
                got = np.asarray(json.loads(subprocess.check_output(cmd, text=True)))
                delta = float(np.max(np.abs(got-pred)))
                assert delta < 1e-10 and np.isfinite(got).all()
                bad = subprocess.run(cmd[:3]+["0"*64, str(inputs)], capture_output=True)
                assert bad.returncode != 0
                result.append({"route":route,"objective":objective,"train":128,"eval":64,"artifact_bytes":f.stat().st_size,"max_python_node_delta":delta,"tamper_rejected":True})
    bad_config = {"route":"linear","objective":"binary-outcome","features":["a"],"seed":1}
    for bad_rows in ([{"x":[1],"y":1}], [{"x":[float('nan')],"y":0}], [{"x":[1],"y":0,"split":"test"}]):
        try:
            fit(bad_config, bad_rows)
        except ValueError:
            continue
        raise AssertionError("invalid rows accepted")
    subprocess.check_call(["node","--input-type=module","-e","import {selectLegal} from './tabular_runtime.mjs'; if(selectLegal({forbidden:-99,ok:2,ASK:3},['ok','ASK'])!=='ok') throw Error('mask'); try{selectLegal({ok:1},['ok','ASK']);throw Error('accepted')}catch(e){if(e.message==='accepted')throw e;}"], cwd=Path(__file__).parent)
    print(json.dumps({"status":"TECHNICAL_FIXTURE_ONLY","python":platform.python_version(),"sklearn":sklearn.__version__,"numpy":np.__version__,"node":subprocess.check_output(["node","--version"],text=True).strip(),"results":result,"checks":{"six_cross_runtime":len(result)==6,"invalid_training_rows":3,"native_mask_fixture":True},"domain_training":"NOT_RUN","sdk_workflow":"NOT_RUN","independent_test":"NOT_ACCESSED"},indent=2))


if __name__ == "__main__":
    main()
