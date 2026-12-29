// TS reference producer. Invoke separately with the pinned, built SDK entry path.
import { createHash } from 'node:crypto';
import { pathToFileURL } from 'node:url';
const dh = await import(pathToFileURL(process.argv[2]).href);
const complete = value => ({ status: 'COMPLETE', value });
const accepted = value => ({ kind: 'accepted', value });

function take(reply) {
    if (reply.kind !== 'accepted')
        throw Error(reply.code);
    return reply.value;
}

function evidence(key, values) {
    const obs = values.map(value => ({ key, origin: 'authority', source: { id: 'studio', scope: 'P', revision: '7' }, state: 'known', value }));
    const context = { scope: 'P', revisions: new Map([['studio', '7']]) };
    return dh.resolveEvidence([{ key, accepts: ['authority'] }], obs, context, { equal: Object.is }, 16).items[0];
}

async function chat() {
    const missing = evidence('direction', []);
    const acl = new Map([['P', true], ['Q', false]]);
    const drafts = [], submissions = [];
    let executions = 0;
    const interaction = new dh.InteractionElement({ onPrompt(prompt, owner) {
            const { intentId, decisionKey, revision } = prompt;
            const response = { intentId, decisionKey, revision, action: 'submit', values: { direction: 'A-B' } };
            submissions.push(owner.submit(response), owner.submit(response));
            acl.set('P', false);
        } });
    const result = await interaction.run({ maxCalls: 4, maxSteps: 5, maxDepth: 0 }, scope => scope.resolve(0, async (_, event) => {
        if (event.kind === 'initial' && missing.status === 'missing') {
            return complete({ kind: 'clarify', state: 1, prompt: { decisionKey: 'direction', title: 'Translation direction', actions: ['submit'],
                    fields: [{ id: 'direction', kind: 'string', label: 'Direction', required: true }] } });
        }
        drafts.push(event.response.values.direction);
        return complete({ kind: 'ready', intent: drafts.at(-1) });
    }));
    if (result.status === 'COMPLETE' && acl.get('P'))
        executions++;
    return { domain: { drafts, authorized: acl.get('P') }, sdk: { evidence: missing.status, status: result.status, submissions }, effects: { executions } };
}

async function projects() {
    const db = new dh.SQLiteDatabaseElement(':memory:');
    try {
        db.transaction(tx => {
            tx.run('CREATE TABLE project(id TEXT PRIMARY KEY, rev INTEGER, seed INTEGER, display TEXT, tokenizer TEXT)', []);
            tx.run("INSERT INTO project VALUES('P',7,0,'old','T1')", []);
        });
        const read = principal => db.transaction(tx => tx.get('SELECT * FROM project WHERE id=? AND id=?', ['P', principal]));
        const update = () => db.transaction(tx => tx.run("UPDATE project SET rev=rev+1,display='new' WHERE id=? AND rev=?", ['P', 7]).changes);
        const plan = ({ id, seed, tokenizer }) => createHash('sha256').update(JSON.stringify([id, Number(seed), tokenizer])).digest('hex');
        const old = read('P');
        const cas = [update(), update()];
        const current = read('P');
        if (old.display === current.display)
            throw Error('display name not updated');
        const manifest = dh.DurableRebindManifest.declare(() => { });
        const acl = { P: true, Q: false };
        const permissions = { read: acl.P };
        const store = storeFor(manifest, { now: 1000 }, permissions);
        let hidden;
        try {
            const flow = flowFor(store, manifest, async (_, data) => ({ kind: 'complete', outcome: complete(data) }), {});
            const start = take(await flow.start('k1', plan(current)));
            take(await flow.resume(start.id, start.revision));
            if (take(flow.readResult(start.id)).outcome.value !== plan(current))
                throw Error('wrong project plan');
            permissions.read = acl.Q;
            const denied = flow.readResult(start.id);
            hidden = read('Q') === undefined && denied.kind === 'rejected' && denied.code === 'SCOPE_DENIED';
        }
        finally {
            store.close();
        }
        return { domain: { revision: Number(current.rev), seed: Number(current.seed), hidden,
                plans: [plan(old), plan(current), plan({ ...current, tokenizer: 'T2' })] }, sdk: { cas }, effects: { writes: cas[0] + cas[1] } };
    }
    finally {
        db.close();
    }
}
const control = () => ({
    limits: { maxWork: 30000000, maxActiveMs: 5000, maxWallMs: 10000, maxSettlementMs: 100, maxNoProgress: 5, maxEvents: 100, maxActiveScopes: 4 },
    knowledge: { maxItems: 10, equal: Object.is, current: () => ({ epoch: 0, context: { scope: 'P', revisions: new Map() } }) },
    current: () => true
});
const limits = { maxCalls: 40, maxSteps: 60, maxDepth: 4 };
const completion = { goal: 'P', requiredKnowledge: [], terminalReads: 0, validate: () => complete(undefined) };

