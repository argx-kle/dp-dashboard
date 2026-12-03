"""AT-PUB: dp publish puts only signed-off weeks on the CDP app, on a branch, never straight to main."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from dp.cli import main
from pipeline.inject import escape_for_script
from pipeline.publish import PACK_PATH, PublishError, prepare, read_snapshot


GOLDEN = Path(__file__).parents[1] / "fixtures" / "golden" / "2026-W41.json"


def _pack(path, week, status="approved", by="Program lead", extra=""):
    """A pack holding a schema-valid snapshot (dp publish validates it first, QA 2026-11-23): the golden week with
    another week id and sign-off, and a notice that tries to close the script element."""
    sign = {"status": status} if status == "draft" else {"status": status, "approvedBy": by, "approvedAt": "2026-11-20T10:00:00+00:00"}
    data = json.loads(GOLDEN.read_text(encoding="utf-8")) | {"weekId": week, "signOff": sign, "notice": "</script> " + extra}
    snapshot = escape_for_script(json.dumps(data))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'<!doctype html><html><body><script type="application/json" id="snapshot">{snapshot}</script></body></html>', encoding="utf-8")
    return path


def _run(*args, cwd=None):
    subprocess.run(list(args), cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def app_remote(tmp_path, monkeypatch):
    """A bare repository standing in for the CDP app, whose main serves a signed-off 2026-W46."""
    for var in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME"):
        monkeypatch.setenv(var, "Test")
    for var in ("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(var, "test@example.com")
    src = tmp_path / "src"
    _run("git", "init", "--quiet", "-b", "main", str(src))
    _pack(src / PACK_PATH, "2026-W46")
    _run("git", "add", "-A", cwd=src)
    _run("git", "commit", "--quiet", "-m", "W46", cwd=src)
    bare = tmp_path / "app.git"
    _run("git", "clone", "--quiet", "--bare", str(src), str(bare))
    return str(bare)


def test_at_pub_01_signed_off_week_is_committed_on_its_own_branch(tmp_path, app_remote):
    pack = _pack(tmp_path / "out" / "2026-W47" / "index.html", "2026-W47")
    checkout = tmp_path / "checkout"
    prep = prepare(pack, "2026-W47", checkout, app_remote)
    assert prep.changed and prep.branch == "publish/2026-W47" and prep.live_week == "2026-W46"
    assert read_snapshot(checkout / PACK_PATH)["weekId"] == "2026-W47"
    head = subprocess.run(["git", "-C", str(checkout), "log", "-1", "--format=%s%n%b"], capture_output=True, text=True).stdout
    assert "Publish 2026-W47" in head and "Program lead" in head
    # main of the app is untouched until someone merges the pull request
    remote_main = subprocess.run(["git", "-C", app_remote, "show", f"main:{PACK_PATH.as_posix()}"], capture_output=True, text=True).stdout
    assert "2026-W46" in remote_main


def test_at_pub_02_drafts_templates_and_wrong_weeks_never_go_live(tmp_path, app_remote):
    checkout = tmp_path / "checkout"
    draft = _pack(tmp_path / "draft.html", "2026-W47", status="draft")
    with pytest.raises(PublishError, match="draft"):
        prepare(draft, "2026-W47", checkout, app_remote)
    template = tmp_path / "template.html"
    template.write_text('<script type="application/json" id="snapshot">{}</script>', encoding="utf-8")
    with pytest.raises(PublishError, match="empty"):
        prepare(template, None, checkout, app_remote)
    other = _pack(tmp_path / "other.html", "2026-W45")
    with pytest.raises(PublishError, match="not 2026-W47"):
        prepare(other, "2026-W47", checkout, app_remote)
    assert not checkout.exists()  # refused before anything was cloned


def test_at_pub_03_an_older_week_or_the_demo_never_replaces_a_newer_signed_off_week_without_force(tmp_path, app_remote):
    checkout = tmp_path / "checkout"
    older = _pack(tmp_path / "older.html", "2026-W45")
    with pytest.raises(PublishError, match="newer than 2026-W45"):
        prepare(older, "2026-W45", checkout, app_remote)
    demo = _pack(tmp_path / "demo.html", "2026-W47", status="draft")
    with pytest.raises(PublishError, match="demo would replace"):
        prepare(demo, None, checkout, app_remote, demo=True)
    prep = prepare(demo, None, checkout, app_remote, demo=True, force=True)
    assert prep.changed and prep.branch == "publish/demo-2026-W47"


def test_at_pub_04_republishing_the_live_week_changes_nothing(tmp_path, app_remote):
    checkout = tmp_path / "checkout"
    live = subprocess.run(["git", "-C", app_remote, "show", f"main:{PACK_PATH.as_posix()}"], capture_output=True, text=True).stdout
    same = tmp_path / "same.html"
    same.write_text(live, encoding="utf-8", newline="")
    prep = prepare(same, "2026-W46", checkout, app_remote)
    assert not prep.changed
    # a second run reuses the local copy
    newer = _pack(tmp_path / "w47.html", "2026-W47")
    assert prepare(newer, "2026-W47", checkout, app_remote).changed


def test_at_pub_05_cli_needs_a_week_and_refuses_a_draft(tmp_path):
    runner = CliRunner()
    res = runner.invoke(main, ["publish"])
    assert res.exit_code != 0 and "--week" in res.output
    _pack(tmp_path / "out" / "2026-W47" / "index.html", "2026-W47", status="draft")
    res = runner.invoke(main, ["publish", "--week", "2026-W47", "--out", str(tmp_path / "out"), "--checkout", str(tmp_path / "co")])
    assert res.exit_code == 1 and "Not published" in res.output and "dp approve" in res.output


# --- Automatic refresh (user request 2026-11-25) ----------------------------------------------------------------------


def test_at_pub_auto_01_fingerprint_ignores_build_time_and_signer_only():
    from pipeline.publish import fingerprint

    a = json.loads(GOLDEN.read_text(encoding="utf-8"))
    b = {**a, "generatedAt": "2030-01-01T00:00:00+00:00", "signOff": {"status": "approved", "approvedBy": "Someone", "approvedAt": "2030-01-01T00:00:00+00:00"}}
    assert fingerprint(a) == fingerprint(b)
    assert fingerprint(a) != fingerprint({**a, "asOfDate": "2030-01-01"})


def test_at_pub_auto_02_reads_the_live_pack_and_labels_an_automatic_refresh(tmp_path, app_remote):
    from pipeline.publish import read_live

    live = read_live(tmp_path / "checkout", app_remote)
    assert live["weekId"] == "2026-W46"
    pack = _pack(tmp_path / "out" / "2026-W47" / "index.html", "2026-W47", by="Automatic refresh (not reviewed by a person)")
    prep = prepare(pack, "2026-W47", tmp_path / "checkout", app_remote, branch="publish/2026-W47-auto-20261125-0900", auto=True)
    assert prep.branch == "publish/2026-W47-auto-20261125-0900" and prep.title == "Automatic refresh 2026-W47"
    assert "Not reviewed by a person" in prep.body
    assert read_live(tmp_path / "checkout", app_remote)["weekId"] == "2026-W46"  # main is untouched until the pull request merges


# --- Twice-daily refresh, merged when the CDP app's checks pass (user request 2026-12-03) ---------------------------


class _FakeGh:
    """Stands in for `gh`: each `pr checks` call answers the next list of check results; `pr merge` is recorded."""

    def __init__(self, answers, merge_rc=0):
        self.answers, self.merge_rc, self.calls = list(answers), merge_rc, []

    def __call__(self, args, **_):
        from types import SimpleNamespace

        self.calls.append(args[1:3])
        if args[1:3] == ["pr", "checks"]:
            buckets = self.answers.pop(0) if self.answers else []
            return SimpleNamespace(returncode=0, stdout=json.dumps([{"name": f"c{i}", "bucket": b} for i, b in enumerate(buckets)]), stderr="")
        return SimpleNamespace(returncode=self.merge_rc, stdout="", stderr="refused" if self.merge_rc else "")


def test_at_pub_auto_03_merges_only_after_every_check_passed_twice():
    from pipeline.publish import merge_when_green

    gh = _FakeGh([[], ["pending", "pass"], ["pass", "skipping"], ["pass", "skipping"]])
    assert merge_when_green("u", "r", run=gh, sleep=lambda s: None) is None
    assert gh.calls.count(["pr", "merge"]) == 1 and gh.calls[-1] == ["pr", "merge"]
    assert gh.calls.count(["pr", "checks"]) == 4  # no merge on the first all-green answer


def test_at_pub_auto_04_a_failed_check_or_a_timeout_leaves_the_pull_request_open():
    from pipeline.publish import merge_when_green

    failed = _FakeGh([["pass", "pending"], ["pass", "fail"]])
    assert "failed" in merge_when_green("u", "r", run=failed, sleep=lambda s: None)
    assert ["pr", "merge"] not in failed.calls
    slow = _FakeGh([["pending"]] * 100)
    assert "did not finish" in merge_when_green("u", "r", wait_minutes=2, poll_seconds=30, run=slow, sleep=lambda s: None)
    assert ["pr", "merge"] not in slow.calls
    refused = _FakeGh([["pass"], ["pass"]], merge_rc=1)
    assert merge_when_green("u", "r", run=refused, sleep=lambda s: None) == "refused"
