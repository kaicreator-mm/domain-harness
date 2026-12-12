// L01 historical technical inventory only. No runtime or adoption authorization.
import assert from 'node:assert/strict';
import {isDeepStrictEqual as equal} from 'node:util';
import {createHash} from 'node:crypto';
import {validateProfiles} from './model-profile-registry.mjs';
const sha=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
const canonical=x=>Array.isArray(x)?'['+x.map(canonical).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}':JSON.stringify(x);
const hash=x=>createHash('sha256').update(canonical(x)).digest('hex');
export function exportInventory(data,native,read){
 const profiles=validateProfiles(data),rows=[],excluded=[],seen=new Set();
 const get=(p,k)=>{assert(p.capabilities.reload.refs.includes(k),'UNREGISTERED_RECEIPT');const pin=data.refs[k],r=read(pin);assert(r&&r.blob===pin.blob,'RECEIPT_PIN');return r.json};
 const check=(p,pins)=>{assert.equal(pins.modelSha256,p.identity.modelSHA256,'BASE');assert.equal(pins.serverSha256,p.identity.serverSHA256,'SERVER');assert.equal(pins.linkageReceiptSha256,p.identity.linkageReceiptSHA256,'LINKAGE');if(pins.runtimeCommit!==undefined)assert.equal(pins.runtimeCommit,p.identity.runtimeCommit,'RUNTIME');if(pins.modelBytes!==undefined)assert.equal(pins.modelBytes,p.identity.bytes,'SIZE')};
 for(const p of profiles){
  if(p.kind!=='REAL_HISTORICAL')continue;
  const n=native.profiles.find(x=>x.id===p.id);assert(n&&equal(n.identity,p.identity)&&n.qualification==='NOT_QUALIFIED','NATIVE_PROFILE');
  const add=(variant,adapterSHA256,keys,scope)=>{
   assert(sha(adapterSHA256)&&!seen.has(adapterSHA256),'ADAPTER');seen.add(adapterSHA256);
   const tuple={modelId:p.id,identity:p.identity,adapterSHA256,variant,nativeProfileDigest:hash(n)};
   rows.push({...tuple,bundleIdentityDigest:hash(tuple),scope,receipts:keys.map(k=>data.refs[k]),status:'HISTORICAL_TECHNICAL_RELOAD_ONLY',qualification:'NOT_QUALIFIED',binaryCurrentness:'REHASH_AND_AFFECTED_SCOPE_REVALIDATION_REQUIRED_BEFORE_USE',rollback:{target:'EXACT_BASE_NO_ADAPTER',identity:p.identity,requiresCurrentQualifiedSelection:true},dispatch:false,adoption:false});
  };
  if(p.id==='minicpm5-2b'){
   const h='experience:d6612a4e038cd381ec685e5615c7dbbf636086ab',d='experience:059742eb20324dbe9a9a5cae27dd02d5dd1e7bdb',f='experience:9fd11815c080b17e704ba9f253b0ec189843a7db';
   for(const [k,v] of [[h,'head'],[d,'last-dense-ffn-down']]){const r=get(p,k),a=r.actual;check(p,a.pins);assert.equal(r.status,'TECH_PASS');assert.equal(a.baseSHAAfter,p.identity.modelSHA256,'BASE_AFTER');assert(a.error===null);assert(k===h?a.nativeParity.zeroLogitMaxAbs===0&&a.nativeParity.zeroHiddenMaxAbs===0:a.nativeParity.zeroExact===true);add(v,a.fit.adapterSHA256,[k],'NEUTRAL_TECHNICAL_ONLY')}
   const fail=get(p,f);check(p,fail.actual.pins);assert.equal(fail.actual.status,'BLOCKED_ATTEMPT_REVIEW');assert.equal(fail.actual.nativeParity,null);excluded.push({modelId:p.id,adapterSHA256:fail.actual.fit.adapterSHA256,reason:'FAILED_NATIVE_PARITY_OR_GAIN',receipt:data.refs[f]});
  }else if(p.id==='gemma-4-12b'){
   const k='experience:af215a40df94015cf1df83b05ce7bbe47e498954',r=get(p,k);check(p,r.pins);assert(r.status==='TECH_PASS_SCOPED'&&r.baseUnchanged&&r.metrics.zeroExact&&r.metrics.frozenGEGLUExact&&r.metrics.frozenAttentionExact);add('last-dense-ffn-down',r.adapterSHA256,[k],'NEUTRAL_TECHNICAL_ONLY');
  }else if(p.id==='minicpm5-15b-a2.5b'){
   const r=get(p,'moeE59'),a=r.actual;check(p,a.pins);assert(r.status==='TECH_PASS_SCOPED'&&a.baseSHAAfter===p.identity.modelSHA256&&a.zero.zeroExact&&a.zero.historicalScaleOne.status==='ACTUAL_ADAPTER_RELOAD_PARITY_PASS'&&a.zero.adapterSHA256===a.zero.historicalScaleOne.adapterSHA256);add('m165-head',a.zero.adapterSHA256,['moeE59'],'NEUTRAL_TECHNICAL_ONLY');
   const b=get(p,'moeBranch'),c=get(p,'moeM180');check(p,b.fit.base);
   for(const f of b.fit.finals){assert(f.accepted&&f.calGate&&f.parity&&f.zero.pass&&f.zero.routeExact,'BRANCH_ZERO_OR_CAL');const cal=b.fit.native.find(x=>x.name===f.kind+'-cal'),z=b.fit.native.find(x=>x.name===f.kind+'-zero'),re=c.actual.reproduction.routes[f.kind],file=b.publication.artifacts['m179-'+f.kind+'-adapter.gguf'];assert(cal&&z&&cal.pass&&z.pass&&cal.cleanUnload&&z.cleanUnload&&cal.scale===1&&z.scale===0&&cal.adapterSHA256===z.adapterSHA256&&re.parityPass&&re.metricExact&&re.adapterSHA256===cal.adapterSHA256&&file.sha256===cal.adapterSHA256,'BRANCH_RELOAD');add('m179-'+f.kind,cal.adapterSHA256,['moeBranch','moeM180'],'HISTORICAL_STRUCTURED_RESEARCH_ONLY')}
  }
 }
 assert(excluded.every(x=>!seen.has(x.adapterSHA256)),'FAILED_ADAPTER_PROMOTED');
 return {schema:'dh-r54-l01-technical-export-inventory/v1',status:'PREPARED_NOT_DISPATCHABLE',rows,excluded,unknownPolicy:'BLOCK_UNREGISTERED_OR_UNSUPPORTED_VARIANT',selection:'NO_PRODUCT_SELECTION_WITHOUT_EXACT_ORIGINAL_GATES',qualification:'NOT_QUALIFIED',dispatch:false};
}
