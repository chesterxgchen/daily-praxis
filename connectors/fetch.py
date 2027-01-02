"""Read one GitHub or Jira Cloud queue into a private, atomic snapshot."""

import argparse
import base64
from datetime import datetime, timezone
import hashlib
from http.client import HTTPSConnection, HTTPException
import json
import os
from pathlib import Path
import re
import ssl
import sys
from tempfile import NamedTemporaryFile
from urllib.parse import urlencode, urlsplit

# The scheduler image includes the same no-follow, ownership and link checks
# used by the agent credential reader. Local tests use PYTHONPATH=container.
sys.path.insert(0, "/usr/local/bin")
from praxis_credentials import CredentialError, read_source, token

CREDENTIALS = Path("/run/credentials")
PAGE_SIZE = 100
MAX_PAGES = 20
MAX_ITEMS = 500
MAX_BYTES = 32 * 1024 * 1024
SOURCES = ("github-issues", "github-prs", "jira", "fixture")


class Problem(Exception):
    """Fixed messages suitable for the snapshot and scheduler log."""

    def __init__(self, reason, action):
        self.error = {"reason": reason, "next": action}


def require(condition):
    if not condition:
        raise ValueError


def credential(name):
    try:
        info = CREDENTIALS.lstat()
        require(CREDENTIALS.is_dir() and not CREDENTIALS.is_symlink())
        require(info.st_uid == os.getuid() and not info.st_mode & 0o077)
        return token(read_source(CREDENTIALS / name).decode("ascii").rstrip("\r\n"))
    except (CredentialError, OSError, ValueError):
        raise Problem(
            f"Cannot read the source {name} file.",
            "Check the read-only credentials mount, deployment UID and private modes (0700 directory, 0600 files).",
        ) from None


def http_failure(code, limited=False):
    if code == 429 or limited:
        return Problem("Source API rate limit reached.", "Wait for the limit to reset and reduce polling.")
    if code == 401:
        return Problem("Source sign-in failed (401).", "Renew the API token and verify its account.")
    if code == 403:
        return Problem("Source access denied (403).", "Check read permissions and organization access.")
    if code == 404:
        return Problem(
            "Source unavailable (404).", "Check the site, project or repository and account access."
        )
    if 300 <= code < 400:
        return Problem(
            "Source redirected the request.", "Use the canonical site or repository. Redirects are disabled."
        )
    return Problem(
        f"Source request failed (HTTP {code}).", "Check API availability and source configuration."
    )


def get(host, path, authorization, **params):
    # Never follow a Location or a pagination URL with a credential.
    connection = HTTPSConnection(host, timeout=20)
    try:
        headers = {"Authorization": authorization, "Accept": "application/json", "User-Agent": "daily-praxis"}
        connection.request("GET", path + "?" + urlencode(params), headers=headers)
        with connection.getresponse() as response:
            if response.status != 200:
                raise http_failure(response.status, response.getheader("X-RateLimit-Remaining") == "0")
            body = response.read(MAX_BYTES + 1)
            require(len(body) <= MAX_BYTES)
            return json.loads(body)
    except ssl.SSLError:
        raise Problem("TLS verification failed.", "Check the site name and trusted certificates.") from None
    except (HTTPException, OSError):
        raise Problem(
            "Source connection failed.", "Check DNS, network access, VPN and API availability."
        ) from None
    finally:
        connection.close()


def excerpt(item, text, limit=8192):
    text = text or ""
    require(isinstance(text, str))
    if len(text) > limit:
        item["incomplete"] = True
    return text[:limit]


def version(item):
    item["revision"] = hashlib.sha256(json.dumps(item, sort_keys=True).encode()).hexdigest()
    return item


