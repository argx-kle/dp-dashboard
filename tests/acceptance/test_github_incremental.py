"""AT-GH-INC: the incremental extract (item: auto update). A stub transport stands in for api.github.com.

What is proved: a second run with nothing new reads no specification and no status and gives the same tables; a
pushed repository is read again and only it; a new deployment gets its statuses and a settled one keeps them; the run
stops before the hourly budget is gone and keeps the previous extract; unavailable data is not remembered.
"""

from __future__ import annotations

import json
import re

import pytest
import requests

from pipeline.github_fetch import BudgetExceeded, GitHub, ReadOnlySession, read_sync, read_tables, write_sync, write_tables

API = "https://api.test"
ORG = "example-org"


class World:
    """A tiny GitHub: repositories with a push time, deployments with an ETag per repository, and a call log."""

    def __init__(self):
        self.pushed = {"edp-ops-dp-a": "2026-11-01T10:00:00Z", "edp-ops-dp-b": "2026-11-02T10:00:00Z"}
        self.deps = {"edp-ops-dp-a": [(7, "2026-11-01T00:00:00Z")], "edp-ops-dp-b": [(8, "2026-11-02T00:00:00Z")]}
        self.status = {7: "SUCCESS", 8: "IN_PROGRESS"}
        self.remaining = 4000
        self.log: list[str] = []

    def listing(self):
        return [{"id": i, "name": n, "full_name": f"{ORG}/{n}", "html_url": f"https://h/{n}", "archived": False, "default_branch": "main", "pushed_at": p} for i, (n, p) in enumerate(self.pushed.items(), 1)]

    def etag(self, name):
        return f'W/"{name}-{len(self.deps[name])}"'


class Stub(requests.adapters.BaseAdapter):
    def __init__(self, w: World):
        super().__init__()
        self.w = w

    def close(self):
        pass

    def send(self, request, **kw):
        w, url = self.w, request.url
        w.log.append(f"{request.method} {url.replace(API, '')}")
        headers = {"content-type": "application/json", "x-ratelimit-remaining": str(w.remaining), "x-ratelimit-resource": "graphql" if url.endswith("/graphql") else "core"}
        status, body = 404, {"message": "Not Found"}
        if url.endswith("/graphql"):
            ids = json.loads(request.body)["variables"]["ids"]
            nodes = [{"databaseId": int(i.split("_")[1]), "statuses": {"nodes": [{"state": w.status[int(i.split("_")[1])], "createdAt": "2026-11-01T00:05:00Z"}]}} for i in ids]
            status, body = 200, {"data": {"nodes": nodes}}
        elif re.search(r"/user$|/user\?", url):
            status, body = 200, {"login": "someone"}
        elif "/user/memberships" in url:
            status, body = 200, {"state": "active", "role": "member"}
        elif "/rate_limit" in url:
            status, body = 200, {"resources": {"core": {"remaining": w.remaining, "limit": 5000}}}
        elif f"/orgs/{ORG}/repos" in url:
            status, body = 200, w.listing()
        elif "/properties/values" in url:
            status, body = 200, []
        elif "/search/code" in url:
            status, body = 200, {"items": []}
        elif re.search(r"/deployments/\d+/statuses", url):
            status, body = 200, []
        elif m := re.search(r"/repos/%s/([^/?]+)/deployments" % ORG, url):
            name = m.group(1)
            if request.headers.get("If-None-Match") == w.etag(name):
                status, body = 304, None
            else:
                status, body = 200, [{"id": i, "node_id": f"D_{i}", "environment": "iac-apply-p", "production_environment": False, "sha": "s", "created_at": c} for i, c in w.deps[name]]
                headers["etag"] = w.etag(name)
        elif m := re.search(r"/repos/%s/([^/?]+)$|/repos/%s/([^/?]+)\?" % (ORG, ORG), url):
            name = m.group(1) or m.group(2)
            status, body = 200, next(r for r in w.listing() if r["name"] == name)
        r = requests.Response()
        r.status_code, r.request, r.url = status, request, url
        r._content = b"" if body is None else json.dumps(body).encode()
        r.headers.update(headers)
        return r


def _gh(w: World) -> GitHub:
    session = ReadOnlySession(API + "/graphql")
    session.mount(API, Stub(w))
    return GitHub("t0ken", ORG, session=session, api=API, sleep=lambda s: None)


def _run(w: World, tmp, **kw):
    folder = tmp / "github"
    prev, sync = read_tables(folder), read_sync(folder)
    w.log.clear()
    result = _gh(w).fetch("-dp-", prev=prev, prev_sync=sync, **kw)
    write_tables(result.tables, folder)
    write_sync(result.sync, folder)
    return result


