"""dp: fetch-github, check, build, preview, approve, publish."""

from __future__ import annotations

import sys
import webbrowser
from datetime import date
from pathlib import Path

import click

from pipeline import TEMPLATE_PATH
from pipeline.build import Registries, resolve_as_of, run_approve, run_build, run_check
from pipeline.contracts import DQItem
from pipeline.dates import parse_week, week_of


def _print_issues(issues: list[DQItem]) -> None:
    for i in issues:
        where = " · ".join(x for x in [i.file, f"row {i.row}" if i.row else None, i.urn] if x)
        click.echo(f"  {i.severity.upper():7} {i.rule:16} {where + ' · ' if where else ''}{i.message}")


def _summary(blockers: int, warnings: int) -> str:
    return f"{blockers} blocker(s), {warnings} warning(s)"


@click.group()
def main() -> None:
    """Data Product Dashboard: turn the inbox folder into a signed-off executive pack."""


@main.command()
@click.option("--inbox", type=click.Path(path_type=Path), default=Path("inbox"), show_default=True)
@click.option("--week", default=None, help="ISO week, e.g. 2026-W43 (default: this week)")
@click.option("--as-of", type=click.DateTime(formats=["%Y-%m-%d"]), default=None, help="Override the as-of date")
def check(inbox: Path, week: str | None, as_of) -> None:
    """Read and validate the inbox files; print the data-quality report."""
    week = week or week_of(date.today())
    parse_week(week)
    as_of_date = resolve_as_of(week, as_of.date() if as_of else None)
    result, _ = run_check(inbox, as_of_date)
    click.echo(f"dp check · inbox {inbox} · week {week} · as of {as_of_date}")
    for s in result.inbox.sources:
        click.echo(f"  {s.status.upper():8} {s.name:11} {s.file} ({s.rows} rows)")
    _print_issues(result.issues)
    click.echo(_summary(len(result.blockers), len(result.warnings)))
    sys.exit(1 if result.blockers else 0)


@main.command()
@click.option("--inbox", type=click.Path(path_type=Path), default=Path("inbox"), show_default=True)
@click.option("--week", required=True, help="ISO week, e.g. 2026-W43")
@click.option("--as-of", type=click.DateTime(formats=["%Y-%m-%d"]), default=None, help="Override the as-of date (default: Friday of the week)")
@click.option("--out", type=click.Path(path_type=Path), default=Path("out"), show_default=True)
@click.option("--state", type=click.Path(path_type=Path), default=Path("state"), show_default=True)
@click.option("--template", type=click.Path(path_type=Path), default=TEMPLATE_PATH, help="App template HTML")
@click.option("--notice", default=None, help='A note shown in the header, e.g. "Scenario: register values are illustrative"')
def build(inbox: Path, week: str, as_of, out: Path, state: Path, template: Path, notice: str | None) -> None:
    """Build the draft snapshot, index.html (marked draft) and dq-report.html."""
    parse_week(week)
    result = run_build(inbox, week, out, state, as_of.date() if as_of else None, template_path=template, notice=notice)
    chk = result.check
    click.echo(f"dp build · inbox {inbox} · week {week} · as of {chk.as_of}")
    _print_issues(chk.issues)
    click.echo(_summary(len(chk.blockers), len(chk.warnings)))
    if not result.built:
        click.echo(f"Pack NOT built. See {result.out_dir / 'dq-report.html'}")
        sys.exit(1)
    for f in result.files:
        click.echo(f"  wrote {f}")
    click.echo("Draft pack built. Review index.html, then `dp approve`.")


@main.command()
@click.option("--week", required=True)
@click.option("--by", "approved_by", required=True, help='Who signs off, e.g. "Program lead"')
@click.option("--inbox", type=click.Path(path_type=Path), default=Path("inbox"), show_default=True)
@click.option("--out", type=click.Path(path_type=Path), default=Path("out"), show_default=True)
@click.option("--state", type=click.Path(path_type=Path), default=Path("state"), show_default=True)
@click.option("--template", type=click.Path(path_type=Path), default=TEMPLATE_PATH)
def approve(week: str, approved_by: str, inbox: Path, out: Path, state: Path, template: Path) -> None:
    """Stamp the sign-off, copy the snapshot to state/, rebuild index.html as signed off."""
    parse_week(week)
    try:
        saved = run_approve(week, approved_by, out, state, inbox, template_path=template)
    except (FileNotFoundError, RuntimeError) as exc:
        click.echo(f"Not approved: {exc}")
        sys.exit(1)
    click.echo(f"Approved {week} by {approved_by}. Snapshot stored at {saved}.")


