// Research-only intake; validates structure, not source authenticity or labels.
// Usage: node compile-route-intake.mjs prior-r2-panel.json new-batches.json output.json
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
function compileIntake(prior, batches) {
  const splits=["train","calibration","test"], labels=Object.keys(prior.questions.route.criteria);
  const norm=s=>s.normalize("NFKC").toLowerCase().trim().replace(/\s+/g," ");
  const need=(ok,msg)=>{if(!ok)throw Error(msg)};
  const str=s=>typeof s==="string"&&s.trim().length>0;
  const seenFamilies=new Set(splits.flatMap(s=>prior.splits[s].map(r=>r.family)));
  const seenStates=new Set(splits.flatMap(s=>prior.splits[s].map(r=>norm(r.state))));
  const groups=new Map(), sources=new Map(), sourceRows=new Set();
  const output={train:[...prior.splits.train],calibration:[],test:[]};
  const stats={};
  for(const batch of batches){
    const {split,sourceKind,sourceRef,rows}=batch;
    need(splits.includes(split)&&str(sourceRef)&&Array.isArray(rows)&&rows.length>0,"INVALID_BATCH");
    need(["external_synthetic","controlled_business","real_user"].includes(sourceKind),"INVALID_SOURCE_KIND");
    need(!sources.has(sourceRef)||sources.get(sourceRef)===split,"SOURCE_CROSSES_SPLITS");
    sources.set(sourceRef,split);
    for(const r of rows){
      need(str(r.family)&&str(r.state)&&["en","zh"].includes(r.lang)&&labels.includes(r.expected?.route)&&str(r.rowRef)&&str(r.validationRef),"INVALID_ROUTE_ROW");
      need(r.contract==="catalog-route-v1","WRONG_CONTRACT");
      need(!seenFamilies.has(r.family),"SEEN_FAMILY");
      need(!seenStates.has(norm(r.state)),"DUPLICATE_STATE");
      need(!groups.has(r.family)||groups.get(r.family)===split,"FAMILY_CROSSES_SPLITS");
      need(!sourceRows.has(JSON.stringify([sourceRef,r.rowRef])),"DUPLICATE_SOURCE_ROW");
      groups.set(r.family,split);seenStates.add(norm(r.state));sourceRows.add(JSON.stringify([sourceRef,r.rowRef]));
      output[split].push({family:r.family,lang:r.lang,state:r.state,expected:{route:r.expected.route},origin:sourceKind,source:{sourceRef,rowRef:r.rowRef,validationRef:r.validationRef}});
    }
  }
  for(const s of splits){
    const added=output[s].slice(s==="train"?prior.splits.train.length:0);
    stats[s]={newRows:added.length,newFamilies:new Set(added.map(r=>r.family)).size,byLabel:Object.fromEntries(labels.map(l=>[l,added.filter(r=>r.expected.route===l).length]))};
    need(labels.every(l=>stats[s].byLabel[l]>0),"MISSING_CLASS_"+s);
  }
  return {status:"STRUCTURE_CHECKED_NOT_SEMANTICALLY_QUALIFIED",source:"R2 train only plus declared new batches; source claims require independent verification",questions:prior.questions,splits:output,stats};
}
const [priorPath,batchPath,outPath]=process.argv.slice(2);
if(!priorPath||!batchPath||!outPath)throw Error('USAGE: prior-r2-panel.json new-batches.json output.json');
const bytes=readFileSync(priorPath);
const blob=createHash('sha1').update('blob '+bytes.length+'\0').update(bytes).digest('hex');
if(blob!=='b2a3efb975a6466dc24654e5cd01b959207f257f')throw Error('WRONG_PRIOR_PANEL');
const result=compileIntake(JSON.parse(bytes),JSON.parse(readFileSync(batchPath,'utf8')));
writeFileSync(outPath,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({status:result.status,stats:result.stats}));
