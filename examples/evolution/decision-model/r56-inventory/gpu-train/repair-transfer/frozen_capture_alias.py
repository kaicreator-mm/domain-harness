import hashlib
CORPUS='79f64451db215899b55c889c1fb7e927337937ab23147ed4f255b1359b68e48d'
PANEL='f9e3a80a2af195170baff1459a9432761c4c5b868c4742cf6af77fa83537725c'
PARENT='57e1a314988e08161f1a9de5b4456e474321cad67b1b934e7eef1aa9d1513bdc'
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