def github(config, auth):
    repo = config["repository"]
    require(re.fullmatch(r"[A-Za-z0-9-]+/(?!\.{1,2}$)[A-Za-z0-9_.-]+", repo))
    pulls = config["source"] == "github-prs"
    endpoint = "pulls" if pulls else "issues"

    def api(path, **params):
        return get("api.github.com", f"/repos/{repo}/{path}", auth, per_page=PAGE_SIZE, **params)

    for page in range(1, MAX_PAGES + 1):
        rows = api(endpoint, state="open", page=page, sort="created", direction="asc")
        require(isinstance(rows, list))
        for row in rows:
            if not pulls and "pull_request" in row:
                continue
            number = row["number"]
            require(type(number) is int and number > 0)
            url = f"https://github.com/{repo}/{'pull' if pulls else 'issues'}/{number}"
            item = {
                "id": str(number),
                "title": row["title"],
                "url": url,
                "status": row["state"],
                "author": (row.get("user") or {}).get("login", ""),
                "owner": (row.get("assignee") or {}).get("login", ""),
                "updated_at": row["updated_at"],
                "labels": [label["name"] for label in row["labels"]],
                "comments": [],
            }
            item["body"] = excerpt(item, row["body"])

            def preview(path, key=None):
                result = api(path)
                entries = result[key] if key else result
                require(isinstance(entries, list))
                if len(entries) >= PAGE_SIZE or (key and result["total_count"] > len(entries)):
                    item["incomplete"] = True
                return entries

            def discussion(entry):
                return {
                    "author": (entry.get("user") or {}).get("login", ""),
                    "body": excerpt(item, entry["body"], 2048),
                    "url": entry["html_url"],
                    "created_at": entry.get("created_at") or entry.get("submitted_at"),
                }

            if pulls or row["comments"]:
                item["comments"] = [discussion(c) for c in preview(f"issues/{number}/comments")]
                if not pulls and len(item["comments"]) != row["comments"]:
                    item["incomplete"] = True
            if pulls:
                sha = row["head"]["sha"]
                require(re.fullmatch(r"[a-f0-9]{40}", sha))
                item["head"] = sha
                item["draft"] = row["draft"]
                prefix = f"pulls/{number}/"
                for comment in preview(prefix + "comments"):
                    item["comments"].append(
                        dict(discussion(comment), path=comment["path"], line=comment["line"])
                    )
                item["reviews"] = [dict(discussion(r), state=r["state"]) for r in preview(prefix + "reviews")]
                item["files"] = []
                remaining = 24000
                for change in preview(prefix + "files"):
                    file = {k: change[k] for k in ("filename", "status", "additions", "deletions")}
                    file["patch"] = excerpt(item, change.get("patch"), min(4096, remaining))
                    if not file["patch"]:
                        item["incomplete"] = True
                    remaining -= len(file["patch"])
                    item["files"].append(file)
                # Files are listed by PR number. Avoid associating a new diff with an old revision.
                current = api(f"pulls/{number}")
                if current["head"]["sha"] != sha or current["base"]["sha"] != row["base"]["sha"]:
                    raise Problem("PR changed during the scan.", "Retry to read the latest revision.")
                if current["changed_files"] != len(item["files"]):
                    item["incomplete"] = True
                item["checks"] = [
                    {key: run[key] for key in ("name", "status", "conclusion")}
                    for run in preview(f"commits/{sha}/check-runs", "check_runs")
                ]
            yield version(item)
        if len(rows) < PAGE_SIZE:
            return
    raise too_many()


def plain(node):
    """Project Jira's document tree to text, without rendering embedded HTML."""
    if node is None or isinstance(node, str):
        return node or ""
    if node["type"] == "text":
        return node["text"]
    return "".join(plain(c) for c in node.get("content", [])) + (
        "\n" if node["type"] in ("paragraph", "hardBreak", "heading") else ""
    )


