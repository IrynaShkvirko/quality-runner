"""COMPAT: moved to scripts/checks/check-blocked-freshness.py - this stub forwards to it and goes away in the next minor release."""
import os
import runpy
import sys

_new = os.path.join(os.path.dirname(os.path.realpath(__file__)), "checks", "check-blocked-freshness.py")
sys.argv[0] = _new
runpy.run_path(_new, run_name="__main__")
