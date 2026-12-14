"""Fresh author contrast panel on exact pre/post checkpoints; reuse existing loader.
No training, no threshold fitting, no independent qualification."""
import importlib.util,pathlib,sys,json,hashlib
P=pathlib.Path;root=P(__file__).resolve().parent
from contrast_metrics import compare
PANEL='9a06efef5853882805792bd9290e670bd9fcf3802dd1bd9041b32158d0f7ec7d'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    assert len(sys.argv)==4,'ARGS parent|successor arm output'
    phase,arm,out=sys.argv[1],sys.argv[2],P(sys.argv[3])
    assert phase in ('parent','successor') and arm in ('joint-sft','mlp-factor')
    base=P.home()/'.cache/domain-harness/v01110'
    # Both new fits and their matched evaluation must terminate before new GPU work.
    assert (base/'r56-inventory-stability01/state').read_text().strip()=='STABILITY_MATCHED_DIAGNOSTIC_TERMINAL_NO_PROMOTION'
    path=root/'panel.json';assert sha(path)==PANEL
    panel=json.loads(path.read_bytes())['rows']
    script=root.parent/('postfit/reload-evaluate.py' if phase=='parent' else 'stability/evaluate-stable.py')
    campaign=base/('r56-inventory-unattended01' if phase=='parent' else 'r56-inventory-stability01')
    spec=importlib.util.spec_from_file_location('pinned_loader',script);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    original=m.preflight
    def checked(camp,a):
        plan,ledger,old,stage,rec=original(camp,a)
        # Original preflight validates the exact training/adapter receipts and
        # prior panel. New panel isolation checked separately, no label prompt.
        train=base/'r56-inventory-unattended01/corpus/train.jsonl'
        stable=root.parent/'stability/train.jsonl'
        assert sha(train)=='9691c85612ae141714e1569ce5c1cc47b836c74bb44dc1026bfb0ebde9e57bbf'
        assert sha(stable)=='bd8c27f83dae4e7cd86c3ed9d5fd5479a1d5ed400acb69afd11c49d37ec90106'
        excluded={m.norm(json.loads(l)['question']) for f in (train,stable) for l in f.read_text().splitlines()}
        excluded.update(m.norm(r['question']) for r in old)
        assert not excluded.intersection(m.norm(r['question']) for r in panel)
        return plan,ledger,panel,stage,rec
    m.preflight=checked
    # Original preflight still needs its original PANEL constant until finished.
    # Output is initially the original schema; bind the actual new panel before
    # final write. A raw intermediate is never treated as completed.
    tmp=out.with_suffix('.raw.json')
    assert not out.exists() and not tmp.exists()
    sys.argv=[str(script),str(campaign),arm,str(tmp)]
    m.main()
    r=json.loads(tmp.read_bytes())
    pred={d['id']:d['prediction'] for d in r['metrics']['detail']}
    r.update(panelSHA256=PANEL,scope='AUTHOR_FRESH_CONTRAST_NOT_INDEPENDENT',phase=phase,contrastMetrics=compare(panel,pred))
    t=out.with_suffix('.tmp');t.write_text(json.dumps(r,indent=2)+'\n');t.replace(out)
    tmp.unlink()
    print('CONTRAST_COMPLETE',phase,arm,r['contrastMetrics']['all_four_exact'],r['contrastMetrics']['correct_delta_pairs'],flush=True)
if __name__=='__main__':main()
