/** B06 前台命令 (CliElement) TS reference scenarios.
 *
 * Each case carries a plain-object spec TV in `input`; `run` rebuilds the executable/argv/options
 * against Node's `process.execPath` and a fixed child script per `mode`. Returned observations are
 * only the public `run` outcome: stdout text on success or `Error(CLI_*)` on rejection, never paths,
 * pids or timings (brief §9).
 */
import os from 'node:os';
import { existsSync, mkdtempSync, rmSync } from 'node:fs';
import { join } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { encode as E } from '../../../validation/oracle/ts/tagged.mjs';

const NODE = process.execPath;

const SCRIPTS = {
  echo: 'process.stdin.pipe(process.stdout)',
  'argv-json': 'process.stdout.write(JSON.stringify(process.argv.slice(1)))',
  ok: 'process.stdout.write("ok")',
  'write-text': 'process.stdout.write(process.argv[1])',
  quiet: '0',
  'stderr-exit': 'process.stderr.write(process.argv[1]);process.exitCode=Number(process.argv[2])',
  both: 'process.stdout.write(process.argv[1]);process.stderr.write(process.argv[2]);process.exitCode=Number(process.argv[3])',
  'overflow-hold': 'process.stdout.write("x".repeat(Number(process.argv[1])));setInterval(()=>{},1000)',
  'stderr-overflow-hold': 'process.stderr.write("e".repeat(Number(process.argv[1])));setInterval(()=>{},1000)',
  'write-hold': 'process.stdout.write(process.argv[1]);setInterval(()=>{},1000)',
  'large-both': 'process.stdout.write("a".repeat(Number(process.argv[1])));process.stderr.write("b".repeat(Number(process.argv[2])))',
  sleep: 'setInterval(()=>{},1000)',
  'swallow-stdin-timeout': 'let d="";process.stdin.on("data",c=>{d+=c.toString("utf8")});process.stdin.on("end",()=>{process.stdout.write("got:"+d);setInterval(()=>{},1000)})',
  'raw-hex': 'require("node:fs").writeSync(1, Buffer.from(process.argv[1], "hex"))',
  'split-utf8': 'const fs=require("node:fs");fs.writeSync(1,Buffer.from(process.argv[1],"hex"));setTimeout(()=>{fs.writeSync(1,Buffer.from(process.argv[2],"hex"))},40)',
  'grandchild-ok': 'require("node:child_process").spawn(process.execPath,["-e","setTimeout(()=>process.exit(0),400)"],{stdio:"ignore",detached:true}).unref();process.stdout.write("ok")',
  'active-abort': 'require("node:fs").writeFileSync(process.argv[1],String(process.pid));setInterval(()=>{},1000)',
};

function ctorArgs(spec) {
  const hasT = Object.hasOwn(spec, 'timeoutMs');
  const hasM = Object.hasOwn(spec, 'maxOutputBytes');
  if (!hasT && !hasM) return [];
  return [hasT ? spec.timeoutMs : undefined, hasM ? spec.maxOutputBytes : undefined];
}

function fileAndArgs(spec) {
  const mode = spec.mode ?? 'ok';
  const script = SCRIPTS[mode];
  if (script === undefined) throw new Error(`UNKNOWN_MODE ${mode}`);
  const spawnKind = spec.spawn ?? 'node';
  const extra = spec.argv ?? [];
  if (spawnKind === 'missing') return { file: 'dh-b06-missing-exec-4c8f19', args: [...extra] };
  if (spawnKind === 'empty') return { file: '', args: [...extra] };
  if (spawnKind === 'nul-file') return { file: 'bad\0file', args: [...extra] };
  if (spawnKind === 'dir') return { file: os.tmpdir(), args: [] };
  return { file: NODE, args: ['-e', script, ...extra] };
}

function baseOptions(spec) {
  const options = {};
  if (Object.hasOwn(spec, 'stdin')) options.stdin = spec.stdin;
  if (Object.hasOwn(spec, 'maxInputBytes')) options.maxInputBytes = spec.maxInputBytes;
  if (spec.signal === 'pre-aborted') {
    const c = new AbortController();
    c.abort();
    options.signal = c.signal;
  } else if (spec.signal === 'null') {
    options.signal = null;
  }
  return options;
}

function callRun(cli, file, args, options, spec) {
  if (spec.optionsMode === 'omit') return cli.run(file, args);
  if (spec.optionsMode === 'null') return cli.run(file, args, null);
  if (spec.optionsMode === 'undefined') return cli.run(file, args, undefined);
  if (spec.optionsMode === 'non-dict') return cli.run(file, args, 5);
  return cli.run(file, args, options);
}

async function runDefault(api, args) {
  const spec = args[0] ?? {};
  const cli = new api.CliElement(...ctorArgs(spec));
  const { file, args: argv } = fileAndArgs(spec);
  return callRun(cli, file, argv, baseOptions(spec), spec);
}

