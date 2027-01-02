"""Read one host credential per launch and serve only the client's access material."""

import base64
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import socket
import socketserver
import stat
import sys
import time

SOURCE_DIR = Path("/run/credentials")
CHANNEL = Path("/run/praxis")
SOCKET = CHANNEL / "access.sock"
LIMIT = 128 * 1024
VARIABLES = {
    "codex-key": "CODEX_API_KEY",
    "claude-key": "ANTHROPIC_API_KEY",
    "claude-oauth": "CLAUDE_CODE_OAUTH_TOKEN",
    "claude-bearer": "ANTHROPIC_AUTH_TOKEN",
}


class CredentialError(Exception):
    """Only fixed diagnostics may cross the socket or reach scheduler logs."""


def read_source(path):
    with open(path, "rb", opener=lambda p, flags: os.open(p, flags | os.O_NOFOLLOW | os.O_NONBLOCK)) as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise CredentialError(
                "Use a regular credential file owned by the deployment user with mode 0600."
            )
        if info.st_size > LIMIT:
            raise CredentialError("Credential file exceeds 128 KiB.")
        raw = f.read(LIMIT + 1)
        after = os.fstat(f.fileno())
        if after.st_nlink == 0 or not os.path.samestat(after, path.lstat()):
            raise FileNotFoundError
        if after.st_nlink != 1 or after.st_ctime_ns != info.st_ctime_ns or len(raw) != info.st_size:
            raise CredentialError("Credential file is linked or changing. Check the host file and try again.")
        return raw


def token(value):
    if (
        not isinstance(value, str)
        or not 0 < len(value) <= 32768
        or not value.isascii()
        or not value.isprintable()
        or " " in value
        or value.startswith(("{", "["))
    ):
        raise ValueError
    return value


def check_expiry(expiry, scale):
    # These timestamps are a freshness check only. The provider authenticates the token.
    if type(expiry) not in (int, float) or not math.isfinite(expiry) or expiry > 10**11 * scale:
        raise ValueError
    if expiry <= (time.time() + 60) * scale:
        raise CredentialError("Login expired or expires within a minute. Renew it on the host.")


def project(raw, kind, account):
    """Construct a new allowlisted result. Never copy the original login document."""
    try:
        if kind in VARIABLES:
            if kind.endswith("-key") and len(raw) > 8192:
                raise ValueError
            value = token(raw.decode("ascii").removesuffix("\n").removesuffix("\r"))
            return {"kind": kind, "value": value}
        if kind == "claude-login":
            entry = json.loads(raw)["claudeAiOauth"]
            check_expiry(entry["expiresAt"], 1000)
            return {"kind": "claude-oauth", "value": token(entry["accessToken"])}
        if kind == "codex-login":
            doc = json.loads(raw)
            entry = doc["tokens"]
            if doc["auth_mode"] != "chatgpt" or not account or account != entry["account_id"]:
                raise CredentialError("Codex account changed. Check the selected login on the host.")
            access = token(entry["access_token"])
            _, payload, _ = access.split(".")
            claims = json.loads(
                base64.b64decode(payload + "=" * (-len(payload) % 4), altchars=b"-_", validate=True)
            )
            check_expiry(claims["exp"], 1)
            return {"kind": kind, "account": account, "access": access, "id": token(entry["id_token"])}
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
        pass
    raise CredentialError("Invalid credential. Check the selected file and credential type.")


class Request(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            directory = SOURCE_DIR.stat()
            if directory.st_uid != os.getuid() or directory.st_mode & 0o077:
                raise CredentialError(
                    "Use a credential directory owned by the deployment user with mode 0700."
                )
            response = project(read_source(self.server.source), self.server.kind, self.server.account)
        except CredentialError as exc:
            response = {"error": str(exc)}
        except OSError:
            response = {"error": "Cannot read the selected credential file."}
        self.connection.settimeout(2)
        try:
            self.wfile.write(json.dumps(response).encode() + b"\n")
        except OSError:
            pass


def serve(kind, account, filename):
    if filename in ("", ".", "..") or Path(filename).name != filename:
        sys.exit("Expected one credential filename.")
    os.umask(0o077)
    path = Path("/var/lib/praxis") / SOCKET.name
    if path.is_socket():
        path.unlink()
    with socketserver.UnixStreamServer(str(path), Request) as server:
        server.kind = kind
        server.account = account
        # Open the leaf on every request. Docker never resolves a replacement
        # symlink on the host because the bind is the directory, not the file.
        server.source = SOURCE_DIR / filename
        server.serve_forever()


def request_access(client):
    if not CHANNEL.is_dir():
        # Older deployments mounted an API key directly into the agent.
        try:
            raw = read_source(Path("/run/secrets") / (client + ".key"))
        except OSError:
            raise CredentialError("Cannot read the selected agent's API key.") from None
        return project(raw, client + "-key", None)

    # Wait briefly for reader startup. No cached credential or alternative source.
    for attempt in range(7):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
                conn.settimeout(2)
                conn.connect(str(SOCKET))
                with conn.makefile("rb") as stream:
                    result = json.loads(stream.readline(LIMIT))
            if "error" in result:
                raise CredentialError(result["error"])
            if not result["kind"].startswith(client + "-"):
                raise CredentialError("Credential belongs to a different client.")
            return result
        except (OSError, ValueError):
            if attempt == 6:
                raise CredentialError(
                    "Credential reader unavailable. Check the host file and restart the agent."
                ) from None
            time.sleep(1)


def environment(client, home):
    """Return CLI settings and the exact secrets to redact for this invocation."""
    access = request_access(client)
    if access["kind"] == "codex-login":
        auth = {
            "auth_mode": "chatgpt",
            # Codex needs a timestamp to attach the bearer token. The reader has
            # already checked the token's actual expiry for this launch.
            "last_refresh": datetime.now(timezone.utc).isoformat(),
            "tokens": {
                "account_id": access["account"],
                "access_token": access["access"],
                "id_token": access["id"],
                "refresh_token": "",
            },
        }
        with open(home / "auth.json", "x", opener=lambda name, flags: os.open(name, flags, 0o600)) as f:
            json.dump(auth, f)
        return {"CODEX_HOME": str(home)}, (access["access"], access["id"], access["account"])
    env = {VARIABLES[access["kind"]]: access["value"]}
    if client == "claude":
        env["CLAUDE_CONFIG_DIR"] = str(home)
    return env, (access["value"],)


if __name__ == "__main__":
    serve(*sys.argv[1:])
