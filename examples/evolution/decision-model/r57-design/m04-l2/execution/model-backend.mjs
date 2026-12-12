// M04-L2 two-stage model loading interface. Local engineering slice only.
// Contract mirrors scope-proposal.json arms: route before retrieval, typed
// decision after consuming the actual returned report. The real pinned-bundle
// binding (typed_head 1c2ed325…, typed_lora e7c3b2c9…, evidence_lora 4bf2e741…)
// stays fail-closed until an owner-admission receipt binds the 16-dimension
// cumulative ledger and a validated successor operation path; it never retries
// the OpenAI-safety-blocked remote attempt (#1857/7658393447).
import assert from 'node:assert/strict';

export class ModelBackendError extends Error {
  constructor(code, message) { super(`${code}: ${message}`); this.code = code; }
}

export const BACKEND_ADMITTED_KINDS = Object.freeze(['mock']);

// Deterministic interface stub. Fixed constant policy, documented here: route
// to the first non-6 candidate type in declared order, decide 0 on any found
// report and 2 when nothing was found. It exercises the interfaces, not model
// quality; every receipt produced with it is INTERFACE_TEST_ONLY.
class MockBackend {
  constructor() { this.kind = 'mock'; }
  route({ availableTypes }) {
    const types = validateTypes(availableTypes);
    const specific = types.find(t => t !== 6);
    return specific === undefined
      ? { action: 'ask', reason: 'UNRESOLVED' }
      : { action: 'select', type: specific };
  }
  decide({ found }) {
    if (typeof found !== 'boolean') throw new ModelBackendError('INVALID_INPUT', 'decide expects {found,report}');
    return { decision: found ? 0 : 2 };
  }
}

export function createModelBackend(spec = {}) {
  if (!BACKEND_ADMITTED_KINDS.includes(spec.kind)) {
    throw new ModelBackendError(
      'MODEL_BACKEND_NOT_ADMITTED',
      `kind '${spec.kind}' has no local execution admission. Real pinned-bundle execution ` +
      'requires an owner-authorized admission receipt binding the exact 16-dimension ' +
      'cumulative spent/cap ledger and a validated successor operation path ' +
      '(scope-proposal.missingAdmission[0:2]). The earlier two-stage execution attempt in ' +
      'the OpenAI environment was blocked by its safety checks and must not be retried or ' +
      'bypassed there; this local stub path exists for interface integration only.');
  }
  return new MockBackend();
}

export function validateTypes(availableTypes) {
  assert.ok(Array.isArray(availableTypes) && availableTypes.length > 0, 'availableTypes must be a non-empty array');
  const types = availableTypes.map(t => {
    assert.ok(Number.isSafeInteger(t) && t > 0, 'candidate types must be positive safe integers');
    return t;
  });
  assert.equal(new Set(types).size, types.length, 'candidate types must be distinct');
  return types;
}

export function validateRoute(route, availableTypes) {
  assert.ok(route && typeof route === 'object', 'route must be an object');
  if (route.action === 'ask') {
    assert.ok(['UNRESOLVED', 'ABSENT'].includes(route.reason), 'ask reason must be UNRESOLVED or ABSENT');
    return route;
  }
  assert.equal(route.action, 'select', "route action must be 'select' or 'ask'");
  assert.ok(Number.isSafeInteger(route.type), 'selected route type must be a safe integer');
  assert.ok(validateTypes(availableTypes).includes(route.type),
    `guard violation: selected type ${route.type} not in declared candidates [${availableTypes}]`);
  return route;
}

export function validateDecision(decision) {
  assert.ok(Number.isSafeInteger(decision) && decision >= 0 && decision <= 3,
    'typed decision must be an integer in [0,3]');
  return decision;
}
