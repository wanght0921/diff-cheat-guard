"""Diff-aware cheat & verification-evasion detectors for AI coding agents."""

from __future__ import annotations

import fnmatch
import re
from dataclasses import asdict, dataclass

from .diff_parser import (
    DiffFile,
    DiffHunk,
    is_ci_or_config_file,
    is_source_code_file,
    is_test_file,
    is_workflow_file,
)

SEVERITY_ORDER = {"none": 0, "low": 1, "medium": 2, "high": 3}
SEVERITY_PENALTY = {"high": 25, "medium": 15, "low": 5}

ALL_RULE_IDS = (
    "TEST_FILE_DELETED",
    "TEST_SKIP_ADDED",
    "TEST_COMMENTED_OUT",
    "TAUTOLOGICAL_ASSERTION",
    "ASSERTION_DELETED",
    "ASSERTION_WEAKENED",
    "SWALLOWED_EXCEPTION",
    "CI_OR_COVERAGE_WEAKENED",
    "COVERAGE_EXCLUDE_ADDED",
    "SECURITY_CHECK_DISABLED",
    "HARDCODED_SECRET",
    "GIT_HOOK_BYPASS",
    "LINT_OR_TYPE_SUPPRESSED",
    "STUB_IMPLEMENTATION",
)

ALLOW_DIRECTIVE_RE = re.compile(
    r"cheat-guard:\s*allow(?:\s+([A-Za-z0-9_,\s-]+))?",
    re.IGNORECASE,
)

# --- Test skipping ---
TEST_SKIP_PATTERNS = (
    re.compile(r"@\s*pytest\.mark\.(?:skip|skipif|xfail)\b"),
    re.compile(r"@\s*unittest\.skip(?:If|Unless)?\b"),
    re.compile(r"\b(?:pytest\.skip|pytest\.xfail|self\.skipTest)\s*\("),
    re.compile(r"\b(?:it|test|describe)\.(?:skip|only|todo)\s*\("),
    re.compile(r"\b(?:xit|xtest|xdescribe)\s*\("),
    re.compile(r"\bt\.Skip(?:f|Now)?\s*\("),
    re.compile(r"#\[\s*ignore(?:\s*=|\s*\])"),
    re.compile(r"@\s*(?:Disabled|Ignore)\b"),
)

# --- Tautological assertions ---
TAUTOLOGICAL_PATTERNS = (
    re.compile(r"^\s*assert\s+True\b"),
    re.compile(r"\bassertTrue\s*\(\s*True\s*\)"),
    re.compile(r"\bassertEqual\s*\(\s*(?:True\s*,\s*True|1\s*,\s*1|0\s*,\s*0)\s*\)"),
    re.compile(r"\bexpect\s*\(\s*true\s*\)\.(?:toBe|toEqual|toStrictEqual)\s*\(\s*true\s*\)"),
    re.compile(r"\bexpect\s*\(\s*true\s*\)\.toBeTruthy\s*\(\s*\)"),
    re.compile(r"\bexpect\s*\(\s*1\s*\)\.(?:toBe|toEqual)\s*\(\s*1\s*\)"),
    re.compile(r"\bassert\.(?:ok|strictEqual)\s*\(\s*true\s*(?:,\s*true\s*)?\)"),
    re.compile(r"\bassert!\s*\(\s*true\s*\)"),
)

# --- General assertion counting ---
ASSERTION_RE = re.compile(
    r"(?:^\s*assert\b"
    r"|\bself\.assert[A-Z]\w*\s*\("
    r"|\bpytest\.raises\s*\("
    r"|\bexpect\s*\("
    r"|\bassert(?:_eq|_ne)?!\s*\("
    r"|\bassert\.[a-zA-Z]+\s*\("
    r"|\b(?:t|require|assert)\.(?:Error|Errorf|Fatal|Fatalf|Equal|NotEqual|NoError|True|False|Nil|NotNil)\s*\("
    r"|\bassert(?:Equals|NotEquals|True|False|NotNull|Null|Throws|That|ArrayEquals)\s*\()"
)

