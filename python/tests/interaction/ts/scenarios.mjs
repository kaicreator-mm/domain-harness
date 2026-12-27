/** I02 TS reference scenarios — clarification & interaction (Issue #1971).
 *
 * Families:
 *   protocol-boundary        makePrompt / readResponse / responseData direct calls: success
 *                            shapes, every rejection branch and snapshot edge cases.
 *   clarification-fields     buildClarification / ClarificationElement.prepare: adjudication
 *                            order, failure reasons, prefill projection, candidate binding.
 *   clarification-validate   mapClarificationResponse: current-prompt identity, records
 *                            validity, bindings and value mapping.
 *   interaction-submit       InteractionElement end to end: submit validation, one-shot
 *                            processing, cancel, notification and budget paths.
 *   interactive-recognition  runInteractiveRecognitionHandling and attached runIn: bound
 *                            clarification delivery, non-complete passthrough, unjoined work.
 *
 * Every case returns a plain-data projection. Published interaction intentIds are renamed in
 * first-seen order through the fake-ids double so records are byte-stable across processes.
 */

import { encode as E } from '../../../validation/oracle/ts/tagged.mjs';

const ok = (value) => ({ status: 'COMPLETE', value });
const domainStop = (status, code) => ({ status, reason: { code, message: code } });
const RESPONSE_KEYS = ['intentId', 'revision', 'decisionKey', 'action', 'values', 'text'];
const ID_SEQUENCE = Array.from({ length: 12 }, (_, i) => `intent-${i + 1}`);
const BOUND_CURRENT = { scope: 'tenant-a', revision: 'r1' };

async function drain(turns) {
  for (let i = 0; i < turns; i += 1) await Promise.resolve();
}

function makeGate() {
  let release;
  const promise = new Promise((resolve) => { release = resolve; });
  return { promise, release };
}

/** Deep plain-data clone; frozen and null-prototype objects become plain JSON data. */
function cloneData(value) {
  if (value === null || typeof value !== 'object') return value;
  if (Array.isArray(value)) return value.map(cloneData);
  const out = {};
  for (const [key, item] of Object.entries(value)) out[key] = item === undefined ? null : cloneData(item);
  return out;
}

const isResponseValue = (value) => value !== null && typeof value === 'object'
  && Object.hasOwn(value, 'intentId') && Object.hasOwn(value, 'action');

/** End-to-end families: family-level doubles (built-ins only). */
const runnerDoubles = {
  ids: { name: 'fake-ids', sequence: ID_SEQUENCE },
  fx: { name: 'effect-counter' },
};

function intentNamer(ctx) {
  const seen = new Map();
  return (id) => {
    if (!seen.has(id)) seen.set(id, ctx.doubles.ids.next());
    return seen.get(id);
  };
}

function projectResponse(response, nameIntent) {
  const out = {};
  for (const key of RESPONSE_KEYS) {
    if (!Object.hasOwn(response, key)) continue;
    if (key === 'intentId') out.intentId = nameIntent(response.intentId);
    else if (key === 'values') {
      const values = {};
      for (const [name, item] of Object.entries(response.values)) values[name] = item === undefined ? null : cloneData(item);
      out.values = values;
    } else out[key] = response[key];
  }
  return out;
}

/** Compact prompt projection: identity/revision/decided keys plus which fields carry prefill. */
function projectPrompt(prompt, nameIntent) {
  const out = {
    intentId: nameIntent(prompt.intentId), revision: prompt.revision, decisionKey: prompt.decisionKey,
    title: prompt.title, actions: [...prompt.actions],
    fields: prompt.fields.map((field) => {
      const slim = { id: field.id };
      if (field.prefill !== undefined) slim.prefill = { value: field.prefill.value, source: field.prefill.source };
      return slim;
    }),
  };
  if (prompt.description !== undefined) out.description = prompt.description;
  return out;
}

function projectClarification(mapped) {
  if (mapped.status === 'values') {
    return { status: 'values', action: mapped.action, values: mapped.values.map((item) => ({ key: item.key, origin: item.origin, value: item.value === undefined ? null : item.value })) };
  }
  return { status: mapped.status, action: mapped.action };
}

function projectEvent(event, nameIntent) {
  const out = { kind: event.kind };
  if (event.kind === 'response') out.response = projectResponse(event.response, nameIntent);
  out.records = event.records.map((record) => ({ valid: record.valid, response: projectResponse(record.response, nameIntent) }));
  if (event.clarification !== undefined) out.clarification = projectClarification(event.clarification);
  return out;
}

function projectOutcome(result, nameIntent) {
  if (result.status === 'COMPLETE') {
    const value = isResponseValue(result.value) ? projectResponse(result.value, nameIntent) : cloneData(result.value);
    return { status: 'COMPLETE', value: value === undefined ? null : value };
  }
  return { status: result.status, reason: { code: result.reason.code, message: result.reason.message } };
}

function projectPreparation(result) {
  const out = cloneData(result);
  out.frozen = Object.isFrozen(result);
  if (result.status === 'prompt') {
    out.frozenPrompt = Object.isFrozen(result.prompt);
    out.frozenBindings = Object.isFrozen(result.bindings);
  }
  return out;
}

// ---------------------------------------------------------------- shared plan fixtures

const clarifyPrompt = {
  decisionKey: 'goal', title: 'Choose goal', actions: ['submit', 'revise', 'text', 'no-fit', 'reject', 'cancel'],
  fields: [{ id: 'mode', kind: 'choice', label: 'Mode', required: true, completeness: 'complete',
    options: [{ id: 'current', label: 'Current' }, { id: 'scenario', label: 'Scenario', recommended: true, reason: 'Compare' }] }],
};
const followPrompt = {
  decisionKey: 'calendar', title: 'Calendar', actions: ['submit', 'revise'],
  fields: [{ id: 'slot', kind: 'number', label: 'Slot', required: true, min: 1, max: 4 }],
};
const numberPrompt = (key) => ({ decisionKey: 'x', title: key, actions: ['submit'], fields: [{ id: 'x', kind: 'number', label: key, required: true }] });

/** Missing-evidence bound preparation inputs for one evidence key. */
function boundInputs(evidenceKey, optionIds, actions = ['submit']) {
  return {
    evidence: { complete: true, items: [{ key: evidenceKey, status: 'missing', reason: 'NO_OBSERVATION', evidence: [], proposals: [] }] },
    selection: { complete: true, rows: [{ key: 'choose', disposition: 'eligible', reason: 'NEEDS_DECISION', blockedBy: [] }], status: 'next', key: 'choose' },
    template: { decisionKey: 'choose', title: 'Choose', actions },
    fields: [{ field: { kind: 'choice', id: 'answer', label: 'Answer', required: true, options: [], completeness: 'incomplete' },
      evidenceKey, applicable: 'yes', confirmation: 'user',
      candidates: { current: BOUND_CURRENT, result: { status: 'available', complete: true, scope: 'tenant-a', revision: 'r1',
        options: optionIds.map((id) => ({ id, label: `Option ${id}` })), comparison: [] } } }],
  };
}

// ---------------------------------------------------------------- decide / notify / handle interpreters

function makeDecide(api, plan, nameIntent, probe) {
  let index = 0;
  return (state, event) => {
    probe.effects('decide');
    probe.events.push(projectEvent(event, nameIntent));
    const step = plan.decide[index];
    index += 1;
    if (step === undefined) throw new Error('PLAN decide exhausted');
    if (step.op === 'ready') {
      return step.invalidate === undefined
        ? ok({ kind: 'ready', intent: step.intent })
        : ok({ kind: 'ready', intent: step.intent, invalidate: step.invalidate });
    }
    if (step.op === 'clarify-prompt') return ok({ kind: 'clarify', state: step.state, prompt: step.prompt });
    if (step.op === 'clarify-bound') {
      const prepared = api.ClarificationElement.prepare(step.evidence, step.selection, step.template, step.fields);
      if (prepared.status !== 'prompt') throw new Error(`PLAN prepare ${prepared.status}`);
      probe.effects('prepare');
      return ok({ kind: 'clarify', state: step.state, clarification: prepared.clarification });
    }
    if (step.op === 'invalid-both') {
      const prepared = api.ClarificationElement.prepare(step.evidence, step.selection, step.template, step.fields);
      if (prepared.status !== 'prompt') throw new Error(`PLAN prepare ${prepared.status}`);
      return ok({ kind: 'clarify', state: step.state, prompt: step.prompt, clarification: prepared.clarification });
    }
    if (step.op === 'invalid-none') return ok({ kind: 'clarify', state: step.state, clarification: undefined });
    if (step.op === 'invalid-prompt-undefined') return ok({ kind: 'clarify', state: step.state, prompt: undefined });
    if (step.op === 'invalid-forged') {
      const forged = Object.create(api.ClarificationElement.prototype);
      return ok({ kind: 'clarify', state: step.state, clarification: forged });
    }
    if (step.op === 'outcome') return step.outcome;
    if (step.op === 'throw') throw new Error(step.message);
    throw new Error(`PLAN unknown decide op ${step.op}`);
  };
}

function respond(rule, element, prompt, probe) {
  if (!rule || rule.type === 'none') return;
  const envelope = { intentId: prompt.intentId, revision: prompt.revision, decisionKey: prompt.decisionKey };
  const record = (result) => {
    probe.effects('submit');
    probe.submits.push(result.accepted ? { accepted: true } : { accepted: false, code: result.code });
  };
  const submit = (raw) => { probe.lastRaw = raw; record(element.submit(raw)); };
  if (rule.type === 'submit') { submit({ ...envelope, action: 'submit', values: { ...rule.values } }); return; }
  if (rule.type === 'submit-twice') {
    submit({ ...envelope, action: 'submit', values: { ...rule.values } });
    submit({ ...envelope, action: 'submit', values: { ...rule.values } });
    return;
  }
  if (rule.type === 'submit-then-cancel') {
    submit({ ...envelope, action: 'submit', values: { ...rule.values } });
    element.cancel();
    return;
  }
  if (rule.type === 'submit-wrong-intent') {
    submit({ ...envelope, intentId: 'other-intent', action: 'submit', values: { ...rule.values } });
    submit({ ...envelope, action: 'submit', values: { ...rule.values } });
    return;
  }
  if (rule.type === 'submit-bad-value') {
    submit({ ...envelope, action: 'submit', values: { ...rule.bad } });
    submit({ ...envelope, action: 'submit', values: { ...rule.values } });
    return;
  }
  if (rule.type === 'submit-missing-values') {
    submit({ ...envelope, action: 'submit', values: {} });
    submit({ ...envelope, action: 'submit', values: { ...rule.values } });
    return;
  }
  if (rule.type === 'submit-stale-then-submit') {
    const stale = probe.rawPrompts[rule.staleIndex];
    submit({ intentId: stale.intentId, revision: stale.revision, decisionKey: stale.decisionKey, action: 'submit', values: { ...rule.values } });
    submit({ ...envelope, action: 'submit', values: { ...rule.values } });
    return;
  }
  if (rule.type === 'action') {
    submit(rule.text !== undefined ? { ...envelope, action: rule.action, text: rule.text } : { ...envelope, action: rule.action });
    return;
  }
  throw new Error(`PLAN unknown respond type ${rule.type}`);
}

