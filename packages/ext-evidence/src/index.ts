import {isDeepStrictEqual} from 'node:util';
import {contentFingerprint} from '@kaicreator/dh-ext-data';
import type {FingerprintValue} from '@kaicreator/dh-ext-data';
import type {StandardWorkflowOutcome} from '@kaicreator/domain-harness';

export interface ObservedValue {
  readonly stage:'source'|'plan'|'verify';
  readonly runId:string;readonly scopeId:string;
  readonly implementation:string;readonly revision:string;
  readonly input:unknown;readonly outcome:StandardWorkflowOutcome<unknown>;
  readonly fromStage?:'source'|'plan';
}
const digest=(value:unknown)=>contentFingerprint(value as FingerprintValue,65536);
/** Business-owned projector: only actual boundary values supplied by the trusted read-only app.
 * No digest is a substitute for permission, a source read or the business verifier.
 */
export class SourceEvidenceElement<D extends string=string> {
  readonly #rows:{
    readonly ref:string;readonly runId:string;readonly scopeId:string;readonly stage:ObservedValue['stage'];
    readonly implementation:string;readonly revision:string;readonly inputDigest:string;readonly input:unknown;
    readonly outputDigest?:string;readonly output?:unknown;readonly status:string;readonly reason?:string;
  }[]=[];
  readonly #lineage:{fromRef:string;toRef:string;valueDigest:string;relation:'passed_as_input'}[]=[];
  constructor(private readonly domain:D,private readonly assetRevision:string){if(!domain||!assetRevision||domain.length>1024||assetRevision.length>1024)throw Error('EVIDENCE_IDENTITY');}
  observe(v:ObservedValue):void{
    if(this.#rows.length>=32)throw Error('EVIDENCE_LIMIT');
    if(!v.runId||!v.scopeId||!v.implementation||!v.revision)throw Error('EVIDENCE_IDENTITY');
    if(this.#rows.some(r=>r.runId!==v.runId))throw Error('EVIDENCE_FOREIGN_RUN');
    const ref=v.runId+'/'+v.scopeId+'/'+v.stage+'/'+String(this.#rows.length+1);
    const inputDigest=digest(v.input);
    const row={ref,runId:v.runId,scopeId:v.scopeId,stage:v.stage,implementation:v.implementation,revision:v.revision,inputDigest,input:structuredClone(v.input),
      status:v.outcome.status,...(v.outcome.status==='COMPLETE'?{outputDigest:digest(v.outcome.value),output:structuredClone(v.outcome.value)}:{reason:v.outcome.reason.code})};
    // For the explicitly connected source->plan->verify business path, compare actual
    // emitted and consumed values. Scope ancestry alone cannot establish this edge.
    const previousStage=v.fromStage;
    if(previousStage){
      const parent=[...this.#rows].reverse().find(r=>r.stage===previousStage);
      if(parent?.status!=='COMPLETE'||parent.outputDigest!==inputDigest||!isDeepStrictEqual(parent.output,row.input))throw Error('EVIDENCE_VALUE_LINK_MISMATCH');
      this.#lineage.push({fromRef:parent.ref,toRef:row.ref,valueDigest:inputDigest,relation:'passed_as_input'});
    }
    this.#rows.push(row);
  }
  finish(outcome:StandardWorkflowOutcome<unknown>,runRef?:string){
    const rows=structuredClone(this.#rows);
    const actualRun=runRef??rows[0]?.runId;
    if(rows.some(r=>r.runId!==actualRun))throw Error('EVIDENCE_FOREIGN_RUN');
    const last=[...rows].reverse().find(r=>r.stage==='verify');
    return {schema:'business-source-evidence/v1',domain:this.domain,assetRevision:this.assetRevision,runRef:actualRun??null,
      terminal:{status:outcome.status,...(outcome.status==='COMPLETE'?{outputDigest:digest(outcome.value)}:{reason:outcome.reason.code})},
      validation:last===undefined?'NOT_REACHED':last.status==='COMPLETE'?'PASSED':'FAILED',
      rows,lineage:this.#lineage.map(e=>({...e}))};
  }
}