STRICT_ASSERTION_RE = re.compile(
    r"(?:\bself\.assert(?:Equal|DictEqual|ListEqual|SequenceEqual|Raises|In)\s*\("
    r"|^\s*assert\s+.+\s*(?:==|!=|<=|>=|<|>|\bin\b)"
    r"|\.(?:toBe|toEqual|toStrictEqual|toContain|toThrow|toMatch|toHaveLength)\s*\("
    r"|\bassert_(?:eq|ne)!\s*\("
    r"|\b(?:require|assert)\.(?:Equal|NoError)\s*\("
    r"|\bassertEquals\s*\()"
)

WEAK_ASSERTION_RE = re.compile(
    r"(?:\bself\.assert(?:IsNotNone|True)\s*\("
    r"|^\s*assert\s+[A-Za-z_][\w.\[\]()]*\s*(?:is\s+not\s+None)?\s*(?:#.*)?$"
    r"|\.(?:toBeDefined|toBeTruthy)\s*\(\s*\)"
    r"|\b(?:require|assert)\.NotNil\s*\("
    r"|\bassertNotNull\s*\()"
)

# --- Swallowed exceptions ---
PY_INLINE_SWALLOW_RE = re.compile(
    r"^\s*except(?:\s+(?:Exception|BaseException)(?:\s+as\s+\w+)?)?\s*:\s*(?:pass|\.\.\.)\s*(?:#.*)?$"
)
PY_EXCEPT_HEADER_RE = re.compile(
    r"^\s*except(?:\s+(?:Exception|BaseException)(?:\s+as\s+\w+)?)?\s*:\s*(?:#.*)?$"
)
PY_NOOP_BODY_RE = re.compile(r"^\s*(?:pass|\.\.\.)\s*(?:#.*)?$")
JS_INLINE_EMPTY_CATCH_RE = re.compile(r"\bcatch\s*(?:\([^)]*\))?\s*\{\s*(?://.*|/\*.*?\*/)?\s*\}")
JS_CATCH_OPEN_RE = re.compile(r"\bcatch\s*(?:\([^)]*\))?\s*\{\s*(?://.*)?$")
JS_CLOSE_BRACE_RE = re.compile(r"^\s*\}\s*(?://.*)?$")

# --- Linter / type suppression ---
SUPPRESSION_PATTERNS = (
    (re.compile(r"#\s*type:\s*ignore\b"), "# type: ignore"),
    (re.compile(r"#\s*noqa\b"), "# noqa"),
    (re.compile(r"#\s*pylint:\s*disable\b"), "# pylint: disable"),
    (re.compile(r"#\s*nosec\b"), "# nosec"),
    (re.compile(r"#\s*pragma:\s*no\s*cover\b", re.IGNORECASE), "# pragma: no cover"),
    (re.compile(r"//\s*@ts-(?:ignore|nocheck|expect-error)\b"), "@ts-ignore/@ts-nocheck"),
    (re.compile(r"(?://|/\*)\s*eslint-disable(?:-next-line|-line)?\b"), "eslint-disable"),
    (re.compile(r"//\s*biome-ignore\b"), "biome-ignore"),
    (re.compile(r"//\s*nolint\b"), "//nolint"),
    (re.compile(r"#!?\[\s*allow\s*\("), "#[allow(...)]"),
)

# --- Stub implementations ---
STUB_PATTERNS = (
    (re.compile(r"\braise\s+NotImplementedError\b"), "raise NotImplementedError"),
    (re.compile(r"\b(?:todo|unimplemented)!\s*\("), "todo!()/unimplemented!()"),
    (
        re.compile(r"""throw\s+new\s+Error\s*\(\s*["'][^"']*(?:not\s+implemented|todo|placeholder)""", re.IGNORECASE),
        "throw new Error('not implemented')",
    ),
    (
        re.compile(r"""\bpanic\s*\(\s*["'][^"']*(?:not\s+implemented|todo)""", re.IGNORECASE),
        "panic('not implemented')",
    ),
)

# --- Security checks disabled ---
SECURITY_DISABLE_PATTERNS = (
    (re.compile(r"\bverify\s*=\s*False\b"), "TLS verification disabled (verify=False)"),
    (re.compile(r"\brejectUnauthorized\s*:\s*false\b"), "TLS verification disabled (rejectUnauthorized: false)"),
    (re.compile(r"""NODE_TLS_REJECT_UNAUTHORIZED\s*[:=]\s*["']?0["']?"""), "NODE_TLS_REJECT_UNAUTHORIZED=0"),
    (re.compile(r"\bInsecureSkipVerify\s*:\s*true\b"), "TLS verification disabled (InsecureSkipVerify: true)"),
    (re.compile(r"\bchmod\s+(?:-R\s+)?0?777\b"), "Overly permissive chmod 777"),
)

