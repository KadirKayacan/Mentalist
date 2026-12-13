#!/usr/bin/env python3
"""Compatibility launcher for the packaged CLI.

The real implementation lives in the ``mentalist`` package; this file keeps
``./mentalist.py`` working for existing users.
"""

from mentalist.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