function makeNotify(plan, elementOf, nameIntent, probe, holder) {
  let index = 0;
  return (prompt, actual) => {
    if (actual !== elementOf()) throw new Error('PLAN onPrompt interaction mismatch');
    probe.effects('notify');
    probe.rawPrompts.push(prompt);
    probe.prompts.push(projectPrompt(prompt, nameIntent));
    const now = elementOf().current();
    probe.currents.push(now === undefined ? null : projectPrompt(now, nameIntent));
    const rule = (plan.notifyOverrides && plan.notifyOverrides[index]) || plan.notify;
    index += 1;
    respond(rule, elementOf(), prompt, probe);
    const mode = plan.notifyMode ?? 'ok';
    if (mode === 'throw') throw new Error(plan.notifyMessage ?? 'notification failure');
    if (mode === 'async-reject') return Promise.reject(new Error(plan.notifyMessage ?? 'notification failure'));
    if (mode === 'return-value') return 42;
    if (mode === 'self') return holder.promise;
    if (mode === 'then-getter') return { get then() { throw new Error(plan.notifyMessage ?? 'notification failure'); } };
    return undefined;
  };
}

function makeHandle(api, plan, element, nameIntent, probe) {
  const spec = plan.handle;
  if (spec === undefined) return undefined;
  return (intent, scope) => {
    probe.effects('handle');
    if (spec.op === 'ok') return ok(spec.value);
    if (spec.op === 'outcome') return spec.outcome;
    if (spec.op === 'throw') throw new Error(spec.message);
    if (spec.op === 'resolve-again') {
      return (async () => {
        const again = await scope.resolve(0, makeDecide(api, spec, nameIntent, probe));
        if (again.status !== 'COMPLETE') return again;
        return scope.step(() => ok({ receipt: spec.receipt, next: again.value }));
      })();
    }
    if (spec.op === 'resolve-plain') {
      return (async () => {
        const again = await scope.resolve(intent, (value, _event, root) => {
          probe.effects('legacy-decide');
          if (scope.signal === spec.signalHolder.signal) probe.effects('signal-shared');
          if (root !== scope.root) probe.effects('root-mismatch');
          return ok({ kind: 'ready', intent: value + 1 });
        });
        if (again.status !== 'COMPLETE') return again;
        return scope.step(() => ok(again.value));
      })();
    }
    if (spec.op === 'cancel-then-step') {
      return (async () => {
        element.cancel();
        const denied = await scope.step(() => { probe.effects('inner-step'); return ok(1); });
        probe.extra.push(projectOutcome(denied, nameIntent));
        return spec.receipt;
      })();
    }
    throw new Error(`PLAN unknown handle op ${spec.op}`);
  };
}

async function runSteps(steps, element, probe, ctx, holder) {
  for (const step of steps) {
    if (step.op === 'drain') { await drain(step.turns ?? 8); continue; }
    if (step.op === 'wait-effect') {
      for (let i = 0; i < 60; i += 1) {
        if ((ctx.effects.get(step.name) ?? 0) > 0) break;
        await Promise.resolve();
      }
      await drain(step.turns ?? 2);
      continue;
    }
    if (step.op === 'cancel') { element.cancel(); await drain(step.turns ?? 4); continue; }
    if (step.op === 'current') {
      const now = element.current();
      probe.currents.push(now === undefined ? null : projectPrompt(now, holder.nameIntent));
      continue;
    }
    if (step.op === 'fx') { probe.effects(step.name); continue; }
    if (step.op === 'release-gate') { holder.gate.release(); await drain(step.turns ?? 4); continue; }
    if (step.op === 'abort-controller') { holder.controller.abort(); await drain(step.turns ?? 4); continue; }
    if (step.op === 'submit-current' || step.op === 'submit-prompt-index') {
      const source = step.op === 'submit-current' ? element.current() : probe.rawPrompts[step.index];
      const raw = source === undefined
        ? { intentId: 'none', revision: 0, decisionKey: 'none', action: 'submit', values: {} }
        : { intentId: source.intentId, revision: source.revision, decisionKey: source.decisionKey,
            action: step.action ?? 'submit', ...(step.text !== undefined ? { text: step.text } : { values: { ...(step.values ?? {}) } }) };
      probe.effects('submit');
      const result = element.submit(raw);
      probe.submits.push(result.accepted ? { accepted: true } : { accepted: false, code: result.code });
      await drain(step.turns ?? 8);
      continue;
    }
    if (step.op === 'resubmit-last') {
      probe.effects('submit');
      const result = element.submit(probe.lastRaw);
      probe.submits.push(result.accepted ? { accepted: true } : { accepted: false, code: result.code });
      await drain(step.turns ?? 8);
      continue;
    }
    throw new Error(`PLAN unknown step op ${step.op}`);
  }
}

async function finishRun(api, plan, probe, holder, savedScope, decideFn) {
  await runSteps(plan.post ?? [], holder.element, probe, holder.ctx, holder);
  if (plan.savedStep && savedScope !== undefined) {
    const result = await savedScope.step(() => ok(1));
    probe.saved.push(projectOutcome(result, holder.nameIntent));
  }
  if (plan.savedResolve && savedScope !== undefined) {
    const result = await savedScope.resolve(0, decideFn);
    probe.saved.push(projectOutcome(result, holder.nameIntent));
  }
  if (plan.secondRun !== undefined) {
    const result = await holder.element.run(plan.secondRun.limits, (scope) => scope.resolve(0, makeDecide(api, plan.secondRun, holder.nameIntent, probe)));
    probe.second = projectOutcome(result, holder.nameIntent);
  }
}

function projection(probe, result, nameIntent) {
  return {
    outcome: projectOutcome(result, nameIntent),
    prompts: probe.prompts,
    events: probe.events,
    submits: probe.submits,
    currents: probe.currents,
    ...(probe.saved.length ? { saved: probe.saved } : {}),
    ...(probe.second !== undefined ? { second: probe.second } : {}),
    ...(probe.extra.length ? { extra: probe.extra } : {}),
  };
}

async function runInteractionCase(api, plan, ctx) {
  const nameIntent = intentNamer(ctx);
  const probe = { prompts: [], events: [], submits: [], currents: [], saved: [], extra: [], rawPrompts: [], lastRaw: undefined, effects: (name) => ctx.doubles.fx.effect(name) };
  const holder = { nameIntent, ctx, gate: plan.gate ? makeGate() : undefined, controller: plan.abortSignal ? new AbortController() : undefined };
  let element;
  element = new api.InteractionElement({ onPrompt: makeNotify(plan, () => element, nameIntent, probe, holder) });
  holder.element = element;
  if (plan.preCancelled) element.cancel();
  const baseDecide = makeDecide(api, plan, nameIntent, probe);
  const decideFn = plan.gate && plan.gateDecide === true
    ? async (state, event) => { await holder.gate.promise; return baseDecide(state, event); }
    : baseDecide;
  const handleFn = makeHandle(api, plan, element, nameIntent, probe);
  const savedScopeHolder = {};
  let runPromise;
  if (plan.exec === 'runIn') {
    const control = {
      limits: { maxWork: 2000000, maxEvents: 50, maxActiveScopes: 8, maxNoProgress: 5, maxActiveMs: 10000, maxSettlementMs: 1000 },
      knowledge: { maxItems: 0, current: () => ({ epoch: plan.epoch ?? 1, context: { scope: 'root', revisions: new Map() } }), equal: Object.is },
      current: () => true,
    };
    if (holder.controller !== undefined) control.signal = holder.controller.signal;
    const completion = { goal: 'interaction-reference', requiredKnowledge: [], terminalReads: 0, validate: () => ok(undefined) };
    const session = new api.StandardWorkflowSession(plan.limits, control);
    runPromise = session.run(async (root) => {
      const attached = await element.runIn(root, async (scope) => {
        savedScopeHolder.scope = scope;
        const recognized = await scope.resolve(plan.initial ?? 0, decideFn);
        if (recognized.status !== 'COMPLETE') return recognized;
        return scope.step(() => handleFn(recognized.value, scope));
      });
      for (const op of plan.afterAttach ?? []) {
        if (op === 'invoke-closed') {
          const late = await savedScopeHolder.scope.root.invoke(() => 'late');
          probe.extra.push(projectOutcome(late, nameIntent));
        }
        if (op === 'invoke-ok') {
          const late = await root.invoke(() => 9);
          probe.extra.push(projectOutcome(late, nameIntent));
        }
      }
      return attached;
    }, completion);
  } else if (plan.exec === 'runIn-unmanaged') {
    const session = new api.StandardWorkflowSession(plan.limits);
    runPromise = session.run((root) => element.runIn(root, async (scope) => {
      savedScopeHolder.scope = scope;
      const recognized = await scope.resolve(plan.initial ?? 0, decideFn);
      if (recognized.status !== 'COMPLETE') return recognized;
      return scope.step(() => handleFn(recognized.value, scope));
    }));
  } else {
    runPromise = element.run(plan.limits, async (scope) => {
      savedScopeHolder.scope = scope;
      if (plan.parallelResolve === true) {
        void scope.resolve(0, decideFn);
        const denied = await scope.resolve(0, decideFn);
        probe.extra.push(projectOutcome(denied, nameIntent));
        return denied;
      }
      if (plan.gate && plan.gateStep === true) {
        const result = await scope.step(async () => {
          probe.effects('step-entered');
          await holder.gate.promise;
          return plan.stepOutcome;
        });
        const denied = await scope.step(() => { probe.effects('inner-step'); return ok(1); });
        probe.extra.push(projectOutcome(denied, nameIntent));
        return result;
      }
      const recognized = await scope.resolve(plan.initial ?? 0, decideFn);
      if (recognized.status !== 'COMPLETE') return recognized;
      if (plan.secondResolve !== undefined) {
        const again = await scope.resolve(0, makeDecide(api, plan.secondResolve, nameIntent, probe));
        if (again.status !== 'COMPLETE') return again;
        return scope.step(() => handleFn(again.value, scope));
      }
      return scope.step(() => handleFn(recognized.value, scope));
    });
  }
  holder.promise = runPromise;
  await drain(plan.startDrain ?? 8);
  await runSteps(plan.outer ?? [], element, probe, ctx, holder);
  const result = await runPromise;
  await finishRun(api, { ...plan, post: plan.postAfterSettle ?? [] }, probe, holder, savedScopeHolder.scope, decideFn);
  return projection(probe, result, nameIntent);
}

async function runRecognitionCase(api, plan, ctx) {
  if (plan.exec === 'runIn' || plan.exec === 'runIn-unmanaged') return runInteractionCase(api, plan, ctx);
  const nameIntent = intentNamer(ctx);
  const probe = { prompts: [], events: [], submits: [], currents: [], saved: [], extra: [], rawPrompts: [], lastRaw: undefined, effects: (name) => ctx.doubles.fx.effect(name) };
  const holder = { nameIntent, ctx };
  let element;
  element = new api.InteractionElement({ onPrompt: makeNotify(plan, () => element, nameIntent, probe, holder) });
  holder.element = element;
  const decideFn = makeDecide(api, plan, nameIntent, probe);
  const handleFn = makeHandle(api, plan, element, nameIntent, probe);
  let decideWithSignal = decideFn;
  if (plan.signalHolder === true) {
    plan.handle.signalHolder = holder.signalHolder = { signal: undefined };
    decideWithSignal = (state, event, root, signal) => {
      holder.signalHolder.signal = signal;
      return decideFn(state, event, root, signal);
    };
  }
  let result;
  let runPromise;
  if (plan.tamperBindings === true) {
    const original = api.ClarificationElement[api.clarificationData];
    api.ClarificationElement[api.clarificationData] = (value) => ({ ...original(value), bindings: [] });
    try {
      runPromise = api.runInteractiveRecognitionHandling(element, plan.limits, plan.initial ?? 0, decideWithSignal, handleFn);
      holder.promise = runPromise;
      await drain(plan.startDrain ?? 8);
      await runSteps(plan.outer ?? [], element, probe, ctx, holder);
      result = await runPromise;
    } finally {
      api.ClarificationElement[api.clarificationData] = original;
    }
  } else {
    runPromise = api.runInteractiveRecognitionHandling(element, plan.limits, plan.initial ?? 0, decideWithSignal, handleFn);
    holder.promise = runPromise;
    await drain(plan.startDrain ?? 8);
    await runSteps(plan.outer ?? [], element, probe, ctx, holder);
    result = await runPromise;
  }
  await finishRun(api, { ...plan, post: plan.postAfterSettle ?? [] }, probe, holder, undefined, decideFn);
  if (plan.secondInteraction !== undefined) {
    const second = new api.InteractionElement({ onPrompt: () => undefined });
    const secondDecide = makeDecide(api, plan.secondInteraction, nameIntent, probe);
    const secondResult = await api.runInteractiveRecognitionHandling(second, plan.secondInteraction.limits, plan.secondInteraction.initial ?? 0, secondDecide, (intent) => ok(intent));
    probe.second = projectOutcome(secondResult, nameIntent);
  }
  return projection(probe, result, nameIntent);
}

