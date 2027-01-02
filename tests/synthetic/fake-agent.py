#!/usr/bin/env python3
"""Offline stand-in for the one CLI installed in an agent image."""

import json
import os
from pathlib import Path
import sys
import time

client = Path(sys.argv[0]).name
other = "claude" if client == "codex" else "codex"
assert not Path("/usr/local/bin", other).exists()
assert not Path("/run/secrets", other + ".key").exists()
assert "GH_TOKEN" not in os.environ
assert Path.home() == Path.cwd()
assert Path.home().parent == Path("/tmp")
assert os.getuid() != 0
key = "fixture-" + client
assert key not in str(sys.argv)
assert os.environ["CODEX_API_KEY" if client == "codex" else "ANTHROPIC_API_KEY"] == key
prompt = sys.stdin.read().strip()
assert prompt not in sys.argv
assert "--timeout" not in sys.argv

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
        Path(sys.argv[sys.argv.index("--output-last-message") + 1]).write_text(client + " reply")
else:
    assert "--no-session-persistence" in sys.argv and "--strict-mcp-config" in sys.argv
    assert sys.argv[sys.argv.index("--tools") + 1] == ""
    if prompt == "invalid":
        print("private diagnostic")
    else:
        print(
            json.dumps({"subtype": "success", "is_error": prompt == "missing", "result": client + " reply"})
        )
