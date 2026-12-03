"""Publish a signed-off pack to the CDP app that serves it (argenxDataAI/cdp-apps-tech-delivery-dashboard).

The CDP app serves one file, app/pack/index.html; every merge to its main branch deploys. Publishing therefore means:
put the week's approved index.html in a working copy of that repository on a branch publish/<week>, commit, push the
branch and open a pull request. Merging the pull request is left to a person.

Refusals, so the live pack never gets worse by accident:
- the pack has no embedded snapshot, or it belongs to another week;
- the pack is a draft (only `dp approve`d weeks go live; --demo is the exception, for the made-up showcase);
- the live pack is a signed-off week newer than this one, or a signed-off week the demo would replace (--force overrides);
- the privacy scan finds an email address, @ sign or login outside the owner fields (pipeline/privacy.py, item 1.3).
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from pipeline import privacy

APP_REPO = "argenxDataAI/cdp-apps-tech-delivery-dashboard"
PACK_PATH = Path("app") / "pack" / "index.html"
SNAPSHOT_RE = re.compile(r'<script[^>]*id="snapshot"[^>]*>([\s\S]*?)</script>')


class PublishError(Exception):
    pass


@dataclass
class Prepared:
    checkout: Path
    branch: str
    week: str
    changed: bool
    live_week: str | None
    title: str
    body: str


def read_snapshot(html_path: Path) -> dict:
    """The snapshot embedded in a pack, as the CDP app's own check reads it."""
    try:
        html = html_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise PublishError(f"No pack at {html_path}") from None
    match = SNAPSHOT_RE.search(html)
    if not match:
        raise PublishError(f"{html_path} has no embedded snapshot: publish the index.html that dp build wrote, not the template")
    try:
        data = json.loads(match.group(1).strip())
    except json.JSONDecodeError as exc:
        raise PublishError(f"The snapshot in {html_path} is not valid JSON: {exc}") from None
    if not data:
        raise PublishError(f"The snapshot in {html_path} is empty: publish the index.html that dp build wrote, not the template")
    return data


def _is_approved(data: dict) -> bool:
    return (data.get("signOff") or {}).get("status") == "approved"


def check_pack(data: dict, week: str | None, demo: bool) -> str:
    """Return the pack's week, or raise if it must not go live. The schema comes first (QA 2026-11-23): a pack that
    is not a snapshot of schema/snapshot.schema.json (an unknown key anywhere, say) is never published."""
    from pipeline.snapshot import validate
    from pipeline.spec_inputs import scrub

    problems = validate(data)
    if problems:
        shown = "; ".join(scrub(p.message) for p in problems[:5])  # a schema message can quote the rejected value
        raise PublishError(f"The snapshot fails schema validation ({len(problems)} problem(s): {shown}); it is not published")
    pack_week = data.get("weekId")
    if not pack_week:
        raise PublishError("The snapshot has no weekId")
    if week and pack_week != week:
        raise PublishError(f"The pack is for {pack_week}, not {week}")
    if not demo and not _is_approved(data):
        raise PublishError(f"{pack_week} is a draft: run `dp approve --week {pack_week} --by ...` first")
    try:
        privacy.check(data)
    except privacy.PrivacyError as exc:
        raise PublishError(f"{exc}; {pack_week} is not published") from None
    return pack_week


def check_against_live(live: dict | None, week: str, demo: bool, force: bool) -> None:
    if force or live is None or not _is_approved(live):
        return
    live_week = live.get("weekId") or ""
    if demo:
        raise PublishError(f"The live pack is the signed-off week {live_week}; the demo would replace it (--force to do it anyway)")
    if week < live_week:
        raise PublishError(f"The live pack is {live_week}, newer than {week} (--force to publish the older week anyway)")


def _git(checkout: Path, *args: str) -> str:
    proc = subprocess.run(["git", "-C", str(checkout), *args], capture_output=True, text=True)
    if proc.returncode != 0:
        raise PublishError(f"git {' '.join(args)} failed: {(proc.stderr or proc.stdout).strip()}")
    return proc.stdout.strip()


def sync_checkout(checkout: Path, remote_url: str) -> None:
    """Clone the CDP app repository on first use, else fetch its main branch. The checkout belongs to dp publish."""
    if not (checkout / ".git").exists():
        checkout.parent.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(["git", "clone", "--quiet", remote_url, str(checkout)], capture_output=True, text=True)
        if proc.returncode != 0:
            raise PublishError(f"Cannot clone {remote_url}: {proc.stderr.strip()}")
    else:
        _git(checkout, "remote", "set-url", "origin", remote_url)
        _git(checkout, "fetch", "--quiet", "origin", "main")


