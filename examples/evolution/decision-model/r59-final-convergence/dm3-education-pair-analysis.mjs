import {readFileSync} from 'node:fs';
function analyzeEducation(receipt){
 const matrix={}, reasons={}, pairs=new Map(), conflicts=[], counts={complete:0,unresolved:0,readyMismatch:0,notReadyMatch:0,notSubmitted:0,gradeAssigned:0,invalidReadiness:0};
 for(const row of receipt.outcomes){
  const x=row.actualResult; if(!pairs.has(row.family))pairs.set(row.family,[]);pairs.get(row.family).push(row);
  if(x?.status!=="COMPLETE"){counts.unresolved++;const k=x?.reason?.code??"UNKNOWN";reasons[k]=(reasons[k]??0)+1;continue;}
  counts.complete++;const v=x.value; const k=`${v.ready?"READY":"NOT_READY"}:${v.answerCheck}`;matrix[k]=(matrix[k]??0)+1;
  if(v.ready&&v.answerCheck==="MISMATCH")counts.readyMismatch++;
  if(!v.ready&&v.answerCheck==="MATCH")counts.notReadyMatch++;
  if(v.answerCheck==="NOT_SUBMITTED")counts.notSubmitted++;
  if(v.grade!=="NOT_ASSIGNED")counts.gradeAssigned++;
  if(v.ready!==(v.missing.length===0))counts.invalidReadiness++;
  if((v.ready&&v.answerCheck==="MISMATCH")||(!v.ready&&v.answerCheck==="MATCH"))conflicts.push({id:row.id,family:row.family,caseDigest:row.caseDigest,ready:v.ready,answerCheck:v.answerCheck,missing:v.missing});
 }
 const pairTypes={};let bothComplete=0,discordantPair=0,oppositePair=0;
 for(const g of pairs.values()){
  const k=g.map(x=>x.actualResult.status).join("|");pairTypes[k]=(pairTypes[k]??0)+1;
  if(g.length===2&&g.every(x=>x.actualResult.status==="COMPLETE")){
   bothComplete++;const [a,b]=g.map(x=>x.actualResult.value);
   if(a.ready!==b.ready&&a.answerCheck!==b.answerCheck)discordantPair++;
   if([a,b].some(v=>v.ready&&v.answerCheck==="MISMATCH")&&[a,b].some(v=>!v.ready&&v.answerCheck==="MATCH"))oppositePair++;
  }
 }
 return {rows:receipt.outcomes.length,families:pairs.size,counts,matrix,reasons,pairTypes,bothComplete,discordantPair,oppositePair,conflicts};
}
if(process.argv[2]) console.log(JSON.stringify(analyzeEducation(JSON.parse(readFileSync(process.argv[2],'utf8'))),null,2));
export const receipt={
  "schema": "dh-r59-dm3-education-pair-analysis/v1",
  "sourceHead": "1fe2f0bbb2e47822ea370aa63c38ac1197d0a4ce",
  "sourcePath": "examples/evolution/decision-model/r55-domain-pipeline/gemini-b003-native-education-learning.json",
  "sourceBlob": "e7de5134610989688c81eccb49b771decacc7dfd",
  "preparedPanel": {
    "path": "examples/evolution/decision-model/r59-final-convergence/dm3-education-pair-feedback-input.json",
    "blob": "c4b8c1915df0f0ffb05b8eabdd66a5691d685b2e",
    "families": 8,
    "rows": 16,
    "selectionCorrection": "First two both-complete pairs have aligned readiness and answer change; next two are NOT_SUBMITTED vs MATCH with readiness reversed. No ready-MISMATCH vs not-ready-MATCH pair in selected panel. Selection is not a balanced benchmark."
  },
  "modelAttempt": {
    "model": "deepseek-flash",
    "status": "PLATFORM_BLOCKED_BEFORE_EXECUTION",
    "newResponses": 0,
    "retry": false
  },
  "execution": "actual JavaScript analysis of existing exposed native results; no provider or workflow execution",
  "result": {
    "rows": 500,
    "families": 250,
    "counts": {
      "complete": 394,
      "unresolved": 106,
      "readyMismatch": 38,
      "notReadyMatch": 74,
      "notSubmitted": 36,
      "gradeAssigned": 0,
      "invalidReadiness": 0
    },
    "matrix": {
      "READY:MATCH": 234,
      "READY:MISMATCH": 38,
      "NOT_READY:MATCH": 74,
      "READY:NOT_SUBMITTED": 36,
      "NOT_READY:MISMATCH": 12
    },
    "reasons": {
      "QUESTION_UNRESOLVED": 40,
      "KNOWLEDGE_UNRESOLVED": 28,
      "REVISION_UNRESOLVED": 26,
      "MISSING_INPUT": 12
    },
    "pairTypes": {
      "UNKNOWN|COMPLETE": 66,
      "COMPLETE|COMPLETE": 158,
      "UNKNOWN|UNKNOWN": 14,
      "ASK|COMPLETE": 12
    },
    "bothComplete": 158,
    "discordantPair": 38,
    "oppositePair": 14,
    "conflicts": [
      {
        "id": "r55-education-learning-train-0657-a",
        "family": "r55-education-learning-train-0657",
        "caseDigest": "50b4dadf9b7780cfc28849652e153440f177dae7611ef9161db0c67d1916f47e",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0657-b",
        "family": "r55-education-learning-train-0657",
        "caseDigest": "c57a4227691485aa5cb2005d9eead66c201d3c8f41018148089c9ca92c62dca5",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "dynamics"
        ]
      },
      {
        "id": "r55-education-learning-train-0658-a",
        "family": "r55-education-learning-train-0658",
        "caseDigest": "9964806e52f58ef0a6fbf1094ffb596baa3b5db350d82a9c3a74359150d1b082",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0658-b",
        "family": "r55-education-learning-train-0658",
        "caseDigest": "2bc233c3b6837787737d1ec70637145798b633c8014bd7d828fde91830a72624",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "genetics"
        ]
      },
      {
        "id": "r55-education-learning-train-0661-a",
        "family": "r55-education-learning-train-0661",
        "caseDigest": "79bfa4cd63d9e198a4980fdf8b401026ea4c80f3ea464c7661c808eb9ab50591",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "functions"
        ]
      },
      {
        "id": "r55-education-learning-train-0662-a",
        "family": "r55-education-learning-train-0662",
        "caseDigest": "d784936830ef8a1ae3ecee3b4b6619ea8e6da44e80a2e25c274dc1ab71e46b77",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "dynamics"
        ]
      },
      {
        "id": "r55-education-learning-train-0663-a",
        "family": "r55-education-learning-train-0663",
        "caseDigest": "620096953b9e83ed4df1aae7165a33525ec684b10b8b0a9470e82cb087c25a82",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "cells"
        ]
      },
      {
        "id": "r55-education-learning-train-0664-a",
        "family": "r55-education-learning-train-0664",
        "caseDigest": "71dc3668cda8d5971133ec7be87efc6b88e759052a0dcd77d33d7f14584e0c0c",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "arrays"
        ]
      },
      {
        "id": "r55-education-learning-train-0667-a",
        "family": "r55-education-learning-train-0667",
        "caseDigest": "7a33d4e9c05fbb324e44e797e40ad14adc06473c489e1799efa3fab963af21e3",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0668-a",
        "family": "r55-education-learning-train-0668",
        "caseDigest": "09b43762d3ac118da028e1b59fda06b9899b6ccfae12de4dd54442ae9cdb02f1",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0679-b",
        "family": "r55-education-learning-train-0679",
        "caseDigest": "22d565a6710d35ce7f21ffc24080b8bf5765fab06c301e95a04feff9afdf953b",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "elasticity"
        ]
      },
      {
        "id": "r55-education-learning-train-0680-b",
        "family": "r55-education-learning-train-0680",
        "caseDigest": "439e0cee831e3fb80e1452c799e1a787cfc694aa7217865ff0d427c2d6f1705c",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "functions"
        ]
      },
      {
        "id": "r55-education-learning-train-0681-a",
        "family": "r55-education-learning-train-0681",
        "caseDigest": "008231da50253542f9e8801e805cba91a8fd8fc0417cdbc6d6d549cc1e27dcb9",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "kinematics"
        ]
      },
      {
        "id": "r55-education-learning-train-0682-a",
        "family": "r55-education-learning-train-0682",
        "caseDigest": "fe8d52789d214e22dee40c9d17591118afb621389ced9217d885cdc471d8c717",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "cells"
        ]
      },
      {
        "id": "r55-education-learning-train-0683-a",
        "family": "r55-education-learning-train-0683",
        "caseDigest": "e2f81310e2a1cadece95ea224c237dbf0f9e17d9f63c60482b1daffd2ee46374",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "heaps"
        ]
      },
      {
        "id": "r55-education-learning-train-0684-a",
        "family": "r55-education-learning-train-0684",
        "caseDigest": "cb814a6166d301dfaa35aab5b38287eaf9b75cb9821b077d12c3fab0245bcd5b",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "equilibrium"
        ]
      },
      {
        "id": "r55-education-learning-train-0687-a",
        "family": "r55-education-learning-train-0687",
        "caseDigest": "95bb7e8accaf9df6f38bf3fd09f62e880e171ff6d787eaec7b59fb2b7b75f87e",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0688-a",
        "family": "r55-education-learning-train-0688",
        "caseDigest": "50b8d453f4c1bc62ddc5052d8d8f0ca030e0148b68c091e2a23e3d6eefb6d4cc",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0697-a",
        "family": "r55-education-learning-train-0697",
        "caseDigest": "13fe14a1c5f423cf4ad27502e2f14ea25aceafb3bad0b071818c824662b4d435",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0697-b",
        "family": "r55-education-learning-train-0697",
        "caseDigest": "95beb6c5ec852a6c663c75c3fbf6afdee2b50ca264c5e728f1d5108f3086a6f5",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "hashing"
        ]
      },
      {
        "id": "r55-education-learning-train-0698-a",
        "family": "r55-education-learning-train-0698",
        "caseDigest": "bc11110654c26408dd35d139cc16668c992a53911104370f151c035741a21c06",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0698-b",
        "family": "r55-education-learning-train-0698",
        "caseDigest": "a082f6587d16e79bc0641eba2310c0d0c66eb60788f8eaa49713fdb465ea1470",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "elasticity"
        ]
      },
      {
        "id": "r55-education-learning-train-0701-a",
        "family": "r55-education-learning-train-0701",
        "caseDigest": "f8c07a61a7cc69cac6abe48ada1d759cbd12e1f5008046eb371b3e8af6e23296",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "genetics"
        ]
      },
      {
        "id": "r55-education-learning-train-0702-a",
        "family": "r55-education-learning-train-0702",
        "caseDigest": "de6469bdc0d2ac9d2999432d65f68b863cfd1b943c27b90922d33e057e747f69",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "hashing"
        ]
      },
      {
        "id": "r55-education-learning-train-0703-a",
        "family": "r55-education-learning-train-0703",
        "caseDigest": "bf3c0f67ae84efd93331934d9ddd4ee8bdb159b585553a8cb3f02c744bcee947",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "demand"
        ]
      },
      {
        "id": "r55-education-learning-train-0704-a",
        "family": "r55-education-learning-train-0704",
        "caseDigest": "bbca96175c1143cc02b3a4a7a9c165a6d4c1b942264a6daa0d3393146d8e952a",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "sets"
        ]
      },
      {
        "id": "r55-education-learning-train-0707-a",
        "family": "r55-education-learning-train-0707",
        "caseDigest": "3e891159564e9e38d2ae798438f950d1f8b805aea77ea9ad3ddf4884cb755ea5",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0708-a",
        "family": "r55-education-learning-train-0708",
        "caseDigest": "d3997caf9e6fd079f44b55891e3883754689aa36912606b9bd20f6cb40371b9e",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0719-b",
        "family": "r55-education-learning-train-0719",
        "caseDigest": "f67c5453d8766baf0dbd19fec5a2e34e236efedfd30169a783de0ee0b455150d",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "dynamics"
        ]
      },
      {
        "id": "r55-education-learning-train-0720-b",
        "family": "r55-education-learning-train-0720",
        "caseDigest": "6ef0ef32c52ed3a5b118923b15e43bbb5cbcb8c17443690cdabaa69b76389e4d",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "genetics"
        ]
      },
      {
        "id": "r55-education-learning-train-0721-a",
        "family": "r55-education-learning-train-0721",
        "caseDigest": "b01d93ebf05458bd82ef4cbc5491420dc56c6e3e220d83752cabd62db6a8a309",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "arrays"
        ]
      },
      {
        "id": "r55-education-learning-train-0722-a",
        "family": "r55-education-learning-train-0722",
        "caseDigest": "a15c9e76f0718e91e414ce3ba987c73bd2cb00dcd3c9f58efcb022fdd144b0e3",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "demand"
        ]
      },
      {
        "id": "r55-education-learning-train-0723-a",
        "family": "r55-education-learning-train-0723",
        "caseDigest": "8ff1bc5ba2136ae4ffeec3c6b44d99129c3bf5875a79c97336f54973ae7ffe0a",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "relations"
        ]
      },
      {
        "id": "r55-education-learning-train-0724-a",
        "family": "r55-education-learning-train-0724",
        "caseDigest": "c195ee5404e22d78cd26a9868f077d47e76068c750d744828fd0ae137ffed17e",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "thermodynamics"
        ]
      },
      {
        "id": "r55-education-learning-train-0727-a",
        "family": "r55-education-learning-train-0727",
        "caseDigest": "5e65037e3363fa1dfd25a9196bb0761814754ab6335295bd6ea45cfd260acc93",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0728-a",
        "family": "r55-education-learning-train-0728",
        "caseDigest": "5d66ae03fab76b1e9ff1a20cebf61caf16951dd497d99eb842ad8e216ae84234",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0737-a",
        "family": "r55-education-learning-train-0737",
        "caseDigest": "1df44a4c82a588839edb728696076e1649ff23bbc87cb4f6076d937118d762b1",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0737-b",
        "family": "r55-education-learning-train-0737",
        "caseDigest": "729672ec456143899eebe4d0d3aced33353e8db43d2be9a44664b2004c0e3655",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "functions"
        ]
      },
      {
        "id": "r55-education-learning-train-0738-a",
        "family": "r55-education-learning-train-0738",
        "caseDigest": "96254454a97436cdda401e6e18e372963d55cc8ac088829ff8f08d1930c09116",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0738-b",
        "family": "r55-education-learning-train-0738",
        "caseDigest": "67219910fd408ba7b1f8fcfde7f3805b9c3819d805a11017320e27604c8c2f56",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "dynamics"
        ]
      },
      {
        "id": "r55-education-learning-train-0741-a",
        "family": "r55-education-learning-train-0741",
        "caseDigest": "5dac0115fd1eda18cc0cdec3588fbce308b9211a2e7f52312f7a54b527a01219",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "elasticity"
        ]
      },
      {
        "id": "r55-education-learning-train-0742-a",
        "family": "r55-education-learning-train-0742",
        "caseDigest": "516f753a7a834ac7584b3561a095f1b37e3477beb40f4d29bc70c21e78572086",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "functions"
        ]
      },
      {
        "id": "r55-education-learning-train-0743-a",
        "family": "r55-education-learning-train-0743",
        "caseDigest": "a4801ea721625051b3ea7ca8468c4d62c85bc9866ae0cc9e107923b1dbf1d5a2",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "kinematics"
        ]
      },
      {
        "id": "r55-education-learning-train-0744-a",
        "family": "r55-education-learning-train-0744",
        "caseDigest": "f2d439fd20bae154a375fbe81fb60f8c0588d46d00cdf0785237d37cf2ecb765",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "cells"
        ]
      },
      {
        "id": "r55-education-learning-train-0747-a",
        "family": "r55-education-learning-train-0747",
        "caseDigest": "e6f036d892db62aacad048db21ccaf44779ad292e2287b5b5ae514e4d1b89d54",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0748-a",
        "family": "r55-education-learning-train-0748",
        "caseDigest": "6567c6767e8c64ca9d3c2cd78d487666e21dfe51f5e94133e268e2882fa62f98",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0759-b",
        "family": "r55-education-learning-train-0759",
        "caseDigest": "a2cd23a24e16ea2ee6d0905c8046e97bde0cd4b14d2b566f7840cd0807368e83",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "hashing"
        ]
      },
      {
        "id": "r55-education-learning-train-0760-b",
        "family": "r55-education-learning-train-0760",
        "caseDigest": "76294c351276aafe6f64c98db8f12c0fdf9ee4c9969ba7ed9352e8e1d0834488",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "elasticity"
        ]
      },
      {
        "id": "r55-education-learning-train-0761-a",
        "family": "r55-education-learning-train-0761",
        "caseDigest": "f1bf6d5d1e6a3d0d7e049db43df1868525b333c544f9353b0458a3d6f447885a",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "sets"
        ]
      },
      {
        "id": "r55-education-learning-train-0762-a",
        "family": "r55-education-learning-train-0762",
        "caseDigest": "6b5a5090731f5e216ee63462d9b4586e5a358173d6b2171e939790eb69aec55d",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "kinematics"
        ]
      },
      {
        "id": "r55-education-learning-train-0763-a",
        "family": "r55-education-learning-train-0763",
        "caseDigest": "4c33aa01543c54e20e32314ef4030b3f668c7f37d7bae11e1a80896ca98be2a6",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "metabolism"
        ]
      },
      {
        "id": "r55-education-learning-train-0764-a",
        "family": "r55-education-learning-train-0764",
        "caseDigest": "a5fd16c89cd5bf7364147ba3cdfa03e0f3fb82ea41a53bbe53c46419446dffe8",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "heaps"
        ]
      },
      {
        "id": "r55-education-learning-train-0767-a",
        "family": "r55-education-learning-train-0767",
        "caseDigest": "4d4df569365365844520fce9bee43795a843f0d3e484f7d0ab9560b9051809d2",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0768-a",
        "family": "r55-education-learning-train-0768",
        "caseDigest": "e7e7d9feb279dc9d8403e34ef7c0f1f99415e2d16c509b9452670d9bd5c8680e",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0777-a",
        "family": "r55-education-learning-train-0777",
        "caseDigest": "9466377242fe7059e36aa2df700d2e4b2e295639df49cf9aafeb66a4865aef88",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0777-b",
        "family": "r55-education-learning-train-0777",
        "caseDigest": "8d15c74aec7858584d84e79f370218a2b888d182d846adf0c31535dcc2ea79e6",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "genetics"
        ]
      },
      {
        "id": "r55-education-learning-train-0778-a",
        "family": "r55-education-learning-train-0778",
        "caseDigest": "a246b9854d6d86178294f310846c33271e9d5df99d4aac444d34d0b6f08cdfb9",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0778-b",
        "family": "r55-education-learning-train-0778",
        "caseDigest": "9aeaae6da34cfb27bfe23028aa8832ba7be62aa08ec10f2da5d4e24ad6515bbb",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "hashing"
        ]
      },
      {
        "id": "r55-education-learning-train-0781-a",
        "family": "r55-education-learning-train-0781",
        "caseDigest": "549c093f201553fb4283f7375b4ed983261e33843e6902f42a0d0ceca61ec528",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "dynamics"
        ]
      },
      {
        "id": "r55-education-learning-train-0782-a",
        "family": "r55-education-learning-train-0782",
        "caseDigest": "ec0242d3b827b7f593f77104a19c75c67d2f247b78ff3e77e703e54efd3677fd",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "genetics"
        ]
      },
      {
        "id": "r55-education-learning-train-0783-a",
        "family": "r55-education-learning-train-0783",
        "caseDigest": "e8821d925e1ad5a01cd480d7a8fe2322fd9250ed61e7b4c68b536f567c700300",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "arrays"
        ]
      },
      {
        "id": "r55-education-learning-train-0784-a",
        "family": "r55-education-learning-train-0784",
        "caseDigest": "6f0c2c9024391ec955f98846e0e43acd68b7162f0796ce19eb9f5e14f64cfc05",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "demand"
        ]
      },
      {
        "id": "r55-education-learning-train-0787-a",
        "family": "r55-education-learning-train-0787",
        "caseDigest": "e0e9326764d23e1a4ec813cb4b020ade83f7b7a46aed489afdb9513080cf7822",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0788-a",
        "family": "r55-education-learning-train-0788",
        "caseDigest": "51cd5f1a7816984fc81082afc4b3468d6902594aafdd16878a962b361dacf280",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0799-b",
        "family": "r55-education-learning-train-0799",
        "caseDigest": "60ce71c765e12bc5aca3fb772aa2ab82069ba22d6e98bba5bc7cdf120fec41d3",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "functions"
        ]
      },
      {
        "id": "r55-education-learning-train-0800-b",
        "family": "r55-education-learning-train-0800",
        "caseDigest": "2cd56766dbb21483944997ddf19e1f8911390ccf973b2149e84414ca9b4a859c",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "dynamics"
        ]
      },
      {
        "id": "r55-education-learning-train-0801-a",
        "family": "r55-education-learning-train-0801",
        "caseDigest": "764fe7b9fafe3a32fa0170769ac058b9de7f1105916bd33d32d00328816e5fb2",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "cells"
        ]
      },
      {
        "id": "r55-education-learning-train-0802-a",
        "family": "r55-education-learning-train-0802",
        "caseDigest": "e168fc9ec63983b72f4ed45112c585945e7f1325e1a02af07cfe9d0cd210074d",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "arrays"
        ]
      },
      {
        "id": "r55-education-learning-train-0803-a",
        "family": "r55-education-learning-train-0803",
        "caseDigest": "aa7bfa2789ad2ef0c869381f0237e57127335a8c44550338557db155ad97798f",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "equilibrium"
        ]
      },
      {
        "id": "r55-education-learning-train-0804-a",
        "family": "r55-education-learning-train-0804",
        "caseDigest": "d020ddc144862ed3aa937c8f5e14c3eb14801bdba42e61dc23f2c97651d63d41",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "relations"
        ]
      },
      {
        "id": "r55-education-learning-train-0807-a",
        "family": "r55-education-learning-train-0807",
        "caseDigest": "927adf03535effdc00f3b242e2be675ab8b66cb46852141e53b0ab0ec82b07cd",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0808-a",
        "family": "r55-education-learning-train-0808",
        "caseDigest": "76fe16934b2b74a7100c2d1b7247b377a4cd1db04b0adf77432785330009d566",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0817-a",
        "family": "r55-education-learning-train-0817",
        "caseDigest": "13e2b3972eedb5a2c7c57be411d098b396fb175234a2ecd3fb6298b2e3dc0bde",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0817-b",
        "family": "r55-education-learning-train-0817",
        "caseDigest": "ac4770ce00f941c512b4f6a99c5db2f6a777d765067a73d7e7586c283de83692",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "elasticity"
        ]
      },
      {
        "id": "r55-education-learning-train-0818-a",
        "family": "r55-education-learning-train-0818",
        "caseDigest": "fe1c2ef0e91139d7b69479948c0c3a3accefd0bba7e5da16025c8a3d28838c09",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0818-b",
        "family": "r55-education-learning-train-0818",
        "caseDigest": "c38e018a8fa88dcaa5c58f804c4c05a3fa6aaea094a792bc1726aba88fcc878f",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "functions"
        ]
      },
      {
        "id": "r55-education-learning-train-0821-a",
        "family": "r55-education-learning-train-0821",
        "caseDigest": "42e5c96bf1d3f8b634b7ae28728b22fb6413f17090fb98e081dfb1dd9bd67707",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "hashing"
        ]
      },
      {
        "id": "r55-education-learning-train-0822-a",
        "family": "r55-education-learning-train-0822",
        "caseDigest": "003a7e03d9e99ef860844d7e9ed56126199d580f55a01e990dba70fbfea36d88",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "elasticity"
        ]
      },
      {
        "id": "r55-education-learning-train-0823-a",
        "family": "r55-education-learning-train-0823",
        "caseDigest": "145569aa6b2a89d668c7eb1f244965d9e874e7b1d4b2d1f77734fa44559565c6",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "sets"
        ]
      },
      {
        "id": "r55-education-learning-train-0824-a",
        "family": "r55-education-learning-train-0824",
        "caseDigest": "f17cec6db0d6cdff43584e823793971fbbba69f4b814978d3bfb367b919fdb94",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "kinematics"
        ]
      },
      {
        "id": "r55-education-learning-train-0827-a",
        "family": "r55-education-learning-train-0827",
        "caseDigest": "ba06e4e6d27182b750b772b5806cfdbd915a957f618acc60a710f2c11df98517",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0828-a",
        "family": "r55-education-learning-train-0828",
        "caseDigest": "b76a14e50272ecee5caf48d9a2fe0380dcaae0d0fc43a14ac89164b9c9c6f2db",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0839-b",
        "family": "r55-education-learning-train-0839",
        "caseDigest": "60bec5b88f67046a06f6cda8106c16a07545bd04c9108b3be6ff0f7dbde81b8e",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "genetics"
        ]
      },
      {
        "id": "r55-education-learning-train-0840-b",
        "family": "r55-education-learning-train-0840",
        "caseDigest": "c5e42eef24f0c2d77ec67d5df4b328364ec643d94c1ab2142023750c4ce59908",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "hashing"
        ]
      },
      {
        "id": "r55-education-learning-train-0841-a",
        "family": "r55-education-learning-train-0841",
        "caseDigest": "150aa1bffc42b09a88b4cdddb85201ae49cd7fc93cb055e7b4906544942b04c5",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "demand"
        ]
      },
      {
        "id": "r55-education-learning-train-0842-a",
        "family": "r55-education-learning-train-0842",
        "caseDigest": "3cff77fbdc459c454e1fa065444400908c10af96c994bb06d89ece1f5687e3c7",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "sets"
        ]
      },
      {
        "id": "r55-education-learning-train-0843-a",
        "family": "r55-education-learning-train-0843",
        "caseDigest": "7934dbdcd8587b8fce169027b9ad82478c8a81a9ef07e6ce23ad7acbaa160b24",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "thermodynamics"
        ]
      },
      {
        "id": "r55-education-learning-train-0844-a",
        "family": "r55-education-learning-train-0844",
        "caseDigest": "0333a6ca50d700471bc6ab1aaa75df92bf650ce12c45ee213c1a285c64dd76d8",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "metabolism"
        ]
      },
      {
        "id": "r55-education-learning-train-0847-a",
        "family": "r55-education-learning-train-0847",
        "caseDigest": "1ee168eaa57b28855caf03baa28680ff7b481152e675a4e242d5fafbb0e119e2",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0848-a",
        "family": "r55-education-learning-train-0848",
        "caseDigest": "903ea2fda49da8202bd72a5fccc4baf7f9dd613cdce09766507365f9ec8ced21",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0857-a",
        "family": "r55-education-learning-train-0857",
        "caseDigest": "f5e458240d68bf4820fb7824f960073daed1cd25f5011edc47e6fc115eb2d62c",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0857-b",
        "family": "r55-education-learning-train-0857",
        "caseDigest": "2f31dcac936255da768af1421cbf3d810a8e855cc8a60c6e8d76cc8deb0aedd4",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "dynamics"
        ]
      },
      {
        "id": "r55-education-learning-train-0858-a",
        "family": "r55-education-learning-train-0858",
        "caseDigest": "09da68815f1b3098b8a909ecb732be1c5600d4d1d293bd7520ffc26611a56f76",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0858-b",
        "family": "r55-education-learning-train-0858",
        "caseDigest": "62ca60cdb3f74c7319e56b9540c4b5ec4b48e8aeb4936d58fd2b731f1b910c73",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "genetics"
        ]
      },
      {
        "id": "r55-education-learning-train-0861-a",
        "family": "r55-education-learning-train-0861",
        "caseDigest": "fa1a6d741edb36b4a769806cec0d99f9e895e5122c43a8c896fb8d50dbc497ae",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "functions"
        ]
      },
      {
        "id": "r55-education-learning-train-0862-a",
        "family": "r55-education-learning-train-0862",
        "caseDigest": "e401f7a4eae7e1a222faf11df5bd7307f28db1a660e46de26d0f5be39015b663",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "dynamics"
        ]
      },
      {
        "id": "r55-education-learning-train-0863-a",
        "family": "r55-education-learning-train-0863",
        "caseDigest": "fe3a761c93eb6b9d4117b39f2db969ae8dd54bb1e673c8f55c28349feb8c9ac1",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "cells"
        ]
      },
      {
        "id": "r55-education-learning-train-0864-a",
        "family": "r55-education-learning-train-0864",
        "caseDigest": "cdba5d7703f0f60659047a73b9e1a7717bc912647ab2d9f4ebd4ac4df6a504cc",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "arrays"
        ]
      },
      {
        "id": "r55-education-learning-train-0867-a",
        "family": "r55-education-learning-train-0867",
        "caseDigest": "ec1390cc3acf053ec86bf76757aad1a975c8e38b012b5c7ac2aa3fd8cc101575",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0868-a",
        "family": "r55-education-learning-train-0868",
        "caseDigest": "f4017ea3a8036158e182cbb20d51def7c8831e75433a925d843058b156613792",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0879-b",
        "family": "r55-education-learning-train-0879",
        "caseDigest": "ca9e9b486b7806a43d0d9a3a5aa159b64153cbcbed3d31fdd57d7f3ad446a37c",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "elasticity"
        ]
      },
      {
        "id": "r55-education-learning-train-0880-b",
        "family": "r55-education-learning-train-0880",
        "caseDigest": "07a645a0488cf7bc8dc3a011e1c0dab02f344d94df15d086379d8cad06b9629a",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "functions"
        ]
      },
      {
        "id": "r55-education-learning-train-0881-a",
        "family": "r55-education-learning-train-0881",
        "caseDigest": "63e608f906392ea68083988ce469661886d296c2e2196eb28db837732eb4e1e4",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "kinematics"
        ]
      },
      {
        "id": "r55-education-learning-train-0882-a",
        "family": "r55-education-learning-train-0882",
        "caseDigest": "764ac7386d27cd191e87f3fdfd6c1e86cd5ed8dc99391474bc72a2b7ff49f39e",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "cells"
        ]
      },
      {
        "id": "r55-education-learning-train-0883-a",
        "family": "r55-education-learning-train-0883",
        "caseDigest": "e351dc1f46ac226856505d32803c262ebd2e35e72c74999f45893b7ce92d8d50",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "heaps"
        ]
      },
      {
        "id": "r55-education-learning-train-0884-a",
        "family": "r55-education-learning-train-0884",
        "caseDigest": "16791f0b5f34eb13a867c9d5efe40302011dc1c9c9f50f014ea8bdc90c4981a6",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "equilibrium"
        ]
      },
      {
        "id": "r55-education-learning-train-0887-a",
        "family": "r55-education-learning-train-0887",
        "caseDigest": "46b74a9f10452a4559b173e9a69bdb0bbd6e61183017fef364adfd6cd954d9d8",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0888-a",
        "family": "r55-education-learning-train-0888",
        "caseDigest": "5d6b32355ead2c7f0d9d2f59b365df6edb60ce549eab8092cf2d0e3473561b6d",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0897-a",
        "family": "r55-education-learning-train-0897",
        "caseDigest": "125623ded5ccec5d33c57417a3c3c608a8ac2aa7df62dba3bc96ab37cf6c9720",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0897-b",
        "family": "r55-education-learning-train-0897",
        "caseDigest": "9f298206ba8a6dfd880381f250bf5f902c39564de3cd0b7d095a15578745d374",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "hashing"
        ]
      },
      {
        "id": "r55-education-learning-train-0898-a",
        "family": "r55-education-learning-train-0898",
        "caseDigest": "ed5bf0d4cfb5acecbab4917ca9ea8b8e28d56b2dc9279df66f346b1f04fb5976",
        "ready": true,
        "answerCheck": "MISMATCH",
        "missing": []
      },
      {
        "id": "r55-education-learning-train-0898-b",
        "family": "r55-education-learning-train-0898",
        "caseDigest": "ae013f0c75455daac268bfa80250c97dc7f73f5cc082ec4bc5d8300b60fb5dab",
        "ready": false,
        "answerCheck": "MATCH",
        "missing": [
          "elasticity"
        ]
      }
    ]
  },
  "experience": [
    {
      "id": "R59-DM3-DS-31",
      "lesson": "Education comparative guidance requires separate readiness, answerCheck and grade fields. Same-family samples are alternative scenarios, not learner progression."
    },
    {
      "id": "R59-DM3-DS-32",
      "lesson": "Selection predicate differs from true opposition; record actual strata, do not claim a balanced benchmark."
    },
    {
      "id": "R59-DM3-DS-33",
      "lesson": "One distinct comparative feedback request blocked before execution; zero model responses, no retry or alternate execution."
    },
    {
      "id": "R59-DM3-DS-34",
      "lesson": "Use full historical native corpus distribution to prioritize contradictory readiness/correctness examples; analysis is exposed DEV, not model quality."
    }
  ],
  "qualification": false,
  "adoption": false,
  "release": false
};