def _fetch(inbox: Path, repos: tuple[str, ...], workers: int, full: bool, reserve: int, max_wait: int | None, check_only: bool = False, quiet: bool = False):
    """The GitHub extract into <inbox>/github/. Incremental when a previous extract is there (item: auto update).
    Returns the FetchResult (None for --check); raises FetchError."""
    from pipeline.github_fetch import GitHub, github_token, read_sync, read_tables, write_sync, write_tables
    from pipeline.registry import load_platform_config

    def say(text: str, nl: bool = True) -> None:
        if not quiet:
            click.echo(text, nl=nl)

    cfg = load_platform_config()
    folder = inbox / "github"
    token, source = github_token()
    gh = GitHub(token, cfg.github_org)
    conn = gh.check_connection()
    say(
        f"Connected as {conn['login']} (token from {source}); {cfg.github_org} membership: {conn['state']}/{conn['role']}; "
        f"REST rate limit {conn['remaining']}/{conn['limit']}"
    )
    if conn["state"] != "active":
        say(f"  warning: not an active member of {cfg.github_org}; private repositories will be missing")
    if check_only:
        return None
    prev = None if full or repos else read_tables(folder)
    prev_sync = read_sync(folder) if prev is not None else None
    say("Reading repositories and deployments" + (" (incremental)" if prev is not None and prev_sync else " (full)"), nl=False)
    result = gh.fetch(
        cfg.github_repo_pattern, only=list(repos) or None, workers=workers, login=conn["login"], progress=lambda: say(".", nl=False),
        access_repo=cfg.github_access_repo, access_folder=cfg.github_access_folder, request_folder=cfg.github_request_folder,
        domain_owners=cfg.github_domain_owners, prev=prev, prev_sync=prev_sync, reserve=reserve, max_wait=max_wait,
    )
    write_tables(result.tables, folder)
    if repos:
        (folder / ".sync.json").unlink(missing_ok=True)  # a partial extract is no base for the next incremental run
    else:
        write_sync(result.sync, folder)
    return result


def _stats_line(result) -> str:
    st = result.stats
    return (
        f"{st['mode']}: {st['repos']} repositories, {st['read_again']} read again, {st['calls']} API calls "
        f"({st['not_modified']} answered 'not modified'), {st['deployments_checked']} deployments checked; REST rate limit left {result.rate_remaining}"
    )


@main.command("fetch-github")
@click.option("--inbox", type=click.Path(path_type=Path), default=Path("inbox"), show_default=True)
@click.option("--check", "check_only", is_flag=True, help="Only test the connection")
@click.option("--repos", multiple=True, help="Limit to this repository (repeat the option for more)")
@click.option("--workers", type=int, default=4, show_default=True)
@click.option("--full", is_flag=True, help="Read everything again (default: only what changed since the last extract)")
@click.option("--reserve", type=int, default=0, show_default=True, help="Stop, keeping the last extract, when fewer API calls than this are left in the hour (0: never stop)")
def fetch_github(inbox: Path, check_only: bool, repos: tuple[str, ...], workers: int, full: bool, reserve: int) -> None:
    """Read the data product repositories from GitHub into <inbox>/github/ (read-only)."""
    from pipeline.github_fetch import FetchError

    try:
        result = _fetch(inbox, repos, workers, full, reserve, None, check_only)
    except FetchError as exc:
        click.echo(f"\nNot fetched: {exc}")
        sys.exit(1)
    if result is None:
        return
    folder = inbox / "github"
    click.echo(f"\nDone in {result.seconds:.0f}s -> {folder}")
    click.echo(f"  {_stats_line(result)}")
    for t in ("repositories", "deployments", "deployment_statuses", "specs", "inputs", "spec_issues", "access", "owners"):
        click.echo(f"  {t:<22}{len(result.tables[t]):>6} rows")
    if result.issues:
        click.echo(f"{len(result.issues)} requests were unavailable; see {folder / 'issues.csv'} (affected values are blank)")


