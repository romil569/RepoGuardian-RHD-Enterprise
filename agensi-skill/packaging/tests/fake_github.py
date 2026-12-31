"""An in-memory GitHub for tests. No test in this folder opens a network connection."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, unquote, urlparse

NOW = datetime.now(timezone.utc).replace(microsecond=0)
NAME = "example-org/sample-app"
WEB = "https://github.com/" + NAME


def ago(days):
    return (NOW - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def issue(number, title, body="", labels=(), created=5, updated=None, state="open", comments=0, user="dev", closed=None, pr=False):
    item = {"number": number, "html_url": f"{WEB}/{'pull' if pr else 'issues'}/{number}", "state": state, "title": title, "body": body, "labels": [{"name": n} for n in labels],
            "user": {"login": user, "type": "Bot" if user.endswith("[bot]") else "User"}, "author_association": "NONE", "comments": comments, "reactions": {"total_count": 0},
            "assignees": [], "milestone": None, "created_at": ago(created), "updated_at": ago(created if updated is None else updated), "closed_at": closed and ago(closed)}
    if pr:
        item["pull_request"] = {"merged_at": None}
    return item


def pull(number, title, files, body="", created=5, checks=(), reviews=(), mergeable="clean", draft=False, user="dev"):
    base = issue(number, title, body, created=created, user=user, pr=True)
    return {**base, "draft": draft, "base": {"ref": "main"}, "head": {"sha": f"{number:040x}"}, "merged_at": None, "mergeable_state": mergeable,
            "additions": sum(f[1] for f in files), "deletions": 0, "changed_files": len(files), "_files": files, "_checks": checks, "_reviews": reviews}


class FakeGitHub:
    """Answers the same (status, headers, body) triple as the real transports."""

    def __init__(self, issues=(), pulls=(), releases=(), paths=("README.md", "src/app.py"), files=None, commits=(), meta=None, compare=None, fail=None, head_age=1):
        self.issues, self.pulls, self.releases, self.paths, self.commits = list(issues), list(pulls), list(releases), list(paths), list(commits)
        self.files = {"README.md": "# Sample app", **(files or {})}
        self.head_age, self.patches = head_age, {}
        self.meta, self.compare, self.fail, self.calls = meta or {}, compare, fail or {}, []

    def __call__(self, path, raw):
        self.calls.append(path)
        url = urlparse(path)
        query, where = {k: v[0] for k, v in parse_qs(url.query).items()}, unquote(url.path)
        for prefix, answer in self.fail.items():
            if where.startswith(prefix):
                return answer.pop(0) if isinstance(answer, list) and answer else answer if isinstance(answer, tuple) else self.route(where, query)
        return self.route(where, query)

    def ok(self, data, headers=None):
        return 200, headers or {}, data if isinstance(data, str) else json.dumps(data)

    def paged(self, items, query):
        size, page = int(query.get("per_page", 30)), int(query.get("page", 1))
        more = len(items) > size * page
        return self.ok(items[size * (page - 1): size * page], {"link": '<https://api.github.com/x>; rel="next"'} if more else {})

    def route(self, where, query):
        base = "/repos/" + NAME
        if where == "/search/issues":
            words, open_only = query["q"].split(), "is:open" in query["q"]
            found = [i for i in self.issues if not open_only or i["state"] == "open"]
            for field in ("updated", "created", "closed"):
                for word in words:
                    if word.startswith(field + ":<"):
                        found = [i for i in found if i[field + "_at"] < word.split("<")[1]]
                    elif word.startswith(field + ":>="):
                        found = [i for i in found if (i[field + "_at"] or "") >= word.split("=")[1]]
            if "comments:0" in words:
                found = [i for i in found if not i["comments"]]
            return self.ok({"total_count": len(found), "incomplete_results": False, "items": []})
        if where == base:
            return self.ok({"full_name": NAME, "html_url": WEB, "description": "Sample", "private": False, "archived": False, "fork": False, "default_branch": "main", "language": "Python", "topics": [],
                            "stargazers_count": 1, "forks_count": 0, "size": 10, "has_issues": True, "license": {"spdx_id": "MIT"}, "created_at": ago(900), "pushed_at": ago(1),
                            "open_issues_count": sum(i["state"] == "open" for i in self.issues) + len(self.pulls), **self.meta})
        rest = where[len(base) + 1:]
        listing = [{k: v for k, v in p.items() if not k.startswith("_")} for p in self.pulls]
        if rest == "pulls":
            return self.paged(listing, query)
        if rest == "issues":
            everything = self.issues + [dict(p, pull_request={"merged_at": None}) for p in listing]
            keep = [i for i in everything if query["state"] == "all" or i["state"] == "open"]
            return self.paged([i for i in keep if "since" not in query or i["updated_at"] >= query["since"]], query)
        if rest == "releases":
            return self.ok(self.releases)
        if rest == "commits":
            return self.paged(self.commits, query)
        if rest.startswith("branches/"):
            return self.ok({"commit": {"sha": "a" * 40, "commit": {"committer": {"date": ago(self.head_age)}}, "author": {"login": "alice", "type": "User"}}})
        if rest.startswith("git/trees/"):
            return self.ok({"sha": "b" * 40, "truncated": False, "tree": [{"path": p, "type": "blob"} for p in self.paths]})
        if rest.startswith("compare/") and self.compare:
            return self.ok({"html_url": f"{WEB}/{rest}", "behind_by": 0, **self.compare})
        if rest.startswith("contents/") and rest[9:] in self.files:
            return self.ok(self.files[rest[9:]])
        parts = rest.split("/")
        if parts[0] == "pulls":
            found = next((p for p in self.pulls if p["number"] == int(parts[1])), None)
            if found and len(parts) == 2:
                return self.ok({k: v for k, v in found.items() if not k.startswith("_")})
            if found and parts[2] == "files":
                return self.paged([{"filename": n, "status": "modified", "additions": a, "deletions": 0, "patch": self.patches.get(n, "@@ -1 +1 @@\n+x = 1")} for n, a in found["_files"]], query)
            if found and parts[2] == "reviews":
                return self.paged([{"user": {"login": "rev"}, "state": s} for s in found["_reviews"]], query)
        if parts[0] == "commits" and parts[-1] == "check-runs":
            found = next(p for p in self.pulls if p["head"]["sha"] == parts[1])
            return self.ok({"check_runs": [{"name": n, "status": "completed", "conclusion": c} for n, c in found["_checks"]]})
        if parts[0] == "issues" and len(parts) == 3:
            return self.paged([], query)
        if parts[0] == "issues" and len(parts) == 2:
            found = next((i for i in self.issues if i["number"] == int(parts[1])), None)
            if found:
                return self.ok(found)
        return 404, {}, '{"message":"Not Found"}'


def release(tag, days, notes="", pre=False):
    return {"tag_name": tag, "name": tag, "html_url": f"{WEB}/releases/tag/{tag}", "prerelease": pre, "draft": False, "published_at": ago(days), "body": notes}


def commit(number, author="alice"):
    return {"sha": f"{number:040x}", "commit": {"committer": {"date": ago(3)}, "message": f"change {number}"}, "author": {"login": author, "type": "User"}}