async function runActiveAbort(api, args) {
  const spec = args[0] ?? {};
  const cli = new api.CliElement(...ctorArgs(spec));
  const dir = mkdtempSync(join(os.tmpdir(), 'dh-b06-abort-'));
  const marker = join(dir, 'pid');
  const controller = new AbortController();
  try {
    const pending = cli.run(NODE, ['-e', SCRIPTS['active-abort'], marker], {
      ...baseOptions(spec), signal: controller.signal,
    });
    let ready = false;
    for (let i = 0; i < 500; i += 1) {
      if (existsSync(marker)) { ready = true; break; }
      await delay(10);
    }
    if (!ready) {
      controller.abort();
      await pending.catch(() => undefined);
      throw new Error('MARKER_TIMEOUT');
    }
    controller.abort();
    return await pending;
  } finally {
    controller.abort();
    rmSync(dir, { recursive: true, force: true });
  }
}

async function runConcurrent(api, args) {
  const spec = args[0] ?? {};
  const cli = new api.CliElement(...ctorArgs(spec));
  const runBoth = values => cli.run(NODE, ['-e', SCRIPTS.both, ...values]);
  return await Promise.allSettled([
    runBoth(['abc', 'xy', '0']),
    runBoth(['abc', 'xyz', '0']),
    runBoth(['abc', '', '0']),
  ]);
}

async function runAfterFailure(api, args) {
  const spec = args[0] ?? {};
  const cli = new api.CliElement(...ctorArgs(spec));
  let first = '';
  try {
    await cli.run(NODE, ['-e', SCRIPTS['overflow-hold'], '2000']);
  } catch (error) {
    first = error.message;
  }
  const ok = await cli.run(NODE, ['-e', SCRIPTS.ok]);
  return { first, ok };
}

const RUNNERS = {
  'active-abort': runActiveAbort,
  'concurrent': runConcurrent,
  'after-failure': runAfterFailure,
};

function c(name, spec = {}) {
  const caseName = `cli/${name}`;
  return {
    case: caseName,
    input: [E(spec)],
    run: RUNNERS[name] ?? runDefault,
  };
}

const argvSpecials = ['x; & $y', 'a b', '', '中文', '🙂', '"q"', "'s'", '%PATH%', '|p', '>r', '*?'];

