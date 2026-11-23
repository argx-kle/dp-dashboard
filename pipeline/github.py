"""GitHub as a platform source: the extract in inbox/github/, matched to register products.

Rules: docs/metric-definitions.md, section "Platform sources" (GitHub). A repository named edp-<team>-dp-<x_y>
belongs to a register product, first hit wins:
1. the crosswalk row with source github (product: a register URN, or a NextData name or product key);
2. the repository's data_product_urn custom property equals the register URN;
3. dp-<team>-x-y, x-y or x-y-nxd is the last segment of the register URN, or a NextData name of its platform product.
Tooling teams and names matching any exclude_patterns entry (registry/platform.yaml) are not counted, as for NextData names.
Every repository, counted or not, also gets a business domain (assign_domains; docs/metric-definitions.md, "Delivery").
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from pipeline.contracts import DQItem, SourceStatus
from pipeline.readers.github import FAILED, GhDeployment, GithubRepo, GithubRun, read_github
from pipeline.registry import DomainRegistry, PlatformConfig

FOLDER = "github"
WINDOW_DAYS = 30
STALE_DAYS = 7
_REPO_NAME = re.compile(r"^edp-([a-z0-9]+)-dp-(.+)$")


@dataclass
class GithubSources:
    run: GithubRun | None = None
    issues: list[DQItem] = field(default_factory=list)
    sources: list[SourceStatus] = field(default_factory=list)


def load_github(inbox_dir: Path) -> GithubSources:
    folder = inbox_dir / FOLDER
    if not folder.is_dir():
        return GithubSources()
    run, issues = read_github(folder)
    as_of = run.fetched_at.isoformat(timespec="seconds") if run else ""
    status = SourceStatus("GitHub", f"{FOLDER}/repositories.csv", as_of, "ok" if run and run.repos else "missing", len(run.repos) if run else 0)
    return GithubSources(run=run, issues=issues, sources=[status])


# ---------------------------------------------------------------------------
# Matching
# ---------------------------------------------------------------------------


def repo_names(repo: str) -> tuple[str | None, list[str]]:
    """edp-claims-dp-channel_partner -> ('claims', ['dp-claims-channel-partner', 'channel-partner', 'channel-partner-nxd'])."""
    m = _REPO_NAME.match(repo.lower())
    if not m:
        return None, [repo.lower()]
    team, rest = m.group(1), m.group(2).replace("_", "-")
    return team, [f"dp-{team}-{rest}", rest, f"{rest}-nxd"]


def exclusion(repo: str, cfg: PlatformConfig) -> str | None:
    team, names = repo_names(repo)
    if team in cfg.exclude_teams:
        return f"{cfg.teams.get(team, team)} tooling, not a business data product"
    for pat, reason in cfg.exclude_patterns:
        if any(pat.search(n) for n in names):
            return reason
    return None


@dataclass
class GithubMatch:
    by_urn: dict[str, GithubRepo] = field(default_factory=dict)
    rule: dict[str, str] = field(default_factory=dict)  # repo -> crosswalk | data_product_urn | name
    unmatched: list[GithubRepo] = field(default_factory=list)  # counted repositories with no register product
    duplicates: list[tuple[GithubRepo, str, GithubRepo]] = field(default_factory=list)  # (repo, urn, the repo the product kept)
    ignored: dict[str, str] = field(default_factory=dict)  # repo -> reason it is not counted
    domain: dict[str, tuple[str, str]] = field(default_factory=dict)  # repo -> (domain id, domain source), every repository


def _product_names(pc) -> list[str]:
    names = [pc.urn]
    if pc.urn.lower().startswith("nxd:"):
        names.append(pc.urn[4:])
    names.append(pc.urn.rsplit(":", 1)[-1])
    pp = pc.platform
    if pp is not None:
        names += [pp.key, *pp.names, *pp.keyids]
    return names


def match_repos(run: GithubRun, products: list, crosswalk: dict, cfg: PlatformConfig) -> GithubMatch:
    """products: ProductCtx list (platform products attached when platform files are present)."""
    index: dict[str, str] = {}
    for pc in products:
        for n in _product_names(pc):
            index.setdefault(n.lower(), pc.urn)

    out = GithubMatch()
    proposals: dict[str, list[tuple[int, str, GithubRepo, str]]] = {}
    for repo in run.repos.values():
        xw = crosswalk.get(("github", repo.name))
        if xw is not None and xw.include is False:
            out.ignored[repo.name] = xw.reason or "Not counted (crosswalk)"
            continue
        if xw is None or xw.include is None:
            reason = exclusion(repo.name, cfg)
            if reason:
                out.ignored[repo.name] = reason
                continue
        target, rank, rule = None, 9, ""
        if xw is not None and xw.product:
            target, rank, rule = index.get(xw.product.lower()), 0, "crosswalk"
        if target is None and repo.urn:
            target, rank, rule = index.get(repo.urn.lower()), 1, "data_product_urn"
        if target is None:
            target = next((index[n] for n in repo_names(repo.name)[1] if n in index), None)
            rank, rule = 2, "name"
        if target is None:
            out.unmatched.append(repo)
        else:
            proposals.setdefault(target, []).append((rank, repo.name, repo, rule))
    for urn, props in proposals.items():
        props.sort(key=lambda p: (p[0], p[1]))
        kept = props[0][2]
        out.by_urn[urn] = kept
        out.rule[kept.name] = props[0][3]
        for _, _, repo, rule in props[1:]:
            out.rule[repo.name] = rule
            out.duplicates.append((repo, urn, kept))
    out.unmatched.sort(key=lambda r: r.name)
    return out


# ---------------------------------------------------------------------------
# Business domain
# ---------------------------------------------------------------------------

_WHERE = {
    "crosswalk": ("crosswalk.csv", "the crosswalk"),
    "product-domains.yaml": ("registry/product-domains.yaml", "registry/product-domains.yaml"),
    "name rule": ("registry/platform.yaml", "a name rule in registry/platform.yaml"),
    "team": ("registry/platform.yaml", "team_domains in registry/platform.yaml"),
    "default": ("registry/platform.yaml", "default_domain in registry/platform.yaml"),
}


def assign_domains(run: GithubRun, match: GithubMatch, products: list, resolution, crosswalk: dict, cfg: PlatformConfig, domains: DomainRegistry) -> list[DQItem]:
    """Fills match.domain for every repository, counted or not; returns GH_UNKNOWN_DOMAIN warnings.

    First hit wins, with the domain-rule labels of pipeline/platform.py business_domain():
    1. crosswalk: the crosswalk row with source github and a domain;
    2. register: the register product the repository belongs to (match_repos, a second repository included);
    3. a NextData product with one of the repository's names (pipeline/github.py repo_names): its domain and
       its own rule (crosswalk, product-domains.yaml, name rule, team), unless no rule decided it (default);
    4. product-domains.yaml, by any of the repository's names;
    5. name rule, on the canonical name dp-<team>-<rest>;
    6. team (team_domains);
    7. default (default_domain).
    A domain name that is not in registry/domains.yaml is a GH_UNKNOWN_DOMAIN warning and the next step decides.
    products: ProductCtx list; resolution: pipeline.platform.Resolution or None.
    """
    register = {pc.urn: pc.domain for pc in products}
    urn_of = {r.name: urn for urn, r in match.by_urn.items()} | {r.name: urn for r, urn, _ in match.duplicates}
    unknown: dict[tuple[str, str, str], list[str]] = {}  # (file, where, name) -> repositories

    def pick(raw: str | None, source: str, repo: str, where: str | None = None) -> str | None:
        if not raw:
            return None
        d = domains.resolve(raw)
        if d is None:
            file, text = _WHERE.get(source, ("registry/platform.yaml", source))
            unknown.setdefault((file, where or text, raw), []).append(repo)
            return None
        return d.id

    for repo in sorted(run.repos.values(), key=lambda r: r.name):
        team, names = repo_names(repo.name)
        found: tuple[str, str] | None = None
        xw = crosswalk.get(("github", repo.name))
        if xw is not None and (d := pick(xw.domain, "crosswalk", repo.name)):
            found = (d, "crosswalk")
        if found is None and register.get(urn_of.get(repo.name, "")):
            found = (register[urn_of[repo.name]], "register")
        if found is None and resolution is not None:
            key = next((resolution.lookup[n] for n in names if n in resolution.lookup), None)
            pp = resolution.products.get(key) if key else None
            if pp is not None and pp.domain_rule != "default" and (d := pick(pp.domain, pp.domain_rule, repo.name, f"the NextData product {pp.key} ({pp.domain_rule})")):
                found = (d, pp.domain_rule)
        if found is None:
            hit = next((n for n in names if n in cfg.product_domains), None)
            if hit and (d := pick(cfg.product_domains[hit], "product-domains.yaml", repo.name)):
                found = (d, "product-domains.yaml")
        if found is None:
            rule = next((r for r in cfg.domain_rules if r.matches(names[0])), None)
            if rule and (d := pick(rule.domain, "name rule", repo.name)):
                found = (d, "name rule")
        if found is None and team in cfg.team_domains and (d := pick(cfg.team_domains[team], "team", repo.name)):
            found = (d, "team")
        if found is None:
            found = (pick(cfg.default_domain, "default", repo.name) or "unknown", "default")
        match.domain[repo.name] = found

    issues = []
    for (file, where, raw), repos in sorted(unknown.items()):
        many = len(repos) != 1
        issues.append(DQItem("warning", "GH_UNKNOWN_DOMAIN", f"Domain {raw!r} from {where} is not in registry/domains.yaml; the next rule decides the domain of {len(repos)} repositor{'ies' if many else 'y'}: {', '.join(repos)}", file=file))
    return issues


# ---------------------------------------------------------------------------
# Facts per repository (as seen on the as-of date)
# ---------------------------------------------------------------------------


def in_window(d: GhDeployment, as_of: date, days: int = WINDOW_DAYS) -> bool:
    return as_of - timedelta(days=days) < d.day <= as_of


def prod_successes(repo: GithubRepo, cfg: PlatformConfig, as_of: date) -> list[GhDeployment]:
    envs = set(cfg.github_prod_environments)
    return [d for d in repo.deployments if d.env in envs and d.outcome == "success" and d.day <= as_of]


def last_prod_deploy(repo: GithubRepo, cfg: PlatformConfig, as_of: date) -> date | None:
    return max((d.day for d in prod_successes(repo, cfg, as_of)), default=None)


def recent(repo: GithubRepo, as_of: date) -> list[GhDeployment]:
    """Deployments with an outcome in the trailing window (pending ones say nothing yet)."""
    return [d for d in repo.deployments if d.outcome != "pending" and in_window(d, as_of)]


def failed(deps: list[GhDeployment]) -> list[GhDeployment]:
    return [d for d in deps if d.outcome in FAILED]


WEEKS = 12
RECENT = 10  # deployments listed on a product page


def weeks(as_of: date) -> list[date]:
    """Mondays of the last WEEKS ISO weeks up to the as-of date, oldest first."""
    monday = as_of - timedelta(days=as_of.weekday())
    return [monday - timedelta(weeks=WEEKS - 1 - i) for i in range(WEEKS)]


def weekly_counts(deps: list[GhDeployment], mondays: list[date]) -> list[int]:
    return [sum(1 for d in deps if m <= d.day < m + timedelta(days=7)) for m in mondays]


def weekly_by_step(deps: list[GhDeployment], mondays: list[date], cfg: PlatformConfig) -> tuple[dict[str, list[int]], list[int]]:
    """Successful deployments per week (aligned with mondays) in each step of the promotion path, in path order with
    zero weeks kept, and the successful ones in environments off the path. Failed, errored and still running
    deployments are not counted, so the steps plus the other environments add up to the week's successes."""
    ok = [d for d in deps if d.outcome == "success"]
    steps = list(cfg.github_environments)
    by_step = {e: weekly_counts([d for d in ok if d.env == e], mondays) for e in steps}
    return by_step, weekly_counts([d for d in ok if d.env not in by_step], mondays)


