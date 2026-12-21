"""diff-cheat-guard: Catch AI coding agents cheating to pass CI."""

from __future__ import annotations

from .diff_parser import DiffFile, DiffHunk, DiffLine, parse_unified_diff
from .rules import (
    ALL_RULE_IDS,
    SEVERITY_ORDER,
    Finding,
    analyze_diff,
    compute_integrity_score,
)

__version__ = "0.2.0"

__all__ = [
    "ALL_RULE_IDS",
    "DiffFile",
    "DiffHunk",
    "DiffLine",
    "Finding",
    "SEVERITY_ORDER",
    "__version__",
    "analyze_diff",
    "compute_integrity_score",
    "parse_unified_diff",
]
