import {mkdir,open,writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {contentFingerprint} from '@kaicreator/dh-ext-data';
import type {FingerprintValue} from '@kaicreator/dh-ext-data';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import type {StandardWorkflowOutcome} from '@kaicreator/domain-harness';

type Outcome<T>=StandardWorkflowOutcome<T>;
export type Asset<T extends FingerprintValue>=Readonly<{id:string;revision:string;rootContract:string;sourceRef:string;content:T}>;
export type Selection=Readonly<{activeRef:string;baselineRef:string;feedbackRef?:string}>;
const stop=(status:'REJECT'|'UNKNOWN'|'FAILED',code:string):Outcome<never>=>({status,reason:{code,message:code}});
const ok=<T>(value:T):Outcome<T>=>({status:'COMPLETE',value});
const reference=<T extends FingerprintValue>(a:Asset<T>)=>contentFingerprint(a,65536);
const valid=(v:unknown):v is string=>typeof v==='string'&&v.length>0&&v.length<=1024;

/** 受信宿主目录内的小型不可变 JSON 资产；返回选择，不负责持久激活。 */
export class CandidateAssetElement<T extends FingerprintValue>{
  constructor(private readonly dir:string,private readonly rootContract:string){}
  async store(asset:Asset<T>):Promise<string>{
    if(![asset.id,asset.revision,asset.rootContract,asset.sourceRef].every(valid)||asset.rootContract!==this.rootContract)throw Error('ASSET_CONTRACT');
    const ref=reference(asset),bytes=JSON.stringify(asset);
    if(Buffer.byteLength(bytes)>65536)throw Error('ASSET_LIMIT');
    // JSON-only assets; reject values which change on storage rather than silently changing identity.
    const roundtrip=JSON.parse(bytes) as Asset<T>;
    if(reference(roundtrip)!==ref)throw Error('ASSET_SERIALIZATION');
    await mkdir(this.dir,{recursive:true});
    const path=join(this.dir,ref+'.json');
    try{await writeFile(path,bytes,{flag:'wx'});}
    catch(e){if((e as NodeJS.ErrnoException).code!=='EEXIST')throw e;}
    if(reference(await this.read(ref))!==ref)throw Error('ASSET_READBACK');
    return ref;
  }
  async read(ref:string):Promise<Asset<T>>{
    if(!/^[a-f0-9]{64}$/u.test(ref))throw Error('ASSET_REF');
    const f=await open(join(this.dir,ref+'.json'),'r');
    let raw:string;
    try{
      const st=await f.stat();
      if(!st.isFile()||st.size>65536)throw Error('ASSET_LIMIT');
      const bytes=Buffer.alloc(65537);let total=0;
      while(total<bytes.length){const r=await f.read(bytes,total,bytes.length-total,null);if(!r.bytesRead)break;total+=r.bytesRead;}
      if(total>65536)throw Error('ASSET_LIMIT');
      raw=new TextDecoder('utf-8',{fatal:true}).decode(bytes.subarray(0,total));
    }finally{await f.close();}
    const value:unknown=JSON.parse(raw);
    if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).length!==5||!['id','revision','rootContract','sourceRef','content'].every(k=>Object.hasOwn(value,k)))throw Error('ASSET_SHAPE');
    const asset=value as Asset<T>;
    if(reference(asset)!==ref||asset.rootContract!==this.rootContract||![asset.id,asset.revision,asset.sourceRef].every(valid))throw Error('ASSET_READBACK');
    return asset;
  }
  /** Each proposal uses an ordinary independent Workflow. A returned selection is not a mutated global pointer. */
  async adopt(selection:Selection,candidateRef:string,
    verify:(asset:Asset<T>)=>Promise<Outcome<{validationRef:string}>>,
    authorize:(ref:string,validationRef:string)=>boolean,
    current:()=>boolean):Promise<Outcome<Selection>>{
    return new StandardWorkflowSession({maxCalls:3,maxSteps:5,maxDepth:0}).run(async root=>{
      if(!current())return stop('UNKNOWN','ASSET_STALE');
      const loaded=await root.invoke(async()=>({active:await this.read(selection.activeRef),candidate:await this.read(candidateRef)}));
      if(loaded.status!=='COMPLETE')return loaded;
      if(loaded.value.active.id!==loaded.value.candidate.id||candidateRef===selection.activeRef)return stop('REJECT','ASSET_INCOMPATIBLE');
      const verified=await root.invokeOutcome(()=>verify(loaded.value.candidate));
      if(verified.status!=='COMPLETE')return verified;
      if(!valid(verified.value.validationRef))return stop('UNKNOWN','ASSET_VALIDATION_MISSING');
      const authorized=await root.invoke(()=>authorize(candidateRef,verified.value.validationRef));
      if(authorized.status!=='COMPLETE')return authorized;
      if(authorized.value!==true)return stop('REJECT','ASSET_UNAUTHORIZED');
      if(!current())return stop('UNKNOWN','ASSET_STALE');
      return ok({activeRef:candidateRef,baselineRef:selection.baselineRef,feedbackRef:verified.value.validationRef});
    });
  }
  /** Rollback uses the same compatibility, actual verification and authorization, never a stale proof. */
  rollback(selection:Selection,verify:(asset:Asset<T>)=>Promise<Outcome<{validationRef:string}>>,
    authorize:(ref:string,validationRef:string)=>boolean,current:()=>boolean):Promise<Outcome<Selection>>{
    return this.adopt(selection,selection.baselineRef,verify,authorize,current);
  }
}

