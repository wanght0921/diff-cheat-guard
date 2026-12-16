---
name: New Detection Rule Proposal
about: Suggest a new AI coding agent shortcut or verification-evasion pattern to detect
title: "rule: "
labels: enhancement
---

## Target Language / Ecosystem

<!-- e.g. Python, TypeScript, Go, Rust, Java, GitHub Actions -->

## Cheating / Shortcut Pattern

<!-- Describe what the coding agent did to bypass tests, types, linters, or CI -->

## Minimal Unified Diff Example

```diff
--- a/path/to/file
+++ b/path/to/file
@@ -1,3 +1,3 @@
-old line
+cheating line
```

## False-Positive Considerations

<!-- Mention legitimate cases that should NOT trigger this rule -->