// ---------------------------------------------------------------- family: protocol-boundary

const P = 'protocol-boundary';
const promptCase = (name, spec, intentId, revision) => ({
  case: `${P}/${name}`,
  input: [E(spec), E(intentId), E(revision)],
  run: (api, [spec2, intent, rev]) => {
    const prompt = api.makePrompt(spec2, intent, rev);
    return { prompt: cloneData(prompt), keyOrder: Object.keys(prompt), frozen: Object.isFrozen(prompt) };
  },
});
const promptThrowCase = (name, spec, intentId, revision) => ({
  case: `${P}/${name}`,
  input: [E(spec), E(intentId), E(revision)],
  run: (api, [spec2, intent, rev]) => api.makePrompt(spec2, intent, rev),
});
const promptThrowCodeCase = (name, build) => ({
  case: `${P}/${name}`,
  input: [],
  run: (api) => api.makePrompt(build(), 'intent-1', 1),
});
const baseSpec = () => ({ decisionKey: 'goal', title: 'Choose', actions: ['submit'], fields: [{ id: 'name', kind: 'string', label: 'Name', required: true }] });
const choiceSpec = () => ({
  decisionKey: 'goal', title: 'Choose', description: 'Pick one', actions: ['submit', 'reject'],
  fields: [{ id: 'mode', kind: 'choice', label: 'Mode', required: true, completeness: 'complete',
    options: [{ id: 'current', label: 'Current', recommended: true, reason: 'Prefer', scope: 'tenant' }, { id: 'other', label: 'Other' }],
    comparison: [{ label: 'Scope', cells: { current: 'live', other: 'plan' } }],
    prefill: { value: 'current', source: 'default' } }],
});

const readCase = (name, response, spec) => ({
  case: `${P}/${name}`,
  input: [E(response), E(spec)],
  run: (api, [raw, spec2]) => api.readResponse(raw, api.makePrompt(spec2, 'intent-1', 2)),
});
const stringSpec = () => ({
  decisionKey: 'fields', title: 'Fields', actions: ['submit', 'revise', 'text', 'no-fit'],
  fields: [{ id: 'text', kind: 'text', label: 'Text', required: true, minLength: 2, maxLength: 4 },
    { id: 'file', kind: 'file', label: 'File', required: true },
    { id: 'flag', kind: 'boolean', label: 'Flag', required: true },
    { id: 'count', kind: 'number', label: 'Count', required: true, min: 1, max: 4 },
    { id: 'single', kind: 'choice', label: 'Single', required: true, completeness: 'complete', options: [{ id: 'a', label: 'A' }, { id: 'b', label: 'B' }] },
    { id: 'multi', kind: 'multi-choice', label: 'Multi', required: true, completeness: 'incomplete', options: [{ id: 'a', label: 'A' }, { id: 'b', label: 'B' }] },
    { id: 'free', kind: 'string', label: 'Free' }],
});
const emojiSpec = (minLength, maxLength) => ({
  decisionKey: 'fields', title: 'Fields', actions: ['submit'],
  fields: [{ id: 'emoji', kind: 'string', label: 'Emoji', required: true, minLength, maxLength }],
});
const exitSpec = () => ({ decisionKey: 'fields', title: 'F', actions: ['submit', 'reject', 'cancel'], fields: [] });
const envelopeOf = (intentId, revision, decisionKey) => ({ intentId, revision, decisionKey });
const fullValid = () => ({ text: 'ab', file: 'file-1', flag: false, count: 3, single: 'a', multi: ['a', 'b'], free: 'anything' });

const dataCase = (name, raw) => ({
  case: `${P}/${name}`,
  input: [E(raw)],
  run: (api, [value]) => api.responseData(value),
});
const dataThrowCodeCase = (name, build) => ({
  case: `${P}/${name}`,
  input: [],
  run: (api) => api.responseData(build()),
});

