"""Verify the installed Codex sends both login headers to an offline model endpoint."""

from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from unittest.mock import patch

sys.path.insert(0, "/usr/local/bin")
import praxis_credentials

# Synthetic JWT payloads contain a future expiry and a dummy identity.
ACCESS = {
    "kind": "codex-login",
    "account": "test-account",
    "access": "test.eyJleHAiOjQxMDI0NDQ4MDB9.test",
    "id": "test.eyJzdWIiOiJmaXh0dXJlIiwiZW1haWwiOiJ0ZXN0QGV4YW1wbGUuaW52YWxpZCJ9.test",
}
requests = []


class Provider(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"models":[]}')

    def do_POST(self):
        if self.path == "/v1/responses":
            requests.append(
                self.headers.get("Authorization") == "Bearer " + ACCESS["access"]
                and self.headers.get("ChatGPT-Account-Id") == ACCESS["account"]
            )
        # End the request here. We only need the outgoing headers.
        self.send_error(400)


with HTTPServer(("127.0.0.1", 0), Provider) as server, tempfile.TemporaryDirectory() as home:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    with patch.object(praxis_credentials, "request_access", return_value=ACCESS):
        auth, _ = praxis_credentials.environment("codex", Path(home))
    subprocess.run(
        [
            "codex",
            "exec",
            "--skip-git-repo-check",
            "--ephemeral",
            "--disable",
            "shell_tool",
            "--disable",
            "apps",
            "--disable",
            "plugins",
            "--model",
            "gpt-5.4",
            "-c",
            f'chatgpt_base_url="{url}"',
            "-c",
            'model_provider="fixture"',
            "-c",
            f'model_providers.fixture={{name="Fixture",base_url="{url}/v1",'
            'wire_api="responses",requires_openai_auth=true,request_max_retries=0,stream_max_retries=0}',
            "test",
        ],
        cwd=home,
        env={"HOME": home, "PATH": os.environ["PATH"], **auth},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=30,
    )
    assert requests and all(requests), "Missing Codex model request, bearer token or account ID"
    print("PASS real Codex sent the access token and account ID to the mock provider")
