# Contributing

Thanks for helping. Rules that keep this tool trustworthy:

- Zero runtime dependencies: Python standard library only.
- Every new verdict or flag needs a test in `tests/test_core.py`.
- Sample data must be obviously fictional; never commit real buyer names,
  phone numbers, amounts or agreement scans.
- Policy defaults must stay configurable and documented as defaults, never
  presented as legal conclusions.
- Run `python3 -m pytest tests -q` and the example CLI before opening a PR.
