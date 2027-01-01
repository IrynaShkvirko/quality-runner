"""A pytest plugin that writes the result of every test to the file named by ``QR_REPORT``, as JSON.

The runner copies it to a temporary folder and loads it in the target's own pytest, so it imports nothing but the
standard library and runs on Python 3.8+.
"""
import json
import os

RESULTS = []
ERRORS = []


def pytest_runtest_makereport(item, call):
    """Runs before pytest builds the report, which copies ``user_properties``. Returns nothing: pytest goes on."""
    if call.excinfo is None:
        return
    line = None
    for entry in call.excinfo.traceback:
        if str(entry.path) == str(item.path):
            line = entry.lineno + 1
    in_test = call.when == "call"                  # an assert in the setup or cleanup is not the test's own
    item.user_properties.append(("qr_assertion", in_test and bool(call.excinfo.errisinstance(AssertionError))))
    item.user_properties.append(("qr_line", line))
    item.user_properties.append(("qr_message", f"{call.excinfo.typename}: {call.excinfo.value}"))


def pytest_runtest_logreport(report):
    xfail = hasattr(report, "wasxfail")
    if report.when != "call" and report.outcome == "passed":
        return
    if report.outcome == "passed":
        status = "expected"                    # also a pass of a test marked xfail without strict
    elif report.outcome == "skipped" and (not xfail or "[NOTRUN]" in report.wasxfail):
        status = "skipped"
    elif report.outcome == "skipped" and report.when == "call":
        status = "expected"
    else:
        status = "unexpected"                  # failed or rerun; setup or cleanup broke, under an xfail mark too
    seen = dict(report.user_properties)
    message = seen.get("qr_message", "")
    if report.when != "call" and message:
        message = f"in the {report.when}, not in the test: {message}"
    RESULTS.append({"name": report.nodeid.split("::", 1)[-1].split("[", 1)[0], "status": status,
                    "assertion": seen.get("qr_assertion", False), "line": seen.get("qr_line"),
                    "message": message})


def pytest_collectreport(report):
    if report.failed:
        ERRORS.append(str(report.longrepr)[-300:])


def pytest_sessionfinish(session):
    target = os.environ.get("QR_REPORT")
    if target and not hasattr(session.config, "workerinput"):      # with xdist the main process has every report
        with open(target, "w", encoding="utf-8") as handle:
            json.dump({"results": RESULTS, "errors": ERRORS}, handle)
