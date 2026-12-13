// M04-L2 two-stage model loading interface. Local engineering slice only.
// Contract mirrors scope-proposal.json arms: route before retrieval, typed
// decision after consuming the actual returned report. The real pinned-bundle
// binding (typed_head 1c2ed325…, typed_lora e7c3b2c9…, evidence_lora 4bf2e741…)
// stays fail-closed until an owner-authorized admission receipt binds (i) the
// legitimate platform review/permission outcome for the operation class refused
// by the remote OpenAI environment safety system (#1857/7658393447 — that
// attempt must not be retried or bypassed) or an owner-directed bounded
// incomplete disposition, and (ii) a validated permitted execution path.
// Historical cumulative spent/cap ledger reconstruction is superseded for this
// independently permitted personal research line (#1847/7659578230): its
// unknowns are retained as facts, never zero-filled, while actual
// per-operation resource measurements across the 16 dimensions remain
// mandatory evidence. Admission basis per admission-reconciliation.json and
// owner-admission-receipt.json (identity-pinned below, 2026-12-13): admission
// additionally requires a loopback scorer endpoint served by real/model-scorer.py
// on the V100 host. This fail-closed boundary cannot be self-authorized or removed.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

export class ModelBackendError extends Error {
  constructor(code, message) { super(`${code}: ${message}`); this.code = code; }
}

export const BACKEND_ADMITTED_KINDS = Object.freeze(['mock']);

const HERE = dirname(fileURLToPath(import.meta.url));
// Owner admission identity (dh-r57-m04-l2-owner-admission/v1, issued 2026-12-13).
// The authorization is the on-disk receipt FILE, not caller-supplied objects:
// any edit to the file breaks this hash and re-closes admission; self-asserted
// receipt objects are never consulted and can never forge admission.
export const OWNER_RECEIPT_SHA256 = '5e74e7231447099c45fec4897ae62b9e479e24d8322f5fdd94c2a3fb14f00920';

function ownerReceiptFileValid() {
  try {
    const digest = createHash('sha256').update(readFileSync(join(HERE, 'owner-admission-receipt.json'))).digest('hex');
    return digest === OWNER_RECEIPT_SHA256;
  } catch { return false; }
}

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

const STANDING_ADMISSION_TEXT =
  'Real pinned-bundle execution requires the intact owner-admission receipt ' +
  '(owner-admission-receipt.json, identity-pinned in this factory) binding the ' +
  'owner-authorized successor execution path for the operation class previously ' +
  'refused by the remote OpenAI environment safety system (#1857/7658393447); ' +
  'that blocked attempt must not be retried or bypassed. The historical ' +
  '16-dimension cumulative spent/cap ledger reconstruction is superseded ' +
  '(#1847/7659578230), yet actual per-operation resource measurements across ' +
  'the 16 dimensions stay mandatory and this fail-closed boundary cannot be ' +
  'self-authorized, removed or worked around; the mock-only path exists for ' +
  'interface integration only.';

