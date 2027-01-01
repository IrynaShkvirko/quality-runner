"""quality-runner.toml fragments that depend on runtime values (a local server's URL)."""
from __future__ import annotations


def live_channels(url: str, web: str = 'tool = "chrome-mcp"\nlogin = "session-reuse"', password_var: str = "QA_ADMIN_PASS") -> str:
    """One env `local` at `url` (live and writes allowed), the role admin from qa-work/.env.qa, a web channel (`web`
    is the [channels.web] body) and the API channel through api-call.py with its login path."""
    return f'''
[envs]
default = "local"
[[envs.list]]
name = "local"
base_url = "{url}"
api_url = "{url}"
live_allowed = "yes"
write_allowed = "yes"
[[roles.list]]
role = "admin"
account = "$QA_ADMIN_EMAIL / ${password_var}"
[roles]
secrets_file = "qa-work/.env.qa"
[channels.web]
{web}
[channels.api]
tool = "api-call"
login_path = "/api/admin/login"
'''
