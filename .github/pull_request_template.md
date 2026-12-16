## Summary

<!-- Briefly explain what this PR changes and link any related issue, e.g. Closes #1 -->

## Checklist

- [ ] Runtime stays zero third-party dependencies (Python 3.8+ standard library only)
- [ ] Added positive and negative (false-positive) tests in `tests/test_guard.py`
- [ ] `python -m unittest discover -s tests -v` passes locally
- [ ] `python -m diff_cheat_guard --fail-on medium` reports no unjustified shortcuts
