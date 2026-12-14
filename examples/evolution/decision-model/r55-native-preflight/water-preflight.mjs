import assert from 'node:assert/strict';
import {SQLiteDatabaseElement} from '@kaicreator/domain-harness';
import {WaterHardnessElement} from '../../../native-domain-app/combined/water-hardness.ts';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
const dir=mkdtempSync(join(tmpdir(),'dh-r55-water-'));const db=new SQLiteDatabaseElement(join(dir,'water.sqlite'));
const revision='usgs-hardness-2026-11-24',unit='mg/L as CaCO3',limits={maxCalls:10,maxSteps:20,maxDepth:2};
try{
 db.transaction(tx=>{
  tx.run('CREATE TABLE samples (network TEXT, revision TEXT, id TEXT, hardness INTEGER, temperature INTEGER, day INTEGER, unit TEXT)',[]);
  tx.run('CREATE TABLE water_links (network TEXT, revision TEXT, upstream TEXT, downstream TEXT, relation TEXT)',[]);
  for(const [id,h,t] of [['A',60,20],['B',61,20],['C',181,22]])tx.run('INSERT INTO samples VALUES (?,?,?,?,?,?,?)',['net',revision,id,h,t,4,unit]);
  tx.run('INSERT INTO water_links VALUES (?,?,?,?,?)',['net',revision,'A','C','flows-to']);
 });
 const snap=()=>db.select('SELECT * FROM samples ORDER BY id',[],32);const before=snap();
 const el=new WaterHardnessElement(db,'net'),rows=[];
 for(const [id,input,status,category] of [['soft',{sample:'A',revision,day:4},'COMPLETE','soft'],['moderate',{sample:'B',revision,day:4},'COMPLETE','moderately hard'],['very-hard',{sample:'C',revision,day:4},'COMPLETE','very hard'],['missing',{revision,day:4},'ASK'],['bad-day',{sample:'A',revision,day:0},'REJECT'],['stale-day',{sample:'A',revision,day:3},'UNKNOWN'],['bad-revision',{sample:'A',revision:'old',day:4},'UNKNOWN']]){
  const result=await el.classify(input,limits);assert.equal(result.status,status,id);if(category)assert.equal(result.value.category,category);
  if(id==='soft'){assert.deepEqual(result.value.similar,['B']);assert.deepEqual(result.value.downstream,['C'])}
  rows.push({id,input,result});
 }
 assert.deepEqual(before,snap());
 console.log(JSON.stringify({status:'TECHNICAL_SOURCE_CAPABILITY_NOT_D01_ADMISSION',actualWorkflowExecutions:rows.length,modelCalls:0,sourceRowsUnchanged:true,rows},null,2));
}finally{db.close();rmSync(dir,{recursive:true,force:true})}
