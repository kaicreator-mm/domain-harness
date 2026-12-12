// R57-06: archived family-level diagnostic; no runtime or dispatch dependency.
// Source: 72ca1f8fb430978205f4e97516fbc5e952307959:examples/evolution/decision-model/r57-design/retrospective/result.json
// Source blob: 3b7f5e281f32998f7a123fb5026557f7538734f5
// Run: node family-evidence.mjs /path/to/exact/retrospective/result.json
// Do not use these conditional statistics to alter frozen gates or infer population quality.
import {readFileSync} from "node:fs";
import {createHash} from "node:crypto";
function analyze(s){
  const wilson=(k,n)=>{if(!Number.isInteger(k)||!Number.isInteger(n)||n<=0||k<0||k>n)throw Error("invalid counts");const z=1.95996398454005,p=k/n,d=1+z*z/n,m=(p+z*z/(2*n))/d,w=z*Math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d;return [Math.max(0,m-w),Math.min(1,m+w)]};
  const a=s.ordinaryEvidence,b=s.pairedEvidence,keys=Object.keys(a.perFamily).sort();
  if(keys.length!==Object.keys(b.perFamily).length||keys.some(k=>!b.perFamily[k]))throw Error("unmatched families");
  for(const x of [s.typedGoal,a,b]){const f=Object.values(x.perFamily);if(f.length!==x.families||f.reduce((n,y)=>n+y[0],0)!==x.rows||f.reduce((n,y)=>n+y[1],0)!==x.exact||f.filter(y=>y[0]===y[1]).length!==x.familiesAllCorrect)throw Error("inconsistent aggregate");}
  if(keys.some(k=>a.perFamily[k][0]!==b.perFamily[k][0]))throw Error("unmatched denominators");
  const delta=Object.fromEntries(keys.map(k=>[k,b.perFamily[k][1]-a.perFamily[k][1]])),nz=Object.values(delta).filter(x=>x!==0);
  if(nz.length>20)throw Error("exact sign flip capped at 20 nonzero families");
  const observed=nz.reduce((t,x)=>t+x,0);let extreme=0;
  for(let m=0;m<2**nz.length;m++){let v=nz.reduce((t,x,i)=>t+((m>>i)&1?x:-x),0);if(Math.abs(v)>=Math.abs(observed))extreme++;}
  return {status:"ARCHIVED_FAMILY_DIAGNOSTIC_ONLY",panels:Object.fromEntries(["typedGoal","ordinaryEvidence","pairedEvidence"].map(k=>{const x=s[k];return [k,{rows:x.rows,rowExact:x.exact,allCorrectFamilies:x.familiesAllCorrect,families:x.families,familyWilson95:wilson(x.familiesAllCorrect,x.families)}]})),pairedDeltaByFamily:delta,pairedRowDelta:observed,pairedExactSignFlipP:extreme/2**nz.length,zeroFailureUpper95IfIndependent64:1-Math.pow(.05,1/64),nForZeroFailureUpperAtMost1Percent:Math.ceil(Math.log(.05)/Math.log(.99)),limitations:["same-author synthetic families; independence/exchangeability not established","Wilson and sign-flip are conditional diagnostic calculations, not population qualification","zero-failure bound is illustrative, not a new acceptance requirement","no new model inference, fit, heldout access, dispatch or qualification"]};
}
const bytes=readFileSync(process.argv[2]);
const h=createHash("sha1").update("blob "+bytes.length+"\0").update(bytes).digest("hex");
if(h!=="3b7f5e281f32998f7a123fb5026557f7538734f5")throw Error("source blob mismatch");
const result=analyze(JSON.parse(bytes));
if(result.pairedRowDelta!==-4||result.pairedExactSignFlipP!==.5||result.panels.ordinaryEvidence.allCorrectFamilies!==9||result.nForZeroFailureUpperAtMost1Percent!==299)throw Error("unexpected archived result");
console.log(JSON.stringify(result,null,2));
/* Actual calculation over exact GitHub-returned source in research session:
{
  "status": "ARCHIVED_FAMILY_DIAGNOSTIC_ONLY",
  "panels": {
    "typedGoal": {
      "rows": 56,
      "rowExact": 53,
      "allCorrectFamilies": 26,
      "families": 28,
      "familyWilson95": [
        0.7735463743160099,
        0.9801879358846942
      ]
    },
    "ordinaryEvidence": {
      "rows": 192,
      "rowExact": 178,
      "allCorrectFamilies": 9,
      "families": 12,
      "familyWilson95": [
        0.46769466506643487,
        0.9110583316059451
      ]
    },
    "pairedEvidence": {
      "rows": 192,
      "rowExact": 174,
      "allCorrectFamilies": 7,
      "families": 12,
      "familyWilson95": [
        0.31951131254955023,
        0.8067396863412432
      ]
    }
  },
  "pairedDeltaByFamily": {
    "paired-2-0": 0,
    "paired-2-1": 0,
    "paired-2-10": 0,
    "paired-2-11": 0,
    "paired-2-2": -2,
    "paired-2-3": 0,
    "paired-2-4": 0,
    "paired-2-5": 0,
    "paired-2-6": 0,
    "paired-2-7": -2,
    "paired-2-8": 0,
    "paired-2-9": 0
  },
  "pairedRowDelta": -4,
  "pairedExactSignFlipP": 0.5,
  "zeroFailureUpper95IfIndependent64": 0.045729702330762456,
  "nForZeroFailureUpperAtMost1Percent": 299,
  "limitations": [
    "same-author synthetic families; independence/exchangeability not established",
    "Wilson and sign-flip are conditional diagnostic calculations, not population qualification",
    "zero-failure bound is illustrative, not a new acceptance requirement",
    "no new model inference, fit, heldout access, dispatch or qualification"
  ]
}
Method: use family as analysis unit; prefer simpler ordinary evidence arm pending genuinely fresh qualification. No new fit recommendation from these results alone. */