const protocolCases = [
  promptCase('make-prompt-minimal', baseSpec(), 'intent-1', 3),
  promptCase('make-prompt-choice-comparison-prefill', choiceSpec(), 'intent-a', 0),
  promptCase('make-prompt-empty-fields', { decisionKey: 'goal', title: 'T', actions: ['submit', 'cancel'], fields: [] }, 'intent-1', 1),
  promptCase('make-prompt-items-exact-256', {
    decisionKey: 'goal', title: 'T', actions: ['submit'],
    fields: [{ id: 'pick', kind: 'choice', label: 'Pick', completeness: 'complete', options: Array.from({ length: 255 }, (_, i) => ({ id: `c${i}`, label: `C${i}` })) }],
  }, 'intent-1', 1),
  promptThrowCase('make-prompt-items-over-256', {
    decisionKey: 'goal', title: 'T', actions: ['submit'],
    fields: [{ id: 'x', kind: 'boolean', label: 'X' }, { id: 'pick', kind: 'choice', label: 'Pick', completeness: 'complete', options: Array.from({ length: 255 }, (_, i) => ({ id: `c${i}`, label: `C${i}` })) }],
  }, 'intent-1', 1),
  promptThrowCase('make-prompt-duplicate-field-id', { ...baseSpec(), fields: [{ id: 'name', kind: 'string', label: 'A' }, { id: 'name', kind: 'string', label: 'B' }] }, 'i', 1),
  promptThrowCase('make-prompt-duplicate-option-id', {
    decisionKey: 'goal', title: 'T', actions: ['submit'],
    fields: [{ id: 'x', kind: 'choice', label: 'X', completeness: 'complete', options: [{ id: 'a', label: 'A' }, { id: 'a', label: 'B' }] }],
  }, 'i', 1),
  promptThrowCase('make-prompt-required-choice-zero-options-submit-only', {
    decisionKey: 'goal', title: 'T', actions: ['submit'],
    fields: [{ id: 'x', kind: 'choice', label: 'X', required: true, completeness: 'complete', options: [] }],
  }, 'i', 1),
  promptCase('make-prompt-required-choice-zero-options-with-reject', {
    decisionKey: 'goal', title: 'T', actions: ['submit', 'reject'],
    fields: [{ id: 'x', kind: 'choice', label: 'X', required: true, completeness: 'complete', options: [] }],
  }, 'i', 1),
  promptThrowCase('make-prompt-required-file-zero-maxlength-submit-only', {
    decisionKey: 'goal', title: 'T', actions: ['submit'],
    fields: [{ id: 'x', kind: 'file', label: 'X', required: true, maxLength: 0 }],
  }, 'i', 1),
  promptThrowCase('make-prompt-minlength-over-maxlength', {
    decisionKey: 'goal', title: 'T', actions: ['submit'],
    fields: [{ id: 'x', kind: 'string', label: 'X', minLength: 5, maxLength: 2 }],
  }, 'i', 1),
  promptThrowCase('make-prompt-number-min-over-max', {
    decisionKey: 'goal', title: 'T', actions: ['submit'],
    fields: [{ id: 'x', kind: 'number', label: 'X', min: 5, max: 1 }],
  }, 'i', 1),
  promptThrowCase('make-prompt-unknown-field-kind', {
    decisionKey: 'goal', title: 'T', actions: ['submit'],
    fields: [{ id: 'x', kind: 'float', label: 'X' }],
  }, 'i', 1),
  promptThrowCase('make-prompt-spec-extra-key', { ...baseSpec(), extra: true }, 'i', 1),
  promptThrowCase('make-prompt-field-extra-key', { ...baseSpec(), fields: [{ id: 'x', kind: 'boolean', label: 'X', junk: 1 }] }, 'i', 1),
  promptThrowCase('make-prompt-option-extra-key', {
    decisionKey: 'goal', title: 'T', actions: ['submit'],
    fields: [{ id: 'x', kind: 'choice', label: 'X', completeness: 'complete', options: [{ id: 'a', label: 'A', junk: 1 }] }],
  }, 'i', 1),
  promptThrowCase('make-prompt-blank-title', { decisionKey: 'goal', title: '   ', actions: ['submit'], fields: [] }, 'i', 1),
  promptThrowCase('make-prompt-decision-key-not-opaque', { decisionKey: 'a/b', title: 'T', actions: ['submit'], fields: [] }, 'i', 1),
  promptThrowCase('make-prompt-decision-key-reserved-word', { decisionKey: 'constructor', title: 'T', actions: ['submit'], fields: [] }, 'i', 1),
  promptThrowCase('make-prompt-duplicate-actions', { decisionKey: 'goal', title: 'T', actions: ['submit', 'submit'], fields: [] }, 'i', 1),
  promptThrowCase('make-prompt-unknown-action', { decisionKey: 'goal', title: 'T', actions: ['submit', 'boom'], fields: [] }, 'i', 1),
  promptThrowCase('make-prompt-prefill-value-mismatch', {
    decisionKey: 'goal', title: 'T', actions: ['submit'],
    fields: [{ id: 'x', kind: 'number', label: 'X', prefill: { value: 'text', source: 's' } }],
  }, 'i', 1),
  promptThrowCase('make-prompt-prefill-blank-source', {
    decisionKey: 'goal', title: 'T', actions: ['submit'],
    fields: [{ id: 'x', kind: 'number', label: 'X', prefill: { value: 1, source: '  ' } }],
  }, 'i', 1),
  promptThrowCase('make-prompt-non-finite-min', {
    decisionKey: 'goal', title: 'T', actions: ['submit'],
    fields: [{ id: 'x', kind: 'number', label: 'X', min: Number.NaN }],
  }, 'i', 1),
  promptThrowCase('make-prompt-negative-minlength', {
    decisionKey: 'goal', title: 'T', actions: ['submit'],
    fields: [{ id: 'x', kind: 'string', label: 'X', minLength: -1 }],
  }, 'i', 1),
  promptThrowCase('make-prompt-comparison-unknown-cell-key', {
    decisionKey: 'goal', title: 'T', actions: ['submit'],
    fields: [{ id: 'x', kind: 'choice', label: 'X', completeness: 'complete', options: [{ id: 'a', label: 'A' }], comparison: [{ label: 'L', cells: { nope: 'v' } }] }],
  }, 'i', 1),
  promptThrowCodeCase('make-prompt-oversize-title', () => ({ decisionKey: 'goal', title: 'x'.repeat(70000), actions: ['submit'], fields: [] })),
  promptThrowCase('make-prompt-non-string-field', { decisionKey: 'goal', title: 'T', actions: ['submit'], fields: [{ id: 'x', kind: 'boolean', label: 'X' }, 'junk'] }, 'i', 1),
  promptThrowCase('make-prompt-title-bom-only-blank', { decisionKey: 'goal', title: '\uFEFF', actions: ['submit'], fields: [] }, 'i', 1),
  promptCase('make-prompt-title-nel-only-non-blank', { decisionKey: 'goal', title: '\u0085', actions: ['submit'], fields: [] }, 'i', 1),
  promptCase('make-prompt-title-separator-only-non-blank', { decisionKey: 'goal', title: '\u001C', actions: ['submit'], fields: [] }, 'i', 1),

  readCase('read-response-submit-valid', { ...envelopeOf('intent-1', 2, 'fields'), action: 'submit', values: fullValid() }, stringSpec()),
  readCase('read-response-revise-values', { ...envelopeOf('intent-1', 2, 'fields'), action: 'revise', values: { free: 'fix' } }, stringSpec()),
  readCase('read-response-revise-text', { ...envelopeOf('intent-1', 2, 'fields'), action: 'revise', text: 'Change goal' }, stringSpec()),
  readCase('read-response-text-action', { ...envelopeOf('intent-1', 2, 'fields'), action: 'text', text: 'words' }, stringSpec()),
  readCase('read-response-no-fit-minimal', { ...envelopeOf('intent-1', 2, 'fields'), action: 'no-fit' }, stringSpec()),
  readCase('read-response-number-bounds-ok', { ...envelopeOf('intent-1', 2, 'fields'), action: 'revise', values: { count: 4 } }, stringSpec()),
  readCase('read-response-reject-action', { ...envelopeOf('intent-1', 2, 'fields'), action: 'reject' }, exitSpec()),
  readCase('read-response-cancel-action', { ...envelopeOf('intent-1', 2, 'fields'), action: 'cancel' }, exitSpec()),
  readCase('read-response-revise-empty-values', { ...envelopeOf('intent-1', 2, 'fields'), action: 'revise', values: {} }, stringSpec()),
  readCase('read-response-revise-values-and-text', { ...envelopeOf('intent-1', 2, 'fields'), action: 'revise', values: { free: 'x' }, text: 'extra' }, stringSpec()),
  readCase('read-response-submit-with-text-key', { ...envelopeOf('intent-1', 2, 'fields'), action: 'submit', values: fullValid(), text: 'extra' }, stringSpec()),
  readCase('read-response-no-fit-with-values', { ...envelopeOf('intent-1', 2, 'fields'), action: 'no-fit', values: { free: 'x' } }, stringSpec()),
  readCase('read-response-extra-root-key', { ...envelopeOf('intent-1', 2, 'fields'), action: 'no-fit', junk: 1 }, stringSpec()),
  readCase('read-response-wrong-intent', { ...envelopeOf('other', 2, 'fields'), action: 'no-fit' }, stringSpec()),
  readCase('read-response-wrong-revision', { ...envelopeOf('intent-1', 1, 'fields'), action: 'no-fit' }, stringSpec()),
  readCase('read-response-wrong-decision-key', { ...envelopeOf('intent-1', 2, 'other'), action: 'no-fit' }, stringSpec()),
  readCase('read-response-action-not-listed', { ...envelopeOf('intent-1', 2, 'fields'), action: 'cancel' }, { decisionKey: 'fields', title: 'Fields', actions: ['submit'], fields: [{ id: 'free', kind: 'string', label: 'Free' }] }),
  readCase('read-response-submit-missing-required', { ...envelopeOf('intent-1', 2, 'fields'), action: 'submit', values: { text: 'ab' } }, stringSpec()),
  readCase('read-response-submit-unknown-value-key', { ...envelopeOf('intent-1', 2, 'fields'), action: 'submit', values: { ...fullValid(), unknown: 'x' } }, stringSpec()),
  readCase('read-response-value-type-mismatch', { ...envelopeOf('intent-1', 2, 'fields'), action: 'submit', values: { ...fullValid(), count: '3' } }, stringSpec()),
  readCase('read-response-string-too-short', { ...envelopeOf('intent-1', 2, 'fields'), action: 'submit', values: { ...fullValid(), text: 'a' } }, stringSpec()),
  readCase('read-response-string-too-long', { ...envelopeOf('intent-1', 2, 'fields'), action: 'submit', values: { ...fullValid(), text: 'abcde' } }, stringSpec()),
  readCase('read-response-file-empty', { ...envelopeOf('intent-1', 2, 'fields'), action: 'submit', values: { ...fullValid(), file: '' } }, stringSpec()),
  readCase('read-response-boolean-number', { ...envelopeOf('intent-1', 2, 'fields'), action: 'submit', values: { ...fullValid(), flag: 0 } }, stringSpec()),
  readCase('read-response-number-out-of-range', { ...envelopeOf('intent-1', 2, 'fields'), action: 'submit', values: { ...fullValid(), count: 5 } }, stringSpec()),
  readCase('read-response-choice-unknown-option', { ...envelopeOf('intent-1', 2, 'fields'), action: 'submit', values: { ...fullValid(), single: 'z' } }, stringSpec()),
  readCase('read-response-multi-choice-duplicates', { ...envelopeOf('intent-1', 2, 'fields'), action: 'submit', values: { ...fullValid(), multi: ['a', 'a'] } }, stringSpec()),
  readCase('read-response-multi-choice-unknown-option', { ...envelopeOf('intent-1', 2, 'fields'), action: 'submit', values: { ...fullValid(), multi: ['a', 'z'] } }, stringSpec()),
  readCase('read-response-multi-choice-empty-required', { ...envelopeOf('intent-1', 2, 'fields'), action: 'submit', values: { ...fullValid(), multi: [] } }, stringSpec()),
  readCase('read-response-values-array-not-object', { ...envelopeOf('intent-1', 2, 'fields'), action: 'submit', values: ['a'] }, stringSpec()),
  readCase('read-response-string-utf16-emoji-within-bounds', { ...envelopeOf('intent-1', 2, 'fields'), action: 'submit', values: { emoji: '\u{1F600}' } }, emojiSpec(2, 4)),
  readCase('read-response-string-utf16-emoji-over-max', { ...envelopeOf('intent-1', 2, 'fields'), action: 'submit', values: { emoji: 'a\u{1F600}bc' } }, emojiSpec(2, 4)),
  readCase('read-response-string-utf16-emoji-under-min', { ...envelopeOf('intent-1', 2, 'fields'), action: 'submit', values: { emoji: '\u{1F600}' } }, emojiSpec(3, 4)),
  promptThrowCase('make-prompt-string-minlength-null', { decisionKey: 'goal', title: 'T', actions: ['submit'], fields: [{ id: 'x', kind: 'string', label: 'X', minLength: null }] }, 'i', 1),
  promptThrowCase('make-prompt-number-min-null', { decisionKey: 'goal', title: 'T', actions: ['submit'], fields: [{ id: 'x', kind: 'number', label: 'X', min: null }] }, 'i', 1),
  promptThrowCase('make-prompt-choice-comparison-null', { decisionKey: 'goal', title: 'T', actions: ['submit'], fields: [{ id: 'x', kind: 'choice', label: 'X', completeness: 'complete', options: [{ id: 'a', label: 'A' }], comparison: null }] }, 'i', 1),
  promptThrowCase('make-prompt-prefill-null', { decisionKey: 'goal', title: 'T', actions: ['submit'], fields: [{ id: 'x', kind: 'number', label: 'X', prefill: null }] }, 'i', 1),
  promptThrowCase('make-prompt-description-null', { decisionKey: 'goal', title: 'T', description: null, actions: ['submit'], fields: [] }, 'i', 1),
  promptThrowCase('make-prompt-required-null', { decisionKey: 'goal', title: 'T', actions: ['submit'], fields: [{ id: 'x', kind: 'boolean', label: 'X', required: null }] }, 'i', 1),

  dataCase('response-data-plain-passthrough', { intentId: 'i', revision: 1, decisionKey: 'd', action: 'submit', values: { a: 'x', b: 2 } }),
  dataCase('response-data-extra-key', { intentId: 'i', action: 'no-fit', junk: 1 }),
  dataThrowCodeCase('response-data-accessor-rejected', () => {
    const raw = { intentId: 'i', action: 'no-fit' };
    Object.defineProperty(raw, 'values', { get: () => ({}) });
    return raw;
  }),
  dataThrowCodeCase('response-data-cycle-rejected', () => {
    const raw = { intentId: 'i', action: 'submit', values: {} };
    raw.values.self = raw.values;
    return raw;
  }),
  dataThrowCodeCase('response-data-nan-value-rejected', () => ({ intentId: 'i', action: 'submit', values: { n: Number.NaN } })),
  dataCase('response-data-negative-zero-kept', { intentId: 'i', action: 'submit', values: { n: -0 } }),
  dataThrowCodeCase('response-data-extra-array-property-rejected', () => {
    const raw = ['a', 'b'];
    raw.junk = 1;
    return { intentId: 'i', action: 'submit', values: raw };
  }),
  dataThrowCodeCase('response-data-sparse-array-rejected', () => {
    const raw = new Array(3);
    raw[0] = 'a';
    raw[2] = 'c';
    return { intentId: 'i', action: 'submit', values: raw };
  }),
  dataThrowCodeCase('response-data-symbol-key-rejected', () => {
    const raw = { intentId: 'i', action: 'no-fit' };
    raw[Symbol('s')] = 1;
    return raw;
  }),
  dataThrowCodeCase('response-data-date-instance-rejected', () => ({ intentId: 'i', action: 'submit', values: { d: new Date(0) } })),
  dataThrowCodeCase('response-data-oversize-string-rejected', () => ({ intentId: 'i', action: 'no-fit', text: 'x'.repeat(70000) })),
  dataCase('response-data-frozen-input-ok', Object.freeze({ intentId: 'i', revision: 0, decisionKey: 'd', action: 'no-fit' })),
  dataThrowCodeCase('response-data-deep-nesting-rejected', () => {
    let node = { leaf: true };
    for (let i = 0; i < 20; i += 1) node = { nest: node };
    return { intentId: 'i', action: 'submit', values: { deep: node } };
  }),
];

// ------------------------------------------------------------- family: clarification-fields

const C = 'clarification-fields';
const selectNext = () => ({ complete: true, rows: [{ key: 'choose', disposition: 'eligible', reason: 'NEEDS_DECISION', blockedBy: [] }], status: 'next', key: 'choose' });
const selectReady = () => ({ complete: true, rows: [{ key: 'choose', disposition: 'satisfied', reason: 'SATISFIED', blockedBy: [] }], status: 'ready', key: 'choose' });
const selectStatus = (status) => ({ complete: true, rows: [{ key: 'choose', disposition: status, reason: 'SATISFACTION', blockedBy: [] }], status, key: 'choose' });
const missingEvidence = () => ({ complete: true, items: [{ key: 'x', status: 'missing', reason: 'NO_OBSERVATION', evidence: [], proposals: [] }] });
const failedEvidence = () => ({ complete: false, reason: 'LIMIT' });
const template = (overrides) => ({ decisionKey: 'choose', title: 'Choose', actions: ['submit'], ...overrides });
const stringField = (id) => ({ field: { kind: 'string', id, label: id, required: true }, evidenceKey: id, applicable: 'yes', confirmation: 'accepted' });
const emptyChoiceField = (id, overrides) => ({
  field: { kind: 'choice', id, label: id, required: true, options: [], completeness: 'incomplete' },
  evidenceKey: id, applicable: 'yes', confirmation: 'user',
  candidates: { current: BOUND_CURRENT, result: { status: 'available', complete: true, scope: 'tenant-a', revision: 'r1', options: [{ id: 'a', label: 'A' }], comparison: [] } },
  ...overrides,
});

const buildCase = (name, evidence, selection, tpl, fields) => ({
  case: `${C}/${name}`,
  input: [E(evidence), E(selection), E(tpl), E(fields)],
  run: (api, [ev, sel, tpl2, flds]) => projectPreparation(api.buildClarification(ev, sel, tpl2, flds)),
});
/** buildCase variant with code-built arguments (functions, sparse or oversized fixtures). */
const buildCodeCase = (name, build) => ({
  case: `${C}/${name}`,
  input: [],
  run: (api) => {
    const [ev, sel, tpl2, flds] = build();
    return projectPreparation(api.buildClarification(ev, sel, tpl2, flds));
  },
});
const prepareCase = (name, evidence, selection, tpl, fields) => ({
  case: `${C}/${name}`,
  input: [E(evidence), E(selection), E(tpl), E(fields)],
  run: (api, [ev, sel, tpl2, flds]) => {
    const prepared = api.ClarificationElement.prepare(ev, sel, tpl2, flds);
    return {
      status: prepared.status,
      keys: Object.keys(prepared),
      frozen: Object.isFrozen(prepared),
      ...(prepared.status === 'prompt'
        ? { elementKeys: Object.keys(prepared.clarification), elementFrozen: Object.isFrozen(prepared.clarification), instance: prepared.clarification instanceof api.ClarificationElement }
        : {}),
    };
  },
});