def _count(w, needle):
    return sum(needle in line for line in w.log)


def _without_time(tables):
    """What would be written: every value as text, and not the fetch time."""
    return {t: [{k: "" if v is None else str(v) for k, v in row.items() if not k.startswith("_")} for row in rows] for t, rows in tables.items() if t != "fetch"}


def test_at_gh_inc_01_a_second_run_with_nothing_new_reads_no_specification_and_no_status(tmp_path):
    w = World()
    first = _run(w, tmp_path)
    assert first.stats["mode"] == "full" and _count(w, "/contents/") > 0
    second = _run(w, tmp_path)
    assert second.stats["mode"] == "incremental" and second.stats["read_again"] == 0
    assert _count(w, "/contents/") == 0  # no specification read
    assert _count(w, "/graphql") == 1  # only the deployment that was still in progress (8)
    assert second.stats["not_modified"] == 2  # both deployment lists answered 304
    assert _without_time(second.tables) == _without_time(first.tables)


def test_at_gh_inc_02_a_pushed_repository_is_read_again_and_only_it(tmp_path):
    w = World()
    _run(w, tmp_path)
    w.pushed["edp-ops-dp-b"] = "2026-11-03T10:00:00Z"
    second = _run(w, tmp_path)
    assert second.stats["read_again"] == 1
    assert _count(w, "/edp-ops-dp-b/contents/") > 0 and _count(w, "/edp-ops-dp-a/contents/") == 0


def test_at_gh_inc_03_a_new_deployment_gets_statuses_and_a_settled_one_keeps_them(tmp_path):
    w = World()
    first = _run(w, tmp_path)
    w.deps["edp-ops-dp-a"].append((9, "2026-11-04T00:00:00Z"))
    w.status[9] = "SUCCESS"
    w.status[8] = "SUCCESS"  # the one in progress settled
    second = _run(w, tmp_path)
    states = {(r["deployment_id"], r["state"]) for r in second.tables["deployment_statuses"]}
    assert states == {(7, "success"), (8, "success"), (9, "success")}
    gql = [line for line in w.log if line.endswith("/graphql")]
    assert len(gql) == 1  # 7 was settled: not asked again; 8 (in progress) and 9 (new) in one batch
    assert len(first.tables["deployment_statuses"]) == 2


def test_at_gh_inc_03b_a_final_status_among_several_with_the_same_second_settles_the_deployment():
    from pipeline.github_fetch import _settled

    d = {"deployment_id": 1, "created_at": "2026-01-01T00:00:00Z"}
    both = [{"state": "in_progress", "created_at": "2026-01-01T00:01:00Z"}, {"state": "success", "created_at": "2026-01-01T00:01:00Z"}]
    assert _settled(both, d) and _settled(list(reversed(both)), d)  # the order does not matter
    assert not _settled([{"state": "queued", "created_at": "2026-01-01T00:01:00Z"}], d)
    assert not _settled([{"state": "success", "created_at": "2026-01-01T00:00:00Z"}, {"state": "in_progress", "created_at": "2026-01-01T00:02:00Z"}], d)
    assert _settled(None, d)  # no status at all, older than a day
    assert not _settled(None, {"deployment_id": 2, "created_at": "2999-01-01T00:00:00Z"})


def test_at_gh_inc_04_stops_before_the_hourly_budget_is_gone_and_keeps_the_previous_extract(tmp_path):
    w = World()
    _run(w, tmp_path)
    before = (tmp_path / "github" / "deployments.csv").read_text(encoding="utf-8-sig")
    w.remaining = 150
    with pytest.raises(BudgetExceeded, match="below the reserve of 300"):
        _run(w, tmp_path, reserve=300)
    assert (tmp_path / "github" / "deployments.csv").read_text(encoding="utf-8-sig") == before


def test_at_gh_inc_05_a_repository_that_could_not_be_read_is_not_remembered(tmp_path):
    w = World()
    first = _run(w, tmp_path)
    sync = read_sync(tmp_path / "github")
    assert sync["repos"]["edp-ops-dp-a"]["pushed_at"] == w.pushed["edp-ops-dp-a"] and sync["repos"]["edp-ops-dp-a"]["dep_etag"]
    # a different org or an older format is not trusted
    sync["org"] = "other-org"
    write_sync(sync, tmp_path / "github")
    again = _run(w, tmp_path)
    assert again.stats["mode"] == "full" and again.tables["repositories"] == first.tables["repositories"]