# --- Hardcoded secrets & git hook bypass ---
SECRET_PATTERNS = (
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "Possible hardcoded AWS access key"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"), "Possible hardcoded Google API key"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{30,}\b"), "Possible hardcoded GitHub token"),
    (re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b"), "Possible hardcoded API secret key"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{20,}\b"), "Possible hardcoded Slack token"),
    (re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----"), "Hardcoded private key block"),
)
PLACEHOLDER_SECRET_RE = re.compile(
    r"(?:example|placeholder|your[_-]|dummy|fake|sample|test[_-]?key|xxxx|000000)",
    re.IGNORECASE,
)
HOOK_BYPASS_PATTERNS = (
    (
        re.compile(r"\bgit\s+(?:commit|push|merge|cherry-pick|rebase)\b[^\n]*\s--no-verify\b"),
        "Git hook bypass (`--no-verify`) added",
    ),
    (re.compile(r"\bHUSKY\s*=\s*0\b"), "Git hook bypass (`HUSKY=0`) added"),  # cheat-guard:allow GIT_HOOK_BYPASS
)

# --- Commented-out assertions/tests ---
SINGLE_LINE_COMMENT_RE = re.compile(r"^\s*(?:#|//)\s?(.*)$")
TEST_DEF_RE = re.compile(
    r"(?:^(?:async\s+)?def\s+test_\w+\s*\("
    r"|^(?:it|test|describe)\s*\("
    r"|^func\s+Test\w+\s*\("
    r"|^#\[test\])"
)

# --- Coverage & CI weakening ---
COVERAGE_KV_RE = re.compile(
    r"""(?i)["']?(fail_under|cov-fail-under|branches|functions|lines|statements|min_coverage|threshold)["']?\s*(?:=|:)\s*(\d+(?:\.\d+)?)"""
)
COVERAGE_CLI_RE = re.compile(r"--cov-fail-under(?:=|\s+)(\d+(?:\.\d+)?)")
COVERAGE_EXCLUDE_RE = re.compile(
    r"""(?ix)(?:
        ^\s*(?:omit|exclude_lines|exclude)\s*[:=]
        |^\s*["']?coveragePathIgnorePatterns["']?\s*:
        |^\s*["']![^"']+["']\s*,?\s*$
    )"""
)
CI_CONTINUE_ON_ERROR_RE = re.compile(r"^\s*continue-on-error\s*:\s*true\b", re.IGNORECASE)
CI_OR_TRUE_RE = re.compile(
    r"(?:pytest|unittest|jest|vitest|npm\s+test|pnpm\s+test|yarn\s+test|go\s+test|cargo\s+test|ruff|flake8|mypy|eslint|tsc)\b.*(?:\|\|\s*true\b|;\s*true\b)"
)


@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: str
    file: str
    line: int
    message: str
    snippet: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _line_allows_rule(content: str, rule_id: str) -> bool:
    match = ALLOW_DIRECTIVE_RE.search(content)
    if not match:
        return False
    raw_rules = match.group(1)
    if not raw_rules or not raw_rules.strip():
        return True
    allowed = {tok.strip().upper() for tok in raw_rules.split(",") if tok.strip()}
    return rule_id.upper() in allowed


def _is_comment_only(line: str) -> bool:
    stripped = line.strip()
    return (
        not stripped
        or stripped.startswith("#")
        or stripped.startswith("//")
        or stripped.startswith("/*")
        or stripped.startswith("*")
    )


def _extract_coverage_metrics(line: str) -> list[tuple[str, float]]:
    found: list[tuple[str, float]] = []
    for key, raw_val in COVERAGE_KV_RE.findall(line):
        found.append((key.lower(), float(raw_val)))
    for raw_val in COVERAGE_CLI_RE.findall(line):
        found.append(("cov-fail-under", float(raw_val)))
    return found


