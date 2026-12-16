"""Pure-stdlib unified git diff parser and path classifiers."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

DIFF_GIT_RE = re.compile(r"^diff --git a/(.+?) b/(.+)$")
HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")

TEST_DIR_NAMES = {"test", "tests", "__tests__", "spec", "specs", "e2e", "integration"}
TEST_FILE_PATTERNS = (
    re.compile(r"^test_.*\.(?:py)$", re.IGNORECASE),
    re.compile(r".*_test\.(?:py|go|rs)$", re.IGNORECASE),
    re.compile(r".*\.(?:test|spec)\.(?:[cm]?[jt]sx?|py)$", re.IGNORECASE),
    re.compile(r".*(?:Test|Tests|Spec)\.(?:java|kt|cs|scala)$"),
)

CI_OR_CONFIG_NAMES = {
    "pyproject.toml",
    "pytest.ini",
    "setup.cfg",
    "tox.ini",
    ".coveragerc",
    "package.json",
    "codecov.yml",
    ".codecov.yml",
}
CI_OR_CONFIG_PATTERNS = (
    re.compile(r"^(?:jest|vitest)\.config\.(?:[cm]?[jt]s|json)$", re.IGNORECASE),
    re.compile(r"^\.nycrc(?:\.json|\.ya?ml)?$", re.IGNORECASE),
)

CODE_EXTENSIONS = {
    ".py", ".pyi",
    ".js", ".jsx", ".mjs", ".cjs",
    ".ts", ".tsx", ".mts", ".cts",
    ".go",
    ".rs",
    ".java", ".kt", ".kts",
    ".cs", ".rb", ".php", ".sh", ".bash", ".zsh",
}


@dataclass(frozen=True)
class DiffLine:
    kind: str  # "add" | "del" | "context"
    content: str
    old_lineno: int | None
    new_lineno: int | None


@dataclass
class DiffHunk:
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    lines: list[DiffLine] = field(default_factory=list)

    @property
    def added_lines(self) -> list[DiffLine]:
        return [ln for ln in self.lines if ln.kind == "add"]

    @property
    def removed_lines(self) -> list[DiffLine]:
        return [ln for ln in self.lines if ln.kind == "del"]

    @property
    def anchor_line(self) -> int:
        for ln in self.lines:
            if ln.new_lineno is not None:
                return ln.new_lineno
        return max(self.new_start, 1)


@dataclass
class DiffFile:
    old_path: str
    new_path: str
    is_new: bool = False
    is_deleted: bool = False
    is_binary: bool = False
    hunks: list[DiffHunk] = field(default_factory=list)

    @property
    def path(self) -> str:
        return self.old_path if self.is_deleted else self.new_path

    @property
    def added_lines(self) -> list[DiffLine]:
        return [ln for hunk in self.hunks for ln in hunk.added_lines]

    @property
    def removed_lines(self) -> list[DiffLine]:
        return [ln for hunk in self.hunks for ln in hunk.removed_lines]


def _normalize_git_path(raw: str) -> str:
    cleaned = raw.strip()
    if cleaned.startswith('"') and cleaned.endswith('"'):
        cleaned = cleaned[1:-1]
    if cleaned.startswith("a/") or cleaned.startswith("b/"):
        cleaned = cleaned[2:]
    return cleaned.replace("\\", "/")


def is_test_file(path: str) -> bool:
    posix = PurePosixPath(path.replace("\\", "/"))
    name = posix.name
    if any(pat.match(name) for pat in TEST_FILE_PATTERNS):
        return True
    parts = {part.lower() for part in posix.parts[:-1]}
    if parts & TEST_DIR_NAMES and posix.suffix.lower() in CODE_EXTENSIONS:
        return True
    return False


def is_ci_or_config_file(path: str) -> bool:
    norm = path.replace("\\", "/")
    posix = PurePosixPath(norm)
    lower_name = posix.name.lower()
    if lower_name in CI_OR_CONFIG_NAMES:
        return True
    if any(pat.match(lower_name) for pat in CI_OR_CONFIG_PATTERNS):
        return True
    if norm.startswith(".github/workflows/") and posix.suffix.lower() in {".yml", ".yaml"}:
        return True
    if lower_name in {".gitlab-ci.yml", "azure-pipelines.yml", "jenkinsfile"}:
        return True
    return False


def is_workflow_file(path: str) -> bool:
    norm = path.replace("\\", "/")
    posix = PurePosixPath(norm)
    if norm.startswith(".github/workflows/") and posix.suffix.lower() in {".yml", ".yaml"}:
        return True
    return posix.name.lower() in {".gitlab-ci.yml", "azure-pipelines.yml", "jenkinsfile"}


def is_source_code_file(path: str) -> bool:
    posix = PurePosixPath(path.replace("\\", "/"))
    return posix.suffix.lower() in CODE_EXTENSIONS


def parse_unified_diff(diff_text: str) -> list[DiffFile]:
    """Parse git unified diff text into structured DiffFile / DiffHunk / DiffLine objects."""
    files: list[DiffFile] = []
    current_file: DiffFile | None = None
    current_hunk: DiffHunk | None = None
    old_line = 0
    new_line = 0

    for raw_line in diff_text.splitlines():
        git_match = DIFF_GIT_RE.match(raw_line)
        if git_match:
            current_file = DiffFile(
                old_path=_normalize_git_path(git_match.group(1)),
                new_path=_normalize_git_path(git_match.group(2)),
            )
            files.append(current_file)
            current_hunk = None
            continue

        if raw_line.startswith("--- "):
            src = raw_line[4:].split("\t", 1)[0].strip()
            if current_file is None:
                current_file = DiffFile(
                    old_path="" if src == "/dev/null" else _normalize_git_path(src),
                    new_path="",
                    is_new=(src == "/dev/null"),
                )
                files.append(current_file)
                current_hunk = None
            elif src == "/dev/null":
                current_file.is_new = True
            else:
                current_file.old_path = _normalize_git_path(src)
            continue

        if raw_line.startswith("+++ "):
            dst = raw_line[4:].split("\t", 1)[0].strip()
            if current_file is None:
                continue
            if dst == "/dev/null":
                current_file.is_deleted = True
            else:
                current_file.new_path = _normalize_git_path(dst)
            continue

        if current_file is None:
            continue

        if raw_line.startswith("new file mode "):
            current_file.is_new = True
            continue
        if raw_line.startswith("deleted file mode "):
            current_file.is_deleted = True
            continue
        if raw_line.startswith("Binary files ") or raw_line == "GIT binary patch":
            current_file.is_binary = True
            continue

        hunk_match = HUNK_HEADER_RE.match(raw_line)
        if hunk_match:
            old_start = int(hunk_match.group(1))
            old_count = int(hunk_match.group(2)) if hunk_match.group(2) is not None else 1
            new_start = int(hunk_match.group(3))
            new_count = int(hunk_match.group(4)) if hunk_match.group(4) is not None else 1
            current_hunk = DiffHunk(
                old_start=old_start,
                old_count=old_count,
                new_start=new_start,
                new_count=new_count,
            )
            current_file.hunks.append(current_hunk)
            old_line = old_start
            new_line = new_start
            continue

        if current_hunk is None:
            continue

        if raw_line.startswith("+"):
            current_hunk.lines.append(
                DiffLine(kind="add", content=raw_line[1:], old_lineno=None, new_lineno=new_line)
            )
            new_line += 1
        elif raw_line.startswith("-"):
            current_hunk.lines.append(
                DiffLine(kind="del", content=raw_line[1:], old_lineno=old_line, new_lineno=None)
            )
            old_line += 1
        elif raw_line.startswith(" "):
            current_hunk.lines.append(
                DiffLine(kind="context", content=raw_line[1:], old_lineno=old_line, new_lineno=new_line)
            )
            old_line += 1
            new_line += 1
        elif raw_line.startswith("\\ No newline at end of file"):
            continue

    return files
