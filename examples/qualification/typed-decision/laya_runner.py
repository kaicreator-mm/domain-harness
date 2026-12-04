"""Existing immutable Laya checkpoint inference; never trains or loads acceptance labels."""
import hashlib
import json
import pathlib
import sys
from contextlib import redirect_stdout

def main():
    model = pathlib.Path(sys.argv[1])
    expected = sys.argv[2]
    with (model / "model.safetensors").open("rb") as f:
        digest = hashlib.sha256()
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
        if digest.hexdigest() != expected:
            raise RuntimeError("MODEL_PIN_MISMATCH")
    req = json.load(sys.stdin)
    if set(req) != {"decisionId", "goal", "context", "candidates"}:
        raise ValueError("PROJECTION")
    criteria = {c["id"]: c["definition"] for c in req["candidates"]}
    if "abstain" in criteria:
        raise ValueError("RESERVED_ABSTAIN")
    criteria["abstain"] = "Insufficient evidence or no eligible semantic choice"
    with redirect_stdout(sys.stderr):
        import torch
        from laya import Agent
        agent = Agent(str(model), device="cuda", backend="eager", vegaml=False)
        out = agent.predict_batch([json.dumps(req["context"], ensure_ascii=False)],
                                  {"choice": {"type": "choice", "instructions": req["goal"], "criteria": criteria}},
                                  batch_size=1, max_len=512, head_max_len=192)
        torch.cuda.synchronize()
    if len(out) != 1 or out[0]["usage"]["truncated"]:
        raise RuntimeError("INFERENCE_TRUNCATED")
    result = out[0]["answers"]["choice"]["choice"]
    if result not in criteria:
        raise RuntimeError("UNKNOWN_CHOICE")
    print(json.dumps({"kind": "abstain"} if result == "abstain" else {"kind": "choice", "candidateId": result}))

if __name__ == "__main__":
    main()
