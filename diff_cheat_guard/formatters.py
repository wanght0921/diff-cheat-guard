"""Output formatters: text, JSON, GitHub Actions annotations, and SARIF 2.1.0."""

from __future__ import annotations

import json

from .rules import Finding, compute_integrity_score


def _escape_github_property(value: str) -> str:
    return (
        value.replace("%", "%25")
        .replace("\r", "%0D")
        .replace("\n", "%0A")
        .replace(":", "%3A")
        .replace(",", "%2C")
    )


def _escape_github_data(value: str) -> str:
    return value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def format_text(findings: list[Finding], files_scanned: int) -> str:
    score = compute_integrity_score(findings)
    if not findings:
        return (
            f"[PASS] diff-cheat-guard: 0 issues across {files_scanned} changed file(s) "
            f"| Integrity Score: {score}/100"
        )

    high_count = sum(1 for f in findings if f.severity == "high")
    med_count = sum(1 for f in findings if f.severity == "medium")
    low_count = sum(1 for f in findings if f.severity == "low")

    lines = [
        f"[ALERT] diff-cheat-guard: {len(findings)} suspicious shortcut(s) found "
        f"(high={high_count}, medium={med_count}, low={low_count}) "
        f"| Integrity Score: {score}/100",
        "",
    ]
    for item in findings:
        tag = item.severity.upper()
        lines.append(f"  [{tag}] {item.file}:{item.line} [{item.rule_id}] {item.message}")
        if item.snippet:
            lines.append(f"         > {item.snippet}")
    return "\n".join(lines)


def format_json(findings: list[Finding], files_scanned: int) -> str:
    payload = {
        "files_scanned": files_scanned,
        "count": len(findings),
        "integrity_score": compute_integrity_score(findings),
        "summary": {
            "high": sum(1 for f in findings if f.severity == "high"),
            "medium": sum(1 for f in findings if f.severity == "medium"),
            "low": sum(1 for f in findings if f.severity == "low"),
        },
        "findings": [f.to_dict() for f in findings],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def format_markdown(findings: list[Finding], files_scanned: int) -> str:
    """Format findings as a concise Markdown summary for PR comments or GITHUB_STEP_SUMMARY."""
    score = compute_integrity_score(findings)
    if not findings:
        return (
            f"### diff-cheat-guard: PASS ({score}/100)\n\n"
            f"Scanned {files_scanned} changed file(s) with 0 suspicious shortcuts."
        )

    high_count = sum(1 for f in findings if f.severity == "high")
    med_count = sum(1 for f in findings if f.severity == "medium")
    low_count = sum(1 for f in findings if f.severity == "low")
    lines = [
        f"### diff-cheat-guard: {len(findings)} finding(s) ({score}/100)",
        "",
        f"Scanned {files_scanned} changed file(s) — high: `{high_count}`, medium: `{med_count}`, low: `{low_count}`.",
        "",
        "| Severity | Location | Rule | Message |",
        "| --- | --- | --- | --- |",
    ]
    for item in findings:
        msg = item.message.replace("|", "\\|").replace("\n", " ")
        loc = f"`{item.file}:{item.line}`"
        lines.append(f"| `{item.severity}` | {loc} | `{item.rule_id}` | {msg} |")
    return "\n".join(lines)


def format_github(findings: list[Finding]) -> str:
    lines: list[str] = []
    for item in findings:
        level = "error" if item.severity == "high" else "warning"
        file_prop = _escape_github_property(item.file.replace("\\", "/"))
        title_prop = _escape_github_property(item.rule_id)
        msg = _escape_github_data(item.message)
        lines.append(f"::{level} file={file_prop},line={item.line},title={title_prop}::{msg}")
    return "\n".join(lines)


def format_sarif(findings: list[Finding], version: str = "0.1.0") -> str:
    rule_ids = sorted({f.rule_id for f in findings})
    rules_meta = [
        {
            "id": rid,
            "shortDescription": {"text": rid.replace("_", " ").title()},
        }
        for rid in rule_ids
    ]
    sarif_results = []
    for item in findings:
        level = "error" if item.severity == "high" else ("warning" if item.severity == "medium" else "note")
        sarif_results.append(
            {
                "ruleId": item.rule_id,
                "level": level,
                "message": {"text": item.message},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": item.file.replace("\\", "/")},
                            "region": {"startLine": max(item.line, 1)},
                        }
                    }
                ],
            }
        )
    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "diff-cheat-guard",
                        "version": version,
                        "informationUri": "https://github.com/wanght0921/diff-cheat-guard",
                        "rules": rules_meta,
                    }
                },
                "results": sarif_results,
            }
        ],
    }
    return json.dumps(sarif, ensure_ascii=False, indent=2)
