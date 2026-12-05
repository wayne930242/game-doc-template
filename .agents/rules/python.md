---
paths:
  - "scripts/**/*.py"
---

# Python conventions

- Start with a module docstring that gives purpose and usage, then `from __future__ import annotations`.
- Build paths from `PROJECT_ROOT = Path(__file__).resolve().parents[1]` with `pathlib`, so scripts work from any cwd.
- Exit codes: 0 success, 1 user or validation error, 2 system error. Gates and skills branch on them.
- Raise or catch specific exceptions; user-facing failures say what to fix.
- Tests live in `scripts/tests/test_*.py` and use the fixtures in `conftest.py`. A script that writes files gets tests for both success and failure.
