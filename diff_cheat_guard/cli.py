"""Command-line interface for diff-cheat-guard."""

from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
from pathlib import Path

from . import __version__
from .diff_parser import parse_unified_diff
from .formatters import format_github, format_json, format_markdown, format_sarif, format_text
from .rules import SEVERITY_ORDER, analyze_diff, compute_integrity_score

DEFAULT_CONFIG_NAME = ".diff-cheat-guard.json"
STARTER_CONFIG = {
    "fail_on": "high",
    "min_score": 0,
    "ignore_rules": [],
    "exclude": ["vendor/*", "dist/*"],
}


def find_config_path(start_dir: Path | None = None) -> Path | None:
    """Walk upward from start_dir to locate .diff-cheat-guard.json, stopping at .git root."""
    current = (start_dir or Path.cwd()).resolve()
    for directory in (current, *current.parents):
        candidate = directory / DEFAULT_CONFIG_NAME
        if candidate.is_file():
            return candidate
        if (directory / ".git").exists():
            break
    return None


def _load_config(config_path: Path | None, repo_dir: Path | None) -> tuple[dict, str | None]:
    target = config_path
    if target is None:
        target = find_config_path(repo_dir)
        if target is None:
            return {}, None
    elif not target.is_file():
        return {}, f"Config file not found: {target}"

    try:
        data = json.loads(target.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        return {}, f"Failed to parse config {target}: {exc}"
    if not isinstance(data, dict):
        return {}, f"Config file must be a JSON object: {target}"
    return data, None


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
    cmd = ["git", "-c", "core.quotepath=false", "diff", "--unified=3", "--no-color", "--no-ext-diff", *git_args]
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
        "--config",
        type=Path,
        default=None,
        help="Path to JSON config file (walks upward to locate .diff-cheat-guard.json, stopping at .git)",
    )
    parser.add_argument(
        "--init",
        action="store_true",
        help="Create a starter .diff-cheat-guard.json config (refuses to overwrite existing file)",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json", "markdown", "github", "sarif"],
        default="text",
        help="Output format (default: text)",
    )
    parser.add_argument(
        "--fail-on",
        choices=["high", "medium", "low", "none"],
        default=None,
        help="Minimum severity that causes exit code 1 (default: high)",
    )
    parser.add_argument(
        "--min-score",
        type=int,
        default=None,
        metavar="SCORE",
        help="Fail with exit code 1 if Integrity Score falls below SCORE (0-100)",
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
    if args.init:
        target_cfg = args.config or ((args.repo or Path.cwd()) / DEFAULT_CONFIG_NAME)
        if target_cfg.exists():
            print(f"error: Config file already exists: {target_cfg}", file=sys.stderr)
            return 2
        try:
            target_cfg.write_text(
                json.dumps(STARTER_CONFIG, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        except OSError as exc:
            print(f"error: Failed to write config file {target_cfg}: {exc}", file=sys.stderr)
            return 2
        print(f"[INIT] Created config file: {target_cfg}")
        return 0

    config, cfg_err = _load_config(args.config, args.repo)
    if cfg_err is not None:
        print(f"error: {cfg_err}", file=sys.stderr)
        return 2

    fail_on = args.fail_on if args.fail_on is not None else str(config.get("fail_on", "high")).lower()
    if fail_on not in SEVERITY_ORDER:
        print(f"error: Invalid fail_on value in config: {fail_on}", file=sys.stderr)
        return 2

    raw_min_score = args.min_score if args.min_score is not None else config.get("min_score")
    min_score: int | None = None
    if raw_min_score is not None:
        if isinstance(raw_min_score, bool) or not isinstance(raw_min_score, int) or not (0 <= raw_min_score <= 100):
            print(f"error: min_score must be an integer between 0 and 100: {raw_min_score}", file=sys.stderr)
            return 2
        min_score = raw_min_score

    cfg_ignore = config.get("ignore_rules") or []
    cfg_exclude = config.get("exclude") or []
    ignore_rules = _parse_rule_list([*(str(x) for x in cfg_ignore), *args.ignore_rule])
    exclude_patterns = [*(str(x) for x in cfg_exclude), *args.exclude]

    diff_text, err = _load_diff_text(args)
    if err is not None or diff_text is None:
        print(f"error: {err}", file=sys.stderr)
        return 2

    diff_files = parse_unified_diff(diff_text)
    findings = analyze_diff(
        diff_files,
        ignore_rules=ignore_rules,
        exclude_patterns=exclude_patterns,
    )

    if args.format == "json":
        print(format_json(findings, files_scanned=len(diff_files)))
    elif args.format == "markdown":
        print(format_markdown(findings, files_scanned=len(diff_files)))
    elif args.format == "github":
        output = format_github(findings)
        if output:
            print(output)
    elif args.format == "sarif":
        print(format_sarif(findings, version=__version__))
    else:
        print(format_text(findings, files_scanned=len(diff_files)))

    severity_failed = False
    if fail_on != "none":
        threshold = SEVERITY_ORDER[fail_on]
        severity_failed = any(SEVERITY_ORDER[f.severity] >= threshold for f in findings)
    score_failed = min_score is not None and compute_integrity_score(findings) < min_score
    return 1 if (severity_failed or score_failed) else 0


def cli() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="backslashreplace")
    if isinstance(sys.stderr, io.TextIOWrapper):
        sys.stderr.reconfigure(errors="backslashreplace")
    sys.exit(main())
