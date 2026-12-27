"""Generate the endpoint-host exception tables (``_uts46_table.py``) and the sampling-pin data
(``pins_data.py``) from Node probe outputs.

Usage (from anywhere; inputs are the probe files, NOT committed):

    python generate_tables.py <cp2-node.tsv> <cp-node.tsv> \
        [--node v22.23.3 --icu 78.3] [--out-table <path>] [--out-pins <path>]

The probe files are recorded with ``probe_cp.mjs`` / ``probe_cp2.mjs`` (see README.md). The
generator fail-closed verifies their SHA-256 against the reference recording constants below —
a different Node/ICU build must never silently produce different product tables. Steps:

1.  Classify every code point from the two-base probe (``a<cp>`` / ``ا<cp>``):
    mapped-to-nothing (ignored), blanket-rejected (residual disallowed, excluding C*/Z* which the
    algorithm rejects by general category, and excluding U+200C/U+200D which the ContextJ check
    owns), and per-code-point mapping truth.
2.  Verify the mapping approximation (per-code-point ``NFC(NFKC(c).casefold())`` plus the four
    UTS46 nontransitional overrides ß/ς/。/｡) reproduces Node's mapping for EVERY code point.
3.  Cross-check the leading-combining-mark table against Node's vendored list and the measured
    single-code-point probe.
4.  Emit the tables plus per-range edge pins (first/last/first-1/last+1) with Node-measured
    expected values into ``pins_data.py``.

Joining-class, virama and leading-combining tables below are extracted from Node v22.23.3's
vendored ada (nodejs/node ``deps/ada/ada.cpp``, constexpr ``combining`` / ``virama`` / ``R`` /
``L`` / ``D`` arrays); they are byte-identical to what Node enforces.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import unicodedata
from bisect import bisect_right
from pathlib import Path

HERE = Path(__file__).resolve().parent

ALEF = "\u0627"
ALEF_HOST = "xn--mgb"
JOINER_CPS = frozenset({0x200C, 0x200D})
# UTS46 nontransitional deviations from the naive NFKC+casefold rule:
#   ß  stays ß (casefold would fold to ss; only ẞ U+1E9E maps to ss)
#   ς  stays ς (nontransitional keeps final sigma; transitional would fold to σ)
#   。 U+3002 and ｡ U+FF61 map to the label separator '.' (U+FF0E already via NFKC)
MAP_OVERRIDES = {0x00DF: "\u00DF", 0x03C2: "\u03C2", 0x3002: ".", 0xFF61: "."}

# Reference recording (Controller-provided copy, re-recorded and verified byte-identical):
REF_SHA256 = {
    "cp-node.tsv": "93161a702516046e1d855843e994551e5509d988a2fbc21b2032c11361ae8de7",
    "cp2-node.tsv": "85d505b2ca19f874461a54425a181a9572d54b8406d6a45c74d401c08adfc5c2",
}
REF_NODE_VERSION = "v22.23.3"
REF_ICU_VERSION = "78.3"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
# URL-syntax characters the probes skip (probe_cp.mjs / probe_cp2.mjs) and surrogates:
SKIP_CPS = frozenset({0x23, 0x2F, 0x3A, 0x3F, 0x40, 0x5C, 0x25})
PROBE_MIN_CP = 0x21
# Path battery sampling pins (dispatch range boundaries + separators / dot / percent +
# surrogates + non-BMP): each entry is pinned in BOTH exhaustive probe positions.
PATH_PIN_CPS = (
    0x00, 0x09, 0x0A, 0x0D, 0x1F, 0x20, 0x21, 0x22, 0x25, 0x2E, 0x2F,
    0x3C, 0x3E, 0x5E, 0x60, 0x7B, 0x7C, 0x7D, 0x7E, 0x7F,
    0xD7FF, 0xD800, 0xDBFF, 0xDFFF, 0xE000, 0xFFFF, 0x10000, 0x10FFFF,
)

# ---------------------------------------------------------------- vendored ada tables (Node v22.23.3)

ADA_COMBINING_RANGES = (
    (0x300, 0x36F), (0x483, 0x489), (0x591, 0x5BD), (0x5BF, 0x5BF), (0x5C1, 0x5C2),
    (0x5C4, 0x5C5), (0x5C7, 0x5C7), (0x610, 0x61A), (0x64B, 0x65F), (0x670, 0x670),
    (0x6D6, 0x6DC), (0x6DF, 0x6E4), (0x6E7, 0x6E8), (0x6EA, 0x6ED), (0x711, 0x711),
    (0x730, 0x74A), (0x7A6, 0x7B0), (0x7EB, 0x7F3), (0x7FD, 0x7FD), (0x816, 0x819),
    (0x81B, 0x823), (0x825, 0x827), (0x829, 0x82D), (0x859, 0x85B), (0x8D3, 0x8E1),
    (0x8E3, 0x903), (0x93A, 0x93C), (0x93E, 0x94F), (0x951, 0x957), (0x962, 0x963),
    (0x981, 0x983), (0x9BC, 0x9BC), (0x9BE, 0x9C4), (0x9C7, 0x9C8), (0x9CB, 0x9CD),
    (0x9D7, 0x9D7), (0x9E2, 0x9E3), (0x9FE, 0x9FE), (0xA01, 0xA03), (0xA3C, 0xA3C),
    (0xA3E, 0xA42), (0xA47, 0xA48), (0xA4B, 0xA4D), (0xA51, 0xA51), (0xA70, 0xA71),
    (0xA75, 0xA75), (0xA81, 0xA83), (0xABC, 0xABC), (0xABE, 0xAC5), (0xAC7, 0xAC9),
    (0xACB, 0xACD), (0xAE2, 0xAE3), (0xAFA, 0xAFF), (0xB01, 0xB03), (0xB3C, 0xB3C),
    (0xB3E, 0xB44), (0xB47, 0xB48), (0xB4B, 0xB4D), (0xB55, 0xB57), (0xB62, 0xB63),
    (0xB82, 0xB82), (0xBBE, 0xBC2), (0xBC6, 0xBC8), (0xBCA, 0xBCD), (0xBD7, 0xBD7),
    (0xC00, 0xC04), (0xC3E, 0xC44), (0xC46, 0xC48), (0xC4A, 0xC4D), (0xC55, 0xC56),
    (0xC62, 0xC63), (0xC81, 0xC83), (0xCBC, 0xCBC), (0xCBE, 0xCC4), (0xCC6, 0xCC8),
    (0xCCA, 0xCCD), (0xCD5, 0xCD6), (0xCE2, 0xCE3), (0xD00, 0xD03), (0xD3B, 0xD3C),
    (0xD3E, 0xD44), (0xD46, 0xD48), (0xD4A, 0xD4D), (0xD57, 0xD57), (0xD62, 0xD63),
    (0xD81, 0xD83), (0xDCA, 0xDCA), (0xDCF, 0xDD4), (0xDD6, 0xDD6), (0xDD8, 0xDDF),
    (0xDF2, 0xDF3), (0xE31, 0xE31), (0xE34, 0xE3A), (0xE47, 0xE4E), (0xEB1, 0xEB1),
    (0xEB4, 0xEBC), (0xEC8, 0xECD), (0xF18, 0xF19), (0xF35, 0xF35), (0xF37, 0xF37),
    (0xF39, 0xF39), (0xF3E, 0xF3F), (0xF71, 0xF84), (0xF86, 0xF87), (0xF8D, 0xF97),
    (0xF99, 0xFBC), (0xFC6, 0xFC6), (0x102B, 0x103E), (0x1056, 0x1059), (0x105E, 0x1060),
    (0x1062, 0x1064), (0x1067, 0x106D), (0x1071, 0x1074), (0x1082, 0x108D), (0x108F, 0x108F),
    (0x109A, 0x109D), (0x135D, 0x135F), (0x1712, 0x1714), (0x1732, 0x1734), (0x1752, 0x1753),
    (0x1772, 0x1773), (0x17B4, 0x17D3), (0x17DD, 0x17DD), (0x180B, 0x180D), (0x1885, 0x1886),
    (0x18A9, 0x18A9), (0x1920, 0x192B), (0x1930, 0x193B), (0x1A17, 0x1A1B), (0x1A55, 0x1A5E),
    (0x1A60, 0x1A7C), (0x1A7F, 0x1A7F), (0x1AB0, 0x1AC0), (0x1B00, 0x1B04), (0x1B34, 0x1B44),
    (0x1B6B, 0x1B73), (0x1B80, 0x1B82), (0x1BA1, 0x1BAD), (0x1BE6, 0x1BF3), (0x1C24, 0x1C37),
    (0x1CD0, 0x1CD2), (0x1CD4, 0x1CE8), (0x1CED, 0x1CED), (0x1CF4, 0x1CF4), (0x1CF7, 0x1CF9),
    (0x1DC0, 0x1DF9), (0x1DFB, 0x1DFF), (0x20D0, 0x20F0), (0x2CEF, 0x2CF1), (0x2D7F, 0x2D7F),
    (0x2DE0, 0x2DFF), (0x302A, 0x302F), (0x3099, 0x309A), (0xA66F, 0xA672), (0xA674, 0xA67D),
    (0xA69E, 0xA69F), (0xA6F0, 0xA6F1), (0xA802, 0xA802), (0xA806, 0xA806), (0xA80B, 0xA80B),
    (0xA823, 0xA827), (0xA82C, 0xA82C), (0xA880, 0xA881), (0xA8B4, 0xA8C5), (0xA8E0, 0xA8F1),
    (0xA8FF, 0xA8FF), (0xA926, 0xA92D), (0xA947, 0xA953), (0xA980, 0xA983), (0xA9B3, 0xA9C0),
    (0xA9E5, 0xA9E5), (0xAA29, 0xAA36), (0xAA43, 0xAA43), (0xAA4C, 0xAA4D), (0xAA7B, 0xAA7D),
    (0xAAB0, 0xAAB0), (0xAAB2, 0xAAB4), (0xAAB7, 0xAAB8), (0xAABE, 0xAABF), (0xAAC1, 0xAAC1),
    (0xAAEB, 0xAAEF), (0xAAF5, 0xAAF6), (0xABE3, 0xABEA), (0xABEC, 0xABED), (0xFB1E, 0xFB1E),
    (0xFE00, 0xFE0F), (0xFE20, 0xFE2F), (0x101FD, 0x101FD), (0x102E0, 0x102E0),
    (0x10376, 0x1037A), (0x10A01, 0x10A03), (0x10A05, 0x10A06), (0x10A0C, 0x10A0F),
    (0x10A38, 0x10A3A), (0x10A3F, 0x10A3F), (0x10AE5, 0x10AE6), (0x10D24, 0x10D27),
    (0x10EAB, 0x10EAC), (0x10F46, 0x10F50), (0x11000, 0x11002), (0x11038, 0x11046),
    (0x1107F, 0x11082), (0x110B0, 0x110BA), (0x11100, 0x11102), (0x11127, 0x11134),
    (0x11145, 0x11146), (0x11173, 0x11173), (0x11180, 0x11182), (0x111B3, 0x111C0),
    (0x111C9, 0x111CC), (0x111CE, 0x111CF), (0x1122C, 0x11237), (0x1123E, 0x1123E),
    (0x112DF, 0x112EA), (0x11300, 0x11303), (0x1133B, 0x1133C), (0x1133E, 0x11344),
    (0x11347, 0x11348), (0x1134B, 0x1134D), (0x11357, 0x11357), (0x11362, 0x11363),
    (0x11366, 0x1136C), (0x11370, 0x11374), (0x11435, 0x11446), (0x1145E, 0x1145E),
    (0x114B0, 0x114C3), (0x115AF, 0x115B5), (0x115B8, 0x115C0), (0x115DC, 0x115DD),
    (0x11630, 0x11640), (0x116AB, 0x116B7), (0x1171D, 0x1172B), (0x1182C, 0x1183A),
    (0x11930, 0x11935), (0x11937, 0x11938), (0x1193B, 0x1193E), (0x11940, 0x11940),
    (0x11942, 0x11943), (0x119D1, 0x119D7), (0x119DA, 0x119E0), (0x119E4, 0x119E4),
    (0x11A01, 0x11A0A), (0x11A33, 0x11A39), (0x11A3B, 0x11A3E), (0x11A47, 0x11A47),
    (0x11A51, 0x11A5B), (0x11A8A, 0x11A99), (0x11C2F, 0x11C36), (0x11C38, 0x11C3F),
    (0x11C92, 0x11CA7), (0x11CA9, 0x11CB6), (0x11D31, 0x11D36), (0x11D3A, 0x11D3A),
    (0x11D3C, 0x11D3D), (0x11D3F, 0x11D45), (0x11D47, 0x11D47), (0x11D8A, 0x11D8E),
    (0x11D90, 0x11D91), (0x11D93, 0x11D97), (0x11EF3, 0x11EF6), (0x16AF0, 0x16AF4),
    (0x16B30, 0x16B36), (0x16F4F, 0x16F4F), (0x16F51, 0x16F87), (0x16F8F, 0x16F92),
    (0x16FE4, 0x16FE4), (0x16FF0, 0x16FF1), (0x1BC9D, 0x1BC9E), (0x1D165, 0x1D169),
    (0x1D16D, 0x1D172), (0x1D17B, 0x1D182), (0x1D185, 0x1D18B), (0x1D1AA, 0x1D1AD),
    (0x1D242, 0x1D244), (0x1DA00, 0x1DA36), (0x1DA3B, 0x1DA6C), (0x1DA75, 0x1DA75),
    (0x1DA84, 0x1DA84), (0x1DA9B, 0x1DA9F), (0x1DAA1, 0x1DAAF), (0x1E000, 0x1E006),
    (0x1E008, 0x1E018), (0x1E01B, 0x1E021), (0x1E023, 0x1E024), (0x1E026, 0x1E02A),
    (0x1E130, 0x1E136), (0x1E2EC, 0x1E2EF), (0x1E8D0, 0x1E8D6), (0x1E944, 0x1E94A),
    (0xE0100, 0xE01EF),
)

ADA_VIRAMA_RANGES = (
    (0x94D, 0x94D), (0x9CD, 0x9CD), (0xA4D, 0xA4D), (0xACD, 0xACD), (0xB4D, 0xB4D),
    (0xBCD, 0xBCD), (0xC4D, 0xC4D), (0xCCD, 0xCCD), (0xD3B, 0xD3C), (0xD4D, 0xD4D),
    (0xDCA, 0xDCA), (0xE3A, 0xE3A), (0xEBA, 0xEBA), (0xF84, 0xF84), (0x1039, 0x103A),
    (0x1714, 0x1714), (0x1734, 0x1734), (0x17D2, 0x17D2), (0x1A60, 0x1A60), (0x1B44, 0x1B44),
    (0x1BAA, 0x1BAB), (0x1BF2, 0x1BF3), (0x2D7F, 0x2D7F), (0xA806, 0xA806), (0xA82C, 0xA82C),
    (0xA8C4, 0xA8C4), (0xA953, 0xA953), (0xA9C0, 0xA9C0), (0xAAF6, 0xAAF6), (0xABED, 0xABED),
    (0x10A3F, 0x10A3F), (0x11046, 0x11046), (0x1107F, 0x1107F), (0x110B9, 0x110B9),
    (0x11133, 0x11134), (0x111C0, 0x111C0), (0x11235, 0x11235), (0x112EA, 0x112EA),
    (0x1134D, 0x1134D), (0x11442, 0x11442), (0x114C2, 0x114C2), (0x115BF, 0x115BF),
    (0x1163F, 0x1163F), (0x116B6, 0x116B6), (0x1172B, 0x1172B), (0x11839, 0x11839),
    (0x1193D, 0x1193E), (0x119E0, 0x119E0), (0x11A34, 0x11A34), (0x11A47, 0x11A47),
    (0x11A99, 0x11A99), (0x11C3F, 0x11C3F), (0x11D44, 0x11D45), (0x11D97, 0x11D97),
)

ADA_JOINING_R_RANGES = (
    (0x622, 0x625), (0x627, 0x627), (0x629, 0x629), (0x62F, 0x632), (0x648, 0x648),
    (0x671, 0x673), (0x675, 0x677), (0x688, 0x699), (0x6C0, 0x6C0), (0x6C3, 0x6CB),
    (0x6CD, 0x6CD), (0x6CF, 0x6CF), (0x6D2, 0x6D3), (0x6D5, 0x6D5), (0x6EE, 0x6EF),
    (0x710, 0x710), (0x715, 0x719), (0x71E, 0x71E), (0x728, 0x728), (0x72A, 0x72A),
    (0x72C, 0x72C), (0x72F, 0x72F), (0x74D, 0x74D), (0x759, 0x75B), (0x854, 0x854),
    (0x8AA, 0x8AC),
)

ADA_JOINING_L_RANGES = (
    (0xA872, 0xA872),
)

ADA_JOINING_D_RANGES = (
    (0x620, 0x620), (0x626, 0x626), (0x628, 0x628), (0x62A, 0x62E), (0x633, 0x63F),
    (0x641, 0x647), (0x649, 0x64A), (0x66E, 0x66F), (0x678, 0x687), (0x69A, 0x6BF),
    (0x6C1, 0x6C2), (0x6CC, 0x6CC), (0x6CE, 0x6CE), (0x6D0, 0x6D1), (0x6FA, 0x6FC),
    (0x6FF, 0x6FF), (0x712, 0x714), (0x71A, 0x71D), (0x71F, 0x727), (0x729, 0x729),
    (0x72B, 0x72B), (0x72D, 0x72E), (0x74E, 0x758), (0x75C, 0x766), (0x850, 0x853),
    (0x855, 0x855), (0x8A0, 0x8A0), (0x8A2, 0x8A9), (0x1807, 0x1807), (0x1820, 0x1877),
    (0x1887, 0x18A8), (0x18AA, 0x18AA), (0xA840, 0xA871),
)

ADA_BIDI_NONE_RANGES = (
    (0x61D, 0x61D), (0x870, 0x88E), (0x890, 0x891), (0x897, 0x89F), (0x8B5, 0x8B5),
    (0x8C8, 0x8D2), (0xC3C, 0xC3C), (0xC5D, 0xC5D), (0xCDD, 0xCDD), (0xCF3, 0xCF3),
    (0xECE, 0xECE), (0x170D, 0x170D), (0x1715, 0x1715), (0x171F, 0x171F), (0x180F, 0x180F),
    (0x1AC1, 0x1ACE), (0x1B4C, 0x1B4C), (0x1B4E, 0x1B4F), (0x1B7D, 0x1B7F), (0x1C89, 0x1C8A),
    (0x1DFA, 0x1DFA), (0x20C0, 0x20C0), (0x2427, 0x2429), (0x2C2F, 0x2C2F), (0x2C5F, 0x2C5F),
    (0x2E53, 0x2E5D), (0x2FFC, 0x2FFF), (0x31E4, 0x31E5), (0x31EF, 0x31EF), (0x9FFD, 0x9FFF),
    (0xA7C0, 0xA7C1), (0xA7CB, 0xA7CD), (0xA7D0, 0xA7D1), (0xA7D3, 0xA7D3), (0xA7D5, 0xA7DC),
    (0xA7F2, 0xA7F4), (0xFBC2, 0xFBC2), (0xFD40, 0xFD4F), (0xFDCF, 0xFDCF), (0xFDFE, 0xFDFF),
    (0x10570, 0x1057A), (0x1057C, 0x1058A), (0x1058C, 0x10592), (0x10594, 0x10595),
    (0x10597, 0x105A1), (0x105A3, 0x105B1), (0x105B3, 0x105B9), (0x105BB, 0x105BC),
    (0x105C0, 0x105F3), (0x10780, 0x10785), (0x10787, 0x107B0), (0x107B2, 0x107BA),
    (0x10D40, 0x10D65), (0x10D69, 0x10D85), (0x10D8E, 0x10D8F), (0x10EC2, 0x10EC4),
    (0x10EFC, 0x10EFF), (0x10F70, 0x10F89), (0x11070, 0x11075), (0x110C2, 0x110C2),
    (0x1123F, 0x11241), (0x11380, 0x11389), (0x1138B, 0x1138B), (0x1138E, 0x1138E),
    (0x11390, 0x113B5), (0x113B7, 0x113C0), (0x113C2, 0x113C2), (0x113C5, 0x113C5),
    (0x113C7, 0x113CA), (0x113CC, 0x113D5), (0x113D7, 0x113D8), (0x113E1, 0x113E2),
    (0x116B9, 0x116B9), (0x116D0, 0x116E3), (0x11740, 0x11746), (0x11AB0, 0x11ABF),
    (0x11B00, 0x11B09), (0x11BC0, 0x11BE1), (0x11BF0, 0x11BF9), (0x11F00, 0x11F10),
    (0x11F12, 0x11F3A), (0x11F3E, 0x11F5A), (0x12F90, 0x12FF2), (0x1342F, 0x1342F),
    (0x13439, 0x13455), (0x13460, 0x143FA), (0x16100, 0x16139), (0x16A70, 0x16ABE),
    (0x16AC0, 0x16AC9), (0x16D40, 0x16D79), (0x18CFF, 0x18CFF), (0x1AFF0, 0x1AFF3),
    (0x1AFF5, 0x1AFFB), (0x1AFFD, 0x1AFFE), (0x1B11F, 0x1B122), (0x1B132, 0x1B132),
    (0x1B155, 0x1B155), (0x1CC00, 0x1CCF9), (0x1CD00, 0x1CEB3), (0x1CF00, 0x1CF2D),
    (0x1CF30, 0x1CF46), (0x1CF50, 0x1CFC3), (0x1D1E9, 0x1D1EA), (0x1D2C0, 0x1D2D3),
    (0x1DF00, 0x1DF1E), (0x1DF25, 0x1DF2A), (0x1E030, 0x1E06D), (0x1E08F, 0x1E08F),
    (0x1E290, 0x1E2AE), (0x1E4D0, 0x1E4F9), (0x1E5D0, 0x1E5FA), (0x1E5FF, 0x1E5FF),
    (0x1E7E0, 0x1E7E6), (0x1E7E8, 0x1E7EB), (0x1E7ED, 0x1E7EE), (0x1E7F0, 0x1E7FE),
    (0x1F6DC, 0x1F6DF), (0x1F774, 0x1F776), (0x1F77B, 0x1F77F), (0x1F7D9, 0x1F7D9),
    (0x1F7F0, 0x1F7F0), (0x1F8B2, 0x1F8BB), (0x1F8C0, 0x1F8C1), (0x1F979, 0x1F979),
    (0x1F9CC, 0x1F9CC), (0x1FA75, 0x1FA77), (0x1FA7B, 0x1FA7C), (0x1FA87, 0x1FA89),
    (0x1FA8F, 0x1FA8F), (0x1FAA9, 0x1FAAF), (0x1FAB7, 0x1FABF), (0x1FAC3, 0x1FAC6),
    (0x1FACE, 0x1FACF), (0x1FAD7, 0x1FADC), (0x1FADF, 0x1FAE9), (0x1FAF0, 0x1FAF8),
    (0x1FBCB, 0x1FBEF), (0x2A6DE, 0x2A6DF), (0x2B735, 0x2B739), (0x2EBF0, 0x2EE5D),
    (0x31350, 0x323AF),
)

# ada dir table entries whose class differs from Python unicodedata (3.12/3.13):
# U+1171E / U+1734 are NSM in ada but L in Unicode 15.x; the five U+1D6xx/1D7xx
# mathematical fullwidth variants are L in ada but ON in Unicode 15.x.
_ADA_BIDI_CLASS_OVERRIDES = {
    0x1734: "NSM", 0x1171E: "NSM", 0x1D6C1: "L", 0x1D6FB: "L", 0x1D735: "L", 0x1D76F: "L", 0x1D7A9: "L"
}


# ---------------------------------------------------------------- truth loading + classification

def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_cp2(path: Path) -> dict[int, tuple[str, str]]:
    rows: dict[int, tuple[str, str]] = {}
    with open(path, encoding="utf-8", newline="") as f:
        for line in f:
            cp, a, alef = line.rstrip("\r\n").split("\t")
            rows[int(cp, 16)] = (a, alef)
    return rows


def load_cp1(path: Path) -> dict[int, str]:
    rows: dict[int, str] = {}
    with open(path, encoding="utf-8", newline="") as f:
        for line in f:
            cp, host = line.rstrip("\r\n").split("\t")
            rows[int(cp, 16)] = host
    return rows


def cell_mapped(host: str, base: str) -> str | None:
    """Node hostname for a '<base><mapped>' label -> the mapped string (None when rejected).

    The recorded label went through UTS46 mapping + NFC, so the decoded label may have composed
    base+mark (e.g. 'a'+U+0301 -> 'a\\u0301' -> hostname xn--0ca decodes to 'a\\u0301'); strip the
    base from the NFD form and re-compose. A hostname of exactly '!' is ambiguous with the
    failure marker for single-code-point probes; callers disambiguate via the mapping truth.
    """
    if host == "!":
        return None
    if host.startswith("xn--"):
        try:
            label = host[4:].encode("ascii").decode("punycode")
        except Exception:  # noqa: BLE001 - undecodable ACE is treated as rejected
            return None
    else:
        label = host
    nfd = unicodedata.normalize("NFD", label)
    if not nfd.startswith(base):
        return None
    return unicodedata.normalize("NFC", nfd[len(base):])


def ranges_of(cps) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    start = prev = None
    for c in sorted(cps):
        if start is None:
            start = prev = c
        elif c == prev + 1:
            prev = c
        else:
            out.append((start, prev))
            start = prev = c
    if start is not None:
        out.append((start, prev))
    return out


def predicted_mapping(ch: str) -> str:
    """The product's per-code-point mapping approximation (with whole-run NFC applied)."""
    cp = ord(ch)
    if cp in MAP_OVERRIDES:
        return unicodedata.normalize("NFC", MAP_OVERRIDES[cp])
    return unicodedata.normalize("NFC", unicodedata.normalize("NFKC", ch).casefold())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cp2_tsv")
    parser.add_argument("cp1_tsv")
    parser.add_argument("--node", default=REF_NODE_VERSION)
    parser.add_argument("--icu", default=REF_ICU_VERSION)
    parser.add_argument("--out-table", default=str(HERE.parent.parent.parent / "src" / "domain_harness" / "model" / "_uts46_table.py"))
    parser.add_argument("--out-pins", default=str(HERE / "pins_data.py"))
    parser.add_argument("--path-tsv", default=None, help="probe_path.mjs output (two exhaustive path positions)")
    parser.add_argument("--path-random-tsv", default=None, help="probe_pathrandom.mjs output (provenance only)")
    parser.add_argument("--hrefset-jsonl", default=None, help="probe_hrefset.mjs output (provenance only)")
    args = parser.parse_args(argv)

    cp2_path, cp1_path = Path(args.cp2_tsv), Path(args.cp1_tsv)
    sha2, sha1 = sha256_file(cp2_path), sha256_file(cp1_path)
    mismatches = [name for name, got, want in (
        (cp2_path.name, sha2, REF_SHA256["cp2-node.tsv"]),
        (cp1_path.name, sha1, REF_SHA256["cp-node.tsv"]),
    ) if got != want]
    if mismatches:
        print(
            "PROVENANCE MISMATCH: " + ", ".join(mismatches)
            + " do not match the Node v22.23.3 / ICU 78.3 reference recording."
            + " Re-record with probe_cp.mjs / probe_cp2.mjs on that build and update REF_SHA256"
            + " / REF_NODE_VERSION / REF_ICU_VERSION in generate_tables.py consciously.",
            file=sys.stderr,
        )
        return 2

    cp2 = load_cp2(cp2_path)
    cp1 = load_cp1(cp1_path)
    missing = set(cp2) ^ set(cp1)
    if missing:
        print(f"cp probe coverage mismatch: {sorted(missing)[:8]!r}", file=sys.stderr)
        return 2

    ignore_cps: set[int] = set()
    mapping_truth: dict[int, str] = {}
    both_rejected: set[int] = set()
    accepted_a: set[int] = set()
    inconsistencies: list[int] = []
    for cp, (a_cell, alef_cell) in cp2.items():
        ma, mal = cell_mapped(a_cell, "a"), cell_mapped(alef_cell, ALEF)
        if ma is not None:
            accepted_a.add(cp)
            if mal is not None:
                if ma == "" and mal == "":
                    ignore_cps.add(cp)
                elif ma != mal:
                    inconsistencies.append(cp)
        elif mal is not None:
            pass  # a-base may lose to the Bidi rules while the AL-base label is accepted
        else:
            both_rejected.add(cp)
    if inconsistencies:
        print(f"a-base/alef-base mapping disagreements: {[hex(c) for c in inconsistencies[:20]]}", file=sys.stderr)
        return 2
    for cp in accepted_a:
        mapping_truth[cp] = cell_mapped(cp2[cp][0], "a")
    for cp, (a_cell, alef_cell) in cp2.items():
        if cp in accepted_a:
            continue
        mal = cell_mapped(alef_cell, ALEF)
        if mal is not None:
            mapping_truth[cp] = mal

    joiner_cps = {cp for cp in both_rejected if cp in JOINER_CPS}
    cz_cps: set[int] = set()
    cz_violations: list[int] = set()
    for cp in cp2:
        if cp in ignore_cps or cp in JOINER_CPS:
            continue
        cat = unicodedata.category(chr(cp))
        if cat.startswith(("C", "Z")):
            cz_cps.add(cp)
            if cp not in both_rejected:
                cz_violations.add(cp)
    if cz_violations:
        print(f"C*/Z* code points Node accepts: {[hex(c) for c in sorted(cz_violations)[:20]]}", file=sys.stderr)
        return 2

    residual_cps = both_rejected - ignore_cps - JOINER_CPS - cz_cps

    # mapping approximation must reproduce Node for every decodable code point
    mapping_diffs: list[tuple[int, str, str]] = []
    for cp, truth in sorted(mapping_truth.items()):
        pred = "" if cp in ignore_cps else predicted_mapping(chr(cp))
        if pred != truth:
            mapping_diffs.append((cp, truth, pred))
    if mapping_diffs:
        print(f"mapping approximation differs from Node for {len(mapping_diffs)} code points:", file=sys.stderr)
        for cp, truth, pred in mapping_diffs[:30]:
            print(f"  U+{cp:04X}: node={truth!r} pred={pred!r}", file=sys.stderr)
        return 2

    # Full verification of the single-code-point column: predicted rejection/acceptance must
    # match Node for EVERY probed code point. A single-char label is rejected exactly when
    # (a) its mapping is empty (empty domain fails), (b) its mapped first character is one of
    # Node's leading-combining marks, or (c) the code point is residual-disallowed / C*/Z* /
    # a joiner. A single-cell hostname of exactly '!' for a code point whose mapping is '!'
    # means accepted (the failure marker collides with that hostname only there).
    ada_combining = {cp for lo, hi in ADA_COMBINING_RANGES for cp in range(lo, hi + 1)}
    single_violations: list[tuple[int, str, str]] = []
    leading_mark_count = 0
    for cp, cell in cp1.items():
        if cp < PROBE_MIN_CP or cp in SKIP_CPS or 0xD800 <= cp <= 0xDFFF:
            continue
        truth = mapping_truth.get(cp)
        rejected_expected = (
            truth is None or truth == "" or (truth != "!" and ord(truth[0]) in ada_combining)
        )
        rejected_actual = cell == "!" and truth != "!"
        if truth is not None and truth != "" and truth != "!" and ord(truth[0]) in ada_combining:
            leading_mark_count += 1
        if rejected_expected != rejected_actual:
            single_violations.append((cp, cell, "reject" if rejected_expected else "accept"))
    if single_violations:
        print(f"single-code-point column mismatches: {len(single_violations)}", file=sys.stderr)
        for cp, cell, expected in single_violations[:20]:
            print(f"  U+{cp:04X}: node={cell!r} expected={expected}", file=sys.stderr)
        return 2

    ignore_rngs = ranges_of(ignore_cps)
    residual_rngs = ranges_of(residual_cps)

    # ---------------------------------------------------------------- emit _uts46_table.py
    tables = {
        "_UTS46_IGNORE_RANGES": ignore_rngs,
        "_UTS46_DISALLOWED_RANGES": residual_rngs,
        "_ADA_COMBINING_FIRST_RANGES": ADA_COMBINING_RANGES,
        "_ADA_VIRAMA_RANGES": ADA_VIRAMA_RANGES,
        "_ADA_JOINING_R_RANGES": ADA_JOINING_R_RANGES,
        "_ADA_JOINING_L_RANGES": ADA_JOINING_L_RANGES,
        "_ADA_JOINING_D_RANGES": ADA_JOINING_D_RANGES,
        "_ADA_BIDI_NONE_RANGES": ADA_BIDI_NONE_RANGES,
    }
    # tuple(): the payload must hash to exactly what the emitted module stores
    payload = "\n".join(f"{name} = {tuple(rngs)!r}" for name, rngs in tables.items())
    table_sha = hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def fmt_ranges(rngs: list[tuple[int, int]], indent: str = "    ") -> str:
        lines, line = [], indent
        for a, b in rngs:
            piece = f"(0x{a:X}, 0x{b:X}), "
            if len(line) + len(piece) > 96:
                lines.append(line.rstrip())
                line = indent
            line += piece
        if line.strip():
            lines.append(line.rstrip())
        return "\n".join(lines)

    parts = [
        '"""GENERATED — exception tables for WHATWG endpoint host parsing (do not edit by hand).',
        "",
        "Regenerate with: python tests/model/host_diff/generate_tables.py <cp2-node.tsv> <cp-node.tsv>",
        f"Source: Node {args.node} (ICU {args.icu}) new URL().hostname probes, TS baseline {TS_SHA}.",
        f"Probe input SHA-256: cp2-node.tsv {sha2}",
        f"                      cp-node.tsv {sha1}",
        f"Canonical table payload SHA-256: {table_sha}",
        "",
        "Statuses covered:",
        "- _UTS46_IGNORE_RANGES: UTS46 'ignored' code points (mapping deletes them).",
        "- _UTS46_DISALLOWED_RANGES: UTS46 'disallowed' residual — code points Node rejects in every",
        "  probed context and that are neither C*/Z* (rejected by general category in _wire.py)",
        "  nor U+200C/U+200D (owned by the ContextJ check).",
        "- _ADA_* tables: Node v22.23.3 vendored ada (deps/ada/ada.cpp) joining-class, virama,",
        "  leading-combining-mark and Bidi-direction data, used by the ContextJ and Bidi checks",
        "  in _wire.py. _ADA_BIDI_NONE_RANGES are code points assigned after ada's Bidi-table",
        "  snapshot (Unicode 13.0): ada's find_direction returns NONE for them, and",
        "  _ADA_BIDI_CLASS_OVERRIDES pins the seven covered code points whose ada class differs",
        "  from Python unicodedata 15.0/15.1.",
        '"""',
        "",
    ]
    for name, rngs in tables.items():
        comment = {
            "_UTS46_IGNORE_RANGES": f"# {len(rngs)} ranges / {len(ignore_cps)} code points (mapped to nothing)",
            "_UTS46_DISALLOWED_RANGES": f"# {len(rngs)} ranges / {len(residual_cps)} code points (UTS46 disallowed residual)",
            "_ADA_COMBINING_FIRST_RANGES": f"# {len(rngs)} ranges (labels must not begin with these)",
            "_ADA_VIRAMA_RANGES": f"# {len(rngs)} ranges (ContextJ: virama + joiner accepted)",
            "_ADA_JOINING_R_RANGES": f"# {len(rngs)} ranges (Joining_Type R)",
            "_ADA_JOINING_L_RANGES": f"# {len(rngs)} ranges (Joining_Type L)",
            "_ADA_JOINING_D_RANGES": f"# {len(rngs)} ranges (Joining_Type D)",
            "_ADA_BIDI_NONE_RANGES": f"# {len(rngs)} ranges (assigned code points absent from Node's vendored Bidi table -> ada direction NONE)",
        }[name]
        parts.append(comment)
        parts.append(f"{name} = (")
        parts.append(fmt_ranges(rngs))
        parts.append(")")
        parts.append("")
    parts.append("# ada Bidi class deltas vs Python unicodedata (see _wire.py _bidi_class)")
    parts.append("_ADA_BIDI_CLASS_OVERRIDES = " + repr(_ADA_BIDI_CLASS_OVERRIDES))
    parts.append("")
    out_table = Path(args.out_table)
    out_table.parent.mkdir(parents=True, exist_ok=True)
    out_table.write_text("\n".join(parts), encoding="utf-8", newline="\n")

    # ---------------------------------------------------------------- emit pins_data.py
    pin_rows: list[tuple[str, int, str, str]] = []
    for table_name, rngs in (("_UTS46_IGNORE_RANGES", ignore_rngs), ("_UTS46_DISALLOWED_RANGES", residual_rngs)):
        for lo, hi in rngs:
            for cp in {lo, hi, lo - 1, hi + 1}:
                if cp < PROBE_MIN_CP or cp in SKIP_CPS or 0xD800 <= cp <= 0xDFFF:
                    continue  # not covered by the probe inputs
                pin_rows.append((table_name, cp, cp2[cp][0], cp1.get(cp, "<unprobed>")))
    pin_payload = repr(pin_rows)
    pins_sha = hashlib.sha256(pin_payload.encode("utf-8")).hexdigest()
    path_doc_lines: list[str] = []
    path_assignment: list[str] = []
    if args.path_tsv:
        with open(args.path_tsv, encoding="utf-8", newline="") as f:
            path_by_cp = {int(line.split("\t")[0], 16): line.rstrip("\r\n").split("\t")[1:] for line in f}
        missing_path_cps = [cp for cp in PATH_PIN_CPS if cp not in path_by_cp]
        if missing_path_cps:
            print(f"path probe missing pinned code points: {[hex(c) for c in missing_path_cps]}", file=sys.stderr)
            return 2
        path_rows = [(cp, path_by_cp[cp][0], path_by_cp[cp][1]) for cp in PATH_PIN_CPS]
        path_random_sha = sha256_file(Path(args.path_random_tsv)) if args.path_random_tsv else "<not given>"
        hrefset_sha = sha256_file(Path(args.hrefset_jsonl)) if args.hrefset_jsonl else "<not given>"
        path_payload = repr(path_rows)
        path_pins_sha = hashlib.sha256(path_payload.encode("utf-8")).hexdigest()
        # the path pin documentation goes INSIDE the module docstring (before the closing quotes)
        path_doc_lines = [
            "",
            "Path differential pins (probe_path.mjs): each PATH_PINS row is",
            "(code_point, node_href_middle, node_href_end) where middle =",
            "https://a.example/v1/<cp>/chat/completions and end =",
            "https://api.example.com/v1/chat/completions<cp>; '!' = URL parse failed (the same",
            "marker is the literal hostname '!', an ambiguity that only affects accepted parses",
            "whose hostname is exactly '!').",
            f"Source: Node {args.node} (ICU {args.icu}); path probe sha256 {sha256_file(Path(args.path_tsv))};",
            f"pathrandom sha256 {path_random_sha}; hrefset sha256 {hrefset_sha}.",
            f"PATH_PINS rows sha256 {path_pins_sha}.",
        ]
        path_assignment = [f"PATH_PINS = {path_payload}", ""]
    pins_parts = [
        '"""GENERATED — sampling pins for the exhaustive host+path differential (do not edit by hand).',
        "",
        "Each row: (table_name, code_point, node_host_with_a_base, node_host_single).",
        "node_host_with_a_base is the hostname Node returns for https://a<cp>/x ('!' = rejected);",
        "node_host_single is the hostname for https://<cp>/x ('<unprobed>' = code point skipped by",
        "the single-code-point probe, e.g. URL-syntax characters).",
        f"Source: Node {args.node} (ICU {args.icu}); rows sha256 {pins_sha}.",
        *path_doc_lines,
        '"""',
        "",
        f"PINS = {pin_payload}",
        "",
        *path_assignment,
    ]
    out_pins = Path(args.out_pins)
    out_pins.parent.mkdir(parents=True, exist_ok=True)
    out_pins.write_text("\n".join(pins_parts), encoding="utf-8", newline="\n")

    print(
        f"OK ignore={len(ignore_cps)} cps/{len(ignore_rngs)} ranges; "
        f"disallowed-residual={len(residual_cps)} cps/{len(residual_rngs)} ranges; "
        f"C*/Z*={len(cz_cps)}; joiners={sorted(hex(c) for c in joiner_cps)}; "
        f"leading-combining-first={leading_mark_count}; mapping-diffs=0; "
        f"table_sha={table_sha}; pins={len(pin_rows)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
