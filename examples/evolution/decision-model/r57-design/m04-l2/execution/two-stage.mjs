// M04-L2 two-stage orchestration over frozen dev scenarios.
// Stage 1: model routes the request to one declared candidate type or asks.
// Stage boundary: one parameterized read-only tool call returns the actual
// report (or found:false). Stage 2: model consumes only that structured
// actual result and emits a typed decision in [0,3]. No reference/gold field
// crosses the boundary; every outcome records whether a structured result
// was actually consumed.
import assert from 'node:assert/strict';
import { validateRoute, validateDecision, validateTypes } from './model-backend.mjs';

export function runTwoStage({ scenarios, backend, selector }) {
  assert.ok(Array.isArray(scenarios) && scenarios.length > 0, 'scenarios required');
  const outcomes = [];
  let guardViolations = 0;
  for (const scenario of scenarios) {
    const types = validateTypes(scenario.availableTypes);
    let route;
    try {
      route = validateRoute(backend.route({ request: scenario.request, availableTypes: types }), types);
    } catch (error) {
      guardViolations += 1;
      outcomes.push({ family: scenario.family, valid: false, violation: String(error.message) });
      continue;
    }
    const asked = route.action === 'ask';
    let tool = { called: false, found: null };
    let decision = null;
    let consumedResult = false;
    if (!asked) {
      const result = selector.selectReport({ record: scenario.recordKey, type: route.type });
      tool = { called: true, found: result.found };
      // Stage 2 receives the structured actual result only.
      decision = validateDecision(backend.decide({ found: result.found, report: result.report }).decision);
      consumedResult = true;
    } else {
      // Route ask finalizes as decision 2 (cannot determine) without a tool call.
      decision = 2;
    }
    outcomes.push({
      family: scenario.family,
      valid: true,
      route: asked ? { action: 'ask', reason: route.reason } : { action: 'select', type: route.type },
      tool,
      decision,
      consumedResult,
    });
  }
  return { outcomes, guardViolations };
}
