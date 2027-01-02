#!/usr/bin/env python3
"""Run one text prompt with the selected CLI in the scheduler container."""

import argparse
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile


class AgentError(Exception):
    """Safe to report to Dagu without logging prompts, credentials or CLI diagnostics."""


def read_key(path):
    # Reject symlinks, shared files and special files before reading anything.
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as source:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise AgentError("Use an owner-only key file (mode 0600) owned by the deployment user.")
            if info.st_size > 8192:
                raise AgentError("API key file is too large.")
            key = source.read(8193).decode("ascii").removesuffix("\n").removesuffix("\r")
    except (OSError, UnicodeError):
        raise AgentError("Cannot read the selected agent's API key.") from None
    if not key or len(key) > 8192 or not key.isprintable() or " " in key:
        raise AgentError("Expected one API key on a single line.")
    return key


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


def codex(prompt, model, key, work, timeout):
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
    invoke([*args, "-"], prompt, work, timeout, CODEX_API_KEY=key)
    try:
        return answer.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        raise AgentError("Codex did not produce a final answer.") from None


def claude(prompt, model, key, work, timeout):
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
    raw = invoke(args, prompt, work, timeout, ANTHROPIC_API_KEY=key, DISABLE_AUTOUPDATER="1")
    try:
        data = json.loads(raw)
    except ValueError:
        raise AgentError("Invalid Claude Code response.") from None
    if not isinstance(data, dict) or data.get("subtype") != "success" or data.get("is_error"):
        raise AgentError("Claude Code did not finish successfully.")
    return data.get("result")


PLUGINS = {"codex": codex, "claude": claude}


def main():
    parser = argparse.ArgumentParser(
        description="Read one prompt from stdin and print only the final answer."
    )
    parser.add_argument(
        "--check", action="store_true", help="Check the local key file without contacting a provider."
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
    os.umask(0o077)
    key = read_key(Path("/run/secrets") / (client + ".key"))
    if args.check:
        print(f"{client} key file readable. Provider access unverified.")
        return
    prompt = sys.stdin.read()
    if not prompt.strip():
        raise AgentError("Provide a prompt on stdin.")
    with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
        answer = PLUGINS[client](prompt, args.model, key, Path(tmp), args.timeout)
    if not isinstance(answer, str) or not answer.strip():
        raise AgentError("Empty agent response.")
    print(answer.strip())


if __name__ == "__main__":
    try:
        main()
    except AgentError as exc:
        sys.exit(str(exc))
