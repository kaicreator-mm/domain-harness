"""R12 bounded alternative backend: actual multilingual NLI cross-encoder.
Development only, no training, no labels, no external model API.
Each candidate definition is a hypothesis; normalized entailment likelihoods
are an experimental decision score, not calibrated intent probabilities.
"""
import argparse, hashlib, json, pathlib, time, os
import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification
def digest(b):return hashlib.sha256(b).hexdigest()
def canonical(x):return json.dumps(x,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
def sha(p):
 h=hashlib.sha256()
 with p.open("rb") as f:
  for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
 return h.hexdigest()
def verify_source(root,source):
 entries=source["files"]
 assert source["repo"]=="MoritzLaurer/mDeBERTa-v3-base-mnli-xnli" and source["revision"]=="8adb042d524ecd5c26d3e3ba0e3fbcf7e2d0864c" and root.name==source["revision"]
 assert digest(canonical(entries))==source["modelSha256"]
 for e in entries:
  p=root/e["path"];assert p.is_file() and p.stat().st_size==e["bytes"] and sha(p)==e["sha256"]
