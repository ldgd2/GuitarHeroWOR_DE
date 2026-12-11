"""Punto de entrada para `python -m gh_suite`."""
from __future__ import annotations

import sys

from gh_suite.cli.app import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
