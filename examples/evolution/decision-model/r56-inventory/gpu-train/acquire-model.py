"""Separate, opt-in public pinned model acquisition. CPU/network only, not fit."""
import sys,pathlib,json,hashlib
from huggingface_hub import snapshot_download
from train import sha,need,MODEL_REV
need(len(sys.argv)==3,'ARGS new_model_dir new_manifest.json')
p=pathlib.Path(sys.argv[1]).resolve();m=pathlib.Path(sys.argv[2]).resolve()
need(not p.exists() and not m.exists() and not m.is_relative_to(p),'NEW_DESTINATION')
p.mkdir(parents=True)
snapshot_download(repo_id='openbmb/MiniCPM5-2B',revision=MODEL_REV,local_dir=str(p),allow_patterns=['*.safetensors','*.json','*.model','*.txt','*.jinja','*.tiktoken','LICENSE*','README.md'])
files={str(f.relative_to(p)):sha(f) for f in p.rglob('*') if f.is_file() and '.cache' not in f.relative_to(p).parts}
need('config.json' in files and any(n.endswith('.safetensors') for n in files),'MISSING_MODEL')
with m.open('x') as f:json.dump({'repo':'openbmb/MiniCPM5-2B','revision':MODEL_REV,'files':files},f,indent=2)
print('MODEL_MANIFEST_SHA256='+sha(m))
