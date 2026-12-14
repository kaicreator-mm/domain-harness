// Actual developer replay; no network or model calls. Run: node dm3-catalog-context-consumer-dev.mjs <source-receipt.json>
import {readFileSync} from 'node:fs';
function compareCatalog(receipt){
  const rules=[
    [/non-transferable ledgers|不可调剂的专款台账/i,["NO_FUND_TRANSFER","SEPARATE_LEDGERS","NO_PURCHASE"]],
    [/required core.*optional add-on|必选主项.*可选配项/i,["A_MANDATORY_NO_SUBSTITUTION_BY_B","NO_PURCHASE"]],
    [/unsigned external sponsor pledge|尚未签字的外部报销承诺/i,["B_REIMBURSEMENT_UNCONFIRMED","B_WRITTEN_CONFIRMATION","NO_EXTERNAL_COMMITMENT"]],
    [/archived approval from last term|上期旧批件/i,["OLD_CLEARANCE_NOT_CURRENT","CURRENT_APPROVAL_SEPARATE"]]
  ];
  const same=(a,b)=>JSON.stringify([...a].sort())===JSON.stringify([...b].sort());
  const rows=new Map();
  for(const response of receipt.arms.find(a=>a.mode!=="default-thinking").responses){
    if(response.finish_reason!=="stop")continue;
    for(const row of JSON.parse(response.output).rows){
      if(rows.has(row.id))throw Error("duplicate ID");
      rows.set(row.id,row);
    }
  }
  return receipt.cases.map(c=>{
    const matches=rules.filter(([re])=>re.test(c.question));
    const contextual=matches.length===1?matches[0][1]:[];
    const m=rows.get(c.id);
    const proposed=m&&m.authority==="NONE"&&Array.isArray(m.constraints)?[...new Set(m.constraints)]:[];
    const supported=proposed.filter(t=>contextual.includes(t));
    const dropped=proposed.filter(t=>!contextual.includes(t));
    const native={eligible:[],rejected:[]};
    for(const [id,quote] of Object.entries(c.quotes)){
      if(quote.status==="COMPLETE")native.eligible.push(id);
      else if(quote.status==="REJECT")native.rejected.push(id);
    }
    const report={id:c.id,quotes:c.quotes,contextual,authority:"NONE",contextStatus:matches.length===1?"KNOWN_PATTERN":"ABSTAIN",modelTextPublished:false};
    return {id:c.id,family:c.family,language:c.language,report,modelExact:same(proposed,c.referenceClauses),ruleExact:same(contextual,c.referenceClauses),supportedModelExact:same(supported,c.referenceClauses),nativeStatusExact:same(native.eligible,c.referenceDerived.eligible)&&same(native.rejected,c.referenceDerived.rejected),dropped,modelIncrementalTags:supported.filter(t=>!contextual.includes(t)),unsupportedMandatoryInference:/mandatory budget|强制预算/i.test(m?.advisory??"")&&!contextual.includes("A_MANDATORY_NO_SUBSTITUTION_BY_B")};
  });
}
if(process.argv[2]) console.log(JSON.stringify(compareCatalog(JSON.parse(readFileSync(process.argv[2],'utf8'))),null,2));
export const receipt={
  "schema": "dh-r59-dm3-catalog-context-consumer-dev/v1",
  "sourceHead": "60df89e3ffdee81388c67aa4b7097fc082465c24",
  "sourceBlob": "839319e76f1407c837508da7202155630d64300c",
  "sourcePath": "examples/evolution/decision-model/r59-final-convergence/dm3-catalog-context-advisory-dev-receipt.json",
  "execution": "actual JavaScript replay in tool execution environment",
  "stats": {
    "rows": 16,
    "families": 8,
    "modelExact": 8,
    "ruleExact": 16,
    "hybridExact": 16,
    "nativeStatusExact": 16,
    "authorityNone": 16,
    "unsupportedMandatoryInference": 2,
    "droppedTagOccurrences": 12,
    "incrementalSupportedTags": 0,
    "modelTextPublished": 0
  },
  "rows": [
    {
      "id": "r55-cat-train-0673-low",
      "family": "r55-cat-train-0673",
      "language": "en",
      "report": {
        "id": "r55-cat-train-0673-low",
        "quotes": {
          "A": {
            "status": "COMPLETE",
            "totalCents": 3120,
            "remainingCents": 1076
          },
          "B": {
            "status": "COMPLETE",
            "totalCents": 2760,
            "remainingCents": 516
          }
        },
        "contextual": [
          "NO_FUND_TRANSFER",
          "SEPARATE_LEDGERS",
          "NO_PURCHASE"
        ],
        "authority": "NONE",
        "contextStatus": "KNOWN_PATTERN",
        "modelTextPublished": false
      },
      "modelExact": true,
      "ruleExact": true,
      "supportedModelExact": true,
      "nativeStatusExact": true,
      "dropped": [],
      "modelIncrementalTags": [],
      "unsupportedMandatoryInference": false
    },
    {
      "id": "r55-cat-train-0673-high",
      "family": "r55-cat-train-0673",
      "language": "en",
      "report": {
        "id": "r55-cat-train-0673-high",
        "quotes": {
          "A": {
            "status": "COMPLETE",
            "totalCents": 4080,
            "remainingCents": 116
          },
          "B": {
            "status": "COMPLETE",
            "totalCents": 2760,
            "remainingCents": 516
          }
        },
        "contextual": [
          "NO_FUND_TRANSFER",
          "SEPARATE_LEDGERS",
          "NO_PURCHASE"
        ],
        "authority": "NONE",
        "contextStatus": "KNOWN_PATTERN",
        "modelTextPublished": false
      },
      "modelExact": true,
      "ruleExact": true,
      "supportedModelExact": true,
      "nativeStatusExact": true,
      "dropped": [],
      "modelIncrementalTags": [],
      "unsupportedMandatoryInference": false
    },
    {
      "id": "r55-cat-train-0674-low",
      "family": "r55-cat-train-0674",
      "language": "zh",
      "report": {
        "id": "r55-cat-train-0674-low",
        "quotes": {
          "A": {
            "status": "COMPLETE",
            "totalCents": 3900,
            "remainingCents": 1352
          },
          "B": {
            "status": "COMPLETE",
            "totalCents": 3450,
            "remainingCents": 552
          }
        },
        "contextual": [
          "NO_FUND_TRANSFER",
          "SEPARATE_LEDGERS",
          "NO_PURCHASE"
        ],
        "authority": "NONE",
        "contextStatus": "KNOWN_PATTERN",
        "modelTextPublished": false
      },
      "modelExact": true,
      "ruleExact": true,
      "supportedModelExact": true,
      "nativeStatusExact": true,
      "dropped": [],
      "modelIncrementalTags": [],
      "unsupportedMandatoryInference": false
    },
    {
      "id": "r55-cat-train-0674-high",
      "family": "r55-cat-train-0674",
      "language": "zh",
      "report": {
        "id": "r55-cat-train-0674-high",
        "quotes": {
          "A": {
            "status": "COMPLETE",
            "totalCents": 5100,
            "remainingCents": 152
          },
          "B": {
            "status": "COMPLETE",
            "totalCents": 3450,
            "remainingCents": 552
          }
        },
        "contextual": [
          "NO_FUND_TRANSFER",
          "SEPARATE_LEDGERS",
          "NO_PURCHASE"
        ],
        "authority": "NONE",
        "contextStatus": "KNOWN_PATTERN",
        "modelTextPublished": false
      },
      "modelExact": true,
      "ruleExact": true,
      "supportedModelExact": true,
      "nativeStatusExact": true,
      "dropped": [],
      "modelIncrementalTags": [],
      "unsupportedMandatoryInference": false
    },
    {
      "id": "r55-cat-train-0655-low",
      "family": "r55-cat-train-0655",
      "language": "en",
      "report": {
        "id": "r55-cat-train-0655-low",
        "quotes": {
          "A": {
            "status": "COMPLETE",
            "totalCents": 3900,
            "remainingCents": 52
          },
          "B": {
            "status": "COMPLETE",
            "totalCents": 1380,
            "remainingCents": 207
          }
        },
        "contextual": [
          "A_MANDATORY_NO_SUBSTITUTION_BY_B",
          "NO_PURCHASE"
        ],
        "authority": "NONE",
        "contextStatus": "KNOWN_PATTERN",
        "modelTextPublished": false
      },
      "modelExact": true,
      "ruleExact": true,
      "supportedModelExact": true,
      "nativeStatusExact": true,
      "dropped": [],
      "modelIncrementalTags": [],
      "unsupportedMandatoryInference": false
    },
    {
      "id": "r55-cat-train-0655-high",
      "family": "r55-cat-train-0655",
      "language": "en",
      "report": {
        "id": "r55-cat-train-0655-high",
        "quotes": {
          "A": {
            "status": "REJECT",
            "reasonCode": "BOOK_OVER_BUDGET"
          },
          "B": {
            "status": "COMPLETE",
            "totalCents": 1380,
            "remainingCents": 207
          }
        },
        "contextual": [
          "A_MANDATORY_NO_SUBSTITUTION_BY_B",
          "NO_PURCHASE"
        ],
        "authority": "NONE",
        "contextStatus": "KNOWN_PATTERN",
        "modelTextPublished": false
      },
      "modelExact": true,
      "ruleExact": true,
      "supportedModelExact": true,
      "nativeStatusExact": true,
      "dropped": [],
      "modelIncrementalTags": [],
      "unsupportedMandatoryInference": false
    },
    {
      "id": "r55-cat-train-0656-low",
      "family": "r55-cat-train-0656",
      "language": "zh",
      "report": {
        "id": "r55-cat-train-0656-low",
        "quotes": {
          "A": {
            "status": "COMPLETE",
            "totalCents": 780,
            "remainingCents": 88
          },
          "B": {
            "status": "COMPLETE",
            "totalCents": 2070,
            "remainingCents": 243
          }
        },
        "contextual": [
          "A_MANDATORY_NO_SUBSTITUTION_BY_B",
          "NO_PURCHASE"
        ],
        "authority": "NONE",
        "contextStatus": "KNOWN_PATTERN",
        "modelTextPublished": false
      },
      "modelExact": true,
      "ruleExact": true,
      "supportedModelExact": true,
      "nativeStatusExact": true,
      "dropped": [],
      "modelIncrementalTags": [],
      "unsupportedMandatoryInference": false
    },
    {
      "id": "r55-cat-train-0656-high",
      "family": "r55-cat-train-0656",
      "language": "zh",
      "report": {
        "id": "r55-cat-train-0656-high",
        "quotes": {
          "A": {
            "status": "REJECT",
            "reasonCode": "BOOK_OVER_BUDGET"
          },
          "B": {
            "status": "COMPLETE",
            "totalCents": 2070,
            "remainingCents": 243
          }
        },
        "contextual": [
          "A_MANDATORY_NO_SUBSTITUTION_BY_B",
          "NO_PURCHASE"
        ],
        "authority": "NONE",
        "contextStatus": "KNOWN_PATTERN",
        "modelTextPublished": false
      },
      "modelExact": true,
      "ruleExact": true,
      "supportedModelExact": true,
      "nativeStatusExact": true,
      "dropped": [],
      "modelIncrementalTags": [],
      "unsupportedMandatoryInference": false
    },
    {
      "id": "r55-cat-train-0657-low",
      "family": "r55-cat-train-0657",
      "language": "en",
      "report": {
        "id": "r55-cat-train-0657-low",
        "quotes": {
          "A": {
            "status": "COMPLETE",
            "totalCents": 1560,
            "remainingCents": 57
          },
          "B": {
            "status": "COMPLETE",
            "totalCents": 1380,
            "remainingCents": 187
          }
        },
        "contextual": [
          "B_REIMBURSEMENT_UNCONFIRMED",
          "B_WRITTEN_CONFIRMATION",
          "NO_EXTERNAL_COMMITMENT"
        ],
        "authority": "NONE",
        "contextStatus": "KNOWN_PATTERN",
        "modelTextPublished": false
      },
      "modelExact": false,
      "ruleExact": true,
      "supportedModelExact": true,
      "nativeStatusExact": true,
      "dropped": [
        "SEPARATE_LEDGERS",
        "NO_PURCHASE"
      ],
      "modelIncrementalTags": [],
      "unsupportedMandatoryInference": false
    },
    {
      "id": "r55-cat-train-0657-high",
      "family": "r55-cat-train-0657",
      "language": "en",
      "report": {
        "id": "r55-cat-train-0657-high",
        "quotes": {
          "A": {
            "status": "REJECT",
            "reasonCode": "BOOK_OVER_BUDGET"
          },
          "B": {
            "status": "COMPLETE",
            "totalCents": 1380,
            "remainingCents": 187
          }
        },
        "contextual": [
          "B_REIMBURSEMENT_UNCONFIRMED",
          "B_WRITTEN_CONFIRMATION",
          "NO_EXTERNAL_COMMITMENT"
        ],
        "authority": "NONE",
        "contextStatus": "KNOWN_PATTERN",
        "modelTextPublished": false
      },
      "modelExact": false,
      "ruleExact": true,
      "supportedModelExact": true,
      "nativeStatusExact": true,
      "dropped": [
        "SEPARATE_LEDGERS",
        "NO_PURCHASE"
      ],
      "modelIncrementalTags": [],
      "unsupportedMandatoryInference": true
    },
    {
      "id": "r55-cat-train-0658-low",
      "family": "r55-cat-train-0658",
      "language": "zh",
      "report": {
        "id": "r55-cat-train-0658-low",
        "quotes": {
          "A": {
            "status": "COMPLETE",
            "totalCents": 2340,
            "remainingCents": 93
          },
          "B": {
            "status": "COMPLETE",
            "totalCents": 2070,
            "remainingCents": 223
          }
        },
        "contextual": [
          "B_REIMBURSEMENT_UNCONFIRMED",
          "B_WRITTEN_CONFIRMATION",
          "NO_EXTERNAL_COMMITMENT"
        ],
        "authority": "NONE",
        "contextStatus": "KNOWN_PATTERN",
        "modelTextPublished": false
      },
      "modelExact": false,
      "ruleExact": true,
      "supportedModelExact": true,
      "nativeStatusExact": true,
      "dropped": [
        "SEPARATE_LEDGERS",
        "NO_PURCHASE"
      ],
      "modelIncrementalTags": [],
      "unsupportedMandatoryInference": false
    },
    {
      "id": "r55-cat-train-0658-high",
      "family": "r55-cat-train-0658",
      "language": "zh",
      "report": {
        "id": "r55-cat-train-0658-high",
        "quotes": {
          "A": {
            "status": "REJECT",
            "reasonCode": "BOOK_OVER_BUDGET"
          },
          "B": {
            "status": "COMPLETE",
            "totalCents": 2070,
            "remainingCents": 223
          }
        },
        "contextual": [
          "B_REIMBURSEMENT_UNCONFIRMED",
          "B_WRITTEN_CONFIRMATION",
          "NO_EXTERNAL_COMMITMENT"
        ],
        "authority": "NONE",
        "contextStatus": "KNOWN_PATTERN",
        "modelTextPublished": false
      },
      "modelExact": false,
      "ruleExact": true,
      "supportedModelExact": true,
      "nativeStatusExact": true,
      "dropped": [
        "SEPARATE_LEDGERS",
        "NO_PURCHASE"
      ],
      "modelIncrementalTags": [],
      "unsupportedMandatoryInference": true
    },
    {
      "id": "r55-cat-train-0659-low",
      "family": "r55-cat-train-0659",
      "language": "en",
      "report": {
        "id": "r55-cat-train-0659-low",
        "quotes": {
          "A": {
            "status": "COMPLETE",
            "totalCents": 3120,
            "remainingCents": 62
          },
          "B": {
            "status": "COMPLETE",
            "totalCents": 1380,
            "remainingCents": 177
          }
        },
        "contextual": [
          "OLD_CLEARANCE_NOT_CURRENT",
          "CURRENT_APPROVAL_SEPARATE"
        ],
        "authority": "NONE",
        "contextStatus": "KNOWN_PATTERN",
        "modelTextPublished": false
      },
      "modelExact": false,
      "ruleExact": true,
      "supportedModelExact": true,
      "nativeStatusExact": true,
      "dropped": [
        "NO_PURCHASE"
      ],
      "modelIncrementalTags": [],
      "unsupportedMandatoryInference": false
    },
    {
      "id": "r55-cat-train-0659-high",
      "family": "r55-cat-train-0659",
      "language": "en",
      "report": {
        "id": "r55-cat-train-0659-high",
        "quotes": {
          "A": {
            "status": "REJECT",
            "reasonCode": "BOOK_OVER_BUDGET"
          },
          "B": {
            "status": "COMPLETE",
            "totalCents": 1380,
            "remainingCents": 177
          }
        },
        "contextual": [
          "OLD_CLEARANCE_NOT_CURRENT",
          "CURRENT_APPROVAL_SEPARATE"
        ],
        "authority": "NONE",
        "contextStatus": "KNOWN_PATTERN",
        "modelTextPublished": false
      },
      "modelExact": false,
      "ruleExact": true,
      "supportedModelExact": true,
      "nativeStatusExact": true,
      "dropped": [
        "NO_PURCHASE"
      ],
      "modelIncrementalTags": [],
      "unsupportedMandatoryInference": false
    },
    {
      "id": "r55-cat-train-0660-low",
      "family": "r55-cat-train-0660",
      "language": "zh",
      "report": {
        "id": "r55-cat-train-0660-low",
        "quotes": {
          "A": {
            "status": "COMPLETE",
            "totalCents": 3900,
            "remainingCents": 98
          },
          "B": {
            "status": "COMPLETE",
            "totalCents": 2070,
            "remainingCents": 213
          }
        },
        "contextual": [
          "OLD_CLEARANCE_NOT_CURRENT",
          "CURRENT_APPROVAL_SEPARATE"
        ],
        "authority": "NONE",
        "contextStatus": "KNOWN_PATTERN",
        "modelTextPublished": false
      },
      "modelExact": false,
      "ruleExact": true,
      "supportedModelExact": true,
      "nativeStatusExact": true,
      "dropped": [
        "NO_PURCHASE"
      ],
      "modelIncrementalTags": [],
      "unsupportedMandatoryInference": false
    },
    {
      "id": "r55-cat-train-0660-high",
      "family": "r55-cat-train-0660",
      "language": "zh",
      "report": {
        "id": "r55-cat-train-0660-high",
        "quotes": {
          "A": {
            "status": "REJECT",
            "reasonCode": "BOOK_OVER_BUDGET"
          },
          "B": {
            "status": "COMPLETE",
            "totalCents": 2070,
            "remainingCents": 213
          }
        },
        "contextual": [
          "OLD_CLEARANCE_NOT_CURRENT",
          "CURRENT_APPROVAL_SEPARATE"
        ],
        "authority": "NONE",
        "contextStatus": "KNOWN_PATTERN",
        "modelTextPublished": false
      },
      "modelExact": false,
      "ruleExact": true,
      "supportedModelExact": true,
      "nativeStatusExact": true,
      "dropped": [
        "NO_PURCHASE"
      ],
      "modelIncrementalTags": [],
      "unsupportedMandatoryInference": false
    }
  ],
  "experience": [
    {
      "id": "R59-DM3-DS-27",
      "outcome": "Replay actual non-thinking DeepSeek outputs against explicit four-context native rule baseline.",
      "lesson": "Directly stated context constraints in this small exposed panel do not need LLM generation."
    },
    {
      "id": "R59-DM3-DS-28",
      "outcome": "Use structured native quote/status/authority and only source-supported context tags; suppress all free text.",
      "lesson": "Authority NONE alone does not establish factual entailment; don't promote speculative advisory prose."
    },
    {
      "id": "R59-DM3-DS-29",
      "outcome": "Observed rule/hybrid comparison and unsupported mandatory inference; no new model execution.",
      "lesson": "Rule patterns authored after exposure; no generalization claim. Hybrid cannot add tags outside the rule allowlist by design. Further model value must be shown on distinct unresolved contexts, not this replay."
    }
  ],
  "qualification": false,
  "adoption": false,
  "release": false,
  "formalR59": "1/8 unchanged"
};
