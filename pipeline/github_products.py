"""The product list from GitHub alone (item 1.11, user decision 2026-11-24: "github should be the single source of truth").

When the inbox has no register (no register.xlsx and no products.csv) and the GitHub extract is present, every counted
repository is one product. Rules: docs/metric-definitions.md, section "Products from GitHub".
- Counted: the same rule as match_repos (the crosswalk, else tooling teams and exclude_patterns); training, tooling,
  templates and tests are not products.
- Identity: urn `nxd:<key>`. The key is the platform product key when a NextData or validation name of the repository
  matches (so earlier weeks and the crosswalk keep their meaning), else dp-<team>-<name> from the repository name.
- Name: the platform display name (crosswalk display_name, repository business name, humanized key), else the
  humanized key. Two products with one name get their team in brackets.
- Domain: placeholder here; `assign_domains` decides it and the build copies it onto the product (apply_domains).
- Nothing else comes from a register: no gates, plans, usage, targets or declared owner. A platform product that no
  repository matches is not a product.
"""

from __future__ import annotations

from collections import defaultdict

from pipeline.contracts import Product, SourceStatus
from pipeline.github import UNKNOWN, GithubMatch, ignored_reason, repo_names
from pipeline.platform import humanize
from pipeline.readers.github import GithubRun
from pipeline.registry import PlatformConfig

SOURCE = "github/repositories.csv"


def github_products(run: GithubRun, resolution, crosswalk: dict, cfg: PlatformConfig) -> tuple[list[Product], SourceStatus]:
    """One Product per counted repository (a second repository of the same product is left to match_repos)."""
    products: dict[str, Product] = {}
    labels: dict[str, str | None] = {}  # urn -> team of the repository, for distinct names
    for repo in sorted(run.repos.values(), key=lambda r: r.name):
        if ignored_reason(repo, crosswalk, cfg) is not None:
            continue
        team, names = repo_names(repo.name)
        xw = crosswalk.get(("github", repo.name))
        candidates = ([xw.product] if xw is not None and xw.product else []) + names
        key = pp = None
        if resolution is not None:
            for n in candidates:
                k = resolution.lookup.get(n) or resolution.lookup.get(n.removeprefix("nxd:"))
                if k is not None:
                    key, pp = k, resolution.products[k]
                    break
        if key is None:
            key = (xw.product.removeprefix("nxd:") if xw is not None and xw.product else names[0])
        urn = f"nxd:{key}"
        if urn in products:
            continue
        # The repository name without its team prefix; a platform name that the crosswalk or the validation report set
        # by hand is kept, one that only humanized the technical key (dp-cpdata-x) is not.
        own = humanize(names[1], cfg) if team else humanize(key, cfg)
        name = pp.display_name if pp is not None and pp.display_name != humanize(pp.key, cfg) else own
        products[urn] = Product(urn=urn, name=name, domain=UNKNOWN, row=len(products) + 1)
        labels[urn] = team
    by_name: dict[str, list[str]] = defaultdict(list)
    for urn, p in products.items():
        by_name[p.name.lower()].append(urn)
    for urns in by_name.values():
        if len(urns) > 1:
            for urn in urns:
                label = cfg.teams.get(labels[urn] or "")
                if label and not products[urn].name.endswith(f"({label})"):
                    products[urn].name = f"{products[urn].name} ({label})"
    out = list(products.values())
    status = SourceStatus("Products", SOURCE, run.fetched_at.isoformat(timespec="seconds"), "ok" if out else "missing", len(out))
    return out, status


def apply_domains(products: list, match: GithubMatch) -> None:
    """Copies each repository's business domain (assign_domains) onto its product. products: ProductCtx list."""
    repo_of = {urn: r.name for urn, r in match.by_urn.items()}
    for pc in products:
        repo = repo_of.get(pc.urn)
        if repo is not None and repo in match.domain:
            pc.p.domain = match.domain[repo][0]

