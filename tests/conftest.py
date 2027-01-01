"""Root of the test suite: test isolation first, then the shared fixtures.

`helpers` is imported before anything else: it gives the whole run (and every subprocess) a throwaway HOME, so no test
reads or writes the real ~/.quality-runner or ~/.claude. The fixtures live in tests/fixtures/, one module per area.
"""
import helpers  # noqa: F401 - must be first: test isolation

pytest_plugins = [
    "fixtures.projects",
    "fixtures.checks",
    "fixtures.run_events",
    "fixtures.runs",
    "fixtures.http",
    "fixtures.guards",
    "fixtures.observability",
    "fixtures.adapter",
    "fixtures.repos",
    "fixtures.stop_gate",
    "fixtures.pyguard",
    "fixtures.security",
    "fixtures.live_api",
    "fixtures.skeptic",
    "fixtures.context",
    "fixtures.skill_size",
    "fixtures.automation",
]