def _known(repo: GithubRepo, as_of: date) -> list[GhDeployment]:
    """Deployments up to the as-of date that have an outcome, oldest first."""
    return sorted((d for d in repo.deployments if d.day <= as_of and d.outcome != "pending"), key=lambda d: d.created_at)


def reached(repo: GithubRepo, cfg: PlatformConfig, as_of: date) -> str | None:
    """The furthest environment of the promotion path with a successful deployment; None when none succeeded."""
    ok = {d.env for d in _known(repo, as_of) if d.outcome == "success"}
    return next((e for e in reversed(list(cfg.github_environments)) if e in ok), None)


@dataclass
class Streak:
    env: str
    since: date  # the first failure after the last success
    last_success: date | None


def failing_streaks(repo: GithubRepo, cfg: PlatformConfig, as_of: date) -> list[Streak]:
    """Path environments whose latest deployment with an outcome failed: failing now, and since when."""
    out = []
    for env in cfg.github_environments:
        deps = [d for d in _known(repo, as_of) if d.env == env]
        if not deps or deps[-1].outcome not in FAILED:
            continue
        last_ok = max((i for i, d in enumerate(deps) if d.outcome == "success"), default=-1)
        out.append(Streak(env=env, since=deps[last_ok + 1].day, last_success=deps[last_ok].day if last_ok >= 0 else None))
    return out


