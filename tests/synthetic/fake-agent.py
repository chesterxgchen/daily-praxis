#!/usr/bin/env python3
"""Offline stand-in for the one CLI installed in an agent image."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time

client = Path(sys.argv[0]).name
other = "claude" if client == "codex" else "codex"
assert not Path("/usr/local/bin", other).exists()
assert not Path("/run/secrets").exists()
assert not Path("/run/credentials").exists()
assert "fixture-refresh" not in str(os.environ)
assert "GH_TOKEN" not in os.environ
assert Path.home() == Path.cwd()
assert Path.home().parent.parent == Path("/tmp")
assert os.getuid() != 0
key = "fixture-" + client
assert key not in str(sys.argv)
prompt = sys.stdin.read().strip()
assert prompt not in sys.argv
assert "--timeout" not in sys.argv

auth = {"CODEX_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN", "CODEX_HOME"}
answer = client + " reply"
slow_login = prompt in ("login-deadline", "login-interrupt", "login-terminate")
if prompt.startswith("login-"):
    expected = "fixture-login-cancellation" if slow_login else "fixture-" + prompt
    if client == "codex":
        assert auth.intersection(os.environ) == {"CODEX_HOME"}
        path = Path(os.environ["CODEX_HOME"]) / "auth.json"
        assert path.parent == Path.home().parent / "config" and path.stat().st_mode & 0o777 == 0o600
        login = json.loads(path.read_text())
        refreshed = datetime.fromisoformat(login["last_refresh"])
        assert refreshed.utcoffset() == timezone.utc.utcoffset(None)
        assert abs(time.time() - refreshed.timestamp()) < 30
        credentials = [login["tokens"][name] for name in ("access_token", "id_token", "account_id")]
        assert login["tokens"]["account_id"] == "test-account"
        assert login["tokens"]["access_token"].endswith("." + expected)
        assert login["tokens"]["refresh_token"] == "" and "fixture-refresh" not in str(login)
    else:
        assert auth.intersection(os.environ) == {"CLAUDE_CODE_OAUTH_TOKEN"}
        credentials = [os.environ["CLAUDE_CODE_OAUTH_TOKEN"]]
        assert os.environ["CLAUDE_CODE_OAUTH_TOKEN"] == expected
        assert Path(os.environ["CLAUDE_CONFIG_DIR"]) == Path.home().parent / "config"
else:
    variable = "CODEX_API_KEY" if client == "codex" else "ANTHROPIC_API_KEY"
    credentials = [os.environ[variable]]
    assert auth.intersection(os.environ) == {variable}
    assert os.environ[variable] == key + ("-new" if prompt == "rotated" else "")

if prompt == "login-echo":
    # The host rotates the file while this request is in flight.
    state = Path("/var/lib/praxis")
    (state / "echo-started").touch()
    for _ in range(200):
        if (state / "echo-resume").exists():
            break
        time.sleep(0.05)
    else:
        sys.exit(1)
if prompt in ("echo-key", "login-echo"):
    answer = "echo " + " ".join(credentials) + " end"

if slow_login:
    Path("/var/lib/praxis", prompt).touch()
    time.sleep(60)

if prompt == "slow":
    time.sleep(3)

if prompt == "fail":
    print("private diagnostic " + key, file=sys.stderr)
    print("partial answer")
    sys.exit(1)

if client == "codex":
    assert sys.argv[1] == "exec" and sys.argv[-1] == "-"
    assert sys.argv[sys.argv.index("--sandbox") + 1] == "read-only"
    assert "--ephemeral" in sys.argv and "shell_tool" in sys.argv
    print("intermediate output")
    if prompt != "missing":
        Path(sys.argv[sys.argv.index("--output-last-message") + 1]).write_text(answer)
else:
    assert "--no-session-persistence" in sys.argv and "--strict-mcp-config" in sys.argv
    assert sys.argv[sys.argv.index("--tools") + 1] == ""
    if prompt == "invalid":
        print("private diagnostic")
    else:
        print(json.dumps({"subtype": "success", "is_error": prompt == "missing", "result": answer}))