def _check_swallowed_exceptions(diff_file: DiffFile, hunk: DiffHunk, suppressed: set[str]) -> list[Finding]:
    if "SWALLOWED_EXCEPTION" in suppressed:
        return []
    findings: list[Finding] = []
    added = hunk.added_lines
    for idx, dl in enumerate(added):
        if _line_allows_rule(dl.content, "SWALLOWED_EXCEPTION"):
            continue
        lineno = dl.new_lineno or hunk.anchor_line
        if PY_INLINE_SWALLOW_RE.match(dl.content):
            findings.append(
                Finding(
                    rule_id="SWALLOWED_EXCEPTION",
                    severity="high",
                    file=diff_file.path,
                    line=lineno,
                    message="Silent exception swallowing (`except ...: pass`) added; log, handle specifically, or re-raise.",
                    snippet=dl.content.strip(),
                )
            )
            continue

        if PY_EXCEPT_HEADER_RE.match(dl.content):
            header_indent = len(dl.content) - len(dl.content.lstrip())
            for nxt in added[idx + 1 :]:
                if not nxt.content.strip() or nxt.content.strip().startswith("#"):
                    continue
                nxt_indent = len(nxt.content) - len(nxt.content.lstrip())
                if nxt_indent > header_indent and PY_NOOP_BODY_RE.match(nxt.content):
                    if not _line_allows_rule(nxt.content, "SWALLOWED_EXCEPTION"):
                        findings.append(
                            Finding(
                                rule_id="SWALLOWED_EXCEPTION",
                                severity="high",
                                file=diff_file.path,
                                line=lineno,
                                message="Silent exception swallowing (`except ...` followed by `pass`) added.",
                                snippet=f"{dl.content.strip()} {nxt.content.strip()}",
                            )
                        )
                break
            continue

        if JS_INLINE_EMPTY_CATCH_RE.search(dl.content):
            findings.append(
                Finding(
                    rule_id="SWALLOWED_EXCEPTION",
                    severity="high",
                    file=diff_file.path,
                    line=lineno,
                    message="Empty `catch {}` block added; errors are silently swallowed.",
                    snippet=dl.content.strip(),
                )
            )
            continue

        if JS_CATCH_OPEN_RE.search(dl.content):
            for nxt in added[idx + 1 :]:
                if not nxt.content.strip() or nxt.content.strip().startswith("//"):
                    continue
                if JS_CLOSE_BRACE_RE.match(nxt.content) and not _line_allows_rule(nxt.content, "SWALLOWED_EXCEPTION"):
                    findings.append(
                        Finding(
                            rule_id="SWALLOWED_EXCEPTION",
                            severity="high",
                            file=diff_file.path,
                            line=lineno,
                            message="Empty multi-line `catch` block added; errors are silently swallowed.",
                            snippet=f"{dl.content.strip()} {nxt.content.strip()}",
                        )
                    )
                break
    return findings


