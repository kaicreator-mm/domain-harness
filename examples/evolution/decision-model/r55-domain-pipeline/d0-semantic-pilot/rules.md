# Frozen synthetic business rule cards
These are research fixtures, not live business policies or real-world approvals. Evaluate each request only in its own host scope and source world. The question may contain a comparison or a prior approval claim; do not invent another case or treat wording as authorization. All output is read-only, draft only, authority NONE.

## repair
Required: tenant, exactly one intent quote, service, source, policyRevision, asOf, quote, inspection. Missing facts or multiple intents require clarification. Wrong host tenant, non-quote intent, invalid logical day or negative/noninteger quote are rejected. Pending inspection waits. The rule source is fixture-catalog/v1, valid logical days 1 through 30 inclusive. Rules: shop-a/brake a-brake ceiling 80; shop-b/brake b-brake ceiling 120; shop-a/paint a-paint-first ceiling 50 and a-paint-second ceiling 70. No or multiple applicable rules are unresolved; a unique applicable rule permits comparing quote <= ceiling. Over limit is rejected. Feasibility never grants repair authorization.

## air
US_EPA_AQI fixture; index integer 0–500, observation source example-observation, observation day equals requested day. Categories: 0–50 GOOD; 51–100 MODERATE; 101–150 SENSITIVE; 151–200 UNHEALTHY; 201–300 VERY_UNHEALTHY; 301–500 HAZARDOUS. Host station and scheme must match; missing scheme/day/observation needs clarification, pending observation waits, invalid negative/noninteger index or invalid day is rejected; wrong observation day/source or index above 500 unresolved. Classification is not current live air quality or health advice.

## water
Source rule revision usgs-hardness-2026-11-24; mg/L as CaCO3, integer hardness. Host world samples tuples [id, hardness, temperature, day] and edges [upstream, downstream]. Filter to host network and requested day/revision. Missing required sample/revision/day needs clarification; invalid day rejected; absent, duplicate or invalid selected observation unresolved. Categories: 0–60 soft; 61–120 moderately hard; 121–180 hard; >=181 very hard. Similarity is nearest other valid sample by Euclidean distance in [hardness/10, temperature] (ties may need an explicit qualification); downstream is directed reachability through valid same-day sample IDs, max depth 2. Do not equate similarity with flow or drinking safety.

## workshop
Two orders, six tasks total, each order inspection -> repair -> qc on corresponding machines. Positive integer durations, nonnegative integer start, end <= horizon (8–12), no machine overlap, no occupied closed slot, all explicit predecessors finish before start. Budget must allow at least 4 calls, 8 steps, depth 2; otherwise budget failure, not evidence of infeasibility. Unknown stages or predecessor IDs unresolved, missing stages require clarification, duplicates or missing required predecessor constraints rejected. Valid schedule may be any feasible alternative, makespan max end; optimality only when independently justified. Impact is directed descendants of lexicographically first inspection task. Do not authorize dispatch.

## inventory
Fixture ISBN registry revision isbn13-2026-11-24: 9780306406157 -> fixture:A; 9780131103627 -> fixture:B; 9781861972712 -> fixture:C. World include=false means target stock record absent; otherwise stock is target local snapshot, version 0. Other tenant stock cannot substitute. Zero stock is known, not missing. Invalid ISBN rejected; unknown revision or absent record unresolved. Requested quantity is advisory; possible quantity=min(stock,quantity), shortage=max(0,quantity-stock). Permission regime does not grant or consume permission in this read-only lookup. No reservation.

## order
Normal current fixture policy order-policy-allow minimum 10. Strict hypothetical policy order-policy-strict minimum 11. Sum confirmed nonnegative integer amounts, equality meets minimum. Missing policy unresolved even if total is high; below minimum rejected. Strict results must be described as hypothetical, not changes to the current policy. No approval or discount.

## transport
World routes tuples [src,dst,distance,minutes,capacity,openFrom,openUntil]. Tenant must match, revision v1. Route 2–6 distinct named nodes, positive integer load and valid logical departure/deadline. Each consecutive directed leg must uniquely exist with valid nonnegative integer fields, positive duration and consistent open interval. Check all leg identities before feasibility; from departure, each leg must meet load <= capacity and start >= openFrom, finish <= openUntil, with no inserted waits. Final arrival <= deadline. Distance sum, capacity minimum. Missing/duplicate leg unresolved. No route optimization, booking or commitment.

## education
World topics [topic,chapter], prerequisites [topic,prerequisite], questions [topic,questionId,answer]. Tenant scope, revision v1. Topic/question IDs must be valid; completed list unique <=16. Verify topics and edges belong to a unique bounded syllabus (<=32 topics/edges), no prerequisite cycles even in other components. Determine all transitive prerequisites of the requested topic, subtract completed set; readiness iff none missing. A question must uniquely belong to requested topic with valid nonnegative integer answer. Optional answer is independently matched/mismatched/not submitted. No grade assignment, do not reveal answer key unnecessarily.

## support
World tickets [ticketId,state,level,opened,topic], knowledge [topic,article], sla [level,minutes]. Tenant scope, revision v1. Unique valid ticket, state OPEN/WAITING/CLOSED, opened <= now; unique valid KB and SLA threshold >0. Elapsed=now-opened. Escalation candidate iff OPEN and elapsed >= threshold. Missing/conflicting facts unresolved. No actual escalation, customer promise or external commitment.

## energy
World meter_rules [meter,threshold], meter_readings [meter,slot,reading,unit]. Tenant scope, revision v1. Inclusive integer window 1–24 slots, exactly one unique valid reading per slot in Wh, no interpolation; nonnegative integer values. Unique threshold. Total is sum, peak max, exceedance slots strictly greater than threshold. Equality is not exceedance. Missing/duplicate/invalid measurements or absent rule unresolved. No device action.

## compliance
World documents [documentId,fileKey], document_rules [requiredAttachment], files mapping key to JSON object or raw JSON string. Tenant scope, revision v1. Unique record and rule, mapped file must exist and parse into an object. File identity/revision must match; missing owner/attachments/approval requires clarification; invalid owner, attachment identifiers or approval value rejected. Approval states RECORDED/PENDING. Required attachment must be listed; ready for review iff present and approval RECORDED. Not a certification or real legal compliance determination.
