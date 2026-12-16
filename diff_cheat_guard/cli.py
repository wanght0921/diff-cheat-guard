"""Command-line interface for diff-cheat-guard."""

from __future__ import annotations

import argparse
import io
import subprocess
import sys
from pathlib import Path

from . import __version__
from .diff_parser import parse_unified_diff
from .formatters import format_github, format_json, format_sarif, format_text
from .rules import SEVERITY_ORDER, analyze_diff


def _parse_rule_list(values: list[str] | None) -> set[str]:
    result: set[str] = set()
    if not values:
        return result
    for entry in values:
        for tok in entry.split(","):
            cleaned = tok.strip().upper()
            if cleaned:
                result.add(cleaned)
    return result


def _run_git_diff(git_args: list[str], cwd: Path | None = None) -> tuple[str | None, str | None]:
    cmd = ["git", "diff", "--unified=3", "--no-color", "--no-ext-diff", *git_args]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError as exc:
        return None, f"Failed to execute git: {exc}"
    if proc.returncode != 0:
        err = proc.stderr.strip() or f"git exited with code {proc.returncode}"
        return None, err
    return proc.stdout, None


def _load_diff_text(args: argparse.Namespace) -> tuple[str | None, str | None]:
    if args.diff is not None:
        if args.diff == "-":
            return sys.stdin.read(), None
        diff_path = Path(args.diff)
        if not diff_path.is_file():
            return None, f"Diff file not found: {diff_path}"
        try:
            return diff_path.read_text(encoding="utf-8", errors="replace"), None
        except OSError as exc:
            return None, f"Failed to read diff file {diff_path}: {exc}"

    cwd = args.repo
    if args.staged:
        return _run_git_diff(["--cached"], cwd=cwd)
    if args.base:
        return _run_git_diff([f"{args.base}...HEAD"], cwd=cwd)
    if args.range:
        return _run_git_diff([args.range], cwd=cwd)

    # Default: compare working tree + index against HEAD; fallback to unstaged diff on unborn HEAD.
    diff_out, err = _run_git_diff(["HEAD"], cwd=cwd)
    if diff_out is not None:
        return diff_out, None
    return _run_git_diff(["--cached"], cwd=cwd)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="diff-cheat-guard",
        description="Detect AI coding agent test-cheating, assertion dilution, and verification shortcuts in git diffs.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    source_group = parser.add_mutually_exclusive_group()
    source_group.add_argument("--staged", action="store_true", help="Inspect staged changes (`git diff --cached`)")
    source_group.add_argument(
        "--base",
        metavar="REF",
        help="Inspect branch diff against base ref (`git diff <REF>...HEAD`)",
    )
    source_group.add_argument(
        "--range",
        metavar="RANGE",
        help="Inspect an explicit git diff range (e.g. `HEAD~3..HEAD`)",
    )
    source_group.add_argument(
        "--diff",
        metavar="FILE_OR_-",
        help="Read unified diff from a patch file or `-` for standard input",
    )

    parser.add_argument(
        "--repo",
        type=Path,
        default=None,
        help="Git repository directory (defaults to current working directory)",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json", "github", "sarif"],
        default="text",
        help="Output format (default: text)",
    )
    parser.add_argument(
        "--fail-on",
        choices=["high", "medium", "low", "none"],
        default="high",
        help="Minimum severity that causes exit code 1 (default: high)",
    )
    parser.add_argument(
        "--ignore-rule",
        action="append",
        default=[],
        metavar="RULE_ID",
        help="Skip specific rule ID(s) (repeatable or comma-separated)",
    )
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="GLOB",
        help="Exclude matching file paths (glob pattern, repeatable)",
    )
    parser.add_argument(
        "ignored_files",
        nargs="*",
        help=argparse.SUPPRESS,
    )

    args = parser.parse_args(argv)
    diff_text, err = _load_diff_text(args)
    if err is not None or diff_text is None:
        print(f"error: {err}", file=sys.stderr)
        return 2

    diff_files = parse_unified_diff(diff_text)
    findings = analyze_diff(
        diff_files,
        ignore_rules=_parse_rule_list(args.ignore_rule),
        exclude_patterns=args.exclude,
    )

    if args.format == "json":
        print(format_json(findings, files_scanned=len(diff_files)))
    elif args.format == "github":
        output = format_github(findings)
        if output:
            print(output)
    elif args.format == "sarif":
        print(format_sarif(findings, version=__version__))
    else:
        print(format_text(findings, files_scanned=len(diff_files)))

    if args.fail_on == "none":
        return 0
    threshold = SEVERITY_ORDER[args.fail_on]
    has_failing = any(SEVERITY_ORDER[f.severity] >= threshold for f in findings)
    return 1 if has_failing else 0


def cli() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="backslashreplace")
    if isinstance(sys.stderr, io.TextIOWrapper):
        sys.stderr.reconfigure(errors="backslashreplace")
    sys.exit(main())
