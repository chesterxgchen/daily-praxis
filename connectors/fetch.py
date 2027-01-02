"""Read one GitHub or Jira Cloud queue into a private, atomic snapshot."""

import argparse
import base64
from datetime import datetime, timezone
import hashlib
from http.client import HTTPSConnection, HTTPException
from itertools import chain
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
                limited = response.getheader("X-RateLimit-Remaining") == "0" or (
                    response.status == 403 and bool(response.getheader("Retry-After"))
                )
                raise http_failure(response.status, limited)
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


def changed(subject):
    return Problem(
        f"{subject} changed during the scan.", "Retry on the next scheduled poll for a consistent snapshot."
    )


def pr_metadata(row):
    # The list and detail endpoints have different response shapes. Compare the
    # common fields used for this snapshot, including the unabridged description.
    return (
        row["number"],
        row["state"],
        row["draft"],
        row["title"],
        row["body"],
        row["updated_at"],
        row["head"]["sha"],
        row["base"]["sha"],
        row["head"].get("ref"),
        row["base"].get("ref"),
        (row.get("assignee") or {}).get("login"),
        (row.get("user") or {}).get("login"),
        [label["name"] for label in row["labels"]],
    )


def closed_pr(row):
    return row["state"] == "closed" or bool(row.get("merged") or row.get("merged_at"))


def github_repository(config):
    repo = config["repository"]
    require(re.fullmatch(r"[A-Za-z0-9-]+/(?!\.{1,2}$)[A-Za-z0-9_.-]+", repo))
    return repo


def github(config, auth):
    repo = github_repository(config)
    pulls = config["source"] == "github-prs"
    endpoint = "pulls" if pulls else "issues"

    def api(path, **params):
        return get("api.github.com", f"/repos/{repo}/{path}", auth, per_page=PAGE_SIZE, **params)

    def listing():
        size = 0
        for page in range(1, MAX_PAGES + 1):
            rows = api(endpoint, state="open", page=page, sort="created", direction="asc")
            require(isinstance(rows, list) and len(rows) <= PAGE_SIZE)
            size += len(json.dumps(rows))
            if size > MAX_BYTES:
                raise too_many()
            yield rows
            if len(rows) < PAGE_SIZE:
                return
        raise too_many()

    # Fetch consecutive pages first. Even PRs excluded from the issues queue
    # occupy a position in GitHub's offset pagination.
    pages = list(listing())
    numbers = [row["number"] for rows in pages for row in rows]
    if len(numbers) != len(set(numbers)):
        raise changed("GitHub listing")
    for row in chain.from_iterable(pages):
        if not pulls and "pull_request" in row:
            continue
        number = row["number"]
        require(type(number) is int and number > 0)
        # Rebuild only the affected PR once, discarding all first-pass evidence.
        for attempt in range(2):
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
                item["reviews"] = []
                for review in preview(prefix + "reviews"):
                    commit_id = review.get("commit_id")
                    status = "unknown" if not commit_id else "current" if commit_id == sha else "stale"
                    item["reviews"].append(
                        dict(
                            discussion(review), state=review["state"], commit_id=commit_id, head_status=status
                        )
                    )
                item["files"] = []
                remaining = 24000
                for change in preview(prefix + "files"):
                    file = {k: change[k] for k in ("filename", "status", "additions", "deletions")}
                    file["patch"] = excerpt(item, change.get("patch"), min(4096, remaining))
                    if not file["patch"]:
                        item["incomplete"] = True
                    remaining -= len(file["patch"])
                    item["files"].append(file)
                item["checks"] = [
                    {key: run[key] for key in ("name", "status", "conclusion")}
                    for run in preview(f"commits/{sha}/check-runs", "check_runs")
                ]
                # The PR can close, merge or change without moving the head.
                current = api(f"pulls/{number}")
                require(current["number"] == number)
                if closed_pr(current):
                    if attempt:
                        raise changed("PR")
                    confirmed = api(f"pulls/{number}")
                    if confirmed["number"] != number or not closed_pr(confirmed):
                        raise changed("PR")
                    break
                if current["state"] != "open":
                    raise changed("PR")
                if pr_metadata(row) != pr_metadata(current):
                    if attempt:
                        raise changed("PR")
                    row = current
                    continue
                if current["changed_files"] != len(item["files"]):
                    item["incomplete"] = True
            yield version(item)
            break
    # One bounded cross-check. The caller publishes only after this generator
    # completes, so a changed page boundary invalidates the entire scan.
    if len(pages) > 1 and numbers != [row["number"] for rows in listing() for row in rows]:
        raise changed("GitHub listing")


