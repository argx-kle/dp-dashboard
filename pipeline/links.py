"""Dependencies between data products: who reads whom (snapshot.links) and which teams may read what (snapshot.grants).

Rules: docs/metric-definitions.md, section "Dependencies". Three sources:
- spec: the inputs each repository's nextdata/spec.py declares (github/inputs.csv, read by dp fetch-github);
- register: the input_products column of the Products sheet;
- grant: team access requests in the onboarding repository (github/access.csv). A grant names a team, not a
  product, so it is a snapshot.grants row, not a link.
A link runs from the producer to the consumer. Its ends are repository names when a repository is known, else
register URNs, else the data product name as the spec writes it (that case is a SPEC_INPUT_UNKNOWN warning).
"""

from __future__ import annotations

from collections import defaultdict

from pipeline.contracts import DQItem, Grant, Link, LinkPath
from pipeline.github import GithubMatch, reached, repo_names
from pipeline.readers.github import GithubRun
from pipeline.registry import PlatformConfig
from pipeline.spec_inputs import scrub

SOURCE_ORDER = {"spec": 0, "grant": 1, "register": 2}


def producer_index(run: GithubRun) -> dict[str, str]:
    """Data product name (lower case) -> repository: the repository's EDP_DP_NAME first, then the name convention
    edp-<team>-dp-<x_y> -> dp-<team>-x-y."""
    index: dict[str, str] = {}
    for repo in sorted(run.repos.values(), key=lambda r: r.name):
        if repo.dp_name:
            index.setdefault(repo.dp_name.lower(), repo.name)
    for repo in sorted(run.repos.values(), key=lambda r: r.name):
        team, names = repo_names(repo.name)
        if team:
            index.setdefault(names[0], repo.name)
    return index


def _urn_of(match: GithubMatch | None) -> dict[str, str]:
    if match is None:
        return {}
    return {r.name: urn for urn, r in match.by_urn.items()} | {r.name: urn for r, urn, _ in match.duplicates}


def _where(file: str, line: int | None) -> str:
    return f"{file}:{line}" if line else file


def dependency_checks(run: GithubRun, match: GithubMatch) -> list[DQItem]:
    """SPEC_UNPARSED (a declaration that could not be read), SPEC_MISSING (counted repositories without a spec),
    SPEC_INPUT_UNKNOWN (an input naming no repository), GRANT_WITHOUT_INPUT (info: a grant no spec uses)."""
    issues: list[DQItem] = []
    urn_of = _urn_of(match)
    missing: dict[str, list[str]] = defaultdict(list)
    for i in run.spec_issues:
        if i.code == "REQUEST_UNPARSED":  # an onboarding request (declared domain): pipeline/github.py domain_source_checks
            continue
        if i.code == "SPEC_MISSING":
            if i.repo in run.repos and i.repo not in match.ignored:
                missing[repo_names(i.repo)[0] or "no team"].append(i.repo)
            continue
        issues.append(DQItem("warning", "SPEC_UNPARSED", f"{i.repo} ({i.ref}) {_where(i.file, i.line)}: {i.reason}. This dependency is not on the interaction map.", urn=urn_of.get(i.repo), file="github/spec_issues.csv"))
    for team, names in sorted(missing.items()):
        many = len(names) != 1
        issues.append(DQItem("warning", "SPEC_MISSING", f"{len(names)} counted {team} repositor{'ies have' if many else 'y has'} no nextdata/spec.py on the default branch or main, so {'their' if many else 'its'} inputs are not known: {', '.join(sorted(names))}", file="github/spec_issues.csv"))

    index = producer_index(run)
    for i in run.inputs:
        if i.producer.lower() not in index:
            issues.append(DQItem("warning", "SPEC_INPUT_UNKNOWN", f"{i.consumer} reads {i.producer} (port {i.port}; {i.ref} {_where('nextdata/spec.py', i.line)}), which matches no repository of the GitHub extract; the link shows the name as written", urn=urn_of.get(i.consumer), file="github/inputs.csv"))

    edges = {(repo_names(i.consumer)[0] or "", index.get(i.producer.lower(), ""), i.port.lower()) for i in run.inputs}
    for g in run.grants:
        envs = ", ".join(g.environments) or "no environment"
        if g.product not in run.repos:
            msg = f"Team {g.team} may read {g.product} (port {g.port}; {envs}), which is not in the GitHub extract"
        elif (g.team.lower(), g.product, g.port.lower()) not in edges:
            msg = f"Team {g.team} may read {g.product} (port {g.port}; {envs}), but no nextdata/spec.py of a {g.team} repository declares it as an input"
        else:
            continue
        issues.append(DQItem("info", "GRANT_WITHOUT_INPUT", msg, urn=urn_of.get(g.product), file="github/access.csv"))
    # Free text from the extract (reasons, names, teams) never carries a person, even from an older extract.
    for i in issues:
        i.message = scrub(i.message)
    return issues


def compute_links(products: list, run: GithubRun | None, match: GithubMatch | None, cfg: PlatformConfig, as_of) -> tuple[list[Link], list[Grant] | None]:
    """products: ProductCtx list. Returns (links, grants); grants is None when the extract has no access.csv."""
    repo_of_urn = {urn: r.name for urn, r in match.by_urn.items()} if match else {}
    product_domain = {pc.urn: pc.domain for pc in products}

    def domain(node: str) -> str | None:
        if match is not None and node in match.domain:
            d = match.domain[node][0]
        else:
            d = product_domain.get(node)
        return d if d and d != "unknown" else None

    def step(node: str) -> str | None:
        repo = run.repos.get(node) if run else None
        return reached(repo, cfg, as_of) if repo is not None else None

    found: dict[tuple, Link] = {}

    def add(frm: str, to: str, port: str | None, source: str) -> None:
        if frm == to or (frm, to, port, source) in found:
            return
        fd, td = domain(frm), domain(to)
        path = LinkPath(**{"from": step(frm), "to": step(to)})
        found[(frm, to, port, source)] = Link(
            **{"from": frm, "to": to},
            port=port,
            source=source,
            crossDomain=(fd != td) if fd and td else None,
            fromDomain=fd,
            toDomain=td,
            onPath=path if (path.from_ or path.to) else None,
        )

    if run is not None:
        index = producer_index(run)
        for i in run.inputs:
            add(index.get(i.producer.lower(), i.producer), i.consumer, i.port, "spec")
    for pc in products:
        if not pc.d.active:
            continue
        for inp in pc.p.input_products:
            add(repo_of_urn.get(inp, inp), repo_of_urn.get(pc.urn, pc.urn), None, "register")
    links = sorted(found.values(), key=lambda link: (SOURCE_ORDER[link.source], link.from_, link.to, link.port or ""))
    grants = None
    if run is not None and run.has_access:
        grants = sorted({(g.team, g.product, g.port): Grant(team=scrub(g.team), product=g.product, port=scrub(g.port), environments=[scrub(e) for e in g.environments]) for g in run.grants}.values(), key=lambda g: (g.product, g.team, g.port))
    return links, grants
