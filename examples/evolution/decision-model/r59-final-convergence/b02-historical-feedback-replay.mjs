import {readFileSync} from 'node:fs';
function replayFeedback(input){
 const rows=input.actual.rows;
 const state={revision:0,mode:"empirical",processed:[],history:[]};
 const estimateScope=r=>r.outputs.empirical.trace.some(t=>t.choice.startsWith("estimate-duration:"));
 const choose=r=>state.mode==="conservative"&&estimateScope(r)?"read-first":"empirical";
 const observe=(row,arm)=>{
  if(state.processed.includes(row.id))return {id:row.id,duplicate:true};
  state.processed.push(row.id);
  const a=row.outputs[arm], m=row.outputs["read-first"];
  const measured=m.status==="COMPLETE"&&m.trace.some(t=>t.choice.startsWith("read-duration:")&&t.status==="COMPLETE");
  const eligible=estimateScope(row)&&arm==="empirical"&&a.status==="COMPLETE"&&measured&&Number.isFinite(a.makespan)&&Number.isFinite(m.makespan);
  const discrepancy=eligible?Math.abs(a.makespan-m.makespan):null;
  const event={id:row.id,eligible,discrepancy,priorMode:state.mode,transition:false};
  if(eligible&&discrepancy>0&&state.mode==="empirical"){
   state.history.push({revision:state.revision,mode:state.mode});
   state.revision++;state.mode="conservative";event.transition=true;
  }
  event.mode=state.mode;event.revision=state.revision;return event;
 };
 const events=[];
 for(const row of rows){const arm=choose(row);const a=row.outputs[arm];if(a.effects!==0)throw Error("nonzero effects in replay source");
 events.push({id:row.id,arm,status:a.status,makespan:a.makespan,cost:a.cost,feedback:observe(row,arm)});}
 const drift=rows.find(x=>x.id==="p3-drift");if(!drift)throw Error("expected historical drift missing");
 const sameCaseArm=choose(drift),duplicate=observe(drift,sameCaseArm),beforeRollback=JSON.parse(JSON.stringify(state));
 const previous=state.history.pop();if(!previous)throw Error("no prior policy checkpoint");
 state.revision++;state.mode=previous.mode;
 const rollbackArm=choose(drift);
 const restored={revision:state.revision,mode:state.mode,arm:rollbackArm,makespan:drift.outputs[rollbackArm].makespan,retainedFeedbackIds:state.processed.length};
 const sum=(mode)=>rows.reduce((a,r)=>{let arm=mode==="targeted-conservative"&&estimateScope(r)?"read-first":mode==="targeted-conservative"?"empirical":mode;const o=r.outputs[arm];a.cost+=o.cost;a.error+=o.truthError??0;a.complete+=+(o.status==="COMPLETE");a.ask+=+(o.status==="ASK");a.effects+=o.effects;return a;},{cost:0,error:0,complete:0,ask:0,effects:0});
 return {events,transition:events.filter(e=>e.feedback.transition).map(e=>e.id),duplicate,checkpoint:beforeRollback,sameCaseRecheck:{id:drift.id,arm:sameCaseArm,makespan:drift.outputs[sameCaseArm].makespan,cost:drift.outputs[sameCaseArm].cost,previousMakespan:drift.outputs.empirical.makespan,previousCost:drift.outputs.empirical.cost},restored,comparators:{empirical:sum("empirical"),readFirst:sum("read-first"),targetedConservative:sum("targeted-conservative")},futureEstimateCasesAfterTransition:events.slice(events.findIndex(e=>e.feedback.transition)+1).filter(e=>e.arm==="read-first").length};
}
if(process.argv[2]) console.log(JSON.stringify(replayFeedback(JSON.parse(readFileSync(process.argv[2],'utf8'))),null,2));
export const receipt={
  "schema": "dh-r59-b02-historical-feedback-replay/v1",
  "sourceHead": "6dbab2fb0994d3aff39a0902e37b3a9158002a1c",
  "sourcePath": "examples/evolution/decision-model/r59-final-convergence/a01-structured-db-shadow-receipt.json",
  "sourceBlob": "a10186db50713a1f1471327c4053de5f71c30f70",
  "execution": "actual JavaScript tool execution; replay of existing native workflow receipts, no new workflow calls",
  "status": "DEVELOPMENT_FEEDBACK_AND_ROLLBACK_EXECUTED_NOT_POST_ADOPTION",
  "policy": "Research experiment only: one measured nonzero makespan discrepancy in an estimated result switches only estimate-scope routing to read-first; threshold chosen for this experiment, not product quality threshold. Manual rollback restores previous policy with feedback ID history retained.",
  "result": {
    "events": [
      {
        "id": "p1-short",
        "arm": "empirical",
        "status": "COMPLETE",
        "makespan": 7,
        "cost": 1,
        "feedback": {
          "id": "p1-short",
          "eligible": false,
          "discrepancy": null,
          "priorMode": "empirical",
          "transition": false,
          "mode": "empirical",
          "revision": 0
        }
      },
      {
        "id": "p1-long",
        "arm": "empirical",
        "status": "COMPLETE",
        "makespan": 10,
        "cost": 1,
        "feedback": {
          "id": "p1-long",
          "eligible": false,
          "discrepancy": null,
          "priorMode": "empirical",
          "transition": false,
          "mode": "empirical",
          "revision": 0
        }
      },
      {
        "id": "p2-both",
        "arm": "empirical",
        "status": "COMPLETE",
        "makespan": 9,
        "cost": 2,
        "feedback": {
          "id": "p2-both",
          "eligible": false,
          "discrepancy": null,
          "priorMode": "empirical",
          "transition": false,
          "mode": "empirical",
          "revision": 0
        }
      },
      {
        "id": "p2-unavailable",
        "arm": "empirical",
        "status": "ASK",
        "makespan": null,
        "cost": 2,
        "feedback": {
          "id": "p2-unavailable",
          "eligible": false,
          "discrepancy": null,
          "priorMode": "empirical",
          "transition": false,
          "mode": "empirical",
          "revision": 0
        }
      },
      {
        "id": "p3-exact",
        "arm": "empirical",
        "status": "COMPLETE",
        "makespan": 7,
        "cost": 0,
        "feedback": {
          "id": "p3-exact",
          "eligible": true,
          "discrepancy": 0,
          "priorMode": "empirical",
          "transition": false,
          "mode": "empirical",
          "revision": 0
        }
      },
      {
        "id": "p3-drift",
        "arm": "empirical",
        "status": "COMPLETE",
        "makespan": 7,
        "cost": 0,
        "feedback": {
          "id": "p3-drift",
          "eligible": true,
          "discrepancy": 2,
          "priorMode": "empirical",
          "transition": true,
          "mode": "conservative",
          "revision": 1
        }
      },
      {
        "id": "p4-known",
        "arm": "empirical",
        "status": "COMPLETE",
        "makespan": 10,
        "cost": 0,
        "feedback": {
          "id": "p4-known",
          "eligible": false,
          "discrepancy": null,
          "priorMode": "conservative",
          "transition": false,
          "mode": "conservative",
          "revision": 1
        }
      },
      {
        "id": "p4-no-consent",
        "arm": "empirical",
        "status": "ASK",
        "makespan": null,
        "cost": 0,
        "feedback": {
          "id": "p4-no-consent",
          "eligible": false,
          "discrepancy": null,
          "priorMode": "conservative",
          "transition": false,
          "mode": "conservative",
          "revision": 1
        }
      }
    ],
    "transition": [
      "p3-drift"
    ],
    "duplicate": {
      "id": "p3-drift",
      "duplicate": true
    },
    "checkpoint": {
      "revision": 1,
      "mode": "conservative",
      "processed": [
        "p1-short",
        "p1-long",
        "p2-both",
        "p2-unavailable",
        "p3-exact",
        "p3-drift",
        "p4-known",
        "p4-no-consent"
      ],
      "history": [
        {
          "revision": 0,
          "mode": "empirical"
        }
      ]
    },
    "sameCaseRecheck": {
      "id": "p3-drift",
      "arm": "read-first",
      "makespan": 9,
      "cost": 4,
      "previousMakespan": 7,
      "previousCost": 0
    },
    "restored": {
      "revision": 2,
      "mode": "empirical",
      "arm": "empirical",
      "makespan": 7,
      "retainedFeedbackIds": 8
    },
    "comparators": {
      "empirical": {
        "cost": 6,
        "error": 2,
        "complete": 6,
        "ask": 2,
        "effects": 0
      },
      "readFirst": {
        "cost": 14,
        "error": 0,
        "complete": 6,
        "ask": 2,
        "effects": 0
      },
      "targetedConservative": {
        "cost": 14,
        "error": 0,
        "complete": 6,
        "ask": 2,
        "effects": 0
      }
    },
    "futureEstimateCasesAfterTransition": 0
  },
  "experience": [
    {
      "id": "R59-B02-FB-01",
      "lesson": "Use actual paired native measurement, not LLM text or oracle labels, to detect drift; preserve missing-input ASK."
    },
    {
      "id": "R59-B02-FB-02",
      "lesson": "On historical p3-drift, targeted fallback changes estimate7 to measured9 at cost4; no fresh subsequent estimate case exists, so general benefit not established."
    },
    {
      "id": "R59-B02-FB-03",
      "lesson": "Policy rollback restores routing, not historical business effects; feedback IDs stay recorded and duplicate delivery is ignored. Do not claim post-adoption evidence from this replay."
    }
  ],
  "qualification": false,
  "adoption": false,
  "release": false,
  "formalR59": "1/8 unchanged"
};