// Live pinned-bundle backend admitted by the owner receipt. Routes through the
// loopback model scorer served by real/model-scorer.py on the V100 host; the
// deterministic goal->type binding and the typed decision validation stay on
// this (Node) side. Async by nature; the frozen sync runner is untouched, the
// real runner mirrors its semantics (see real/run-two-stage-real.mjs).
class RealBackend {
  constructor(scorerUrl) {
    this.kind = 'pinned-bundle';
    this.scorerUrl = scorerUrl;
    this.stats = { routeCalls: 0, decideCalls: 0, buildLoadUnloadAttempts: 0, adapterValueSwitches: 0 };
  }
  async post(pathname, payload) {
    let res;
    try {
      res = await fetch(this.scorerUrl + pathname, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(payload),
        signal: AbortSignal.timeout(120000),
      });
    } catch (error) {
      throw new ModelBackendError('SCORER_UNAVAILABLE', String(error.message || error));
    }
    if (!res.ok) throw new ModelBackendError('SCORER_ERROR', `HTTP ${res.status}: ${(await res.text()).slice(0, 200)}`);
    return res.json();
  }
  async selectTypedAsset(asset) {
    assert.ok(['typed-head', 'typed-lora'].includes(asset), 'arm typed asset must be typed-head or typed-lora');
    const r = await this.post('/use-typed', { asset });
    assert.ok(Number.isSafeInteger(r.buildLoadUnloadAttempts), 'scorer must report buildLoadUnloadAttempts');
    this.stats.buildLoadUnloadAttempts = r.buildLoadUnloadAttempts;
    this.stats.adapterValueSwitches = Number.isSafeInteger(r.adapterValueSwitches) ? r.adapterValueSwitches : 0;
    return r;
  }
  scorerMeasurements() {
    return this.stats;
  }
  async getStats() {
    const res = await fetch(this.scorerUrl + '/stats', { signal: AbortSignal.timeout(30000) });
    if (!res.ok) throw new ModelBackendError('SCORER_ERROR', `stats HTTP ${res.status}`);
    return res.json();
  }
  async route({ request, availableTypes }) {
    assert.ok(typeof request === 'string' && request.length > 0, 'route expects a non-empty request string');
    const types = validateTypes(availableTypes);
    const r = await this.post('/route', { text: request });
    if (!Number.isSafeInteger(r.goal) || r.goal < 0 || r.goal > 6) {
      throw new ModelBackendError('SCORER_ERROR', `route goal out of range: ${JSON.stringify(r.goal)}`);
    }
    this.stats.routeCalls += 1;
    if (r.goal === 6) return { action: 'ask', reason: 'UNRESOLVED' };
    if (types.includes(r.goal)) return { action: 'select', type: r.goal };
    // The model named a concrete goal whose type is not declared: it cannot
    // name an absent operation, so the native binding asks.
    return { action: 'ask', reason: 'ABSENT' };
  }
  async decide({ found, report }) {
    if (typeof found !== 'boolean') throw new ModelBackendError('INVALID_INPUT', 'decide expects {found,report}');
    if (found === false) return { decision: 2 }; // no actual result: no basis, ask
    assert.ok(typeof report === 'string' && report.length > 0, 'decide expects the actual report text');
    const r = await this.post('/decide', { text: report });
    if (!Number.isSafeInteger(r.decision) || r.decision < 0 || r.decision > 3) {
      throw new ModelBackendError('SCORER_ERROR', `decide decision out of range: ${JSON.stringify(r.decision)}`);
    }
    this.stats.decideCalls += 1;
    return { decision: r.decision };
  }
}

export function createModelBackend(spec = {}) {
  if (spec.kind === 'mock') return new MockBackend();
  if (spec.kind === 'pinned-bundle') {
    if (!ownerReceiptFileValid()) {
      throw new ModelBackendError(
        'MODEL_BACKEND_NOT_ADMITTED',
        `pinned-bundle admission refused: owner-admission-receipt.json is missing or its ` +
        `identity does not match the factory pin (${OWNER_RECEIPT_SHA256}). ${STANDING_ADMISSION_TEXT}`);
    }
    if (typeof spec.scorerUrl !== 'string' || !/^http:\/\/127\.0\.0\.1:\d+$/.test(spec.scorerUrl)) {
      throw new ModelBackendError(
        'MODEL_BACKEND_NOT_ADMITTED',
        `pinned-bundle admission staged but no loopback scorer endpoint supplied ` +
        `(expected http://127.0.0.1:<port> served by real/model-scorer.py on the V100 host). ` +
        `Caller-supplied receipt objects are never trusted. ${STANDING_ADMISSION_TEXT}`);
    }
    return new RealBackend(spec.scorerUrl);
  }
  throw new ModelBackendError(
    'MODEL_BACKEND_NOT_ADMITTED',
    `kind '${spec.kind === undefined ? String(spec.kind) : spec.kind}' has no local execution admission. ${STANDING_ADMISSION_TEXT}`);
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