def recovery_hours(repo: GithubRepo, as_of: date) -> list[float]:
    """Per environment: hours from a failed deployment in the window to the next successful one."""
    out = []
    by_env: dict[str, list[GhDeployment]] = {}
    for d in _known(repo, as_of):
        by_env.setdefault(d.env, []).append(d)
    for deps in by_env.values():
        failed_at = None
        for d in deps:
            if d.outcome in FAILED and failed_at is None and in_window(d, as_of):
                failed_at = d.created_at
            elif d.outcome == "success" and failed_at is not None:
                out.append((d.created_at - failed_at).total_seconds() / 3600)
                failed_at = None
    return out


def unvalidated_prod(repo: GithubRepo, cfg: PlatformConfig, as_of: date) -> tuple[list[GhDeployment], int]:
    """Successful production deployments in the window whose commit had no earlier successful deployment in an
    environment before production on the path (validation); and the number of production commits in the window."""
    path = list(cfg.github_environments)
    prod = set(cfg.github_prod_environments)
    gate = [e for e in path if e not in prod][-1:]  # the last step before production (Validation)
    known = _known(repo, as_of)
    prod_ok = [d for d in known if d.env in prod and d.outcome == "success" and in_window(d, as_of) and d.sha]
    first: dict[str, GhDeployment] = {}
    for d in prod_ok:
        first.setdefault(d.sha, d)
    bypass = [
        d for d in first.values()
        if not any(v.env in gate and v.outcome == "success" and v.sha == d.sha and v.created_at <= d.created_at for v in known)
    ]
    return bypass, len(first)
