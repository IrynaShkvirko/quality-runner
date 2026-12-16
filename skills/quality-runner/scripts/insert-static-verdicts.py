"""COMPAT: moved to scripts/cases/insert-static-verdicts.py - this stub forwards to it and goes away in the next minor release."""
import os
import runpy
import sys

_new = os.path.join(os.path.dirname(os.path.realpath(__file__)), "cases", "insert-static-verdicts.py")
sys.argv[0] = _new
runpy.run_path(_new, run_name="__main__")
