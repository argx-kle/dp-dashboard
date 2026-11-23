"""Delivery: every data product repository in the GitHub extract and how it deploys, register or not.

Built from the extract alone, so it shows real numbers while the register is still being filled. A repository
is counted unless it is tooling, a template or a test (pipeline/github.py exclusion(), or the crosswalk);
excluded repositories are listed but left out of every total. Delivery health (failing now, production commits
that skipped validation, recovery time, onboarding) comes from the same deployments, and so do the milestones:
the first successful deployment of each repository in each step of the promotion path. Every repository has a
business domain (pipeline/github.py assign_domains); the same totals, environments, weeks and teams are computed
for the organisation and for each domain (byDomain). Rules: docs/metric-definitions.md, sections "Delivery" and
"Delivery health".
"""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from statistics import median

from pipeline.contracts import ClassificationCode, ClassificationKind, Delivery, DeliveryBroken, DeliveryBypass, DeliveryEnv, DeliveryMilestone, DeliveryRepo, DeliveryScope, DeliveryTeam, DeliveryTotals, DeliveryWeek, RepoEnv
from pipeline.dates import iso, week_of
from pipeline.github import (
    WINDOW_DAYS,
    GithubMatch,
    failed,
    failing_streaks,
    in_window,
    reached,
    recent,
    recovery_hours,
    repo_names,
    unvalidated_prod,
    weekly_counts,
    weeks,
)
from pipeline.readers.github import FAILED, GhDeployment, GithubRepo, GithubRun
from pipeline.registry import PlatformConfig


def _envs(run: GithubRun, cfg: PlatformConfig) -> list[str]:
    """The promotion path in its configured order, then the other environments by number of deployments."""
    seen = Counter(d.env for r in run.repos.values() for d in r.deployments)
    path = list(cfg.github_environments)
    return path + [e for e, _ in seen.most_common() if e not in path]


def _repo(repo: GithubRepo, deps: list[GhDeployment], envs: list[str], mondays: list[date], cfg: PlatformConfig, as_of: date, urn: str | None, excluded: str | None, domain: tuple[str, str]) -> DeliveryRepo:
    prod = set(cfg.github_prod_environments)
    window = recent(repo, as_of)
    prod_ok = [d for d in deps if d.env in prod and d.outcome == "success"]
    weekly = weekly_counts(deps, mondays)
    by_env = []
    for e in envs:
        here = [d for d in deps if d.env == e]
        if not here:
            continue
        w = [d for d in window if d.env == e]
        by_env.append(RepoEnv(env=e, lastSuccess=iso(max((d.day for d in here if d.outcome == "success"), default=None)), deploys30d=len(w), failed30d=len(failed(w))))
    return DeliveryRepo(
        name=repo.name,
        url=repo.url,
        team=repo_names(repo.name)[0],
        domain=domain[0],
        domainSource=domain[1],
        urn=urn,
        excluded=excluded,
        envs=by_env,
        lastDeploy=iso(max((d.day for d in deps), default=None)),
        lastFailure=iso(max((d.day for d in deps if d.outcome in FAILED), default=None)),
        lastProdDeploy=iso(max((d.day for d in prod_ok), default=None)),
        prodDeploys=len(prod_ok),
        deploys30d=len(window),
        failed30d=len(failed(window)),
        weekly=weekly,
        reached=reached(repo, cfg, as_of),
        failingNow=[s.env for s in failing_streaks(repo, cfg, as_of)],
        classification=dict(repo.classification) or None,
    )


Counted = list[tuple[GithubRepo, list[GhDeployment], DeliveryRepo]]  # (repository, deployments up to the as-of date, its row)


