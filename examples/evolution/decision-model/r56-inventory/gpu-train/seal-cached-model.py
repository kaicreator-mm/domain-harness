"""Recover a fully downloaded exact public HF snapshot from pinned cache metadata.
No network, no new model download, no GPU. Fail closed if any bytes are missing.
"""
import json,pathlib,hashlib,os,re,sys
from train import need,MODEL_REV
need(len(sys.argv)==3,'ARGS model_dir manifest')
p=pathlib.Path(sys.argv[1]).resolve();m=pathlib.Path(sys.argv[2]).resolve()
need(p.is_dir() and not m.exists(),'RECOVERY_DESTINATION')
expected={'config.json','generation_config.json','chat_template.jinja','model-00000-of-00001.safetensors','model.safetensors.index.json','README.md','special_tokens_map.json','tokenizer_config.json','tokenizer.json'}
actual={str(f.relative_to(p)) for f in p.rglob('*') if f.is_file() and '.cache' not in f.relative_to(p).parts}
need(actual==expected,'INCOMPLETE_OR_EXTRA_MODEL_FILES')
files={};meta=p/'.cache/huggingface/download'
for name in sorted(expected):
    f=p/name;need(f.is_file() and not f.is_symlink(),'FILE_TYPE')
    lines=(meta/(name+'.metadata')).read_text().splitlines()
    need(len(lines)>=3 and lines[0]==MODEL_REV,'CACHE_REVISION:'+name)
    etag=lines[1].strip('"')
    need(bool(re.fullmatch(r'[a-f0-9]{40}|[a-f0-9]{64}',etag)),'CACHE_ETAG')
    sha256=hashlib.sha256()
    gitsha=hashlib.sha1();gitsha.update(('blob '+str(f.stat().st_size)+'\0').encode())
    with f.open('rb') as stream:
        for b in iter(lambda:stream.read(8<<20),b''):
            sha256.update(b)
            if len(etag)==40:gitsha.update(b)
    digest=sha256.hexdigest()
    need((digest if len(etag)==64 else gitsha.hexdigest())==etag,'CACHE_CONTENT_HASH:'+name)
    files[name]=digest
    print('VERIFIED',name,f.stat().st_size,flush=True)
index=json.loads((p/'model.safetensors.index.json').read_bytes())
need(set(index['weight_map'].values())=={'model-00000-of-00001.safetensors'},'SHARD_INDEX')
tmp=m.with_suffix('.recovery.tmp')
with tmp.open('x') as f:
    json.dump({'repo':'openbmb/MiniCPM5-2B','revision':MODEL_REV,'files':files,'verification':'cached HF revision/ETag against actual bytes, nine files, offline recovery'},f,indent=2)
    f.flush();os.fsync(f.fileno())
need(not m.exists(),'MANIFEST_ALREADY_EXISTS')
os.link(tmp,m);tmp.unlink()
print('MODEL_MANIFEST_SEALED',flush=True)
