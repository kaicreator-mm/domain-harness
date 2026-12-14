// Pure evidence-field checks; never substitutes for actual file hashing or native raw trace audit.
export function validateAcquisitionReceipt(model,limits,r){
 const fail=(reason)=>({ok:false,reason});
 if(!model?.gguf||!limits||!r||typeof r!=="object")return fail("INPUT");
 const g=model.gguf;
 for(const [k,v] of Object.entries({model:model.id,repo:g.repo,revision:g.rev,filename:g.name,expectedBytes:g.bytes,expectedSha256:g.sha256,maxNetworkBytes:limits.bytes,maxAttempts:limits.attempts,maxWallSeconds:limits.seconds}))if(r[k]!==v)return fail("PIN_"+k);
 for(const k of ["attempts","networkBytes","persistedBytes"])if(!Number.isSafeInteger(r[k])||r[k]<0)return fail("COUNTER_"+k);
 if(!Number.isFinite(r.wallSeconds)||r.wallSeconds<0)return fail("COUNTER_wallSeconds");
 if(r.attempts>limits.attempts||r.networkBytes>limits.bytes||r.wallSeconds>limits.seconds||r.persistedBytes>g.bytes||r.networkBytes<r.persistedBytes)return fail("BUDGET_OR_SIZE");
 if(typeof r.prefixSha256!=="string"||!/^[0-9a-f]{64}$/.test(r.prefixSha256))return fail("PREFIX_SHA");
 if(r.status!=="FULL_WEIGHT_SHA_VERIFIED")return fail("NOT_TERMINAL_VERIFIED");
 if(r.persistedBytes!==g.bytes||r.prefixSha256!==g.sha256)return fail("FINAL_INTEGRITY");
 if(r.error!=null)return fail("ERROR_PRESENT");
 return {ok:true,state:"RECEIPT_CONSISTENT_REQUIRES_FILE_REHASH",model:model.id,expectedBytes:g.bytes,expectedSha256:g.sha256};
}

export function validateRuntimeEvidence(model,acquisition,evidence){
 const fail=reason=>({ok:false,reason});
 if(!model?.gguf||!evidence||typeof evidence!=="object")return fail("INPUT");
 if(!acquisition?.ok||acquisition.model!==model.id||acquisition.expectedSha256!==model.gguf.sha256||acquisition.expectedBytes!==model.gguf.bytes)return fail("ACQUISITION");
 if(evidence.model!==model.id||evidence.fileSha256!==acquisition.expectedSha256||evidence.fileBytes!==acquisition.expectedBytes)return fail("FILE_IDENTITY");
 if(evidence.fileRehashVerified!==true)return fail("FILE_REHASH");
 if(evidence.architecture!==model.architecture)return fail("ARCHITECTURE");
 if(evidence.gpuArchitecture!==70||evidence.gpuCount!==1||!Number.isSafeInteger(evidence.gpuTotalMiB)||evidence.gpuTotalMiB<16000||evidence.gpuTotalMiB>16384)return fail("DEVICE");
 if(evidence.context!==4096||evidence.concurrency!==1||evidence.actualPromptTokens<2048||evidence.actualPromptTokens>=4096||!Number.isSafeInteger(evidence.actualPromptTokens))return fail("CONTEXT");
 if(!Number.isFinite(evidence.peakMiB)||!Number.isFinite(evidence.initialFreeMiB)||evidence.peakMiB<=0||evidence.initialFreeMiB<=0||evidence.initialFreeMiB>evidence.gpuTotalMiB||evidence.initialFreeMiB-evidence.peakMiB<1024)return fail("HEADROOM");
 if(evidence.allModelTensorsOnGpu!==true||evidence.kvOnGpu!==true||evidence.noCpuOrSsdWeightOffload!==true)return fail("RESIDENCY");
 if(evidence.reloadPass!==true||evidence.cleanUnload!==true||evidence.nativeGenerationPass!==true)return fail("RUNTIME");
 if(typeof evidence.rawTraceSha256!=="string"||!/^[0-9a-f]{64}$/.test(evidence.rawTraceSha256))return fail("TRACE");
 if(model.id==="gemma-4-12b"&&(evidence.slidingAttentionLayers!==40||evidence.globalAttentionLayers!==8||evidence.projectorLoaded!==false))return fail("GEMMA_TEXT_SWA");
 return {ok:true,state:"EVIDENCE_FIELDS_CONSISTENT_REQUIRES_RAW_TRACE_AUDIT",model:model.id};
}
