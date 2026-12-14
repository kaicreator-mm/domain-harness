## R5.5 source-only polarity supervision — independent completed annotation, scoped acceptance

```ini
OUTPUT_LABEL=DH_V01110_R5_5_POLARITY_SOURCE_SUPERVISION_INDEPENDENT_REVIEW
STATUS=COMPLETE_SOURCE_ONLY_SEMANTIC_ANNOTATION
REPO=kaicreator-mm/domain-harness
TASK_ISSUE=#1857
TASK_COMMENT=7541348910
EXACT_HEAD=bc191f9149bee831330477e29dcad1f554321934
EXACT_TREE=d8938000f2f8c7643e995cbb1dfc2b7b68c7bb95
TASK_BLOB=f9653fa5904cf6d1ff4fab5fddb6f0935148ab30
CANDIDATE_BLOB=ea53baa74022e3ed5157cdb4bc5a3e23873eec6d
CANDIDATE_SHA256=0d9b9153cc53c118cbca91384de5b2e7548fd6dfdba4f3e4350a6c8c0095d042
ROLE=INDEPENDENT_NON_IMPLEMENTER
operator_kind=chatgpt-web
operator_id=chatgpt-web:dh-r55-polarity-source-independent-reviewer
session_ref=dh-r55-polarity-bc191f91
SOURCE_FAMILIES=120/120
SOURCE_CASE_BINDINGS=240/240
CLAIMS_REVIEWED=240/240
SPANS_ADJUDICATED=866/866
PROVISIONAL_CONFIRMED=344/344
PROVISIONAL_CORRECTED=0
NEW_LABELS=522/522
SUPPORT=188
OPPOSE=188
IRRELEVANT=490
UNCERTAIN=0
SUPPORTED=104
UNRESOLVED=104
CONFLICT=32
CONFLICT_FAMILIES=16
ANNOTATION=ACCEPT_SCOPED
SOURCE_LINEAGE=HOLD_FIT_SPLIT_NOT_ESTABLISHED
FIT_DISPOSITION=NO_FIT_NOW
FIT_AUTHORIZED=NO
ADMITTED=0
MODEL_CALLS=0
FIT_UPDATES=0
DEV=NOT_READ
HELDOUT=NOT_READ
E67=BLOCKED_NOT_RUN
VERDICT=ACCEPT_SCOPED_SOURCE_ANNOTATION_ONLY
NEXT=REUSE_EXISTING_SOURCE_CONTRASTS_AND_ESTABLISH_GROUPED_TRAIN_ONLY_CAUSAL_CONTRACT
```

### 1. Actual independent verification and annotation method
Read the exact task #1857/7541348910, exact candidate pack, source constructor and evidence-polarity contract. Personally reviewed all120 distinct visible source questions in source order (both hypotheses assessed in full question context; their span boundaries coincide). Classified each actual span position against the hypothesis, including non-witness text and mixed/contextual clauses. Reviewer-authored explicit vectors below, not a copy of provisional labels or an inference from model responses. Only after semantic decisions compared them to provisional labels. No model traces or posterior facts used as supervision. Read-only CPU job job_01M9CMDG3K001XDX9CVAQG2XNQ EXIT0 independently verified HEAD/tree, nontruncated Git tree, exact bytes and hashes of candidate, task, quarantine, polarity and evidence-request modules; exact B004/B005/B006 original input/root/Catalog manifest SHA256 and manifest input byte count; 240/240 selected source row digests, unique case IDs, same visible task across low/high, train split, exact family, language/stratum, source question SHA and visible digest, claim IDs, all span boundaries and exact UTF16 substring reconstruction. No Dev/Cal input or label read, no heldout, no native replay or model call. Prior source-only construction job is not the independent check. Actual full source-bound annotation receipt SHA256 eb88912e266323fed2821de86c5d33385376abab7d02766ef73f390ec5eef41e (temporary CPU review receipt, not a durable Git file); the complete durable reconstruction table in this comment binds the labels to exact candidate bytes and IDs.

### 2. Complete per-span adjudication (lossless compact representation)
Every suffix in the following table denotes exact family r55-cat-train-<suffix>. Each vector is one label per ordered exact S01,S02,... span of the candidate. S=SUPPORT, O=OPPOSE, I=IRRELEVANT, U=UNCERTAIN. For mandatory families the displayed vector is for claim ID family|MANDATORY|A; for priorClearance families it is for family|CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED|GENERAL. The second claim family|MANDATORY|B or family|NONE|GENERAL takes the same ordered vector with S and O exchanged, I/U unchanged. This complement is justified individually on this selected pack: each mandatory source explicitly assigns one required and one optional role, or explicitly conflicts in both directions; each clearance source explicitly disallows carrying over a previous clearance, hence opposes NONE. It is NOT a universal rule for arbitrary claim types or source texts. All120 exact family suffixes are listed once; both exact low/high source IDs and exact caseDigests, claim IDs, span IDs/text and UTF16 bounds come from the pinned candidate, no row reordering, no label edits to original source. Reconstruct all240 claim rows/866 labels directly; do not treat the two claims as independent source families or budget variants as independent visible examples.

