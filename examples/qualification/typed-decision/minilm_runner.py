"""Pinned pretrained NLI inference, no fitting, no chat generation or acceptance labels."""
import hashlib
import json
import pathlib
import sys

def main():
    model = pathlib.Path(sys.argv[1])
    expected = json.loads(sys.argv[2])
    files = ["config.json", "tokenizer.json", "model_quint8_avx2.onnx"]
    if set(expected) != set(files):
        raise ValueError("MODEL_PIN_SET")
    for name in files:
        with (model / name).open("rb") as f:
            h = hashlib.sha256()
            for b in iter(lambda: f.read(1024 * 1024), b""):
                h.update(b)
            if h.hexdigest() != expected[name]:
                raise ValueError("MODEL_PIN_MISMATCH")
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer
    req = json.load(sys.stdin)
    if set(req) != {"decisionId","goal","context","candidates"}:
        raise ValueError("PROJECTION")
    utterance = req["context"].get("utterance")
    if not isinstance(utterance,str) or not utterance.strip():
        print('{"kind":"abstain"}')
        return
    candidates = req["candidates"]
    if not 1 <= len(candidates) <= 16:
        raise ValueError("CANDIDATES")
    config = json.loads((model / "config.json").read_text())
    labels = {str(v).lower(): int(k) for k,v in config["id2label"].items()}
    entailment = labels["entailment"]
    tokenizer = Tokenizer.from_file(str(model / "tokenizer.json"))
    tokenizer.enable_padding()
    pairs = tokenizer.encode_batch([(utterance, c["definition"]) for c in candidates])
    if any(len(p.ids) > 512 for p in pairs):
        raise ValueError("MODEL_INPUT_LIMIT")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 1
    opts.inter_op_num_threads = 1
    session = ort.InferenceSession(str(model / "model_quint8_avx2.onnx"), sess_options=opts, providers=["CPUExecutionProvider"])
    data = {"input_ids": np.asarray([p.ids for p in pairs], dtype=np.int64),
            "attention_mask": np.asarray([p.attention_mask for p in pairs], dtype=np.int64),
            "token_type_ids": np.asarray([p.type_ids for p in pairs], dtype=np.int64)}
    logits = session.run(None,{i.name:data[i.name] for i in session.get_inputs()})[0]
    probs = np.exp(logits-logits.max(axis=1,keepdims=True))
    probs /= probs.sum(axis=1,keepdims=True)
    scores = probs[:,entailment]
    order = np.argsort(-scores)
    first = int(order[0])
    # Fixed conservative abstention threshold, not calibrated probabilities.
    choice = {"kind":"abstain"}
    if scores[first] >= 0.50 and (len(order)==1 or scores[first]-scores[int(order[1])] >= 0.10):
        choice = {"kind":"choice","candidateId":candidates[first]["id"]}
    print(json.dumps(choice,allow_nan=False))

if __name__ == "__main__":
    main()
