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
        return cfg.team_exclusion(team)
    for pat, reason in cfg.exclude_patterns:
        if any(pat.search(n) for n in names):
            return reason
    return None


def ignored_reason(repo: GithubRepo, crosswalk: dict, cfg: PlatformConfig) -> str | None:
    """Why a repository is not counted (the crosswalk first, then tooling teams and name patterns); None when it is."""
    xw = crosswalk.get(("github", repo.name))
    if xw is not None and xw.include is False:
        return xw.reason or "Not counted (crosswalk)"
    if xw is None or xw.include is None:
        return exclusion(repo.name, cfg)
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
        reason = ignored_reason(repo, crosswalk, cfg)
        if reason is not None:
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
    "onboarding request": ("github/repositories.csv", "the onboarding request (request_domain)"),
    "nxd params": ("github/repositories.csv", "EDP_DATA_PRODUCT_DOMAIN of nextdata/.nxd-params.json (nxd_domain)"),
    "product-domains.yaml": ("registry/product-domains.yaml", "registry/product-domains.yaml"),
    "name rule": ("registry/platform.yaml", "a name rule in registry/platform.yaml"),
    "team": ("registry/platform.yaml", "team_domains in registry/platform.yaml"),
    "default": ("registry/platform.yaml", "default_domain in registry/platform.yaml"),
}
UNKNOWN = "unknown"  # the domain id of Unknown (registry/domains.yaml)


def rule_name(repo: str) -> str:
    """The name the name rules read: the repository name without its team prefix (edp-claims-dp-rx_claims -> rx-claims)."""
    team, names = repo_names(repo)
    return names[1] if team else names[0]


def assign_domains(run: GithubRun, match: GithubMatch, products: list, resolution, crosswalk: dict, cfg: PlatformConfig, domains: DomainRegistry) -> list[DQItem]:
    """Fills match.domain for every repository, counted or not; returns the domain data-quality items.

    First hit wins, with the domain-rule labels of pipeline/platform.py business_domain():
    1. crosswalk: the crosswalk row with source github and a domain;
    2. register: the register product the repository belongs to (match_repos, a second repository included), when
       the register gives a domain other than Unknown (since 2026-11-23);
    3. onboarding request: the domain the team declared in its onboarding request (request_domain), else
       EDP_DATA_PRODUCT_DOMAIN of the repository's .nxd-params.json (nxd_domain); values that name only an area
       (github.area_only_domains: commercial, dt, governance) are skipped without a warning, and so are unknown
       values of a repository that is not counted (added 2026-11-23);
    4. a NextData product with one of the repository's names (pipeline/github.py repo_names): its domain and
       its own rule (crosswalk, product-domains.yaml, name rule, team), unless no rule decided it (default);
    5. product-domains.yaml, by any of the repository's names;
    6. name rule, on the name without the team prefix (rule_name; since 2026-11-23);
    7. team (team_domains);
    8. default (default_domain).
    A domain name that is not in registry/domains.yaml is a GH_UNKNOWN_DOMAIN warning and the next step decides.
    Disagreements between the declared domains and the name rule are GH_DOMAIN_CONFLICT warnings, missing declared
    domains GH_DOMAIN_SOURCE_MISSING (domain_source_checks).
    products: ProductCtx list; resolution: pipeline.platform.Resolution or None.
    """
    register = {pc.urn: pc.domain for pc in products}
    urn_of = {r.name: urn for urn, r in match.by_urn.items()} | {r.name: urn for r, urn, _ in match.duplicates}
    unknown: dict[tuple[str, str, str], list[str]] = {}  # (file, where, name) -> repositories
    declared: dict[str, tuple[str | None, str | None, str | None]] = {}  # repo -> (request, nxd, name rule) domain ids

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
        reg = register.get(urn_of.get(repo.name, ""))
        if found is None and reg and reg != UNKNOWN:
            found = (reg, "register")
        # declared values of a repository that is not counted (training, tooling) raise no GH_UNKNOWN_DOMAIN
        quiet = repo.name in match.ignored
        req = None if cfg.area_only(repo.request_domain) or (quiet and not domains.resolve(repo.request_domain)) else pick(repo.request_domain, "onboarding request", repo.name)
        nxd = None if cfg.area_only(repo.nxd_domain) or (quiet and not domains.resolve(repo.nxd_domain)) else pick(repo.nxd_domain, "nxd params", repo.name)
        if found is None and (req or nxd):
            found = (req or nxd, "onboarding request")
        if found is None and resolution is not None:
            key = next((resolution.lookup[n] for n in names if n in resolution.lookup), None)
            pp = resolution.products.get(key) if key else None
            if pp is not None and pp.domain_rule != "default" and (d := pick(pp.domain, pp.domain_rule, repo.name, f"the NextData product {pp.key} ({pp.domain_rule})")):
                found = (d, pp.domain_rule)
        if found is None:
            hit = next((n for n in names if n in cfg.product_domains), None)
            if hit and (d := pick(cfg.product_domains[hit], "product-domains.yaml", repo.name)):
                found = (d, "product-domains.yaml")
        rule = next((r for r in cfg.domain_rules if r.matches(rule_name(repo.name))), None)
        by_rule = domains.resolve(rule.domain) if rule else None
        if found is None and rule and (d := pick(rule.domain, "name rule", repo.name)):
            found = (d, "name rule")
        if found is None and team in cfg.team_domains and (d := pick(cfg.team_domains[team], "team", repo.name)):
            found = (d, "team")
        if found is None:
            found = (pick(cfg.default_domain, "default", repo.name) or UNKNOWN, "default")
        match.domain[repo.name] = found
        declared[repo.name] = (req, nxd, by_rule.id if by_rule else None)

    issues = []
    for (file, where, raw), repos in sorted(unknown.items()):
        many = len(repos) != 1
        issues.append(DQItem("warning", "GH_UNKNOWN_DOMAIN", f"Domain {raw!r} from {where} is not in registry/domains.yaml; the next rule decides the domain of {len(repos)} repositor{'ies' if many else 'y'}: {', '.join(repos)}", file=file))
    return issues + domain_source_checks(run, match, declared, cfg, domains)