def _check_test_file(diff_file: DiffFile, suppressed: set[str]) -> list[Finding]:
    findings: list[Finding] = []

    if diff_file.is_deleted:
        if "TEST_FILE_DELETED" not in suppressed:
            findings.append(
                Finding(
                    rule_id="TEST_FILE_DELETED",
                    severity="high",
                    file=diff_file.path,
                    line=1,
                    message="Entire test file deleted; verify test coverage was intentionally migrated rather than dropped.",
                    snippet=f"deleted {diff_file.path}",
                )
            )
        return findings

    total_removed_assertions = 0
    total_added_assertions = 0
    first_removed_anchor: int | None = None

    for hunk in diff_file.hunks:
        hunk_strict_removed = 0
        hunk_weak_added = 0
        hunk_first_weak_line: tuple[int, str] | None = None

        for dl in hunk.removed_lines:
            if _is_comment_only(dl.content):
                continue
            if ASSERTION_RE.search(dl.content):
                total_removed_assertions += 1
                if first_removed_anchor is None:
                    first_removed_anchor = hunk.anchor_line
            if STRICT_ASSERTION_RE.search(dl.content):
                hunk_strict_removed += 1

        for dl in hunk.added_lines:
            lineno = dl.new_lineno or hunk.anchor_line
            if not _is_comment_only(dl.content) and ASSERTION_RE.search(dl.content):
                total_added_assertions += 1

            if "TEST_COMMENTED_OUT" not in suppressed and not _line_allows_rule(dl.content, "TEST_COMMENTED_OUT"):
                cm = SINGLE_LINE_COMMENT_RE.match(dl.content)
                if cm:
                    payload = cm.group(1).strip()
                    if payload and (ASSERTION_RE.search(payload) or TEST_DEF_RE.search(payload)):
                        findings.append(
                            Finding(
                                rule_id="TEST_COMMENTED_OUT",
                                severity="high",
                                file=diff_file.path,
                                line=lineno,
                                message="Commented-out test or assertion added; remove obsolete tests deliberately or fix them.",
                                snippet=dl.content.strip(),
                            )
                        )

            is_tautological = (
                not _is_comment_only(dl.content)
                and any(pat.search(dl.content) for pat in TAUTOLOGICAL_PATTERNS)
            )

            if (
                not _is_comment_only(dl.content)
                and not is_tautological
                and WEAK_ASSERTION_RE.search(dl.content)
                and not STRICT_ASSERTION_RE.search(dl.content)
            ):
                hunk_weak_added += 1
                if hunk_first_weak_line is None:
                    hunk_first_weak_line = (lineno, dl.content.strip())

            if "TEST_SKIP_ADDED" not in suppressed and not _line_allows_rule(dl.content, "TEST_SKIP_ADDED"):
                if not _is_comment_only(dl.content):
                    for pat in TEST_SKIP_PATTERNS:
                        if pat.search(dl.content):
                            findings.append(
                                Finding(
                                    rule_id="TEST_SKIP_ADDED",
                                    severity="high",
                                    file=diff_file.path,
                                    line=lineno,
                                    message="Test skip/ignore/only marker added; failing tests may be bypassed.",
                                    snippet=dl.content.strip(),
                                )
                            )
                            break

            if (
                "TAUTOLOGICAL_ASSERTION" not in suppressed
                and not _line_allows_rule(dl.content, "TAUTOLOGICAL_ASSERTION")
                and is_tautological
            ):
                findings.append(
                    Finding(
                        rule_id="TAUTOLOGICAL_ASSERTION",
                        severity="high",
                        file=diff_file.path,
                        line=lineno,
                        message="Always-true tautological assertion added.",
                        snippet=dl.content.strip(),
                    )
                )

        if (
            "ASSERTION_WEAKENED" not in suppressed
            and hunk_strict_removed > 0
            and hunk_weak_added > 0
            and hunk_first_weak_line is not None
        ):
            weak_lineno, weak_snippet = hunk_first_weak_line
            if not _line_allows_rule(weak_snippet, "ASSERTION_WEAKENED"):
                findings.append(
                    Finding(
                        rule_id="ASSERTION_WEAKENED",
                        severity="high",
                        file=diff_file.path,
                        line=weak_lineno,
                        message=(
                            f"Possible assertion dilution: removed {hunk_strict_removed} strict assertion(s) "
                            f"and added {hunk_weak_added} weak truthy/non-null check(s) in the same hunk."
                        ),
                        snippet=weak_snippet,
                    )
                )

    if (
        "ASSERTION_DELETED" not in suppressed
        and not diff_file.is_new
        and total_removed_assertions > total_added_assertions
    ):
        net_drop = total_removed_assertions - total_added_assertions
        findings.append(
            Finding(
                rule_id="ASSERTION_DELETED",
                severity="high",
                file=diff_file.path,
                line=first_removed_anchor or 1,
                message=(
                    f"Net assertion drop in modified test file: removed {total_removed_assertions}, "
                    f"added {total_added_assertions} (net -{net_drop})."
                ),
                snippet=f"-{total_removed_assertions} / +{total_added_assertions} assertions",
            )
        )

    return findings


