import {createServer} from 'node:http';
import {timingSafeEqual} from 'node:crypto';
import {hostname} from 'node:os';
import {SQLiteDatabaseElement,StandardWorkflowSession} from '@kaicreator/domain-harness';
import {contract,revision,isbn,validRequest,digest} from './protocol.mjs';
const pin=process.env.DH_PACK_PIN,token=process.env.DH_REMOTE_TOKEN;
if(!pin||!token||token.length<32)throw Error('HOST_CONFIG');
const db=new SQLiteDatabaseElement(':memory:');
db.transaction(tx=>{
  tx.run('CREATE TABLE price (isbn TEXT, revision TEXT, cents INTEGER)',[]);
  tx.run('INSERT INTO price VALUES (?,?,?)',[isbn,'price-v1',1200]);
});
const send=(res,status,data)=>{res.writeHead(status,{'content-type':'application/json'});res.end(JSON.stringify(data));};
const authorized=value=>{const a=Buffer.from(value??''),b=Buffer.from('Bearer '+token);return a.length===b.length&&timingSafeEqual(a,b);};
const server=createServer(async(req,res)=>{
  if(req.method!=='POST'||req.url!=='/quote'||!authorized(req.headers.authorization)){send(res,403,{status:'REJECT'});return;}
  try{
    const chunks=[];let size=0;
    for await(const c of req){size+=c.length;if(size>4096){send(res,400,{status:'REJECT'});return;}chunks.push(c);}
    const q=JSON.parse(Buffer.concat(chunks).toString('utf8'));
    if(!validRequest(q,pin)){send(res,400,{status:'REJECT'});return;}
    const out=await new StandardWorkflowSession({maxCalls:3,maxSteps:6,maxDepth:0}).run(async root=>{
      const read=await root.invoke(()=>db.select('SELECT cents FROM price WHERE isbn=? AND revision=?',[q.input.isbn,q.input.priceRevision],2));
      if(read.status!=='COMPLETE')return read;
      if(read.value.length!==1)return {status:'UNKNOWN',reason:{code:'PRICE_UNKNOWN',message:'PRICE_UNKNOWN'}};
      const price=read.value[0].cents,total=price*q.input.quantity;
      if(!Number.isSafeInteger(total)||total>q.input.budgetCents)return {status:'REJECT',reason:{code:'OVER_BUDGET',message:'OVER_BUDGET'}};
      const result={isbn:q.input.isbn,quantity:q.input.quantity,priceCents:price,totalCents:total,priceRevision:q.input.priceRevision};
      const validated=await root.invoke(()=>db.select('SELECT cents FROM price WHERE isbn=? AND revision=?',[q.input.isbn,q.input.priceRevision],2));
      if(validated.status!=='COMPLETE'||validated.value.length!==1||validated.value[0].cents!==price)return {status:'UNKNOWN',reason:{code:'PRICE_STALE',message:'PRICE_STALE'}};
      return {status:'COMPLETE',value:{contract,assetRevision:revision,packagePin:pin,correlation:q.correlation,parentRun:q.parentRun,parentScope:q.parentScope,input:q.input,
        remoteHost:hostname(),remoteRun:root.runId,remoteScope:root.scopeId,result,validationRef:digest([root.runId,root.scopeId,q.input,result])}};
    });
    if(out.status!=='COMPLETE'){send(res,out.status==='REJECT'?403:409,{status:out.status});return;}
    console.log(JSON.stringify({status:'REMOTE_WORKFLOW_COMPLETE',remoteRun:out.value.remoteRun,parentRun:q.parentRun,correlation:q.correlation,validationRef:out.value.validationRef}));
    send(res,200,out.value);
  }catch{send(res,400,{status:'REJECT'});}
});
server.requestTimeout=5000;
server.listen(Number(process.env.DH_REMOTE_PORT??0),'127.0.0.1',()=>console.log(JSON.stringify({status:'READY',host:hostname(),port:server.address().port,pin,node:process.version})));
process.on('SIGTERM',()=>server.close(()=>{db.close();process.exit(0);}));
