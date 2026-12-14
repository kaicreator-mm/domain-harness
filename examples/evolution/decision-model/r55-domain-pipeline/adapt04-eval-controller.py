"""Run only previously NOT_RUN expressions on local loopback, preserving frozen request bodies."""
import sys,pathlib,json,hashlib,time,urllib.request,urllib.error,os
here=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((here/n).read_bytes())
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
p=read('adapt04-eval-protocol.json');pack=read('adapt04-eval-inputs.json')
assert p['status']=='FROZEN_ADAPT04_MATCHED_EVAL'
for n,h in p['pins'].items():assert sha((here/n).read_bytes())==h,n
assert len(pack['rows'])==48 and len({r['id'] for r in pack['rows']})==48
arm=sys.argv[4];assert arm in ['base','adapted']
assert p['caps']['exposures']==48 and p['caps']['modelCalls']==48
profile=next(x for x in p['models'] if x['id']==sys.argv[3])
port=int(sys.argv[1]);out=pathlib.Path(sys.argv[2]);fd=out.open('x',encoding='utf-8');start=time.monotonic()
previous=sha((here/'adapt04-eval-protocol.json').read_bytes());protocol_sha=previous
spent={k:0 for k in ['endpointCalls','modelCalls','completionTokens','promptTokens','exposures']}
stage='START'
def write(x):
 global previous
 e={'previous':previous,**x};h=sha(canon(e));fd.write(json.dumps({**e,'hash':h},ensure_ascii=False,separators=(',',':'))+'\n');fd.flush();os.fsync(fd.fileno());previous=h
def reserve(k,n):
 assert isinstance(n,int) and 0<=n and spent[k]+n<=p['caps'][k],('CAP',k,n)
 spent[k]+=n;write({'kind':'RESERVE','k':k,'n':n,'total':spent[k]})
def post(route,body):
 global stage
 stage=route;assert time.monotonic()-start<210,'WALL_CAP';reserve('endpointCalls',1)
 req=urllib.request.Request(f'http://127.0.0.1:{port}'+route,data=json.dumps(body,ensure_ascii=False,separators=(',',':')).encode(),headers={'Content-Type':'application/json'},method='POST')
 with urllib.request.urlopen(req,timeout=15) as resp:
  assert resp.status==200;data=resp.read(2*1024*1024+1);assert len(data)<=2*1024*1024
 return json.loads(data)
stop=None
write({'kind':'START','modelId':profile['id'],'protocolSHA256':protocol_sha,'caps':p['caps'],'arm':arm})
try:
 stage='ADAPTER_STATE';reserve('endpointCalls',1)
 with urllib.request.urlopen(f'http://127.0.0.1:{port}/lora-adapters',timeout=15) as resp: state=json.load(resp)
 assert state==[] if arm=='base' else len(state)==1 and state[0]['scale']==1 and pathlib.Path(state[0]['path']).name=='adapter.gguf'
 write({'kind':'ADAPTER_STATE','state':state})
 for row in pack['rows']:
  if stop or time.monotonic()-start>195:
   stop=stop or 'WALL_CAP';write({'kind':'NOT_RUN','id':row['id'],'reason':stop});continue
  reserve('exposures',1)
  try:
   req=row['request'];messages=req['messages']
   prompt=post('/apply-template',{'messages':messages,'add_generation_prompt':True,'chat_template_kwargs':{'enable_thinking':False}})['prompt']
   bare=post('/tokenize',{'content':prompt,'add_special':False,'parse_special':True})['tokens']
   auto=post('/tokenize',{'content':prompt,'add_special':True,'parse_special':True})['tokens']
   stage='TOKEN_PARITY';assert auto==([profile['bos'],*bare] if profile['autoBos'] else bare) and auto[0]==profile['bos'] and auto.count(profile['bos'])==1 and len(auto)+160<=4096
   reserve('modelCalls',1);reserve('promptTokens',len(auto));reserve('completionTokens',160)
   write({'kind':'ATTEMPT','id':row['id'],'request':req,'promptTokens':len(auto)})
   z=post('/v1/chat/completions',req);write({'kind':'RESPONSE','id':row['id'],'response':z})
   stage='RESPONSE_USAGE';assert z['usage']['prompt_tokens']==len(auto) and isinstance(z['usage']['completion_tokens'],int) and z['usage']['completion_tokens']<=160
   try:
    c=z['choices'];assert len(c)==1 and c[0]['finish_reason']=='stop'
    v=json.loads(c[0]['message']['content']);assert isinstance(v,list) and len(v)==row['m'] and all(isinstance(x,str) and len(x)==row['n'] and set(x)<=set('SOIU') for x in v)
    write({'kind':'RESULT','id':row['id'],'status':'BOUND_UNVERIFIED','vectors':v})
   except Exception as e:write({'kind':'RESULT','id':row['id'],'status':'INVALID_OUTPUT','reason':type(e).__name__+': '+str(e)[:300]})
  except Exception as e:
   stop='TECHNICAL_FAILURE';write({'kind':'RESULT','id':row['id'],'status':'STOPPED','stage':stage,'reason':type(e).__name__+': '+str(e)[:400]})
finally:
 write({'kind':'END','spent':spent,'stop':stop,'wallMs':int((time.monotonic()-start)*1000)});fd.close();print(json.dumps({'spent':spent,'stop':stop}),flush=True)