def _scope(counted: Counted, envs: list[str], mondays: list[date], cfg: PlatformConfig, as_of: date) -> tuple[DeliveryScope, list[DeliveryBroken], list[DeliveryBypass]]:
    """Totals, environments (every one of envs, in order, zero rows kept), weeks and teams over a set of counted repositories."""
    prod = set(cfg.github_prod_environments)
    window = [d for repo, _, _ in counted for d in recent(repo, as_of)]
    prod_window = [d for d in window if d.env in prod]
    last_prod = max(((r.lastProdDeploy, r.name) for _, _, r in counted if r.lastProdDeploy), default=(None, None))

    broken, bypass, recovery = [], [], []
    path_envs = prod_commits = 0
    for repo, deps, row in counted:
        path_envs += sum(1 for e in row.envs if e.env in cfg.github_environments and any(d.env == e.env and d.outcome != "pending" for d in deps))
        for s in failing_streaks(repo, cfg, as_of):
            broken.append(DeliveryBroken(repo=repo.name, urn=row.urn, env=s.env, since=s.since.isoformat(), lastSuccess=iso(s.last_success)))
        skipped, commits = unvalidated_prod(repo, cfg, as_of)
        prod_commits += commits
        bypass += [DeliveryBypass(repo=repo.name, urn=row.urn, sha=d.sha[:7], at=d.day.isoformat()) for d in skipped]
        recovery += recovery_hours(repo, as_of)
    broken.sort(key=lambda b: (b.since, b.repo, b.env))
    bypass.sort(key=lambda b: (b.at, b.repo), reverse=True)
    first_deploy = [min(d.day for d in deps) for _, deps, _ in counted if deps]
    totals = DeliveryTotals(
        repos=len(counted),
        active30d=sum(1 for repo, deps, _ in counted if any(in_window(d, as_of) for d in deps)),
        deploys30d=len(window),
        failed30d=len(failed(window)),
        succeeded30d=sum(1 for d in window if d.outcome == "success"),
        prodAttempts30d=len(prod_window),
        prodFailed30d=len(failed(prod_window)),
        reachedProd=sum(1 for _, _, r in counted if r.prodDeploys),
        notInRegister=sum(1 for _, _, r in counted if r.urn is None),
        lastProdDeploy=last_prod[0],
        lastProdRepo=last_prod[1],
        brokenNow=len(broken),
        pathEnvs=path_envs,
        bypass30d=len(bypass),
        prodCommits30d=prod_commits,
        recoveryHours30d=round(median(recovery), 1) if recovery else None,
        recoverySamples=len(recovery),
        onboarded=len(first_deploy),
    )

    env_rows = []
    for e in envs:
        w = [d for d in window if d.env == e]
        env_rows.append(
            DeliveryEnv(
                id=e,
                label=cfg.github_environments.get(e, e),
                prod=e in prod,
                path=e in cfg.github_environments,
                repos=sum(1 for _, deps, _ in counted if any(d.env == e and d.outcome == "success" for d in deps)),
                deploys30d=len(w),
                failed30d=len(failed(w)),
            )
        )

    weekly = []
    for m in mondays:
        week = [d for _, deps, _ in counted for d in deps if m <= d.day < m + timedelta(days=7)]
        ok = [d for d in week if d.outcome == "success"]
        weekly.append(
            DeliveryWeek(
                week=week_of(m),
                start=m.isoformat(),
                deploys=len(week),
                failed=sum(1 for d in week if d.outcome in FAILED),
                prodSuccess=sum(1 for d in week if d.env in prod and d.outcome == "success"),
                firstDeploys=sum(1 for f in first_deploy if m <= f < m + timedelta(days=7)),
                succeeded=len(ok),
                byStep={e: sum(1 for d in ok if d.env == e) for e in cfg.github_environments},
                succeededOther=sum(1 for d in ok if d.env not in cfg.github_environments),
            )
        )

    by_team: dict[str, list[DeliveryRepo]] = {}
    for _, _, r in counted:
        by_team.setdefault(r.team or "other", []).append(r)
    teams = [
        DeliveryTeam(
            team=t,
            label=cfg.teams.get(t, t),
            repos=len(rows),
            deploys30d=sum(r.deploys30d for r in rows),
            failed30d=sum(r.failed30d for r in rows),
            reachedProd=sum(1 for r in rows if r.prodDeploys),
            succeeded30d=sum(1 for repo, _, r in counted if r in rows for d in recent(repo, as_of) if d.outcome == "success"),
            reached={e: sum(1 for r in rows if any(x.env == e and x.lastSuccess for x in r.envs)) for e in cfg.github_environments},
        )
        for t, rows in sorted(by_team.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    ]
    return DeliveryScope(totals=totals, envs=env_rows, weekly=weekly, teams=teams), broken, bypass


def compute_delivery(run: GithubRun, match: GithubMatch, cfg: PlatformConfig, as_of: date, domain_ids: list[str] | None = None) -> Delivery:
    """domain_ids: the snapshot.domains ids, the order of byDomain (a domain not listed there comes last)."""
    envs = _envs(run, cfg)
    mondays = weeks(as_of)
    urn_of = {r.name: urn for urn, r in match.by_urn.items()} | {r.name: urn for r, urn, _ in match.duplicates}

    repos, counted = [], []
    for repo in sorted(run.repos.values(), key=lambda r: r.name):
        deps = [d for d in repo.deployments if d.day <= as_of]
        row = _repo(repo, deps, envs, mondays, cfg, as_of, urn_of.get(repo.name), match.ignored.get(repo.name), match.domain.get(repo.name, ("unknown", "default")))
        repos.append(row)
        if row.excluded is None:
            counted.append((repo, deps, row))

    org, broken, bypass = _scope(counted, envs, mondays, cfg, as_of)
    order = list(domain_ids or [])
    present = {r.domain for _, _, r in counted}
    by_domain = {
        dom: _scope([c for c in counted if c[2].domain == dom], envs, mondays, cfg, as_of)[0]
        for dom in [*[d for d in order if d in present], *sorted(present - set(order))]
    }

    milestones = [
        DeliveryMilestone(repo=repo.name, urn=row.urn, env=e, at=min(d.day for d in deps if d.env == e and d.outcome == "success").isoformat())
        for repo, deps, row in counted
        for e in cfg.github_environments
        if any(d.env == e and d.outcome == "success" for d in deps)
    ]
    milestones.sort(key=lambda m: (m.at, list(cfg.github_environments).index(m.env), m.repo), reverse=True)

    return Delivery(
        fetchedAt=run.fetched_at.isoformat(timespec="seconds"),
        org=run.org,
        windowDays=WINDOW_DAYS,
        envs=org.envs,
        totals=org.totals,
        weekly=org.weekly,
        teams=org.teams,
        repos=repos,
        broken=broken,
        bypass=bypass,
        milestones=milestones,
        classification=[
            ClassificationKind(kind=k.kind, label=k.label, codes=[ClassificationCode(code=c, label=n, definition=d) for c, (n, d) in k.codes.items()])
            for k in cfg.github_classification
        ]
        or None,
        byDomain=by_domain,
    )