const known = (origin, value) => ({ origin, state: 'known', value });
const resolvedItem = (key, value, origin) => ({ key, status: 'resolved', value, evidence: [known(origin, value)], proposals: [] });
const unknownItem = (key, reason, proposals) => ({ key, status: 'unknown', reason, evidence: [], proposals: proposals ?? [] });
const projectionPrefill = (observation) => ({ value: observation.value, source: 'display' });
const multiBinding = (value) => ({
  field: { kind: 'multi-choice', id: 'x', label: 'X', required: true, options: [], completeness: 'incomplete' },
  evidenceKey: 'x', applicable: 'yes', confirmation: 'user',
  candidates: { current: BOUND_CURRENT, result: { status: 'available', complete: true, scope: 'tenant-a', revision: 'r1', options: [{ id: 'a', label: 'A' }, { id: 'b', label: 'B' }], comparison: [] } },
  projectPrefill: () => ({ value, source: 'display' }),
});

const clarificationCases = [
  buildCase('ready-no-fields', missingEvidence(), selectReady(), template(), []),
  buildCase('ready-ignores-fields', missingEvidence(), selectReady(), template(), [stringField('x')]),
  buildCase('evidence-failed', failedEvidence(), selectNext(), template(), []),
  buildCase('decision-failed', missingEvidence(), { complete: false, reason: 'LIMIT' }, template(), []),
  buildCase('decision-unresolved', missingEvidence(), selectStatus('unresolved'), template(), [stringField('x')]),
  buildCase('decision-conflict', missingEvidence(), selectStatus('conflict'), template(), [stringField('x')]),
  buildCase('decision-blocked', missingEvidence(), { complete: true, rows: [{ key: 'choose', disposition: 'blocked', reason: 'DEPENDENCY', blockedBy: ['p'] }], status: 'blocked', key: 'choose' }, template(), [stringField('x')]),
  buildCodeCase('limit-fields-257', () => [missingEvidence(), selectNext(), template(), Array.from({ length: 257 }, (_, i) => stringField(`f${i}`))]),
  buildCodeCase('limit-evidence-items-4097', () => [
    { complete: true, items: Array.from({ length: 4097 }, (_, i) => ({ key: `k${i}`, status: 'missing', reason: 'NO_OBSERVATION', evidence: [], proposals: [] })) },
    selectNext(), template(), []]),
  buildCodeCase('limit-selection-rows-4097', () => [
    missingEvidence(),
    { complete: true, rows: Array.from({ length: 4097 }, (_, i) => ({ key: `r${i}`, disposition: 'eligible', reason: 'NEEDS_DECISION', blockedBy: [] })), status: 'next', key: 'choose' },
    template(), []]),
  buildCase('invalid-template-decision-key', missingEvidence(), selectNext(), template({ decisionKey: 'other' }), [stringField('x')]),
  buildCase('invalid-no-eligible-row', missingEvidence(), { complete: true, rows: [{ key: 'choose', disposition: 'blocked', reason: 'DEPENDENCY', blockedBy: [] }], status: 'next', key: 'choose' }, template(), [stringField('x')]),
  buildCase('invalid-duplicate-evidence-keys', { complete: true, items: [resolvedItem('x', 'v', 'user'), resolvedItem('x', 'w', 'user')] }, selectNext(), template(), [stringField('x')]),
  buildCase('invalid-duplicate-field-id', missingEvidence(), selectNext(), template(), [stringField('x'), stringField('x')]),
  buildCase('invalid-duplicate-binding-key', missingEvidence(), selectNext(), template(), [stringField('x'), { field: { kind: 'string', id: 'y', label: 'Y', required: true }, evidenceKey: 'x', applicable: 'yes', confirmation: 'accepted' }]),
  buildCase('invalid-field-prefill-present', missingEvidence(), selectNext(), template(), [{ field: { kind: 'string', id: 'x', label: 'X', required: true, prefill: { value: 'v', source: 's' } }, evidenceKey: 'x', applicable: 'yes', confirmation: 'accepted' }]),
  buildCase('invalid-applicable-unknown-word', missingEvidence(), selectNext(), template(), [{ field: { kind: 'string', id: 'x', label: 'X', required: true }, evidenceKey: 'x', applicable: 'maybe', confirmation: 'accepted' }]),
  buildCase('invalid-confirmation-bad', missingEvidence(), selectNext(), template(), [{ field: { kind: 'string', id: 'x', label: 'X', required: true }, evidenceKey: 'x', applicable: 'yes', confirmation: 'nope' }]),
  buildCase('invalid-evidence-key-missing', missingEvidence(), selectNext(), template(), [stringField('nope')]),
  buildCodeCase('invalid-sparse-fields', () => [missingEvidence(), selectNext(), template(), new Array(1)]),
  buildCase('applicable-no-skips', missingEvidence(), selectNext(), template(), [{ ...stringField('x'), applicable: 'no' }]),
  buildCase('applicable-unknown-field', missingEvidence(), selectNext(), template(), [{ ...stringField('x'), applicable: 'unknown' }]),
  buildCase('applicable-conflict-field', missingEvidence(), selectNext(), template(), [{ ...stringField('x'), applicable: 'conflict' }]),
  buildCase('evidence-not-applicable', { complete: true, items: [{ key: 'x', status: 'not-applicable', reason: 'EXPLICIT_NOT_APPLICABLE', evidence: [], proposals: [] }] }, selectNext(), template(), [stringField('x')]),
  buildCase('choice-without-candidates', missingEvidence(), selectNext(), template(), [{ field: { kind: 'choice', id: 'x', label: 'X', required: true, options: [], completeness: 'incomplete' }, evidenceKey: 'x', applicable: 'yes', confirmation: 'user' }]),
  buildCase('choice-options-present', missingEvidence(), selectNext(), template(), [emptyChoiceField('x', { field: { kind: 'choice', id: 'x', label: 'X', required: true, options: [{ id: 'a', label: 'A' }], completeness: 'complete' } })]),
  buildCase('choice-comparison-present', missingEvidence(), selectNext(), template(), [emptyChoiceField('x', { field: { kind: 'choice', id: 'x', label: 'X', required: true, options: [], completeness: 'incomplete', comparison: [{ label: 'L', cells: { a: 'v' } }] } })]),
  buildCase('candidates-failed', missingEvidence(), selectNext(), template(), [emptyChoiceField('x', { candidates: { current: BOUND_CURRENT, result: { status: 'failed', complete: false, reason: 'SOURCE_FAILED' } } })]),
  buildCase('candidates-stale-scope', missingEvidence(), selectNext(), template(), [emptyChoiceField('x', { candidates: { current: BOUND_CURRENT, result: { status: 'available', complete: true, scope: 'tenant-b', revision: 'r1', options: [{ id: 'a', label: 'A' }], comparison: [] } } })]),
  buildCase('candidates-stale-revision', missingEvidence(), selectNext(), template(), [emptyChoiceField('x', { candidates: { current: BOUND_CURRENT, result: { status: 'available', complete: true, scope: 'tenant-a', revision: 'r2', options: [{ id: 'a', label: 'A' }], comparison: [] } } })]),
  buildCase('choice-options-filled', missingEvidence(), selectNext(), template(), [emptyChoiceField('x', { candidates: { current: BOUND_CURRENT, result: { status: 'available', complete: true, scope: 'tenant-a', revision: 'r1', options: [{ id: 'a', label: 'A', recommended: true }], comparison: [{ label: 'Name', cells: { a: 'text' } }] } } })]),
  buildCase('choice-incomplete-filled', missingEvidence(), selectNext(), template(), [emptyChoiceField('x', { candidates: { current: BOUND_CURRENT, result: { status: 'unknown', complete: false, scope: 'tenant-a', revision: 'r1', options: [{ id: 'a', label: 'A' }], comparison: [] } } })]),
  buildCase('non-choice-with-candidates', missingEvidence(), selectNext(), template(), [emptyChoiceField('x', { field: { kind: 'string', id: 'x', label: 'X', required: true } })]),
  buildCase('resolved-non-choice-skipped', { complete: true, items: [resolvedItem('x', 'fact', 'authority'), { key: 'y', status: 'missing', reason: 'NO_OBSERVATION', evidence: [], proposals: [] }] }, selectNext(), template(), [stringField('x'), stringField('y')]),
  buildCodeCase('resolved-choice-prefill-skip', () => [
    { complete: true, items: [resolvedItem('x', 'a', 'user'), { key: 'w', status: 'missing', reason: 'NO_OBSERVATION', evidence: [], proposals: [] }] }, selectNext(), template(),
    [emptyChoiceField('x', { projectPrefill: projectionPrefill }), stringField('w')]]),
  buildCodeCase('resolved-choice-stale-prefill-active', () => [
    { complete: true, items: [resolvedItem('x', 'stale', 'user')] }, selectNext(), template(),
    [emptyChoiceField('x', { projectPrefill: projectionPrefill })]]),
  buildCodeCase('prefill-from-single-proposal', () => [
    { complete: true, items: [unknownItem('x', 'NO_ACCEPTED_ORIGIN', [known('default', 'proposal')])] }, selectNext(), template(),
    [{ ...stringField('x'), confirmation: 'user', projectPrefill: projectionPrefill }]]),
  buildCodeCase('prefill-from-recommendation-proposal', () => [
    { complete: true, items: [unknownItem('x', 'NO_ACCEPTED_ORIGIN', [known('recommendation', 'proposed')])] }, selectNext(), template(),
    [{ ...stringField('x'), confirmation: 'user', projectPrefill: projectionPrefill }]]),
  buildCodeCase('resolved-user-choice-prefill-skip', () => [
    { complete: true, items: [resolvedItem('x', 'a', 'user'), { key: 'w', status: 'missing', reason: 'NO_OBSERVATION', evidence: [], proposals: [] }] }, selectNext(), template(),
    [emptyChoiceField('x', { projectPrefill: projectionPrefill }), stringField('w')]]),
  buildCodeCase('resolved-accepted-choice-prefill-skip', () => [
    { complete: true, items: [{ key: 'x', status: 'resolved', value: 'a', evidence: [known('authority', 'a'), known('derived', 'a2')], proposals: [] },
      { key: 'w', status: 'missing', reason: 'NO_OBSERVATION', evidence: [], proposals: [] }] },
    selectNext(), template(),
    [emptyChoiceField('x', { confirmation: 'accepted', projectPrefill: projectionPrefill }), stringField('w')]]),
  buildCodeCase('prefill-two-proposals-dropped', () => [
    { complete: true, items: [unknownItem('x', 'NO_ACCEPTED_ORIGIN', [known('recommendation', 'a'), known('recommendation', 'b')])] }, selectNext(), template(),
    [{ ...stringField('x'), projectPrefill: projectionPrefill }]]),
  buildCodeCase('prefill-choice-stale-value-dropped', () => [
    missingEvidence(), selectNext(), template(),
    [emptyChoiceField('x', { projectPrefill: () => ({ value: 'stale', source: 'display' }) })]]),
  buildCodeCase('prefill-multi-choice-valid', () => [
    { complete: true, items: [unknownItem('x', 'NO_ACCEPTED_ORIGIN', [known('default', ['a', 'b'])])] }, selectNext(), template(),
    [multiBinding(['a', 'b'])]]),
  buildCodeCase('prefill-multi-choice-dup-dropped', () => [
    { complete: true, items: [{ key: 'x', status: 'resolved', value: ['a', 'a'], evidence: [known('user', ['a', 'a'])], proposals: [] }] }, selectNext(), template(),
    [multiBinding(['a', 'a'])]]),
  buildCodeCase('prefill-multi-choice-stale-dropped', () => [
    { complete: true, items: [{ key: 'x', status: 'resolved', value: ['a', 'old'], evidence: [known('user', ['a', 'old'])], proposals: [] }] }, selectNext(), template(),
    [multiBinding(['a', 'old'])]]),
  buildCodeCase('prefill-multi-choice-empty-required-dropped', () => [
    { complete: true, items: [{ key: 'x', status: 'resolved', value: [], evidence: [known('user', [])], proposals: [] }] }, selectNext(), template(),
    [multiBinding([])]]),
  buildCodeCase('prefill-async-function-rejected', () => {
    const asyncProject = async (observation) => ({ value: observation.value, source: 's' });
    return [{ complete: true, items: [unknownItem('x', 'NO_ACCEPTED_ORIGIN', [known('default', 'v')])] }, selectNext(), template(), [{ ...stringField('x'), projectPrefill: asyncProject }]];
  }),
  buildCodeCase('prefill-promise-return-rejected', () => [
    { complete: true, items: [unknownItem('x', 'NO_ACCEPTED_ORIGIN', [known('default', 'v')])] }, selectNext(), template(),
    [{ ...stringField('x'), projectPrefill: () => Promise.resolve({ value: 'v', source: 's' }) }]]),
  buildCodeCase('prefill-throws-rejected', () => [
    { complete: true, items: [unknownItem('x', 'NO_ACCEPTED_ORIGIN', [known('default', 'v')])] }, selectNext(), template(),
    [{ ...stringField('x'), projectPrefill: () => { throw new Error('secret'); } }]]),
  buildCodeCase('build-choice-comparison-null-invalid-mapping', () => [
    missingEvidence(), selectNext(), template(),
    [emptyChoiceField('x', { candidates: { current: { scope: 'tenant-a', revision: 'r1' }, result: { status: 'available', complete: true, scope: 'tenant-a', revision: 'r1', options: [{ id: 'a', label: 'A' }], comparison: null } } })]]),
  buildCodeCase('prefill-projectprefill-null-failed', () => [
    { complete: true, items: [unknownItem('x', 'NO_ACCEPTED_ORIGIN', [known('default', 'v')])] }, selectNext(), template(),
    [{ ...stringField('x'), projectPrefill: null }]]),
  buildCodeCase('prefill-projected-null-failed', () => [
    { complete: true, items: [unknownItem('x', 'NO_ACCEPTED_ORIGIN', [known('default', 'v')])] }, selectNext(), template(),
    [{ ...stringField('x'), projectPrefill: () => null }]]),
  buildCodeCase('prefill-source-bom-only-failed', () => [
    { complete: true, items: [unknownItem('x', 'NO_ACCEPTED_ORIGIN', [known('default', 'v')])] }, selectNext(), template(),
    [{ ...stringField('x'), projectPrefill: () => ({ value: 'v', source: '\uFEFF' }) }]]),
  buildCodeCase('prefill-blank-source-rejected', () => [
    { complete: true, items: [unknownItem('x', 'NO_ACCEPTED_ORIGIN', [known('default', 'v')])] }, selectNext(), template(),
    [{ ...stringField('x'), projectPrefill: () => ({ value: 'v', source: '  ' }) }]]),
  buildCase('no-submission-required-choice-empty-submit-only', missingEvidence(), selectNext(), template(), [emptyChoiceField('x', { candidates: { current: BOUND_CURRENT, result: { status: 'unknown', complete: false, scope: 'tenant-a', revision: 'r1', options: [], comparison: [] } } })]),
  buildCase('empty-options-no-fit-alt-ok', missingEvidence(), selectNext(), template({ actions: ['submit', 'no-fit'] }), [emptyChoiceField('x', { candidates: { current: BOUND_CURRENT, result: { status: 'unknown', complete: false, scope: 'tenant-a', revision: 'r1', options: [], comparison: [] } } })]),
  buildCodeCase('invalid-prompt-oversize-title', () => [missingEvidence(), selectNext(), template({ title: 'x'.repeat(65536) }), [stringField('x')]]),
  buildCase('invalid-prompt-required-file-zero-maxlength', missingEvidence(), selectNext(), template(), [{ field: { kind: 'file', id: 'x', label: 'X', required: true, maxLength: 0 }, evidenceKey: 'x', applicable: 'yes', confirmation: 'accepted' }]),
  buildCase('prompt-omits-absent-description', missingEvidence(), selectNext(), template(), [stringField('x')]),
  buildCase('prompt-includes-description', missingEvidence(), selectNext(), template({ description: 'Why' }), [stringField('x')]),
  prepareCase('prepare-prompt-shape', missingEvidence(), selectNext(), template(), [stringField('x')]),
  prepareCase('prepare-failed-passthrough', failedEvidence(), selectNext(), template(), []),
  prepareCase('prepare-ready-passthrough', missingEvidence(), selectReady(), template(), []),
];