def plain(item, node):
    """Project Jira's document tree to text. Never render or follow embedded links."""
    if isinstance(node, str):
        return node
    if not isinstance(node, dict):
        item["incomplete"] = True
        return ""
    kind = node.get("type")
    attrs = node.get("attrs", {})
    if not isinstance(attrs, dict):
        item["incomplete"] = True
        attrs = {}

    def value(text):
        if isinstance(text, str) and text.strip():
            return text
        item["incomplete"] = True
        return ""

    if kind == "text":
        text = node.get("text")
        if not isinstance(text, str):
            item["incomplete"] = True
            return ""
        marks = node.get("marks", [])
        if not isinstance(marks, list):
            item["incomplete"] = True
            return text
        for mark in marks:
            if not isinstance(mark, dict) or not isinstance(mark.get("attrs", {}), dict):
                item["incomplete"] = True
                continue
            if mark.get("type") == "link":
                href = value(mark.get("attrs", {}).get("href"))
                if href and href != text:
                    text += f" ({href})"
            elif mark.get("type") not in (
                "strong",
                "em",
                "code",
                "strike",
                "underline",
                "textColor",
                "subsup",
            ):
                item["incomplete"] = True
        return text
    if kind == "hardBreak":
        return "\n"
    if kind in ("mention", "status"):
        return value(attrs.get("text"))
    if kind in ("inlineCard", "blockCard", "embedCard"):
        return value(attrs.get("url")) + ("" if kind == "inlineCard" else "\n")
    if kind == "emoji":
        return value(attrs.get("text") or attrs.get("shortName"))
    if kind == "date":
        try:
            return datetime.fromtimestamp(int(attrs.get("timestamp")) / 1000, timezone.utc).date().isoformat()
        except (ValueError, TypeError, OSError, OverflowError):
            item["incomplete"] = True
            return ""
    content = node.get("content", [])
    if (kind == "doc" and "content" not in node) or not isinstance(content, list):
        item["incomplete"] = True
        return ""
    text = "".join(plain(item, child) for child in content)
    if kind == "codeBlock":
        if not content:
            item["incomplete"] = True
        return f"~~~{attrs.get('language') or ''}\n{text}\n~~~\n"
    if kind in ("paragraph", "heading", "listItem", "blockquote", "tableRow"):
        return text + "\n"
    if kind not in ("doc", "bulletList", "orderedList", "table", "tableCell", "tableHeader", "panel"):
        item["incomplete"] = True
    return text


def jira_project(config, auth):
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
    return host, base


def jira(config, auth):
    site, project = config["site"], config["project"]
    host, base = jira_project(config, auth)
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
            description = fields.get("description")
            if "description" not in fields:
                item["incomplete"] = True
            item["body"] = excerpt(item, plain(item, description)) if description is not None else ""
            thread = fields.get("comment") or {}
            item["comments"] = [
                {
                    "author": (c.get("author") or {}).get("displayName", ""),
                    "body": excerpt(item, plain(item, c.get("body")), 2048),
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


def authorization(source):
    secret = credential("token")
    if source == "jira":
        encoded = base64.b64encode(f"{credential('email')}:{secret}".encode()).decode()
        return "Basic " + encoded, [secret, encoded]
    return "Bearer " + secret, [secret]


def collect(config):
    source = config["source"]
    secrets = []
    if source == "fixture":
        rows = config["items"]
        require(isinstance(rows, list))
    else:
        auth, secrets = authorization(source)
        rows = jira(config, auth) if source == "jira" else github(config, auth)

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