async function region(input, policy) {
    const ctl = control();
    const definition = {
        id: 'policy', goal: 'P', replay: 'pure-read-only',
        limits: { maxWork: 20000000, maxDescendantDepth: 1, maxCandidateBytes: 16384, maxJsonDepth: 10, maxJsonItems: 1024,
            maxNodes: 1, maxBindings: 1, maxEdits: 1, maxProjectionBytes: 16384 },
        knowledge: ctl.knowledge, current: () => true, capabilities: [], contextSlots: {}, layout: [], requiredKnowledge: [], optionalKnowledge: [], constraints: [],
        plan: async (view) => complete({ source: 'native', proposal: { runId: view.runId, regionId: view.regionId,
                planRevision: view.planRevision ?? 0, factRevision: view.factRevision, action: 'finish', edits: [] } }),
        refresh: async () => complete({ observations: [], dependencies: [], changed: [], slotEvidence: {} }),
        admit: () => complete(), canSkip: () => complete(), canRebind: () => complete(),
        complete: () => complete(policy(input))
    };
    const run = await new dh.StandardWorkflowSession(limits, ctl).run(root => dh.runWorkflowRegion(root, definition, input), completion);
    if (run.status !== 'COMPLETE')
        throw Error(JSON.stringify(run));
    return run;
}

async function fit() {
    const domain = [], sdk = [];
    for (const [count, degraded] of [[799, false], [800, false], [1599, false], [1600, true], [1600, false]]) {
        const ab = evidence('ab', [count]), ba = evidence('ba', [1600]);
        const input = { ab: ab.value, ba: ba.value, degraded };
        const outcome = await region(input, x => {
            const min = Math.min(x.ab, x.ba);
            const stages = ['C_smoke'];
            if (min >= 800)
                stages.push('C0', 'C25');
            if (min >= 1600 && !x.degraded)
                stages.push('C50');
            return stages.filter(stage => stage !== 'C_smoke');
        });
        domain.push({ ...input, eligible: outcome.value });
        sdk.push([ab.status, ba.status, outcome.status]);
    }
    return { domain, sdk, effects: { training: 0 } };
}

async function edges() {
    const domain = [], sdk = [], skipReceipts = [];
    for (const name of ['success', 'policy-skip', 'wait', 'cancel', 'failure', 'resource', 'no-reason']) {
        const state = name === 'no-reason' ? 'policy-skip' : name;
        const reason = name === 'policy-skip' ? 'retain-J' : '';
        const result = await region({ C50: { state, reason }, D2: { state, reason } }, p => ({
            C_select: p.C50.state === 'success' || (p.C50.state === 'policy-skip' && p.C50.reason.length > 0),
            E1: p.D2.state === 'success'
        }));
        domain.push({ case: name, ...result.value });
        sdk.push(result.status);
        if (state === 'policy-skip' && reason) {
            for (const stage of ['D1', 'D2'])
                skipReceipts.push({ stage, reason, receipt: 'k1-' + stage });
        }
    }
    return { domain, sdk, effects: { skipReceipts } };
}

function storeFor(declarations, clock, permissions) {
    const yes = () => accepted(true);
    const policy = {
        authorize: q => permissions[q.action] === false ? { kind: 'rejected', code: 'SCOPE_DENIED' } : yes(),
        currentOwner: () => ({ id: 'worker', hostId: 'here', processId: process.pid, incarnationNonce: 'first' }),
        trustedNow: () => accepted({ wallMs: clock.now, sourceId: 'fake' }),
        confirmContinuity: yes, confirmExclusiveMaintenance: yes, confirmFormerStopped: yes, verifyCurrentness: yes
    };
    return take(dh.ClientWorkflowStoreElement.open({ namespace: 'P', storeId: 'app', path: ':memory:', declarations, policy }, 'create-new'));
}

function flowFor(store, manifest, run, memory) {
    const codec = { id: 'text', version: 1, encode: String, decode: accepted };
    const pin = { definitionId: 'P', version: '1', packageId: 'studio', packageDigest: 'a'.repeat(64),
        schemaVersion: 1, codecId: 'text', codecVersion: 1, codecManifestDigest: '0'.repeat(64) };
    const d = { pin, input: codec, state: codec, output: codec, memory, manifest, limits, control, completion,
        initialize: state => ({ next: 'run', state }), continuations: { run } };
    pin.codecManifestDigest = take(dh.DurableRebindManifest.definitionDigest(d));
    return take(store.bind(d));
}