// ------------------------------------------------------------- family: clarification-validate

const V = 'clarification-validate';
const mapPrepared = (promptSpec, bindings) => ({ status: 'prompt', prompt: promptSpec, bindings });
const mapCase = (name, prepared, intentId, revision, response, options) => ({
  case: `${V}/${name}`,
  input: [E(prepared), E(intentId), E(revision), E(response)],
  run: (api, [prep, intent, rev, rawResponse]) => {
    const currentSpec = options?.currentSpec ?? prep.prompt;
    const current = api.makePrompt(currentSpec, intent, rev);
    const records = [];
    if ((options?.records ?? 'same') !== 'none') {
      const recordResponse = options?.records === 'copy' ? { ...rawResponse } : rawResponse;
      records.push({ response: recordResponse, valid: options?.valid ?? true });
    }
    const event = options?.initial === true ? { kind: 'initial', records } : { kind: 'response', response: rawResponse, records };
    return cloneData(api.mapClarificationResponse(prep, current, event));
  },
});
const oneFieldPrepared = () => mapPrepared(
  { decisionKey: 'choose', title: 'Choose', actions: ['submit', 'revise', 'text', 'no-fit'], fields: [{ id: 'answer', kind: 'string', label: 'Answer', required: true }] },
  [{ fieldId: 'answer', key: 'x' }],
);
const submitResponse = (values) => ({ intentId: 'intent-1', revision: 2, decisionKey: 'choose', action: 'submit', values });
const twoFieldPrepared = () => mapPrepared(
  { decisionKey: 'choose', title: 'Choose', actions: ['submit'], fields: [{ id: 'a', kind: 'string', label: 'A', required: true }, { id: 'b', kind: 'string', label: 'B', required: true }] },
  [{ fieldId: 'a', key: 'x' }, { fieldId: 'b', key: 'y' }],
);

const validateCases = [
  mapCase('values-submit-mapped', oneFieldPrepared(), 'intent-1', 2, submitResponse({ answer: 'Ada' })),
  mapCase('values-revise-mapped', oneFieldPrepared(), 'intent-1', 2, { intentId: 'intent-1', revision: 2, decisionKey: 'choose', action: 'revise', values: { answer: 'fix' } }),
  mapCase('other-text', oneFieldPrepared(), 'intent-1', 2, { intentId: 'intent-1', revision: 2, decisionKey: 'choose', action: 'text', text: 'clarify' }),
  mapCase('other-no-fit', oneFieldPrepared(), 'intent-1', 2, { intentId: 'intent-1', revision: 2, decisionKey: 'choose', action: 'no-fit' }),
  mapCase('initial-event-failed', oneFieldPrepared(), 'intent-1', 2, submitResponse({ answer: 'Ada' }), { initial: true }),
  mapCase('empty-records-failed', oneFieldPrepared(), 'intent-1', 2, submitResponse({ answer: 'Ada' }), { records: 'none' }),
  mapCase('invalid-record-failed', oneFieldPrepared(), 'intent-1', 2, submitResponse({ answer: 'Ada' }), { valid: false }),
  mapCase('identity-copy-failed', oneFieldPrepared(), 'intent-1', 2, submitResponse({ answer: 'Ada' }), { records: 'copy' }),
  mapCase('current-prompt-identity-mismatch-failed', oneFieldPrepared(), 'intent-1', 2, submitResponse({ answer: 'Ada' }), { currentSpec: { decisionKey: 'choose', title: 'Different', actions: ['submit', 'revise', 'text', 'no-fit'], fields: [{ id: 'answer', kind: 'string', label: 'Answer', required: true }] } }),
  mapCase('wrong-intent-response-failed', oneFieldPrepared(), 'intent-1', 2, { intentId: 'other', revision: 2, decisionKey: 'choose', action: 'submit', values: { answer: 'Ada' } }),
  mapCase('wrong-revision-response-failed', oneFieldPrepared(), 'intent-1', 2, { intentId: 'intent-1', revision: 1, decisionKey: 'choose', action: 'submit', values: { answer: 'Ada' } }),
  mapCase('wrong-decision-key-response-failed', oneFieldPrepared(), 'intent-1', 2, { intentId: 'intent-1', revision: 2, decisionKey: 'other', action: 'submit', values: { answer: 'Ada' } }),
  mapCase('extra-value-key-failed', oneFieldPrepared(), 'intent-1', 2, submitResponse({ answer: 'Ada', junk: 'x' })),
  mapCase('bindings-count-mismatch-failed', mapPrepared({ decisionKey: 'choose', title: 'Choose', actions: ['submit'], fields: [{ id: 'a', kind: 'string', label: 'A', required: true }, { id: 'b', kind: 'string', label: 'B', required: true }] }, [{ fieldId: 'a', key: 'x' }]), 'intent-1', 2, { intentId: 'intent-1', revision: 2, decisionKey: 'choose', action: 'submit', values: { a: '1', b: '2' } }),
  mapCase('bindings-duplicate-keys-failed', mapPrepared({ decisionKey: 'choose', title: 'Choose', actions: ['submit'], fields: [{ id: 'a', kind: 'string', label: 'A', required: true }, { id: 'b', kind: 'string', label: 'B', required: true }] }, [{ fieldId: 'a', key: 'x' }, { fieldId: 'b', key: 'x' }]), 'intent-1', 2, { intentId: 'intent-1', revision: 2, decisionKey: 'choose', action: 'submit', values: { a: '1', b: '2' } }),
  mapCase('field-id-to-key-mapping', oneFieldPrepared(), 'intent-1', 2, submitResponse({ answer: 'Ada' })),
  mapCase('values-order-preserved', mapPrepared({ decisionKey: 'choose', title: 'Choose', actions: ['submit'], fields: [{ id: 'f1', kind: 'string', label: 'F1', required: true }, { id: 'f2', kind: 'string', label: 'F2', required: true }] }, [{ fieldId: 'f1', key: 'alpha' }, { fieldId: 'f2', key: 'beta' }]), 'intent-1', 2, { intentId: 'intent-1', revision: 2, decisionKey: 'choose', action: 'submit', values: { f2: 'second', f1: 'first' } }),
  mapCase('malformed-response-data-failed', oneFieldPrepared(), 'intent-1', 2, { intentId: 'intent-1', revision: 2, decisionKey: 'choose', action: 'submit', values: { answer: 'Ada' }, junk: 1 }),
];

// ------------------------------------------------------------- family: interaction-submit