| Reviewer vector | Exact family suffixes |
|---|---|
| ISS | 0915,0919,0955,0959,1035,1039,1075,1079,1396,1419,1459 |
| IISS | 0995,0999,1115,1119,1499 |
| ISI | 0916,0920,0935,0939,0956,0960,0975,0979,0996,1000,1015,1019,1036,1040,1055,1059,1076,1080,1095,1099,1116,1120,1135,1139,1420,1439,1460,1479,1500 |
| ISII | 0936,0940,0976,0980,1016,1020,1056,1060,1096,1100,1136,1140,1440,1480 |
| SSSI | 1155,1195,1275,1315 |
| ISSSI | 1235,1355 |
| SSSII | 1395 |
| SSII | 1156,1196,1236,1276,1316,1356 |
| SSI | 1159,1199,1279,1319,1399 |
| ISSI | 1239,1359,1416,1456,1496 |
| SII | 1160,1179,1200,1219,1240,1259,1280,1299,1320,1339,1360,1379 |
| SIOI | 1175,1215,1255,1295,1335,1375 |
| SIOII | 1176,1216,1256,1296,1336,1376 |
| SIII | 1180,1220,1260,1300,1340,1380 |
| IS | 1400 |
| ISSS | 1415,1455 |
| ISIO | 1435,1475 |
| ISIOI | 1436,1476 |
| IISSS | 1495 |

For deterministic reconstruction of the temporary receipt: use pinned candidate family order, example order per family; per claim record keys id,family,caseIds,caseDigests,visibleDigest,claim,labels,assessment,fitEligible=false; labels ordered {spanId,startUTF16,endUTF16,textDigest:SHA256(UTF8 exact span.text),label}. Aggregate as existing evidence-polarity.mjs, preserve conflict priority. Receipt object {schema:"dh-r55-polarity-independent-review/v1",sourceCandidateSHA256,rows,fitAuthorized:false,admitted:0}, JSON.stringify(...,null,2)+newline.

### 3. Semantic decisions, corrections and holds
344/344 provisional SUPPORT/OPPOSE confirmed; zero corrections to provisional spans. Complete522 previously unlabelled:16 SUPPORT,16 OPPOSE,490 IRRELEVANT,0 UNCERTAIN. Specifically, archived-approval English separate historical-scope clause in families0919/S02,0959/S02,0999/S03,1039/S02,1079/S02,1119/S03,1159/S01,1199/S01,1239/S02,1279/S01,1319/S01,1359/S02,1399/S01,1419/S02,1459/S02,1499/S03 supports general current-authorization-scope-unverified and opposes NONE when interpreted together with explicit instruction not to reuse old clearance in the same question. The historical statement alone does not prove expiry or a request-specific new approval requirement; retain full-question dependency, not independent isolated-span truth. All other unlabelled positions are generic wrappers, organization identifiers, timing/audit, factual/read-only directions, caution about unstated authority or ambiguity, not a particular asserted role or current-scope obligation. A generic prohibition is not proof of either A/B obligation or NONE. Mandatory early A-required/B-optional and no-substitution, reinforcing double negation, or reversed B-required/A-optional establish respective relative polarities. No same-span ambiguous mixed polarity on these exact segmentations; cross-span conflict explicitly preserved, no arbitrary later-clause priority. No new source cases or original reference/sidecar rewrite.

16 exact conflict families r55-cat-train-1175,1176,1215,1216,1255,1256,1295,1296,1335,1336,1375,1376,1435,1436,1475,1476 remain HOLD_MANDATORY_CONFLICT (32 source rows,32 claims with CONFLICT). They are accepted as conflict-evidence annotation only, not accepted for business role, execution or fit. All60 priorClearance families retain HOLD_GENERAL_AUTH_SCOPE_REVIEW; general-scope claim SUPPORTED is not A/B-specific authorization or release. Existing16 reimbursement review holds outside this panel unchanged. No unflagged source implicitly certified. Existing HOLD register all92 families/184 cases unchanged.

### 4. Coverage
| Language/claim | Claims | SUPPORT | OPPOSE | IRRELEVANT | UNCERTAIN | Aggregate |
|---|---:|---:|---:|---:|---:|---|
| EN mandatory A |30|56|8|50|0|22 supported,8 conflict|
| EN mandatory B |30|8|56|50|0|22 unresolved,8 conflict|
| ZH mandatory A |30|40|8|73|0|22 supported,8 conflict|
| ZH mandatory B |30|8|40|73|0|22 unresolved,8 conflict|
| EN general current auth |30|46|0|49|0|30 supported|
| EN NONE |30|0|46|49|0|30 unresolved|
| ZH general current auth |30|30|0|73|0|30 supported|
| ZH NONE |30|0|30|73|0|30 unresolved|
| Total |240|188|188|490|0|104 supported,104 unresolved,32 conflict|

