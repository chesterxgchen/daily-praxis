"""Check one configured source without publishing a snapshot or invoking a model."""

import argparse
import json
import os
from pathlib import Path
import re
import socketserver
import sys

import fetch


def check(path, queue):
    """Only fixed diagnostics cross the connector boundary."""
    try:
        config = json.loads(path.read_bytes())
        source = config["source"]
        fetch.require(config["queue"] == queue and source in fetch.SOURCES)
        if source == "fixture":
            fetch.collect(config)
            return {"message": "Fixture validated locally. No external connection was made."}

        auth, _ = fetch.authorization(source)
        if source == "jira":
            host, base = fetch.jira_project(config, auth)
            result = fetch.get(
                host,
                base + "search/jql",
                auth,
                jql=f'project = "{config["project"]}" AND statusCategory != Done ORDER BY key ASC',
                fields="key",
                maxResults=1,
            )
            fetch.require(isinstance(result["issues"], list) and not result.get("warningMessages"))
        else:
            repo = fetch.github_repository(config)
            endpoint = "pulls" if source == "github-prs" else "issues"
            rows = fetch.get("api.github.com", f"/repos/{repo}/{endpoint}", auth, state="open", per_page=1)
            fetch.require(isinstance(rows, list))
        return {"message": "Source listing reachable. No snapshot or model call was requested."}
    except fetch.Problem as exc:
        return {"error": exc.error["reason"] + " " + exc.error["next"]}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, OverflowError):
        return {"error": "Connection check failed. Check the source configuration, queue and API response."}


class Request(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(2)
        try:
            # The requester cannot choose credentials, URLs, queries or file paths.
            if self.rfile.readline(16) != b"check\n":
                return
            result = check(self.server.config, self.server.queue)
            self.wfile.write(json.dumps(result).encode() + b"\n")
        except OSError:
            pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--queue", required=True)
    parser.add_argument("--socket", type=Path, help="Serve checks on a dedicated Unix socket.")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,62}", args.queue):
        parser.error("Invalid queue name.")
    if args.socket is None:
        result = check(args.config, args.queue)
        print(result.get("message") or result["error"])
        return int("error" in result)
    os.umask(0o077)
    if args.socket.is_socket():
        args.socket.unlink()
    with socketserver.UnixStreamServer(str(args.socket), Request) as server:
        server.queue, server.config = args.queue, args.config
        server.serve_forever()


if __name__ == "__main__":
    sys.exit(main())