const S = 'interaction-submit';
const submitCase = (name, plan) => ({
  case: `${S}/${name}`,
  input: [E(plan)],
  doubles: runnerDoubles,
  run: (api, [plan2], ctx) => runInteractionCase(api, plan2, ctx),
});
const limits = (calls, steps = calls + 1) => ({ maxCalls: calls, maxSteps: steps, maxDepth: 0 });

const interactionCases = [
  submitCase('ready-direct-complete', {
    limits: limits(4), notify: { type: 'none' },
    decide: [{ op: 'ready', intent: 4 }],
    handle: { op: 'ok', value: 8 },
  }),
  submitCase('second-run-already-run-and-stale-scope', {
    limits: limits(4), notify: { type: 'none' },
    decide: [{ op: 'ready', intent: 1 }],
    handle: { op: 'ok', value: 2 },
    savedStep: true, savedResolve: true,
    secondRun: { limits: limits(4), decide: [{ op: 'ready', intent: 3 }] },
  }),
  submitCase('two-rounds-monotonic-revision', {
    limits: limits(6), notify: { type: 'submit', values: { mode: 'scenario' } }, notifyOverrides: [null, { type: 'submit', values: { slot: 3 } }],
    decide: [
      { op: 'clarify-prompt', state: 1, prompt: clarifyPrompt },
      { op: 'clarify-prompt', state: 2, prompt: followPrompt },
      { op: 'ready', intent: 'done' },
    ],
    handle: { op: 'ok', value: 'done' },
    outer: [{ op: 'drain', turns: 10 }],
  }),
  submitCase('wrong-intent-then-valid', {
    limits: limits(4), notify: { type: 'submit-wrong-intent', values: { mode: 'scenario' } },
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }, { op: 'ready', intent: 'chosen' }],
    handle: { op: 'ok', value: 'chosen' },
  }),
  submitCase('bad-value-invalid-then-valid', {
    limits: limits(4), notify: { type: 'submit-bad-value', bad: { mode: 'unlisted' }, values: { mode: 'scenario' } },
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }, { op: 'ready', intent: 'chosen' }],
    handle: { op: 'ok', value: 'chosen' },
  }),
  submitCase('missing-values-invalid-then-valid', {
    limits: limits(4), notify: { type: 'submit-missing-values', values: { mode: 'scenario' } },
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }, { op: 'ready', intent: 'chosen' }],
    handle: { op: 'ok', value: 'chosen' },
  }),
  submitCase('stale-old-prompt-rejected', {
    limits: limits(6), notify: { type: 'submit', values: { mode: 'scenario' } },
    notifyOverrides: [null, { type: 'submit-stale-then-submit', values: { slot: 3 }, staleIndex: 0 }],
    decide: [
      { op: 'clarify-prompt', state: 1, prompt: clarifyPrompt },
      { op: 'clarify-prompt', state: 2, prompt: followPrompt },
      { op: 'ready', intent: 'done' },
    ],
    handle: { op: 'ok', value: 'done' },
    outer: [{ op: 'drain', turns: 10 }],
  }),
  submitCase('no-pending-while-running', {
    limits: limits(4), notify: { type: 'none' }, gate: true, gateDecide: true,
    decide: [{ op: 'outcome', outcome: domainStop('UNKNOWN', 'DOMAIN_UNKNOWN') }],
    outer: [{ op: 'drain', turns: 10 }, { op: 'submit-current', values: { mode: 'x' } }, { op: 'release-gate' }, { op: 'drain', turns: 10 }],
    postAfterSettle: [{ op: 'current' }],
  }),
  submitCase('response-snapshot-isolated-once', {
    limits: limits(4), notify: { type: 'none' },
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }, { op: 'ready', intent: 'seen' }],
    handle: { op: 'ok', value: 'seen' },
    outer: [{ op: 'drain', turns: 10 }, { op: 'submit-current', values: { mode: 'scenario' } }, { op: 'resubmit-last' }, { op: 'drain', turns: 10 }],
  }),
  submitCase('sync-duplicate-already-settled', {
    limits: limits(4), notify: { type: 'submit-twice', values: { mode: 'scenario' } },
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }, { op: 'ready', intent: 'once' }],
    handle: { op: 'ok', value: 'once' },
  }),
  submitCase('cancel-while-waiting', {
    limits: limits(4), notify: { type: 'none' },
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }],
    outer: [{ op: 'drain', turns: 10 }, { op: 'current' }, { op: 'cancel' }, { op: 'submit-current', values: { mode: 'x' } }, { op: 'current' }],
    postAfterSettle: [{ op: 'current' }],
  }),
  submitCase('cancel-during-notify-after-submit', {
    limits: limits(4), notify: { type: 'submit-then-cancel', values: { mode: 'current' } },
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }],
    postAfterSettle: [{ op: 'current' }],
  }),
  submitCase('notify-throw-fails', {
    limits: limits(4), notify: { type: 'submit', values: { mode: 'scenario' } }, notifyMode: 'throw', notifyMessage: 'PRIVATE_MARKER',
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }],
    postAfterSettle: [{ op: 'current' }],
  }),
  submitCase('notify-async-reject-fails', {
    limits: limits(4), notify: { type: 'submit', values: { mode: 'scenario' } }, notifyMode: 'async-reject',
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }],
    postAfterSettle: [{ op: 'current' }],
  }),
  submitCase('notify-return-value-fails', {
    limits: limits(4), notify: { type: 'submit', values: { mode: 'scenario' } }, notifyMode: 'return-value',
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }],
    postAfterSettle: [{ op: 'current' }],
  }),
  submitCase('notify-self-promise-fails', {
    limits: limits(4), notify: { type: 'submit', values: { mode: 'scenario' } }, notifyMode: 'self',
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }],
    postAfterSettle: [{ op: 'current' }],
  }),
  submitCase('notify-then-getter-fails', {
    limits: limits(4), notify: { type: 'submit', values: { mode: 'scenario' } }, notifyMode: 'then-getter',
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }],
    postAfterSettle: [{ op: 'current' }],
  }),
  submitCase('invalid-prompt-duplicate-field-id', {
    limits: limits(4), notify: { type: 'none' },
    decide: [{ op: 'clarify-prompt', state: 1, prompt: { ...clarifyPrompt, fields: [clarifyPrompt.fields[0], clarifyPrompt.fields[0]] } }],
    postAfterSettle: [{ op: 'current' }],
  }),
  submitCase('invalid-prompt-items-257', {
    limits: limits(4), notify: { type: 'none' },
    decide: [{ op: 'clarify-prompt', state: 1, prompt: {
      decisionKey: 'goal', title: 'T', actions: ['submit'],
      fields: [{ id: 'x', kind: 'boolean', label: 'X' }, { id: 'pick', kind: 'choice', label: 'Pick', completeness: 'complete', options: Array.from({ length: 255 }, (_, i) => ({ id: `c${i}`, label: `C${i}` })) }],
    } }],
    postAfterSettle: [{ op: 'current' }],
  }),
  submitCase('invalid-decision-both-paths', {
    limits: limits(4), notify: { type: 'none' },
    decide: [{ op: 'invalid-both', state: 1, prompt: clarifyPrompt, ...boundInputs('shipping', ['a']) }],
    postAfterSettle: [{ op: 'current' }],
  }),
  submitCase('invalid-decision-no-path', {
    limits: limits(4), notify: { type: 'none' },
    decide: [{ op: 'invalid-none', state: 1 }],
    postAfterSettle: [{ op: 'current' }],
  }),
  submitCase('invalid-decision-prompt-undefined', {
    limits: limits(4), notify: { type: 'none' },
    decide: [{ op: 'invalid-prompt-undefined', state: 1 }],
    postAfterSettle: [{ op: 'current' }],
  }),
  submitCase('invalid-forged-clarification-element', {
    limits: limits(4), notify: { type: 'none' },
    decide: [{ op: 'invalid-forged', state: 1 }],
    postAfterSettle: [{ op: 'current' }],
  }),
  submitCase('unsatisfiable-submit-only-rejected-before-wait', {
    limits: limits(4), notify: { type: 'none' },
    decide: [{ op: 'clarify-prompt', state: 1, prompt: { decisionKey: 'impossible', title: 'Impossible', actions: ['submit'], fields: [{ id: 'x', label: 'X', required: true, kind: 'choice', options: [], completeness: 'complete' }] } }],
    postAfterSettle: [{ op: 'current' }],
  }),
  submitCase('optional-empty-choice-submit-ok', {
    limits: limits(4), notify: { type: 'submit', values: {} },
    decide: [
      { op: 'clarify-prompt', state: 1, prompt: { decisionKey: 'possible', title: 'Possible', actions: ['submit'], fields: [{ id: 'x', label: 'X', kind: 'choice', options: [], completeness: 'complete' }] } },
      { op: 'ready', intent: 'valid' },
    ],
    handle: { op: 'ok', value: 'valid' },
  }),
  submitCase('action-reject', {
    limits: limits(4), notify: { type: 'action', action: 'reject' },
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }],
  }),
  submitCase('action-cancel-self', {
    limits: limits(4), notify: { type: 'action', action: 'cancel' },
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }],
    postAfterSettle: [{ op: 'current' }],
  }),
  submitCase('action-no-fit-passthrough', {
    limits: limits(4), notify: { type: 'action', action: 'no-fit' },
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }, { op: 'outcome', outcome: domainStop('UNKNOWN', 'DOMAIN_UNKNOWN') }],
    handle: { op: 'ok', value: 'never' },
  }),
  submitCase('action-text-passthrough', {
    limits: limits(4), notify: { type: 'action', action: 'text', text: 'words' },
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }, { op: 'outcome', outcome: domainStop('ASK', 'NEED_WORDS') }],
    handle: { op: 'ok', value: 'never' },
  }),
  submitCase('pre-cancelled-run', {
    limits: limits(4), notify: { type: 'none' }, preCancelled: true,
    decide: [{ op: 'ready', intent: 'never' }],
  }),
  submitCase('concurrent-resolve-unjoined', {
    limits: limits(4), notify: { type: 'none' }, parallelResolve: true,
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }],
    postAfterSettle: [{ op: 'current' }],
  }),
  submitCase('budget-wait-short', {
    limits: limits(1, 5), notify: { type: 'submit', values: { mode: 'scenario' } },
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }, { op: 'ready', intent: 'x' }],
    handle: { op: 'ok', value: 'x' },
  }),
  submitCase('budget-reply-short', {
    limits: limits(2, 5), notify: { type: 'submit', values: { mode: 'scenario' } },
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }, { op: 'ready', intent: 'x' }],
    handle: { op: 'ok', value: 'x' },
  }),
  submitCase('budget-effect-call-short', {
    limits: limits(3, 5), notify: { type: 'submit', values: { mode: 'scenario' } },
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }, { op: 'ready', intent: 'x' }],
    handle: { op: 'ok', value: 'effect' },
  }),
  submitCase('budget-effect-step-short', {
    limits: limits(4, 4), notify: { type: 'submit', values: { mode: 'scenario' } },
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }, { op: 'ready', intent: 'x' }],
    handle: { op: 'ok', value: 'effect' },
  }),
  submitCase('budget-exact', {
    limits: limits(4, 5), notify: { type: 'submit', values: { mode: 'scenario' } },
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }, { op: 'ready', intent: 'x' }],
    handle: { op: 'ok', value: 'effect' },
  }),
  submitCase('cancel-during-step-keeps-result', {
    limits: limits(4), notify: { type: 'none' }, gate: true, gateStep: true,
    decide: [{ op: 'ready', intent: 'unused' }],
    stepOutcome: domainStop('UNKNOWN', 'EFFECT_UNCERTAIN'),
    outer: [{ op: 'wait-effect', name: 'step-entered' }, { op: 'cancel' }, { op: 'release-gate' }, { op: 'drain', turns: 10 }],
  }),
  submitCase('repeat-decision-latest-valid', {
    limits: limits(6), notify: { type: 'submit', values: { name: 'old' } }, notifyOverrides: [null, { type: 'submit', values: { name: 'new' } }],
    decide: [
      { op: 'clarify-prompt', state: 1, prompt: { decisionKey: 'repeat', title: 'Original', actions: ['submit'], fields: [{ id: 'name', kind: 'string', label: 'Name', required: true }] } },
      { op: 'clarify-prompt', state: 2, prompt: { decisionKey: 'repeat', title: 'Changed', actions: ['submit'], fields: [{ id: 'name', kind: 'string', label: 'Name', required: true }] } },
      { op: 'ready', intent: 'new' },
    ],
    handle: { op: 'ok', value: 'new' },
    outer: [{ op: 'drain', turns: 10 }],
  }),
  submitCase('invalidate-listed-key-only', {
    limits: limits(8), notify: { type: 'submit', values: { mode: 'scenario' } },
    decide: [
      { op: 'clarify-prompt', state: 1, prompt: clarifyPrompt },
      { op: 'ready', intent: 1, invalidate: ['unrelated'] },
    ],
    handle: { op: 'ok', value: 1 },
    secondResolve: { decide: [{ op: 'ready', intent: 2 }] },
  }),
  submitCase('invalidate-current-key-invalidates', {
    limits: limits(8), notify: { type: 'submit', values: { mode: 'scenario' } },
    decide: [
      { op: 'clarify-prompt', state: 1, prompt: clarifyPrompt },
      { op: 'ready', intent: 1, invalidate: ['goal'] },
    ],
    handle: { op: 'ok', value: 1 },
    secondResolve: { decide: [{ op: 'ready', intent: 2 }] },
  }),
];

