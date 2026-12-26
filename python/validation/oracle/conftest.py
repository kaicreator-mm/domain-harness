"""Pytest configuration: put ``python/validation/oracle`` on ``sys.path`` so ``import dh_oracle`` works."""
from __future__ import annotations

import sys
from pathlib import Path

ORACLE_DIR = str(Path(__file__).resolve().parent)
if ORACLE_DIR not in sys.path:
    sys.path.insert(0, ORACLE_DIR)