async function admission() {
    const domain = [], sdk = [], inferences = [], dispatch = [];
    for (const name of ['valid', 'expired', 'lease', 'invalid', 'late']) {
        const clock = { now: 1000 };
        const lease = clock.now + 100;
        const manifest = dh.DurableRebindManifest.declare(() => { });
        const store = storeFor(manifest, clock, {});
        try {
            const decision = [];
            const request = { decisionId: 'stage', revision: '7', goal: 'P', factsRef: 'facts', planRef: 'plan', assetRefs: [],
                context: { seed: 0 }, candidates: [{ id: 'C0', definition: 'dry run' }] };
            const adapter = { id: 'local', revision: '1', limits: { requestBytes: 4096, responseBytes: 1024, timeoutMs: 2500 },
                infer: async () => {
                    inferences.push(name);
                    if (name === 'late')
                        take(store.control(start.id, 0, 'cancel'));
                    return { kind: 'choice', candidateId: name === 'invalid' ? 'C99' : 'C0' };
                } };
            const flow = flowFor(store, manifest, async (ctx, value) => {
                const result = await new dh.TypedDecisionElement(adapter).decide(ctx.root, request, () => clock.now < lease);
                decision.push(result.status);
                if (result.status === 'COMPLETE' && result.value.candidateId === 'C0' && clock.now < lease && !ctx.root.signal.aborted)
                    dispatch.push(name);
                return { kind: 'complete', outcome: dispatch.includes(name) ? complete(value) : { status: 'REJECT', reason: { code: 'BLOCKED', message: 'admission denied' } } };
            }, {});
            const start = take(await flow.start('k1', 'seed0'));
            if (name === 'expired')
                clock.now += 10000;
            if (name === 'lease')
                clock.now = lease;
            const reply = await flow.resume(start.id, 0);
            const terminal = take(store.inspect(start.id));
            domain.push({ case: name, eligible: dispatch.includes(name) });
            sdk.push({ phase: terminal.phase, decision, resume: reply.kind });
        }
        finally {
            store.close();
        }
    }
    return { domain, sdk, effects: { inferences, dispatch } };
}

async function experience() {
    const facts = [], suggestions = [], domain = [], reports = [];
    for (const [name, counts, gain] of [['missing', [1600], 2], ['denominator', [1599, 1600], 2], ['flat', [1600, 1600], 0], ['negative', [1600, 1600], -1], ['positive', [1600, 1600], 1]]) {
        reports.push({ case: name, counts, gain });
    }
    const scope = { kind: 'task', id: 'P' };
    const note = { codec: { id: 'text', version: 1, encode: String, decode: accepted }, scopes: ['task', 'workflow'], retentionMs: 500,
        maxEntries: 10, confirm: c => accepted({ value: c.value, confirmation: { status: 'confirmed', source: c.provenance[0] } }) };
    const history = { id: 'history', pin: 'v1', fields: { note } };
    const manifest = dh.DurableRebindManifest.declare(r => r.memory(history));
    const permissions = { 'memory-read': true };
    const store = storeFor(manifest, { now: 1000 }, permissions);
    const projections = [];
    try {
        const memory = take(store.memory(history));
        const ref = take(memory.capture('note', scope, { origin: 'user', value: JSON.stringify(reports), sources: [],
            provenance: [{ scope, sourceId: 'report', revision: '7' }] }));
        for (const { case: name, counts, gain } of JSON.parse(take(memory.read('note', ref)).value)) {
            const items = ['ab', 'ba'].map((direction, i) => evidence(direction, counts.slice(i, i + 1)));
            const comparable = items.every(item => item.status === 'resolved' && item.value === 1600);
            facts.push(name);
            if (comparable && gain > 0)
                suggestions.push(name);
            domain.push({ case: name, comparable, choice: suggestions.includes(name) ? 'candidate' : 'J' });
        }
        const flow = flowFor(store, manifest, async (ctx, value) => {
            for (const grant of [true, false]) {
                permissions['memory-read'] = grant;
                const answer = dh.selectMemoryContext(ctx.root, ctx.memory, 2, 4096, { required: [ref], optional: [] });
                projections.push(answer.code ?? answer.kind);
            }
            return { kind: 'complete', outcome: complete(value) };
        }, history.fields);
        const start = take(await flow.start('k1', 'P'));
        take(memory.handoff(ref, { kind: 'workflow', id: start.id }));
        const terminal = take(await flow.resume(start.id, 0));
        return { domain, sdk: { projections, phase: terminal.phase }, effects: { facts, suggestions, automatic: 0 } };
    }
    finally {
        store.close();
    }
}
console.log(JSON.stringify({ R01: await chat(), R02: await projects(), R03: await fit(), R04: await edges(), R07: await admission(), R08: await experience() }));
