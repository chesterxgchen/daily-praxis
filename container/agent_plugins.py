#!/usr/bin/env python3
"""Run one text prompt with the selected CLI in the scheduler container."""

import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

from praxis_credentials import CredentialError, environment


class AgentError(Exception):
    """Safe to report to Dagu without logging prompts, credentials or CLI diagnostics."""


def invoke(args, prompt, work, timeout, **auth):
    # No host environment, source-reader tokens, project configuration or saved sessions.
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(work), "LANG": "C.UTF-8", **auth}
    try:
        result = subprocess.run(
            args,
            cwd=work,
            env=env,
            input=prompt,
            encoding="utf-8",
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            check=True,
        )
    except subprocess.TimeoutExpired:
        raise AgentError(f"Agent timed out after {timeout}s.") from None
    except (OSError, subprocess.CalledProcessError, UnicodeError):
        raise AgentError("Agent failed. Check the selected CLI, model and credentials.") from None
    return result.stdout


def codex(prompt, model, auth, work, timeout):
    answer = work / "answer.txt"
    args = [
        "codex",
        "exec",
        "--skip-git-repo-check",
        "--ephemeral",
        "--no-read-memories",
        "--no-subagents",
        "--sandbox",
        "read-only",
        "--disable",
        "shell_tool",
        "--disable",
        "apps",
        "--disable",
        "plugins",
        "--web-search",
        "disabled",
        "-c",
        'approval_policy="never"',
        "--output-last-message",
        str(answer),
    ]
    if model:
        args.extend(["--model", model])
    invoke([*args, "-"], prompt, work, timeout, **auth)
    try:
        return answer.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        raise AgentError("Codex did not produce a final answer.") from None


def claude(prompt, model, auth, work, timeout):
    args = [
        "claude",
        "--print",
        "--output-format",
        "json",
        "--no-session-persistence",
        "--tools",
        "",
        "--permission-mode",
        "dontAsk",
        "--strict-mcp-config",
        "--max-turns",
        "1",
    ]
    if model:
        args.extend(["--model", model])
    raw = invoke(args, prompt, work, timeout, DISABLE_AUTOUPDATER="1", **auth)
    try:
        data = json.loads(raw)
    except ValueError:
        raise AgentError("Invalid Claude Code response.") from None
    if not isinstance(data, dict) or data.get("subtype") != "success" or data.get("is_error"):
        raise AgentError("Claude Code did not finish successfully.")
    return data.get("result")


PLUGINS = {"codex": codex, "claude": claude}


def cleanup_guard(tmp):
    # A hard workflow timeout can kill the entire step without running finally.
    # A separate session sees EOF when the launcher closes or loses its pipe.
    # The guard starts before authentication and inherits no prompt or credentials.
    return subprocess.Popen(
        [
            sys.executable,
            "-I",
            "-c",
            "import shutil, sys; sys.stdin.read(); shutil.rmtree(sys.argv[1], ignore_errors=True)",
            tmp,
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env={},
        start_new_session=True,
    )


def terminate(signum, frame):
    # Unwind subprocess.run and TemporaryDirectory on a Dagu cancellation.
    raise SystemExit(128 + signum)


def main():
    parser = argparse.ArgumentParser(
        description="Read one prompt from stdin and print only the final answer."
    )
    parser.add_argument(
        "--check", action="store_true", help="Check the selected credential without contacting a provider."
    )
    parser.add_argument("--model", help="Use a model supported by the selected CLI.")
    parser.add_argument(
        "--timeout", type=int, default=155, metavar="SECONDS", help="Client time limit (default %(default)s)."
    )
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("--timeout must be a positive number of seconds")
    # Dagu can filter environment variables. The image itself selects the client.
    installed = [name for name in PLUGINS if os.access("/usr/local/bin/" + name, os.X_OK)]
    if len(installed) != 1:
        raise AgentError("Expected exactly one agent CLI in this image.")
    client = installed[0]
    if os.getuid() == 0:
        raise AgentError("Run as the deployment user.")
    signal.signal(signal.SIGTERM, terminate)
    os.umask(0o077)
    prompt = "" if args.check else sys.stdin.read()
    if not args.check and not prompt.strip():
        raise AgentError("Provide a prompt on stdin.")
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="praxis-") as tmp, cleanup_guard(tmp):
        # Keep the short-lived login outside the CLI's working directory.
        work = Path(tmp) / "work"
        home = Path(tmp) / "config"
        work.mkdir()
        home.mkdir()
        auth, secrets = environment(client, home)
        if args.check:
            print(f"{client} credential readable. Provider access unverified.")
            return
        answer = PLUGINS[client](prompt, args.model, auth, work, args.timeout)
    if not isinstance(answer, str) or not answer.strip():
        raise AgentError("Empty agent response.")
    # Keep the original values even if the host rotated the file during the call.
    for secret in sorted(secrets, key=len, reverse=True):
        answer = answer.replace(secret, "[REDACTED]")
    print(answer.strip())


if __name__ == "__main__":
    try:
        main()
    except (AgentError, CredentialError) as exc:
        sys.exit(str(exc))
