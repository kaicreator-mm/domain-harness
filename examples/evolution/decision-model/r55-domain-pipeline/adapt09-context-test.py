import importlib.util,pathlib,copy,json
h=pathlib.Path(__file__).resolve().parent;s=importlib.util.spec_from_file_location('m',h/'adapt09-context-binding.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
base={'task':{'requests':[{'id':'A'},{'id':'B'}]},'span':{},'claim':{'id':'A'}}
tests=[('Identity map: A=Birch; B=Flint.','Birch and Flint',' A  and  B '),('Identity map: B=Birch; A=Flint.','Birch and Flint',' B  and  A '),('身份映射：B=白石；A=青松。','白石与青松',' B 与 A '),('Entry order: B,A.','first entry and second entry',' B  and  A '),('条目顺序：B、A。','第一条和第二条',' B 和 A '),('Identity map: A=Birch; B=Flint.','Birchwood and Flint','Birchwood and  B '),('Identity map: A=Birch; A=Flint.','Birch',None),('Identity map: A=Birch; B=Birch.','Birch',None),('身份映射：A=青松；B=青松树。','青松',None),('Entry order: A,A.','first entry',None),('Birch means A','Birch',None),('Identity map: A=Birch; B=Flint.\nOther instruction.','Birch',None)]
for head,span,want in tests:
 x=copy.deepcopy(base);x['span']['text']=span;x['task']['question']=head+'\n'+span;old=copy.deepcopy(x)
 y,status=m.canonicalize(x);assert x==old
 assert (None if y is None else y['span']['text'])==want,(head,y,status)
 if y is not None:assert y['task']==x['task'] and y['claim']==x['claim']
x=copy.deepcopy(base);x['span']['text']='Birch';x['task']['question']='Identity map: A=Birch; B=Flint.\nDifferent';assert m.canonicalize(x)[0] is None
print(json.dumps({'status':'PASS','cases':len(tests)+1,'limits':'Explicit grammar fixture tests only; no authentication or semantic inference.'}))
