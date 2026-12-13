"""Mentalist — verified username availability checker."""

__version__ = "2.11.0"

# Re-export the public core API so `import mentalist as u` keeps working for
# scripts, plugins and the test-suite.
from .core import *  # noqa: F401,F403,E402