def jira(config, auth):
    site = config["site"]
    project = config["project"]
    require(re.fullmatch(r"[a-z0-9][a-z0-9-]*\.atlassian\.net", site))
    require(re.fullmatch(r"[A-Z][A-Z0-9_]*", project))
    host = site
    base = "/rest/api/3/"
    if "cloud_id" in config:
        cloud = config["cloud_id"]
        require(re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", cloud))
        host = "api.atlassian.com"
        base = f"/ex/jira/{cloud}" + base
    # An anonymous search may return a misleading empty result.
    if not get(host, base + "myself", auth).get("accountId"):
        raise Problem("Jira did not identify the account.", "Check the email, token and cloud ID.")
    if get(host, base + "project/" + project, auth).get("key") != project:
        raise Problem("Jira returned a different project.", "Check the project key and account permissions.")
    params = {
        "jql": f'project = "{project}" AND statusCategory != Done ORDER BY key ASC',
        "fields": "summary,description,reporter,assignee,updated,status,labels,comment,priority,fixVersions,components,issuetype",
        "maxResults": PAGE_SIZE,
    }
    for _ in range(MAX_PAGES):
        result = get(host, base + "search/jql", auth, **params)
        if result.get("warningMessages"):
            raise Problem("Jira returned a search warning.", "Check project access and search fields.")
        require(isinstance(result["issues"], list))
        for issue in result["issues"]:
            key = issue["key"]
            require(re.fullmatch(project + r"-[0-9]+", key))
            fields = issue["fields"]
            url = f"https://{site}/browse/{key}"
            item = {
                "id": key,
                "title": fields["summary"],
                "url": url,
                "status": fields["status"]["name"],
                "updated_at": fields["updated"],
                "author": (fields.get("reporter") or {}).get("displayName", ""),
                "owner": (fields.get("assignee") or {}).get("displayName", ""),
                "labels": fields.get("labels", []),
                "priority": (fields.get("priority") or {}).get("name", ""),
                "issue_type": (fields.get("issuetype") or {}).get("name", ""),
                "fix_versions": [v["name"] for v in fields.get("fixVersions", [])],
                "components": [v["name"] for v in fields.get("components", [])],
            }
            item["body"] = excerpt(item, plain(fields.get("description")))
            thread = fields.get("comment") or {}
            item["comments"] = [
                {
                    "author": (c.get("author") or {}).get("displayName", ""),
                    "body": excerpt(item, plain(c["body"]), 2048),
                    "created_at": c["created"],
                    "url": url + "?" + urlencode({"focusedCommentId": c["id"]}),
                }
                for c in thread.get("comments", [])[:PAGE_SIZE]
            ]
            if thread.get("total") != len(item["comments"]):
                item["incomplete"] = True
            yield version(item)
        if result.get("isLast") is True:
            return
        cursor = result["nextPageToken"]
        require(isinstance(cursor, str) and cursor and params.get("nextPageToken") != cursor)
        params["nextPageToken"] = cursor
    raise too_many()


def too_many():
    return Problem("Queue exceeds the scan limit.", "Use a smaller queue. No partial snapshot was published.")


def check_links(value):
    if isinstance(value, dict):
        for key, child in value.items():
            if key == "url":
                parsed = urlsplit(child)
                require(
                    parsed.scheme == "https"
                    and parsed.hostname
                    and parsed.username is None
                    and "\\" not in child
                    and not any(c.isspace() or ord(c) < 32 for c in child)
                )
            check_links(child)
    elif isinstance(value, list):
        for child in value:
            check_links(child)


def collect(config):
    source = config["source"]
    secrets = []
    if source == "fixture":
        rows = config["items"]
        require(isinstance(rows, list))
    else:
        secret = credential("token")
        if source == "jira":
            encoded = base64.b64encode(f"{credential('email')}:{secret}".encode()).decode()
            secrets.append(encoded)
            rows = jira(config, "Basic " + encoded)
        else:
            rows = github(config, "Bearer " + secret)
        secrets.append(secret)

    seen = set()
    items = []
    size = 0
    for item in rows:
        if not isinstance(item, dict) or not all(
            isinstance(item.get(k), str) and item[k].strip() for k in ("id", "title", "revision")
        ):
            raise Problem(
                "Each source item requires non-empty id, title and revision strings.",
                "Correct the missing or invalid field and run the connector again.",
            )
        if item["id"] in seen:
            raise Problem(
                "Duplicate item ID in the source queue.",
                "Give each fixture item a unique ID or retry the live scan after the queue settles.",
            )
        if len(item["id"]) > 128 or len(item["revision"]) > 256:
            raise Problem(
                "Source item ID or revision exceeds the length limit.",
                "Use up to 128 characters for id and 256 for revision.",
            )
        if len(seen) >= MAX_ITEMS:
            raise too_many()
        seen.add(item["id"])
        labels = item.get("labels", [])
        require(isinstance(labels, list) and all(isinstance(label, str) for label in labels))
        for field in ("comments", "reviews", "files", "checks"):
            entries = item.get(field, [])
            require(isinstance(entries, list) and all(isinstance(entry, dict) for entry in entries))
        check_links(item)
        encoded = json.dumps(item, allow_nan=False)
        if any(json.dumps(secret)[1:-1] in encoded for secret in secrets):
            raise Problem(
                "Source returned sensitive data.", "Rotate the source token and inspect its origin."
            )
        size += len(encoded) + 2
        if size > MAX_BYTES - 1024:
            raise too_many()
        items.append(item)
    return items


def publish(path, snapshot):
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as tmp:
        try:
            json.dump(snapshot, tmp)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def run(config, output):
    queue, source = config["queue"], config["source"]
    require(re.fullmatch(r"[a-z][a-z0-9_-]{0,62}", queue) and source in SOURCES)
    snapshot = {"schema": 1, "queue": queue, "source": source}
    try:
        snapshot["items"] = collect(config)
    except Problem as exc:
        snapshot["error"] = exc.error
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError, OverflowError):
        snapshot["error"] = {
            "reason": "Invalid source configuration or API response.",
            "next": "Check source settings, permissions and API format.",
        }
    snapshot["fetched_at"] = datetime.now(timezone.utc).isoformat()
    publish(output, snapshot)
    if "error" in snapshot:
        print(snapshot["error"]["reason"], snapshot["error"]["next"], file=sys.stderr)
        return 1
    print(f"Published {len(snapshot['items'])} items for {queue}.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        sys.exit(run(json.loads(args.config.read_text()), args.output))
    except (OSError, KeyError, TypeError, ValueError, RecursionError):
        sys.exit("Cannot publish a snapshot. Check configuration, queue identity and output permissions.")