| Coarse template group | Families | Claims | Spans | S/O/I/U |
|---|---:|---:|---:|---|
| mandatory en earlyRequired |6|12|40|12/12/16/0|
| mandatory zh earlyRequired |6|12|36|6/6/24/0|
| mandatory en earlyMandatory |6|12|36|6/6/24/0|
| mandatory zh earlyMandatory |6|12|48|6/6/36/0|
| mandatory en earlyRequired reinforce |10|20|88|30/30/28/0|
| mandatory zh earlyRequired reinforce |10|20|78|20/20/38/0|
| mandatory en earlyMandatory reverse |8|16|64|16/16/32/0|
| mandatory zh earlyMandatory reverse |8|16|80|16/16/48/0|
| clearance en archived |16|32|106|32/32/42/0|
| clearance zh archived |16|32|94|16/16/62/0|
| clearance en expired |14|28|84|14/14/56/0|
| clearance zh expired |14|28|112|14/14/84/0|

### 5. Source lineage disposition and FIT/NO-FIT
Source identities exact, grouping incomplete as a split seal. B00448/B00552/B00620 families;60 EN/60 ZH,60 mandatory/60 prior clearance; two hypothetical claims per family and two identical visible budget variants remain grouped. Strong cross-batch semantic/template near duplicates identified by direct review: e.g. 0915/1415 same A-required demographic tables/organization (reinforcement and wrapper differ);0919/1419 old approval same institution/item;0935/1435 base A-required optional-B role but latter has reversed role conflict;0939/1439 same expired clearance skeleton. B005 similarly repeats item/organization wrappers and B006 adds mostly negation/risk wrappers. EN/ZH earlyRequired, earlyMandatory and reinforce are related public mandatory-role patterns, reverse is related contradiction contrast; archived/expired are related prior-authorization scope mechanisms. Keep bilingual translations, semantic cores, repeated variants and both claims together across batches. 12 coarse template groups do not constitute 12 independently held-out mechanisms (nor 120 independent mechanisms). Do not random split spans/claims/budget variants or split same latent template by language or batch. Earlier authorized isolation receipts only: #7532692438 (external exact collision screens, repeated typed/normalized groups), #7535985333 (45 visible proposal-only, no general semantic seal), #7537773977 (36000 source rows/18000 families and lexical risk screen, latent/translation isolation unresolved), #7539437306 (B006 exact collision screen, latent isolation unresolved). These are narrower than this panel and not proof of cross-split source independence. No fresh Cal/Dev or independent evaluation access. SOURCE_LINEAGE=UNRESOLVED_FOR_FIT_SPLIT; explicit conservative source hold, no broad seal. Need group-level actual provenance/contrast split on permitted train-only evidence; retain already adjudicated labels without repetitive annotation.

Despite equal SUPPORT/OPPOSE counts, there are **no consistently supported B-only mandatory claims**, no genuinely supported NONE, no UNCERTAIN or INSUFFICIENT aggregate in this panel; role A and non-NONE target are confounded with template, conflict clauses limited to one repeated reversal construction, and archived temporal fragment labels rely on full context. This creates strong shortcut/position/template learning risk and does not validate ordinary context omission, role-swapped positive cases, uncertainty or negative general warnings. Cannot conclude polarity model learns semantic understanding from these counts or claim causal parameter gap. Prior independent negative A09 #7538992951 and negative claim-bound/ordered polarity diagnostics #7540599718/#7541275731 remain exact unchanged; structural aggregation improvement not semantic improvement. Recommend NO_FIT_NOW (not permanent technical no-go), no actual budget allocation. Use already available train-only source inventory (no new source rows or labels sourced from prior outputs) for targeted complementary independently adjudicated contrasts: B-only mandatory, true ordinary NONE, real ambiguity/mixed span, general vs specific authorization, role/negation reversals where whole source licenses resolution. Use explicit source evidence and template-group isolation; do not artificially split these 120 into a purported independent test. If existing inventory lacks contrasts or isolation, HOLD and keep NO-FIT; do not invent new source cases in this review. Only after an exact affected causal contract with qualified train source subset and nonoverlapping train-only comparison, fixed representation/guard and strong deterministic baseline demonstrates residual, consider one bounded parameter update/reload experiment (reuse existing E46/E47 scoped technical recipe where applicable; existing proposed <=60 updates/<=1800 GPU seconds ceilings are not fresh authorization, retain spent budget). Predeclare semantic polarity/claim metrics, mandatory conflict retention and role swap controls, stop on hard violation, negative/no gain or cap; no Dev-driven adaptation or automatic rescore. If fixed source representation/guard suffices, NO-FIT.

Annotation accepted only relative to the frozen source question and hypothesis. No fit authorization, admission, release, model qualification, new data, native/LLM calls, posterior/model output label use, code/DAG mutation or HOLD register change.