def prepare(pack: Path, week: str | None, checkout: Path, remote_url: str, demo: bool = False, force: bool = False, branch: str | None = None, auto: bool = False) -> Prepared:
    """Check the pack, then commit it as app/pack/index.html on publish/<week>, branched from the app's main."""
    data = read_snapshot(pack)
    week = check_pack(data, week, demo)
    try:
        privacy.check(html=pack.read_text(encoding="utf-8"))
    except privacy.PrivacyError as exc:
        raise PublishError(f"{exc}; {week} is not published") from None
    sync_checkout(checkout, remote_url)
    # A week that was already merged keeps its branch name on the remote, which cannot be force-pushed: pass a new one.
    branch = branch or (f"publish/demo-{week}" if demo else f"publish/{week}")
    _git(checkout, "checkout", "--quiet", "--force", "-B", branch, "origin/main")
    _git(checkout, "clean", "--quiet", "-fd")

    target = checkout / PACK_PATH
    live = read_snapshot(target) if target.exists() else None
    check_against_live(live, week, demo, force)
    live_week = live.get("weekId") if live else None

    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(pack, target)
    changed = bool(_git(checkout, "status", "--porcelain", "--", str(PACK_PATH)))

    sign = data.get("signOff") or {}
    if demo:
        title = f"Publish the demo week {week} (made-up values)"
        body = f"Replaces the live pack ({live_week or 'none'}) with the made-up showcase week {week}, to preview the current design."
    elif auto:
        title = f"Automatic refresh {week}"
        body = f"The {week} pack rebuilt from the latest GitHub data at {sign.get('approvedAt')}. Not reviewed by a person. Replaces {live_week or 'nothing'}."
    else:
        title = f"Publish {week}"
        body = f"The {week} pack, signed off by {sign.get('approvedBy')} at {sign.get('approvedAt')}. Replaces {live_week or 'nothing'}."
    body += "\n\nMerging deploys it. Written by `dp publish`."

    if changed:
        _git(checkout, "add", "--", str(PACK_PATH))
        _git(checkout, "commit", "--quiet", "-m", title, "-m", body)
    return Prepared(checkout=checkout, branch=branch, week=week, changed=changed, live_week=live_week, title=title, body=body)


def push_and_open_pr(prep: Prepared, repo: str) -> str:
    """Push publish/<week> and open its pull request (or return the one already open). Needs the GitHub CLI login."""
    _git(prep.checkout, "push", "--quiet", "--force", "-u", "origin", prep.branch)
    existing = subprocess.run(
        ["gh", "pr", "list", "--repo", repo, "--head", prep.branch, "--state", "open", "--json", "url", "--jq", ".[0].url"],
        capture_output=True, text=True,
    )
    if existing.returncode == 0 and existing.stdout.strip():
        return existing.stdout.strip()
    proc = subprocess.run(
        ["gh", "pr", "create", "--repo", repo, "--base", "main", "--head", prep.branch, "--title", prep.title, "--body", prep.body],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise PublishError(f"Branch {prep.branch} is pushed but the pull request was not opened: {proc.stderr.strip()}")
    return proc.stdout.strip().splitlines()[-1]


def fingerprint(data: dict) -> str:
    """A snapshot's content without the time it was built and who signed it: two builds of the same data share one."""
    return json.dumps({k: v for k, v in data.items() if k not in ("generatedAt", "signOff")}, sort_keys=True, separators=(",", ":"))


def read_live(checkout: Path, remote_url: str) -> dict | None:
    """The snapshot of the pack that is live now (the CDP app's main branch), or None when there is none."""
    sync_checkout(checkout, remote_url)
    proc = subprocess.run(["git", "-C", str(checkout), "show", f"origin/main:{PACK_PATH.as_posix()}"], capture_output=True, text=True, encoding="utf-8")
    match = SNAPSHOT_RE.search(proc.stdout) if proc.returncode == 0 else None
    try:
        return json.loads(match.group(1).strip()) if match else None
    except json.JSONDecodeError:
        return None


def enable_auto_merge(url: str, repo: str) -> str | None:
    """Ask GitHub to merge the pull request as soon as the CDP app's required checks pass. None when it is set;
    else why not (auto-merge off for the repository, a review required, ...): the pull request then waits for a person."""
    proc = subprocess.run(["gh", "pr", "merge", url, "--repo", repo, "--squash", "--auto"], capture_output=True, text=True)
    return None if proc.returncode == 0 else (proc.stderr or proc.stdout).strip()


def check_buckets(url: str, repo: str, run=subprocess.run) -> list[str] | None:
    """The result of each check on the pull request: pass, fail, pending, skipping or cancel. None when unknown."""
    proc = run(["gh", "pr", "checks", url, "--repo", repo, "--json", "name,bucket"], capture_output=True, text=True)
    try:  # gh exits non-zero while checks are pending or failed, and still prints the list
        return [c.get("bucket", "") for c in json.loads(proc.stdout or "")]
    except (ValueError, AttributeError):
        return None


def merge_when_green(url: str, repo: str, wait_minutes: int = 25, poll_seconds: int = 30, run=subprocess.run, sleep=None) -> str | None:
    """Merge the pull request once every CDP app check has passed: for a CDP app that does not allow auto-merge.

    Waits for the checks to settle (the same all-green answer twice in a row, so a late check is not missed). None
    when merged; else why not: a check failed or was cancelled, or the checks did not finish in time. The pull
    request then stays open for a person."""
    import time

    sleep = sleep or time.sleep
    green_in_a_row = 0
    for _ in range(max(1, wait_minutes * 60 // poll_seconds)):
        sleep(poll_seconds)
        buckets = check_buckets(url, repo, run)
        if not buckets:
            green_in_a_row = 0
            continue
        if any(b in ("fail", "cancel") for b in buckets):
            return "a CDP app check failed"
        if "pending" in buckets:
            green_in_a_row = 0
            continue
        green_in_a_row += 1
        if green_in_a_row >= 2:
            proc = run(["gh", "pr", "merge", url, "--repo", repo, "--squash"], capture_output=True, text=True)
            return None if proc.returncode == 0 else ((proc.stderr or proc.stdout).strip() or "the merge was refused")
    return f"the CDP app checks did not finish in {wait_minutes} minutes"