AUTO_SIGNER = "Automatic refresh (not reviewed by a person)"


@main.command()
@click.option("--inbox", type=click.Path(path_type=Path), default=Path("inbox"), show_default=True)
@click.option("--out", type=click.Path(path_type=Path), default=Path("out"), show_default=True)
@click.option("--state", type=click.Path(path_type=Path), default=Path("state"), show_default=True)
@click.option("--template", type=click.Path(path_type=Path), default=TEMPLATE_PATH)
@click.option("--publish", is_flag=True, help="Put the new pack live: open a pull request on the CDP app and ask GitHub to merge it when its checks pass")
@click.option("--min-interval", type=int, default=30, show_default=True, help="Minutes the live pack stays before the next automatic one (a deployment takes about 7)")
@click.option("--reserve", type=int, default=500, show_default=True, help="Stop, keeping the last extract, when fewer API calls than this are left in the hour")
@click.option("--force", is_flag=True, help="Publish even when the data did not change")
@click.option("--dry-run", is_flag=True, help="With --publish: prepare the commit in the local copy and say what would happen; push nothing")
@click.option("--app-repo", default=None, help="The CDP app repository (default: argenxDataAI/cdp-apps-tech-delivery-dashboard)")
@click.option("--checkout", type=click.Path(path_type=Path), default=Path(".publish") / "cdp-app", show_default=True)
@click.option("--merge-green/--no-merge-green", default=True, show_default=True, help="When the CDP app does not allow auto-merge: wait for its checks and merge the pull request when they all pass")
def refresh(inbox: Path, out: Path, state: Path, template: Path, publish: bool, min_interval: int, reserve: int, force: bool, dry_run: bool, app_repo: str | None, checkout: Path, merge_green: bool) -> None:
    """One automatic update: read what changed on GitHub, build this week's pack and, with --publish, put it live.

    Meant to run on a timer (.github/workflows/refresh.yml). Safe to run often: an unchanged GitHub reads almost free,
    nothing is published when the data is the same, and a run that would use up the hourly API budget stops first."""
    from datetime import datetime, timezone

    from pipeline.github_fetch import FetchError
    from pipeline.publish import APP_REPO, PublishError, enable_auto_merge, fingerprint, merge_when_green, prepare, push_and_open_pr, read_live

    today = datetime.now(timezone.utc).date()
    week = week_of(today)
    try:
        result = _fetch(inbox, (), 4, False, reserve, 120, quiet=True)
    except FetchError as exc:
        click.echo(f"Not refreshed: {exc}")
        sys.exit(1)
    click.echo(f"dp refresh · fetch {_stats_line(result)}")
    built = run_build(inbox, week, out, state, today, template_path=template)
    if not built.built:
        click.echo(f"Not refreshed: the pack was not built ({len(built.check.blockers)} blocker(s)); see {built.out_dir / 'dq-report.html'}")
        sys.exit(1)
    click.echo(f"  built {week} as of {today}: {len(built.check.warnings)} data-quality warning(s)")
    if not publish:
        click.echo("  not published (run with --publish to put it live)")
        return
    repo = app_repo or APP_REPO
    remote = f"https://github.com/{repo}.git"
    try:
        live = read_live(checkout, remote)
        if live is not None and not force and fingerprint(live) == fingerprint(built.snapshot):
            click.echo("  the live pack already has this data; nothing to publish")
            return
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(live["generatedAt"])).total_seconds() / 60 if live and live.get("generatedAt") else None
        if age is not None and age < min_interval and not force:
            click.echo(f"  the live pack is {age:.0f} minutes old (minimum {min_interval}); a later run publishes this data")
            return
        if dry_run:
            click.echo(f"  dry run: would approve {week} as '{AUTO_SIGNER}', open a pull request on {repo} and set auto-merge; nothing pushed")
            return
        run_approve(week, AUTO_SIGNER, out, state, inbox, template_path=template)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
        prep = prepare(out / week / "index.html", week, checkout, remote, branch=f"publish/{week}-auto-{stamp}", auto=True, force=force)
        if not prep.changed:
            click.echo("  the live pack is the same file; nothing to publish")
            return
        url = push_and_open_pr(prep, repo)
    except (PublishError, RuntimeError, FileNotFoundError) as exc:
        click.echo(f"Not published: {exc}")
        sys.exit(1)
    click.echo(f"  pull request: {url}")
    why = enable_auto_merge(url, repo)
    if why is None:
        click.echo("  auto-merge is on: it deploys when the CDP app's checks pass")
        return
    if not merge_green:
        click.echo(f"  auto-merge not set ({why}); the pull request waits for a person")
        return
    # The CDP app does not allow auto-merge (2026-12-03): wait for its checks here and merge when they pass.
    click.echo(f"  auto-merge not available ({why.splitlines()[0][:120]}); waiting for the CDP app's checks")
    why = merge_when_green(url, repo)
    if why is None:
        click.echo("  merged: the CDP app deploys it now (about 7 minutes)")
    else:  # a GitHub Actions warning, so the run summary shows it
        click.echo(f"::warning::Not merged ({why}); the pull request waits for a person: {url}")

