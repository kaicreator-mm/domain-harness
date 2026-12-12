"""Mechanical scope checks; external evidence and authority still required."""
REQUIRED=("domainProblem","actualWorkflowPath","existingHarnessCapabilityEvidence","structuredInputContract","residualNotDeterministicReason","expectedBusinessArtifact","nativeStrongControl","candidateMechanismAndHypothesis","matchedMetricsAndBudget","trainCalDevFamilySplit","originalWitnessCrosswalk","languageRequirementAndReason","stopCondition","reuseAndMethodRef")
def decide(s):
 missing=[k for k in REQUIRED if not s.get(k)]
 if missing:return {"status":"INCOMPLETE_SCOPE","train":False,"missing":missing}
 if s.get("residualStatus")=="DETERMINISTIC_COMPLETE":return {"status":"NO_MODEL_REQUIRED","train":False}
 if s.get("residualStatus")!="RESIDUAL_ADMITTED":return {"status":"RESIDUAL_UNPROVEN","train":False}
 if s.get("referenceStatus") not in ("INDEPENDENT_SEALED","OWNER_ALLOWED_RESEARCH_ONLY"):return {"status":"REFERENCE_NOT_READY","train":False}
 if s.get("heldout")!="NOT_READ" or s.get("productionAdoption") is not False:return {"status":"BOUNDARY_VIOLATION","train":False}
 return {"status":"SCOPED_RESEARCH_ADMITTED","train":True,"qualification":"NOT_QUALIFIED"}