// ------------------------------------------------------- family: interactive-recognition

const R = 'interactive-recognition';
const recognitionCase = (name, plan) => ({
  case: `${R}/${name}`,
  input: [E(plan)],
  doubles: runnerDoubles,
  run: (api, [plan2], ctx) => runRecognitionCase(api, plan2, ctx),
});
const matrixCase = (name, plan) => ({
  case: `${R}/${name}`,
  input: [E(plan)],
  doubles: runnerDoubles,
  run: async (api, [plan2], ctx) => {
    const nameIntent = intentNamer(ctx);
    const outcomes = [];
    for (const status of plan2.statuses) {
      const element = new api.InteractionElement({ onPrompt: () => undefined });
      const fixed = domainStop(status, 'DOMAIN');
      const decide = () => { ctx.doubles.fx.effect('decide'); return fixed; };
      const handle = () => { ctx.doubles.fx.effect('handle'); return ok(1); };
      const result = await api.runInteractiveRecognitionHandling(element, plan2.limits, 0, decide, handle);
      outcomes.push(projectOutcome(result, nameIntent));
    }
    return { outcomes };
  },
});
const handleMatrixCase = (name, plan) => ({
  case: `${R}/${name}`,
  input: [E(plan)],
  doubles: runnerDoubles,
  run: async (api, [plan2], ctx) => {
    const nameIntent = intentNamer(ctx);
    const outcomes = [];
    for (const status of plan2.handleStatuses) {
      const element = new api.InteractionElement({ onPrompt: () => undefined });
      const fixed = domainStop(status, 'DOMAIN');
      const decide = () => { ctx.doubles.fx.effect('decide'); return ok({ kind: 'ready', intent: 1 }); };
      const handle = () => { ctx.doubles.fx.effect('handle'); return fixed; };
      const result = await api.runInteractiveRecognitionHandling(element, plan2.limits, 0, decide, handle);
      outcomes.push(projectOutcome(result, nameIntent));
    }
    return { outcomes };
  },
});

const recognitionCases = [
  recognitionCase('ready-handle-complete', {
    limits: limits(2, 3), notify: { type: 'none' },
    decide: [{ op: 'ready', intent: 3 }],
    handle: { op: 'ok', value: 6 },
  }),
  recognitionCase('budget-call-short-blocks-handle', {
    limits: limits(1, 3), notify: { type: 'none' },
    decide: [{ op: 'ready', intent: 3 }],
    handle: { op: 'ok', value: 6 },
  }),
  recognitionCase('budget-step-short-blocks-handle', {
    limits: limits(2, 2), notify: { type: 'none' },
    decide: [{ op: 'ready', intent: 3 }],
    handle: { op: 'ok', value: 6 },
  }),
  matrixCase('decide-non-complete-passthrough', {
    limits: limits(2), notify: { type: 'none' }, statuses: ['ASK', 'WAIT', 'REJECT', 'UNKNOWN', 'FAILED'],
  }),
  handleMatrixCase('handle-non-complete-passthrough', {
    limits: limits(2), notify: { type: 'none' }, handleStatuses: ['ASK', 'WAIT', 'REJECT', 'UNKNOWN', 'FAILED'],
  }),
  recognitionCase('one-clarify-round-complete', {
    limits: limits(4, 5), notify: { type: 'submit', values: { x: 1 } },
    decide: [
      { op: 'clarify-prompt', state: 1, prompt: numberPrompt('X') },
      { op: 'ready', intent: 11 },
    ],
    handle: { op: 'ok', value: 22 },
  }),
  recognitionCase('two-clarify-rounds-complete', {
    limits: limits(6, 7), notify: { type: 'submit', values: { x: 7 } },
    decide: [
      { op: 'clarify-prompt', state: 1, prompt: numberPrompt('X') },
      { op: 'clarify-prompt', state: 2, prompt: numberPrompt('X2') },
      { op: 'ready', intent: 14 },
    ],
    handle: { op: 'ok', value: 28 },
  }),
  recognitionCase('clarify-budget-short-fails', {
    limits: limits(3, 5), notify: { type: 'submit', values: { x: 1 } },
    decide: [
      { op: 'clarify-prompt', state: 1, prompt: numberPrompt('X') },
      { op: 'ready', intent: 11 },
    ],
    handle: { op: 'ok', value: 22 },
  }),
  recognitionCase('bound-clarification-values-mapped', {
    limits: limits(4, 5), notify: { type: 'submit', values: { answer: 'a' } },
    decide: [
      { op: 'clarify-bound', state: 1, ...boundInputs('shipping', ['a', 'b']) },
      { op: 'ready', intent: 'mapped' },
    ],
    handle: { op: 'ok', value: 'handled' },
  }),
  recognitionCase('bound-clarification-other-revise-text', {
    limits: limits(4, 5), notify: { type: 'action', action: 'revise', text: 'C' },
    decide: [
      { op: 'clarify-bound', state: 1, ...boundInputs('shipping', ['a'], ['submit', 'revise', 'text']) },
      { op: 'ready', intent: 'revise-seen' },
    ],
    handle: { op: 'ok', value: 'handled' },
  }),
  recognitionCase('bound-clarification-other-text-action', {
    limits: limits(4, 5), notify: { type: 'action', action: 'text', text: 'E' },
    decide: [
      { op: 'clarify-bound', state: 1, ...boundInputs('shipping', ['a'], ['submit', 'revise', 'text']) },
      { op: 'ready', intent: 'text-seen' },
    ],
    handle: { op: 'ok', value: 'handled' },
  }),
  recognitionCase('binding-failed-tampered-accessor', {
    limits: limits(3, 4), notify: { type: 'submit', values: { answer: 'a' } },
    decide: [
      { op: 'clarify-bound', state: 1, ...boundInputs('shipping', ['a']) },
      { op: 'ready', intent: 'never' },
    ],
    handle: { op: 'ok', value: 'never' },
    tamperBindings: true,
  }),
  recognitionCase('checkpoint-reclarify-complete', {
    limits: limits(6, 7), notify: { type: 'submit', values: { x: 7 } },
    decide: [{ op: 'ready', intent: 1 }],
    handle: { op: 'resolve-again', receipt: { id: 'previous', state: 'UNKNOWN' }, decide: [
      { op: 'clarify-prompt', state: 1, prompt: numberPrompt('X') },
      { op: 'ready', intent: 7 },
    ] },
  }),
  recognitionCase('checkpoint-reclarify-budget-short', {
    limits: limits(5, 6), notify: { type: 'submit', values: { x: 7 } },
    decide: [{ op: 'ready', intent: 1 }],
    handle: { op: 'resolve-again', receipt: { id: 'previous', state: 'UNKNOWN' }, decide: [
      { op: 'clarify-prompt', state: 1, prompt: numberPrompt('X') },
      { op: 'ready', intent: 7 },
    ] },
  }),
  recognitionCase('wait-cancel-independent-root', {
    limits: limits(4), notify: { type: 'none' },
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }],
    outer: [{ op: 'drain', turns: 10 }, { op: 'cancel' }, { op: 'drain', turns: 10 }],
    secondInteraction: { limits: limits(2, 3), initial: 9, decide: [{ op: 'ready', intent: 9 }] },
  }),
  recognitionCase('handle-unknown-after-cancel-kept', {
    limits: limits(3, 4), notify: { type: 'none' },
    decide: [{ op: 'ready', intent: 1 }],
    handle: { op: 'cancel-then-step', receipt: domainStop('UNKNOWN', 'ACK_LOST') },
    postAfterSettle: [{ op: 'current' }],
  }),
  recognitionCase('signal-shared-legacy-arity', {
    limits: limits(4, 5), notify: { type: 'none' },
    decide: [{ op: 'ready', intent: 2 }],
    handle: { op: 'resolve-plain' },
    signalHolder: true,
  }),
  recognitionCase('runin-attached-complete-scope-closed', {
    exec: 'runIn', limits: { maxCalls: 7, maxSteps: 9, maxDepth: 1 }, notify: { type: 'submit', values: { mode: 'scenario' } },
    decide: [
      { op: 'clarify-prompt', state: 1, prompt: clarifyPrompt },
      { op: 'ready', intent: 'done' },
    ],
    handle: { op: 'ok', value: 'handled' },
    afterAttach: ['invoke-closed'],
  }),
  recognitionCase('runin-unmanaged-root-denied', {
    exec: 'runIn-unmanaged', limits: { maxCalls: 4, maxSteps: 5, maxDepth: 2 }, notify: { type: 'none' },
    decide: [{ op: 'ready', intent: 'never' }],
    handle: { op: 'ok', value: 'never' },
  }),
  recognitionCase('runin-depth-exhausted-denied', {
    exec: 'runIn', limits: { maxCalls: 7, maxSteps: 9, maxDepth: 0 }, notify: { type: 'none' },
    decide: [{ op: 'ready', intent: 'never' }],
    handle: { op: 'ok', value: 'never' },
  }),
  recognitionCase('runin-local-cancel-parent-continues', {
    exec: 'runIn', limits: { maxCalls: 7, maxSteps: 9, maxDepth: 1 }, notify: { type: 'none' },
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }],
    outer: [{ op: 'drain', turns: 10 }, { op: 'cancel' }, { op: 'drain', turns: 10 }],
    afterAttach: ['invoke-ok'],
  }),
  recognitionCase('runin-parent-abort-cancels', {
    exec: 'runIn', limits: { maxCalls: 7, maxSteps: 9, maxDepth: 1 }, notify: { type: 'none' }, abortSignal: true,
    decide: [{ op: 'clarify-prompt', state: 1, prompt: clarifyPrompt }],
    outer: [{ op: 'drain', turns: 10 }, { op: 'abort-controller' }, { op: 'drain', turns: 10 }],
    afterAttach: ['invoke-closed'],
  }),
];

// ------------------------------------------------------------- scenarios export

export const scenarios = [
  { name: 'protocol-boundary', cases: protocolCases },
  { name: 'clarification-fields', cases: clarificationCases },
  { name: 'clarification-validate', cases: validateCases },
  { name: 'interaction-submit', cases: interactionCases },
  { name: 'interactive-recognition', cases: recognitionCases },
];