def _many(n: int, one: str, more: str) -> str:
    return f"{n} counted {one if n == 1 else more}"


def domain_source_checks(run: GithubRun, match: GithubMatch, declared: dict[str, tuple[str | None, str | None, str | None]], cfg: PlatformConfig, domains: DomainRegistry) -> list[DQItem]:
    """GH_DOMAIN_CONFLICT (warning): counted repositories whose sources disagree, so the program lead sees every case:
    the onboarding request against EDP_DATA_PRODUCT_DOMAIN, and the declared domain (request, else .nxd-params.json)
    against the domain the name rule would give. Not raised when the crosswalk decided (that is already a decision).
    GH_DOMAIN_SOURCE_MISSING (info): counted repositories without a declared domain, or an extract without the
    columns; a warning for an onboarding request file that cannot be read. Only repository and domain names are listed."""
    name = {d.id: d.name for d in domains.domains}
    counted = [r for r in sorted(run.repos) if r not in match.ignored]
    issues: list[DQItem] = []

    def label(repo: str, text: str) -> str:
        dom, source = match.domain[repo]
        return f"{repo} ({text}; shows under {name[dom]}, by {source})"

    vs_nxd, vs_rule = [], []
    for repo in counted:
        if match.domain[repo][1] == "crosswalk":
            continue
        req, nxd, by_rule = declared[repo]
        if req and nxd and req != nxd:
            vs_nxd.append(label(repo, f"request {name[req]}, .nxd-params.json {name[nxd]}"))
        own = req or nxd
        if own and by_rule and own != by_rule:
            vs_rule.append(label(repo, f"{'request' if req else '.nxd-params.json'} {name[own]}, name rule {name[by_rule]}"))
    if vs_nxd:
        head = _many(len(vs_nxd), "repository has", "repositories have")
        issues.append(DQItem("warning", "GH_DOMAIN_CONFLICT", f"{head} an onboarding request domain that differs from EDP_DATA_PRODUCT_DOMAIN in nextdata/.nxd-params.json; the request is used until the program lead decides: {', '.join(vs_nxd)}", file="github/repositories.csv"))
    if vs_rule:
        head = _many(len(vs_rule), "repository declares", "repositories declare")
        issues.append(DQItem("warning", "GH_DOMAIN_CONFLICT", f"{head} a domain that the name rule would not give; the declared domain wins over the name rule until the program lead decides: {', '.join(vs_rule)}", file="github/repositories.csv"))

    if not run.has_domain_sources:
        if run.repos:
            issues.append(DQItem("info", "GH_DOMAIN_SOURCE_MISSING", "The GitHub extract has no request_domain and nxd_domain columns (it was made before onboarding requests were read), so no declared domain is used; run `dp fetch-github`", file="github/repositories.csv"))
        return issues
    where = f"{cfg.github_access_repo or 'the onboarding repository'} {cfg.github_request_folder or 'requests'}"
    no_request = [r for r in counted if not run.repos[r].request_domain]
    no_nxd = [r for r in counted if not run.repos[r].nxd_domain]
    if no_request:
        head = _many(len(no_request), "repository has", "repositories have")
        issues.append(DQItem("info", "GH_DOMAIN_SOURCE_MISSING", f"{head} no domain from an onboarding request (no request in {where} names edp-<team>-dp-<product>, or the request sets no domain): {', '.join(no_request)}", file="github/repositories.csv"))
    if no_nxd:
        head = _many(len(no_nxd), "repository has", "repositories have")
        issues.append(DQItem("info", "GH_DOMAIN_SOURCE_MISSING", f"{head} no domain in the parameter file (EDP_DATA_PRODUCT_DOMAIN in .nxd-params.json on the default branch): {', '.join(no_nxd)}", file="github/repositories.csv"))
    for i in run.spec_issues:
        if i.code == "REQUEST_UNPARSED":
            at = f"{i.file}:{i.line}" if i.line else i.file
            issues.append(DQItem("warning", "GH_DOMAIN_SOURCE_MISSING", f"Onboarding request {i.repo} ({i.ref}) {at}: {i.reason}; no declared domain is taken from it", file="github/spec_issues.csv"))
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