export const scenarios = [
  {
    name: 'cli',
    cases: [
      c('ctor-default', {}),
      c('ctor-explicit-undefined', { timeoutMs: undefined, maxOutputBytes: undefined }),
      c('ctor-max-upper-bound', { timeoutMs: 2_147_483_647, maxOutputBytes: 2_147_483_647 }),
      c('ctor-float-int', { timeoutMs: 5000.0, maxOutputBytes: 16.0 }),
      c('ctor-timeout-zero', { timeoutMs: 0 }),
      c('ctor-timeout-neg-zero', { timeoutMs: -0.0 }),
      c('ctor-timeout-neg', { timeoutMs: -1 }),
      c('ctor-timeout-frac', { timeoutMs: 1.5 }),
      c('ctor-timeout-nan', { timeoutMs: NaN }),
      c('ctor-timeout-inf', { timeoutMs: Infinity }),
      c('ctor-timeout-neg-inf', { timeoutMs: -Infinity }),
      c('ctor-timeout-too-big', { timeoutMs: 2_147_483_648 }),
      c('ctor-timeout-bool', { timeoutMs: true }),
      c('ctor-timeout-null', { timeoutMs: null }),
      c('ctor-timeout-string', { timeoutMs: '100' }),
      c('ctor-max-zero', { maxOutputBytes: 0 }),
      c('ctor-max-neg', { maxOutputBytes: -5 }),
      c('ctor-max-frac', { maxOutputBytes: 2.5 }),
      c('ctor-max-nan', { maxOutputBytes: NaN }),
      c('ctor-max-too-big', { maxOutputBytes: 2_147_483_648 }),
      c('ctor-max-null', { maxOutputBytes: null }),

      c('run-max-input-zero', { mode: 'echo', stdin: 'a', maxInputBytes: 0 }),
      c('run-max-input-nan', { maxInputBytes: NaN }),
      c('run-max-input-frac', { maxInputBytes: 0.5 }),
      c('run-max-input-too-big', { maxInputBytes: 2_147_483_648 }),
      c('run-max-input-bool', { maxInputBytes: true }),
      c('run-max-input-null-default', { mode: 'echo', stdin: 'hello', maxInputBytes: null }),
      c('run-max-input-undef-default', { mode: 'echo', stdin: 'hello', maxInputBytes: undefined }),
      c('pre-limit-before-abort', { stdin: 'a', maxInputBytes: 0, signal: 'pre-aborted' }),
      c('pre-abort-before-stdin-type', { stdin: 123, signal: 'pre-aborted' }),
      c('pre-abort-before-input-limit', { stdin: '中文🙂', maxInputBytes: 1, signal: 'pre-aborted' }),
      c('pre-abort-before-spawn', { spawn: 'missing', signal: 'pre-aborted' }),
      c('input-null', { stdin: null }),
      c('input-num-zero', { stdin: 0 }),
      c('input-bool-false', { stdin: false }),
      c('input-array', { stdin: [] }),
      c('input-undef-means-none', { mode: 'quiet', stdin: undefined }),
      c('input-limit-exact-utf8', { mode: 'echo', stdin: '中文🙂', maxInputBytes: 10 }),
      c('input-limit-over-utf8', { mode: 'echo', stdin: '中文🙂', maxInputBytes: 9 }),
      c('input-limit-default-exact', { mode: 'echo', stdin: 'x'.repeat(65_536), timeoutMs: 8000 }),
      c('input-limit-default-over', { mode: 'echo', stdin: 'x'.repeat(65_537) }),
      c('input-lone-surrogate-exact', { mode: 'echo', stdin: '\ud800', maxInputBytes: 3 }),
      c('input-lone-surrogate-over', { mode: 'echo', stdin: '\ud800', maxInputBytes: 2 }),
      c('options-null', { optionsMode: 'null', mode: 'write-text', argv: ['ok-null'] }),
      c('options-undefined', { optionsMode: 'undefined' }),
      c('options-omit', { optionsMode: 'omit' }),
      c('options-non-dict', { optionsMode: 'non-dict' }),
      c('signal-null', { signal: 'null' }),

      c('spawn-missing-file', { spawn: 'missing' }),
      c('spawn-empty-file', { spawn: 'empty' }),
      c('spawn-nul-file', { spawn: 'nul-file' }),
      c('spawn-directory', { spawn: 'dir' }),
      c('spawn-nul-arg', { mode: 'ok', argv: ['secret\0input'] }),
      c('argv-literal-specials', { mode: 'argv-json', argv: argvSpecials }),
      c('argv-empty', { mode: 'argv-json', argv: [] }),

      c('ok-stdout', { mode: 'write-text', argv: ['hello world'] }),
      c('quiet-stdout', { mode: 'quiet' }),
      c('stderr-discarded-on-success', { mode: 'both', argv: ['out', 'err-noise', '0'] }),
      c('stderr-exit-sanitized-7', { mode: 'stderr-exit', argv: ['PRIVATE_INPUT_MARKER', '7'] }),
      c('exit-1', { mode: 'stderr-exit', argv: ['', '1'] }),
      c('exit-42', { mode: 'stderr-exit', argv: ['x', '42'] }),
      c('exit-255', { mode: 'stderr-exit', argv: ['', '255'] }),
      c('limit-combined-exact', { mode: 'both', argv: ['abc', 'xy', '0'], maxOutputBytes: 5, timeoutMs: 5000 }),
      c('limit-combined-over', { mode: 'both', argv: ['abc', 'xyz', '0'], maxOutputBytes: 5, timeoutMs: 5000 }),
      c('limit-stderr-only-over', { mode: 'stderr-overflow-hold', argv: ['64'], maxOutputBytes: 5, timeoutMs: 5000 }),
      c('limit-stdout-hold-over', { mode: 'overflow-hold', argv: ['64'], maxOutputBytes: 63, timeoutMs: 5000 }),
      c('limit-multibyte-exact', { mode: 'write-text', argv: ['中🙂'], maxOutputBytes: 7, timeoutMs: 5000 }),
      c('limit-multibyte-over', { mode: 'write-hold', argv: ['中🙂'], maxOutputBytes: 6, timeoutMs: 5000 }),
      c('limit-large-both-under', { mode: 'large-both', argv: ['90000', '90000'], maxOutputBytes: 200000, timeoutMs: 10000 }),
      c('utf8-invalid-bytes', { mode: 'raw-hex', argv: ['fffe80'] }),
      c('utf8-truncated', { mode: 'raw-hex', argv: ['e4b8'] }),
      c('utf8-surrogate-encoded', { mode: 'raw-hex', argv: ['eda080'] }),
      c('utf8-bom-preserved', { mode: 'raw-hex', argv: ['efbbbfa'] }),
      c('utf8-mixed-valid-invalid', { mode: 'raw-hex', argv: ['41e4b842'] }),
      c('utf8-split-multibyte', { mode: 'split-utf8', argv: ['f09f', '9880'], timeoutMs: 5000 }),
      c('timeout-sleep', { mode: 'sleep', timeoutMs: 300 }),
      c('timeout-swallow-stdin', { mode: 'swallow-stdin-timeout', stdin: 'abc', timeoutMs: 700 }),
      c('active-abort', { timeoutMs: 8000 }),
      c('concurrent', { timeoutMs: 5000, maxOutputBytes: 5 }),
      c('after-failure', { timeoutMs: 5000, maxOutputBytes: 16 }),
      c('grandchild-ok', { timeoutMs: 5000 }),
    ],
  },
];
