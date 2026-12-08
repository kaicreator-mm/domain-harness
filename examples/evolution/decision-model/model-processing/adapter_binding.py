"""Fixture-only base/adapter identity binding; not a native loader or dispatch gate."""
import hashlib
import json
import os
import pathlib
import struct
import tempfile
import numpy as np
from gguf_inventory import inventory, canonical_sha
from cpu_quant_adapter import require, export, read_adapter, TARGETS, strings, pad, fixture_bytes


def file_identity(path, expected_size, expected_sha, expected_dir, arch):
    with pathlib.Path(path).open('rb') as f:
        before = os.fstat(f.fileno())
        require(before.st_size == expected_size, 'BASE_SIZE')
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1024*1024), b''): h.update(chunk)
        require(h.hexdigest() == expected_sha, 'BASE_SHA')
        f.seek(0)
        inv = inventory(f, before.st_size, expected_size)
        after = os.fstat(f.fileno())
        require((before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns),'BASE_CHANGED')
    require(inv['architecture']==arch,'BASE_ARCH')
    require(inv['tensorDirectorySha256']==expected_dir,'BASE_DIRECTORY')
    return inv


def bind_fixture(base, pin, adapter, arch, targets):
    require(pin.get('scope')=='SYNTHETIC_FIXTURE_ONLY','FIXTURE_SCOPE_REQUIRED')
    require(arch in TARGETS and isinstance(targets,set) and bool(targets) and targets<=set(TARGETS[arch]),'TARGET_POLICY')
    inv=file_identity(base,pin['bytes'],pin['sha256'],pin['directorySha256'],arch)
    # Reuse the current inventory's exact endpoint summaries; intermediate layers are not admitted by this bounded API.
    rows={r['name']:r for r in inv['globalTensors']}
    indices=sorted(map(int,inv['layerCounts']))
    if indices:
        for idx,group in ((indices[0],inv['firstLayer']),(indices[-1],inv['lastLayer'])):
            rows.update({f"blk.{idx}.{r['suffix']}":r for r in group})
    raw=pathlib.Path(adapter).read_bytes()
    pairs=read_adapter(raw,arch,targets)
    bound=[]
    for name in sorted(targets):
        require(name in rows,'BASE_TARGET_ABSENT')
        a,b=pairs[name]; row=rows[name]
        require(row['shape']==[a.shape[1],b.shape[0]],'BASE_TARGET_SHAPE')
        require(row['type'] in ('Q4_0','Q4_K','Q6_K'),'BASE_TARGET_QUANT')
        bound.append({'tensor':name,'shape':row['shape'],'quant':row['type'],'rank':a.shape[0],
                      'factorSHA256':[hashlib.sha256(x.tobytes()).hexdigest() for x in (a,b)]})
    return {'scope':'SYNTHETIC_FIXTURE_ONLY','status':'IDENTITY_BOUND_FORMAT_ONLY_NOT_NATIVE_LOAD',
            'base':{'bytes':pin['bytes'],'sha256':pin['sha256'],'directorySha256':pin['directorySha256'],'architecture':arch},
            'adapter':{'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'targets':bound},'nativeLoad':'NOT_RUN','realModelFit':'NOT_RUN'}


def verify_fixture(base,pin,adapter,arch,targets,expected):
    require(bind_fixture(base,pin,adapter,arch,targets)==expected,'BINDING_DRIFT')
    return True


def synthetic_base(path,arch,targets,shape_override=None):
    payload=bytearray();directory=[]
    for idx,name in enumerate(sorted(targets)):
        i,o=TARGETS[arch][name] if shape_override is None else shape_override
        typ=2 if arch=='gemma4' else 14 if name.endswith('attn_v.weight') else 12
        payload.extend(b'\0'*pad(len(payload))); off=len(payload)
        directory.append(strings(name)+struct.pack('<IQQIQ',2,i,o,typ,off))
        payload.extend(fixture_bytes(typ,i,o,340+idx))
    meta=strings('general.architecture')+struct.pack('<I',8)+strings(arch)
    header=b'GGUF'+struct.pack('<IQQ',3,len(directory),1)+meta+b''.join(directory)
    path.write_bytes(header+b'\0'*pad(len(header))+payload)
    with path.open('rb') as f:inv=inventory(f,path.stat().st_size)
    return {'scope':'SYNTHETIC_FIXTURE_ONLY','bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'directorySha256':inv['tensorDirectorySha256']}


def self_test():
    checks=[]; bundles=[]
    def check(name,ok):require(bool(ok),name);checks.append(name)
    def reject(name,fn,reason):
        try:fn()
        except ValueError as e:check(name,str(e)==reason)
        else:raise ValueError(name)
    rng=np.random.default_rng(33)
    with tempfile.TemporaryDirectory() as root:
        root=pathlib.Path(root)
        for arch,shapes in TARGETS.items():
            targets=set(shapes);base=root/(arch+'.base.gguf');adapter=root/(arch+'.adapter.gguf')
            pin=synthetic_base(base,arch,targets)
            factors={n:(rng.normal(size=(4,i)).astype(np.float32),rng.normal(size=(o,4)).astype(np.float32)) for n,(i,o) in shapes.items()}
            raw=export(arch,factors);adapter.write_bytes(raw);m=bind_fixture(base,pin,adapter,arch,targets)
            manifest=root/(arch+'.json');manifest.write_text(json.dumps(m,sort_keys=True));m=json.loads(manifest.read_text())
            check(arch+' exact bundle re-read',verify_fixture(base,pin,adapter,arch,targets,m))
            reject(arch+' wrong base size',lambda:bind_fixture(base,{**pin,'bytes':pin['bytes']+1},adapter,arch,targets),'BASE_SIZE')
            reject(arch+' wrong full hash',lambda:bind_fixture(base,{**pin,'sha256':'0'*64},adapter,arch,targets),'BASE_SHA')
            reject(arch+' wrong directory',lambda:bind_fixture(base,{**pin,'directorySha256':'0'*64},adapter,arch,targets),'BASE_DIRECTORY')
            reject(arch+' real scope forbidden',lambda:bind_fixture(base,{**pin,'scope':'REAL_MODEL'},adapter,arch,targets),'FIXTURE_SCOPE_REQUIRED')
            reject(arch+' foreign target',lambda:bind_fixture(base,pin,adapter,arch,{'output.weight'}),'TARGET_POLICY')
            saved=base.read_bytes();base.write_bytes(saved[:-1]+bytes([saved[-1]^1]))
            reject(arch+' same-size base payload mutation',lambda:verify_fixture(base,pin,adapter,arch,targets,m),'BASE_SHA');base.write_bytes(saved)
            adapter.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
            reject(arch+' same-size factor mutation',lambda:verify_fixture(base,pin,adapter,arch,targets,m),'BINDING_DRIFT');adapter.write_bytes(raw)
            wrong=root/(arch+'.wrong.gguf');wp=synthetic_base(wrong,arch,targets,(256,8))
            reject(arch+' valid base wrong target shape',lambda:bind_fixture(wrong,wp,adapter,arch,targets),'BASE_TARGET_SHAPE')
            bundles.append(m)
    return {'status':'PASS_FIXTURE_BINDING_ONLY','checks':checks,'bundles':bundles,'gpu':'NOT_RUN','nativeLoad':'NOT_RUN','realModelFit':'NOT_RUN'}


if __name__=='__main__':print(json.dumps(self_test(),indent=2))
