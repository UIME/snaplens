"""Tiny standalone helper used by run.bat / run.sh.

Prints the path to an installed Chrome (or empty string if not found) on stdout.
Run as: python -m app._bootstrap_check
"""

from __future__ import annotations

import sys

from .utils import find_chrome_executable


def main() -> int:
    p = find_chrome_executable()
    sys.stdout.write(str(p) if p else "")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
