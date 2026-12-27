/** Deterministic replacement for the runtime's randomUUID source.
 *
 * Node snapshots the named exports of `node:crypto` when that module is first imported through
 * ESM, so the recorder installs this patch before ANY ESM import of node:crypto happens in the
 * process (see ts/record.mjs: install first, then dynamic-import everything else). While
 * `uuidHolder.current` is null the original crypto.randomUUID is used; the `fake-uuid` double
 * (registered on the model-run family) sets it to a per-case `m-uuid-<n>` sequence factory and
 * records every id it hands out on the observation ids channel. The Python side reproduces this by
 * monkeypatching its uuid source with the same sequence for the duration of one case.
 */
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const cryptoCjs = require('node:crypto');
const realRandomUUID = cryptoCjs.randomUUID;
const holder = { current: null };

export const uuidHolder = holder;

export function installDeterministicUuid() {
  cryptoCjs.randomUUID = () => (holder.current === null ? realRandomUUID() : holder.current());
}