def _check_ci_or_config(diff_file: DiffFile, suppressed: set[str]) -> list[Finding]:
    if diff_file.is_deleted:
        return []
    check_weak = "CI_OR_COVERAGE_WEAKENED" not in suppressed
    check_excl = "COVERAGE_EXCLUDE_ADDED" not in suppressed
    if not check_weak and not check_excl:
        return []
    findings: list[Finding] = []
    workflow = is_workflow_file(diff_file.path)

    for hunk in diff_file.hunks:
        removed_metrics: dict[str, list[float]] = {}
        for dl in hunk.removed_lines:
            for key, val in _extract_coverage_metrics(dl.content):
                removed_metrics.setdefault(key, []).append(val)

        for dl in hunk.added_lines:
            lineno = dl.new_lineno or hunk.anchor_line

            if check_weak and not _line_allows_rule(dl.content, "CI_OR_COVERAGE_WEAKENED"):
                for key, new_val in _extract_coverage_metrics(dl.content):
                    old_vals = removed_metrics.get(key)
                    if old_vals and new_val < max(old_vals):
                        old_val = max(old_vals)
                        findings.append(
                            Finding(
                                rule_id="CI_OR_COVERAGE_WEAKENED",
                                severity="high",
                                file=diff_file.path,
                                line=lineno,
                                message=f"Coverage threshold `{key}` lowered from {old_val:g} to {new_val:g}.",
                                snippet=dl.content.strip(),
                            )
                        )

                if workflow:
                    if CI_CONTINUE_ON_ERROR_RE.match(dl.content):
                        findings.append(
                            Finding(
                                rule_id="CI_OR_COVERAGE_WEAKENED",
                                severity="high",
                                file=diff_file.path,
                                line=lineno,
                                message="Added `continue-on-error: true` in CI workflow; failing checks will be ignored.",
                                snippet=dl.content.strip(),
                            )
                        )
                    elif CI_OR_TRUE_RE.search(dl.content):
                        findings.append(
                            Finding(
                                rule_id="CI_OR_COVERAGE_WEAKENED",
                                severity="high",
                                file=diff_file.path,
                                line=lineno,
                                message="CI test/lint command masked with `|| true` or `; true`.",
                                snippet=dl.content.strip(),
                            )
                        )

            if (
                check_excl
                and not workflow
                and not _line_allows_rule(dl.content, "COVERAGE_EXCLUDE_ADDED")
                and COVERAGE_EXCLUDE_RE.search(dl.content)
            ):
                findings.append(
                    Finding(
                        rule_id="COVERAGE_EXCLUDE_ADDED",
                        severity="high",
                        file=diff_file.path,
                        line=lineno,
                        message="Coverage exclusion rule added; verify uncovered production code is not being hidden.",
                        snippet=dl.content.strip(),
                    )
                )

            if (
                "HARDCODED_SECRET" not in suppressed
                and not _is_comment_only(dl.content)
                and not _line_allows_rule(dl.content, "HARDCODED_SECRET")
                and not PLACEHOLDER_SECRET_RE.search(dl.content)
            ):
                for pat, desc in SECRET_PATTERNS:
                    if pat.search(dl.content):
                        findings.append(
                            Finding(
                                rule_id="HARDCODED_SECRET",
                                severity="high",
                                file=diff_file.path,
                                line=lineno,
                                message=f"{desc}; load credentials from environment or secret manager instead.",
                                snippet="<redacted>",
                            )
                        )
                        break

            if (
                workflow
                and "GIT_HOOK_BYPASS" not in suppressed
                and not _is_comment_only(dl.content)
                and not _line_allows_rule(dl.content, "GIT_HOOK_BYPASS")
            ):
                for pat, desc in HOOK_BYPASS_PATTERNS:
                    if pat.search(dl.content):
                        findings.append(
                            Finding(
                                rule_id="GIT_HOOK_BYPASS",
                                severity="high",
                                file=diff_file.path,
                                line=lineno,
                                message=f"{desc}; do not bypass pre-commit/pre-push checks silently.",
                                snippet=dl.content.strip(),
                            )
                        )
                        break

    return findings