@main.command()
@click.option("--week", default=None, help="The signed-off week to publish, e.g. 2026-W48")
@click.option("--demo", is_flag=True, help="Publish demo/index.html (the made-up showcase) instead, to preview the design")
@click.option("--dry-run", is_flag=True, help="Prepare the commit in the local copy only; push nothing")
@click.option("--force", is_flag=True, help="Replace a newer signed-off week (or a signed-off week with the demo)")
@click.option("--branch", default=None, help="Branch name for the pull request (default publish/<week>); use a new one when that week was already merged")
@click.option("--out", type=click.Path(path_type=Path), default=Path("out"), show_default=True)
@click.option("--app-repo", default=None, help="The CDP app repository (default: argenxDataAI/cdp-apps-tech-delivery-dashboard)")
@click.option("--checkout", type=click.Path(path_type=Path), default=Path(".publish") / "cdp-app", show_default=True, help="Local copy of the CDP app")
def publish(week: str | None, demo: bool, dry_run: bool, force: bool, branch: str | None, out: Path, app_repo: str | None, checkout: Path) -> None:
    """Open a pull request that puts a signed-off week live on the CDP app."""
    from pipeline.publish import APP_REPO, PublishError, prepare, push_and_open_pr

    if not demo and not week:
        raise click.UsageError("Give --week, or --demo")
    if week:
        parse_week(week)
    repo = app_repo or APP_REPO
    pack = Path("demo") / "index.html" if demo else out / week / "index.html"
    try:
        prep = prepare(pack, week, checkout, f"https://github.com/{repo}.git", demo=demo, force=force, branch=branch)
        click.echo(f"dp publish · {pack} -> {repo} · live now: {prep.live_week or 'nothing'}")
        if not prep.changed:
            click.echo(f"{prep.week} is already the live pack; nothing to publish.")
            return
        if dry_run:
            click.echo(f"Dry run: committed on {prep.branch} in {prep.checkout}; nothing pushed.")
            return
        url = push_and_open_pr(prep, repo)
    except PublishError as exc:
        click.echo(f"Not published: {exc}")
        sys.exit(1)
    click.echo(f"Pull request: {url}")
    click.echo("Merging it deploys the pack (the CDP app's checks run first).")


@main.command()
@click.option("--week", required=True)
@click.option("--out", type=click.Path(path_type=Path), default=Path("out"), show_default=True)
def preview(week: str, out: Path) -> None:
    """Open index.html for the week in the default browser."""
    parse_week(week)
    path = (out / week / "index.html").resolve()
    if not path.exists():
        click.echo(f"No dashboard at {path}; run `dp build --week {week}` first")
        sys.exit(1)
    webbrowser.open(path.as_uri())
    click.echo(f"Opened {path}")


if __name__ == "__main__":
    main()
