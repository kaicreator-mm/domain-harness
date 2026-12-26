/** A02 base TS reference scenarios — ECMA-262 Number::toString notation thresholds (A02-fix).
 *
 * One scenario family `base-number-to-string`. Each case feeds a single TV `num` (an exact IEEE754
 * double; the wire payload is the 16-hex-digit bit pattern, so values cross the language boundary
 * bit-exactly) to the probe `String(v)` — the ECMAScript number formatting that the Python
 * `domain_harness.base._numbers.js_number_to_string` must reproduce.
 *
 * Inputs straddle BOTH sides of the fixed-point notation boundaries (ECMA-262: fixed point iff
 * 1e-6 <= |x| < 1e21):
 *   - lower boundary: 1e-6 / 1.5e-6 / 1e-5 (fixed) vs 9.999999e-7 / 1e-7 (exponential)
 *   - upper boundary: 1e20 / 1.5e20 / 123456789012345680000 (fixed) vs 1e21 (exponential)
 * plus -0, 0, the minimum subnormal 5e-324, MAX_VALUE 1.7976931348623157e308, and the negatives of
 * every boundary value. The A01 value/js-probe records only had one side of each threshold, so a
 * mutation narrowing the implementation's fixed-point range (lower 1e-6 -> 1e-5, upper 1e21 -> 1e20)
 * went uncaught; this family closes that gap (each mutation is caught by the recorded cases).
 *
 * Manual expectations live in ../manual/expectations.json and were written from the ECMA-262
 * Number::toString notation-selection rules, committed BEFORE the first recorder run (PROTOCOL §7.3).
 */
import { encode as E } from '../../../validation/oracle/ts/tagged.mjs';

export const extraModules = [];

/** The probe: JS String(v) for one decoded number. A language builtin — no SDK module involved. */
function runToString(_api, args) {
  return String(args[0]);
}

const numCase = (name, value) => ({
  case: `base-number-to-string/${name}`,
  input: [E(value)],
  run: runToString,
});

export const scenarios = [
  {
    name: 'base-number-to-string',
    cases: [
      // Lower boundary of the fixed-point range: 1e-6 is the smallest magnitude printed fixed-point.
      numCase('1e-6', 1e-6),
      numCase('-1e-6', -1e-6),
      numCase('9.999999e-7', 9.999999e-7),
      numCase('-9.999999e-7', -9.999999e-7),
      numCase('1.5e-6', 1.5e-6),
      numCase('-1.5e-6', -1.5e-6),
      numCase('1e-7', 1e-7),
      numCase('-1e-7', -1e-7),
      numCase('1e-5', 1e-5),
      numCase('-1e-5', -1e-5),
      // Upper boundary: 1e21 is the smallest magnitude printed exponential.
      numCase('1e20', 1e20),
      numCase('-1e20', -1e20),
      numCase('1.5e20', 1.5e20),
      numCase('-1.5e20', -1.5e20),
      numCase('123456789012345680000', 123456789012345680000),
      numCase('-123456789012345680000', -123456789012345680000),
      numCase('1e21', 1e21),
      numCase('-1e21', -1e21),
      // Zero sign, extreme magnitudes.
      numCase('neg-zero', -0),
      numCase('zero', 0),
      numCase('5e-324', 5e-324),
      numCase('-5e-324', -5e-324),
      numCase('1.7976931348623157e308', 1.7976931348623157e308),
      numCase('-1.7976931348623157e308', -1.7976931348623157e308),
    ],
  },
];
