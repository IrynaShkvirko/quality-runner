"""Python version guard for the quality-runner scripts and adapters.

The scripts need Python 3.12+ (the lowest version CI tests; ``tomllib`` alone would need 3.11), but hooks and humans call plain ``python3``, which on stock macOS is 3.9.
Without this guard an old interpreter ends in a ``ModuleNotFoundError`` traceback on every hook call, even in folders
that are not quality-runner projects.

Contract:
  * ``require()`` — direct script runs: on Python < 3.12 print one line to stderr and exit 3 (config/environment
    error). ``_common`` calls it before anything else, so every script that imports ``_common`` is covered.
  * ``defer()`` — hook entry points (adapters) call it before importing ``_common``: they first decide whether the
    payload belongs to a quality-runner project (outside one they must exit 0 silently on any Python), and only then
    check ``ok()`` and report ``message()`` in their own hook format.
  * ``ok()`` / ``message()`` — the check and the text, for adapters.

This module must parse and run on Python 3.8+ (and stay importable on older 3.x): no ``match``, no ``X | Y`` in
runtime-evaluated annotations, no f-strings with ``=``, standard library only. Every module imported before it must
obey the same rule.
"""
import sys

MIN_VERSION = (3, 12)
EXIT_CONFIG = 3

_deferred = False


def ok():
    """True when the running interpreter is new enough."""
    return tuple(sys.version_info[:2]) >= MIN_VERSION


def message():
    """The one-line explanation shown to the human (and, in a hook, to the model)."""
    return ("quality-runner needs Python %d.%d+, found %d.%d at %s; install it and make `python3` point to it "
            "(e.g. `brew install python@3.12`)"
            % (MIN_VERSION[0], MIN_VERSION[1], sys.version_info[0], sys.version_info[1], sys.executable))


def defer():
    """Hook entry point: do not exit in ``require()``; the caller checks ``ok()`` after its project check."""
    global _deferred
    _deferred = True


def require():
    """Direct script run: exit 3 with the message on an old interpreter. No-op after ``defer()``."""
    if _deferred or ok():
        return
    sys.stderr.write(message() + "\n")
    sys.exit(EXIT_CONFIG)
