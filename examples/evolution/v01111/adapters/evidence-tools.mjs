import {LexicalSearchElement,fuseRankings} from '@kaicreator/dh-ext-knowledge';
import {findRuleConflicts,matchDecisionRows} from '@kaicreator/dh-ext-rule';
import {classificationMetrics,splitDataset} from '@kaicreator/dh-ext-evaluation';
import {contentFingerprint} from '@kaicreator/dh-ext-data';
const ok=value=>({status:'COMPLETE',value});
const stop=(status,code)=>({status,reason:{code,message:code}});
const digest=x=>contentFingerprint(x,65536);
const valid=x=>typeof x==='string'&&x.length>0&&x.length<=256;
/** Bounded retrieval and rule interpretation; source identity and currentness remain Host-owned. */
export class EvolutionEvidenceTools {
 #sources;#indices;#rules;
 constructor({sources,rules}){
  if(!Array.isArray(sources)||sources.length<1||sources.length>4)throw Error('EVOLUTION_SOURCE_LIMIT');
  this.#sources=new Map();this.#indices=[];
  for(const source of sources){
   if(!valid(source.id)||!valid(source.revision)||!Array.isArray(source.documents))throw Error('EVOLUTION_SOURCE_ID');
   const docs=source.documents.map(d=>{if(!valid(d.id)||this.#sources.has(d.id)||!valid(d.kind))throw Error('EVOLUTION_SOURCE_DOCUMENT');const row=Object.freeze({id:d.id,kind:d.kind,sourceId:source.id,revision:source.revision,tokens:Object.freeze([...d.tokens])});this.#sources.set(d.id,row);return row;});
   this.#indices.push(new LexicalSearchElement(docs,{maxDocuments:64,maxTokens:4096}));
  }
  this.#rules=structuredClone(rules);
  if(findRuleConflicts(this.#rules,64).length)throw Error('EVOLUTION_RULE_CONFLICT');
 }
 read(input,currentSource){
  try{
   const ranks=this.#indices.map(index=>index.search(input.tokens,4));
   const fused=fuseRankings(ranks.map(r=>({ids:r.map(x=>x.id)})),4,60,16);
   if(!fused.length)return stop('ASK','EVOLUTION_KNOWLEDGE_MISSING');
   const evidence=fused.map(r=>{const doc=this.#sources.get(r.id);return {id:r.id,kind:doc.kind,sourceId:doc.sourceId,revision:doc.revision,contentRef:digest(doc),sourceRanks:r.sourceRanks};});
   if(evidence.some(e=>currentSource(e.sourceId,e.revision,e.contentRef)!==true))return stop('UNKNOWN','EVOLUTION_KNOWLEDGE_STALE');
   return ok({facts:structuredClone(input.facts),evidence});
  }catch{return stop('FAILED','EVOLUTION_KNOWLEDGE_INVALID');}
 }
 analyze(observation){
  try{
   const hits=matchDecisionRows(this.#rules,observation.facts,64);
   if(!hits.length)return stop('ASK','EVOLUTION_RULE_MISSING');
   if(hits.length!==1)return stop('UNKNOWN','EVOLUTION_RULE_AMBIGUOUS');
   const hit=hits[0],support=observation.evidence.filter(e=>e.kind===hit.then.requiredKind);
   if(!support.length)return stop('ASK','EVOLUTION_RULE_UNSUPPORTED');
   return ok({opportunity:hit.then.opportunity,ruleId:hit.id,support:structuredClone(support)});
  }catch{return stop('FAILED','EVOLUTION_RULE_INVALID');}
 }
}
/** Expected labels are supplied by caller. Never infer truth from the candidate or retrieved text. */
export function evaluateTechnicalPanel(panel,predict){
 try{
  if(!Array.isArray(panel)||!panel.length||panel.length>128||panel.some(r=>!valid(r.id)||!valid(r.group)||!valid(r.expected)))return stop('REJECT','EVOLUTION_PANEL_INVALID');
  const pairs=panel.map(r=>({expected:r.expected,predicted:predict(r.input)}));
  return ok({referenceRef:digest(panel),metrics:classificationMetrics(pairs,['growth','repair','none'],128)});
 }catch{return stop('FAILED','EVOLUTION_EVALUATION_INVALID');}
}
/** This only partitions caller-owned exposed data, not independent Oracle admission. */
export function partitionExposedPanel(rows){return splitDataset(rows,'evolution-exposed-technical-v1',.2,.2,128);}
