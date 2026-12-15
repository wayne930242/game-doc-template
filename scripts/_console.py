"""Make stdout/stderr safe for non-UTF-8 consoles (e.g. Windows cp950).

Importing this module reconfigures the standard streams to UTF-8 so scripts that
print ✓, ❌ or Chinese text do not crash with UnicodeEncodeError.
"""

from __future__ import annotations

import sys


def ensure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        encoding = (getattr(stream, "encoding", None) or "").lower().replace("-", "")
        if encoding == "utf8" or not hasattr(stream, "reconfigure"):
            continue
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass


ensure_utf8()
