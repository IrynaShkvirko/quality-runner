"""COMPAT: moved to scripts/cases/check-coverage-map.py - this stub forwards to it and goes away in the next minor release."""
import os
import runpy
import sys

_new = os.path.join(os.path.dirname(os.path.realpath(__file__)), "cases", "check-coverage-map.py")
sys.argv[0] = _new
runpy.run_path(_new, run_name="__main__")
