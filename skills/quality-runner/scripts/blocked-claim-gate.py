"""COMPAT: moved to scripts/guards/blocked-claim-gate.py - this stub forwards to it and goes away in the next minor release."""
import os
import runpy
import sys

_new = os.path.join(os.path.dirname(os.path.realpath(__file__)), "guards", "blocked-claim-gate.py")
sys.argv[0] = _new
runpy.run_path(_new, run_name="__main__")