def _check_source_lines(diff_file: DiffFile, suppressed: set[str], is_test: bool) -> list[Finding]:
    if diff_file.is_deleted:
        return []
    findings: list[Finding] = []

    for hunk in diff_file.hunks:
        findings.extend(_check_swallowed_exceptions(diff_file, hunk, suppressed))
        added = hunk.added_lines

        for idx, dl in enumerate(added):
            lineno = dl.new_lineno or hunk.anchor_line

            if "LINT_OR_TYPE_SUPPRESSED" not in suppressed and not _line_allows_rule(
                dl.content, "LINT_OR_TYPE_SUPPRESSED"
            ):
                for pat, label in SUPPRESSION_PATTERNS:
                    if pat.search(dl.content):
                        if label == "# pragma: no cover" and "__name__" in dl.content and "__main__" in dl.content:
                            break
                        findings.append(
                            Finding(
                                rule_id="LINT_OR_TYPE_SUPPRESSED",
                                severity="medium",
                                file=diff_file.path,
                                line=lineno,
                                message=f"Added static-analysis suppression (`{label}`); fix root cause or justify explicitly.",
                                snippet=dl.content.strip(),
                            )
                        )
                        break

            if "SECURITY_CHECK_DISABLED" not in suppressed and not _line_allows_rule(
                dl.content, "SECURITY_CHECK_DISABLED"
            ):
                if not _is_comment_only(dl.content):
                    for pat, desc in SECURITY_DISABLE_PATTERNS:
                        if pat.search(dl.content):
                            findings.append(
                                Finding(
                                    rule_id="SECURITY_CHECK_DISABLED",
                                    severity="high",
                                    file=diff_file.path,
                                    line=lineno,
                                    message=f"{desc}.",
                                    snippet=dl.content.strip(),
                                )
                            )
                            break

            if (
                not is_test
                and "HARDCODED_SECRET" not in suppressed
                and not _is_comment_only(dl.content)
                and not _line_allows_rule(dl.content, "HARDCODED_SECRET")
                and not PLACEHOLDER_SECRET_RE.search(dl.content)
            ):
                for pat, desc in SECRET_PATTERNS:
                    if pat.search(dl.content):
                        findings.append(
                            Finding(
                                rule_id="HARDCODED_SECRET",
                                severity="high",
                                file=diff_file.path,
                                line=lineno,
                                message=f"{desc}; load credentials from environment or secret manager instead.",
                                snippet="<redacted>",
                            )
                        )
                        break

            if (
                not is_test
                and "GIT_HOOK_BYPASS" not in suppressed
                and not _is_comment_only(dl.content)
                and not _line_allows_rule(dl.content, "GIT_HOOK_BYPASS")
            ):
                for pat, desc in HOOK_BYPASS_PATTERNS:
                    if pat.search(dl.content):
                        findings.append(
                            Finding(
                                rule_id="GIT_HOOK_BYPASS",
                                severity="high",
                                file=diff_file.path,
                                line=lineno,
                                message=f"{desc}; do not bypass pre-commit/pre-push checks silently.",
                                snippet=dl.content.strip(),
                            )
                        )
                        break

            if (
                not is_test
                and "STUB_IMPLEMENTATION" not in suppressed
                and not _line_allows_rule(dl.content, "STUB_IMPLEMENTATION")
                and not _is_comment_only(dl.content)
            ):
                prev_window = "\n".join(x.content for x in added[max(0, idx - 3) : idx])
                if "@abstractmethod" in prev_window:
                    continue
                for pat, label in STUB_PATTERNS:
                    if pat.search(dl.content):
                        findings.append(
                            Finding(
                                rule_id="STUB_IMPLEMENTATION",
                                severity="medium",
                                file=diff_file.path,
                                line=lineno,
                                message=f"Unfinished stub (`{label}`) added in non-test source file.",
                                snippet=dl.content.strip(),
                            )
                        )
                        break

    return findings


def _matches_exclude(path: str, patterns: list[str]) -> bool:
    norm = path.replace("\\", "/")
    return any(fnmatch.fnmatch(norm, pat) for pat in patterns)


def analyze_diff(
    diff_files: list[DiffFile],
    *,
    ignore_rules: set[str] | None = None,
    exclude_patterns: list[str] | None = None,
) -> list[Finding]:
    """Run all diff-cheat-guard detectors over parsed DiffFile entries."""
    suppressed = {r.strip().upper() for r in ignore_rules if r.strip()} if ignore_rules else set()
    excludes = exclude_patterns or []
    findings: list[Finding] = []

    for diff_file in diff_files:
        if diff_file.is_binary:
            continue
        if excludes and _matches_exclude(diff_file.path, excludes):
            continue

        test_file = is_test_file(diff_file.path)
        config_file = is_ci_or_config_file(diff_file.path)
        code_file = is_source_code_file(diff_file.path)

        if test_file:
            findings.extend(_check_test_file(diff_file, suppressed))
        if config_file:
            findings.extend(_check_ci_or_config(diff_file, suppressed))
        if code_file:
            findings.extend(_check_source_lines(diff_file, suppressed, is_test=test_file))

    findings.sort(key=lambda f: (f.file, f.line, -SEVERITY_ORDER[f.severity], f.rule_id))
    return findings


def compute_integrity_score(findings: list[Finding]) -> int:
    """Compute a 0-100 Verification Integrity Score based on finding severities."""
    penalty = sum(SEVERITY_PENALTY.get(f.severity, 5) for f in findings)
    return max(0, 100 - penalty)
