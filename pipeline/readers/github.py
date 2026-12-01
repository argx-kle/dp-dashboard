"""GitHub extract (dp fetch-github, inbox/github/): data product repositories and their deployments.

One record per repository with every deployment and its outcome. A deployment's outcome is its latest terminal
status (success, failure or error); GitHub marks a superseded success inactive, and queued or in_progress say
nothing yet, so those are ignored. A deployment with no terminal status is pending. Optional input: problems
are warnings.

Dependencies (added 2026-11-22): inputs.csv (the inputs each spec declares), spec_issues.csv (what could not be
read) and access.csv (team access requests). An extract made before these files existed has none of them; that is
a GH_FETCH warning, so a missing map is never mistaken for a product without dependencies.

Declared domain (added 2026-11-23): repositories.csv request_domain (the onboarding request) and nxd_domain
(EDP_DATA_PRODUCT_DOMAIN of .nxd-params.json), as written. An extract made before these columns existed has
neither (has_domain_sources is False); pipeline/github.py says so.

Owners (added 2026-11-23, item 1.3): owners.csv, each repository's declared owner (pipeline/owners.py) and
fetch.csv owner_heads (how many team heads domain-owners.yaml gave; blank when it could not be read), owner_heads.csv
(head_hash: SHA-256 of each head's lower-cased email, so a head named by any source counts as the onboarding default).
Only an email of a declared or default owner is kept from owners.csv; any other value is dropped as it is read.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path

from pipeline.contracts import DQItem
from pipeline.readers.base import normalise_header, read_csv_rows

TERMINAL = {"success", "failure", "error"}
FAILED = {"failure", "error"}
MAX_FETCH_LINES = 5  # more unavailable requests than this are summarised in one line


@dataclass
class GhDeployment:
    id: str
    env: str
    created_at: datetime
    outcome: str  # success | failure | error | pending
    sha: str = ""

    @property
    def day(self) -> date:
        return self.created_at.date()


@dataclass
class GithubRepo:
    name: str
    url: str | None = None
    archived: bool = False
    urn: str | None = None
    deployments: list[GhDeployment] = field(default_factory=list)
    classification: dict[str, str] = field(default_factory=dict)  # kind -> code, from the spec (specs.csv)
    dp_name: str | None = None  # the data product name (EDP_DP_NAME), which other specs use to name it
    request_domain: str | None = None  # domain of the repository's onboarding request, as written
    nxd_domain: str | None = None  # EDP_DATA_PRODUCT_DOMAIN of its nextdata/.nxd-params.json, as written
    created: date | None = None  # the day the repository was created (repositories.csv created_at; added 2026-12-01)


@dataclass
class GhInput:
    consumer: str  # repository
    producer: str  # data product name, as the spec writes it
    port: str
    input_name: str | None
    how: str
    ref: str
    line: int | None


@dataclass
class GhSpecIssue:
    repo: str
    ref: str
    file: str
    line: int | None
    code: str  # SPEC_UNPARSED | SPEC_MISSING
    reason: str


@dataclass
class GhOwner:
    repo: str
    ref: str
    source: str | None  # params | spec
    status: str  # declared | default | login_like | not_email | empty | missing | no_spec
    email: str | None  # only for declared and default
    mismatch: bool = False  # spec.py and .nxd-params.json name different owners (params is used)
    name: str | None = None  # the display name README.md gives this owner (owner_name; added 2026-12-01)


@dataclass
class GhGrant:
    team: str  # the requesting team, as the request writes it
    product: str  # repository of the product the team may read
    port: str
    environments: list[str]
    file: str


@dataclass
class GithubRun:
    fetched_at: datetime
    org: str | None
    repos: dict[str, GithubRepo]
    inputs: list[GhInput] = field(default_factory=list)
    spec_issues: list[GhSpecIssue] = field(default_factory=list)
    grants: list[GhGrant] = field(default_factory=list)
    has_inputs: bool = False  # inputs.csv is in the extract
    has_access: bool = False  # access.csv is in the extract
    has_domain_sources: bool = False  # repositories.csv has the request_domain and nxd_domain columns
    owners: dict[str, GhOwner] = field(default_factory=dict)  # repository -> declared owner (owners.csv)
    has_owners: bool = False  # owners.csv is in the extract
    owner_heads: int | None = None  # team heads read from domain-owners.yaml; None when not read
    head_hashes: set[str] | None = None  # SHA-256 of each team head's email (owner_heads.csv); None when absent


def _rows(path: Path) -> list[dict[str, str]]:
    headers, body = read_csv_rows(path)
    norm = [normalise_header(h) for h in headers]
    return [dict(zip(norm, [*r, *[""] * (len(norm) - len(r))])) for r in body if any(c.strip() for c in r)]


def _time(value: str) -> datetime | None:
    try:
        t = datetime.fromisoformat((value or "").strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


def _int(value: str) -> int | None:
    try:
        return int((value or "").strip())
    except ValueError:
        return None


def read_github(folder: Path) -> tuple[GithubRun | None, list[DQItem]]:
    repo_file = folder / "repositories.csv"
    if not repo_file.is_file():
        return None, [DQItem("warning", "UNREADABLE", "The GitHub folder has no repositories.csv; run `dp fetch-github`", file="github/")]
    issues: list[DQItem] = []
    try:
        repos: dict[str, GithubRepo] = {}
        header = {normalise_header(h) for h in read_csv_rows(repo_file)[0]}
        has_domain_sources = {"request_domain", "nxd_domain"} <= header
        for r in _rows(repo_file):
            name = r.get("repo_name", "").strip()
            if name:
                repos[name] = GithubRepo(
                    name=name, url=r.get("html_url") or None, archived=r.get("archived", "").lower() == "true", urn=(r.get("data_product_urn") or "").strip() or None, dp_name=(r.get("dp_name") or "").strip() or None,
                    request_domain=(r.get("request_domain") or "").strip() or None, nxd_domain=(r.get("nxd_domain") or "").strip() or None,
                    created=(lambda t: t.date() if t else None)(_time(r.get("created_at") or "")),
                )

        statuses: dict[str, list[tuple[datetime, str]]] = {}
        if (folder / "deployment_statuses.csv").is_file():
            for r in _rows(folder / "deployment_statuses.csv"):
                t = _time(r.get("created_at", ""))
                state = r.get("state", "").strip().lower()
                if t is not None and state in TERMINAL:
                    statuses.setdefault(r.get("deployment_id", "").strip(), []).append((t, state))

        if (folder / "specs.csv").is_file():
            for r in _rows(folder / "specs.csv"):
                repo = repos.get(r.get("repo_name", "").strip())
                kind, code = r.get("kind", "").strip(), r.get("code", "").strip()
                if repo is not None and kind and code:
                    repo.classification.setdefault(kind, code)

        inputs, spec_issues, grants = [], [], []
        has_inputs, has_access = (folder / "inputs.csv").is_file(), (folder / "access.csv").is_file()
        if has_inputs:
            for r in _rows(folder / "inputs.csv"):
                consumer, producer, port = r.get("consumer_repo", "").strip(), r.get("producer_dp_name", "").strip(), r.get("port", "").strip()
                if consumer and producer and port:
                    inputs.append(GhInput(consumer, producer, port, r.get("input_name", "").strip() or None, r.get("resolved_how", "").strip(), r.get("ref", "").strip(), _int(r.get("line", ""))))
        if (folder / "spec_issues.csv").is_file():
            for r in _rows(folder / "spec_issues.csv"):
                if r.get("repo", "").strip():
                    spec_issues.append(GhSpecIssue(r["repo"].strip(), r.get("ref", "").strip(), r.get("file", "").strip(), _int(r.get("line", "")), r.get("code", "").strip() or "SPEC_UNPARSED", r.get("reason", "").strip()))
        if has_access:
            for r in _rows(folder / "access.csv"):
                team, product, port = r.get("requesting_team", "").strip(), r.get("product", "").strip(), r.get("port", "").strip()
                if team and product and port:
                    envs = [e.strip() for e in r.get("environments", "").replace(",", ";").split(";") if e.strip()]
                    grants.append(GhGrant(team, product, port, envs, r.get("file", "").strip()))
        owners: dict[str, GhOwner] = {}
        has_owners = (folder / "owners.csv").is_file()
        if has_owners:
            from pipeline.owners import EMAIL_STATUSES, FETCH_STATUSES, LOGIN, is_email

            for r in _rows(folder / "owners.csv"):
                name = r.get("repo_name", "").strip()
                status = r.get("status", "").strip().lower()
                email = (r.get("owner_email") or "").strip()
                if not name:
                    continue
                if status not in FETCH_STATUSES:
                    status = "missing"
                if status in EMAIL_STATUSES and (not is_email(email) or LOGIN.search(email)):
                    status = "not_email"
                display = " ".join((r.get("owner_name") or "").split()) or None
                owners[name] = GhOwner(name, r.get("ref", "").strip(), (r.get("source") or "").strip() or None, status, email if status in EMAIL_STATUSES else None, r.get("mismatch", "").strip().lower() == "true", display if status in EMAIL_STATUSES and display and not LOGIN.search(display) and "@" not in display else None)
        head_hashes = None
        if (folder / "owner_heads.csv").is_file():
            hashes = (r.get("head_hash", "").strip().lower() for r in _rows(folder / "owner_heads.csv"))
            head_hashes = {h for h in hashes if re.fullmatch(r"[0-9a-f]{64}", h)}
        if repos and not has_owners:
            issues.append(DQItem("warning", "GH_FETCH", "The GitHub extract has no owners.csv (it was made before owners were read), so no repository owners are shown; run `dp fetch-github`", file="github/owners.csv"))
        if repos and not has_inputs:
            issues.append(DQItem("warning", "GH_FETCH", "The GitHub extract has no inputs.csv (it was made before specs were read for dependencies), so no spec dependencies are shown; run `dp fetch-github`", file="github/inputs.csv"))

        bad = 0
        if (folder / "deployments.csv").is_file():
            for r in _rows(folder / "deployments.csv"):
                repo = repos.get(r.get("repo_name", "").strip())
                t = _time(r.get("created_at", ""))
                if repo is None or t is None:
                    bad += 1
                    continue
                dep_id = r.get("deployment_id", "").strip()
                terminal = sorted(statuses.get(dep_id, []))
                repo.deployments.append(GhDeployment(id=dep_id, env=r.get("environment", "").strip(), created_at=t, outcome=terminal[-1][1] if terminal else "pending", sha=r.get("sha", "").strip()))
        if bad:
            issues.append(DQItem("warning", "GH_FETCH", f"{bad} deployments name no known repository or have no date and were ignored", file="github/deployments.csv"))

        fetched_at, org, owner_heads = None, None, None
        if (folder / "fetch.csv").is_file():
            meta = _rows(folder / "fetch.csv")
            if meta:
                fetched_at, org = _time(meta[0].get("fetched_at", "")), meta[0].get("org") or None
                owner_heads = _int(meta[0].get("owner_heads", ""))
        if fetched_at is None:
            fetched_at = datetime.fromtimestamp(repo_file.stat().st_mtime, tz=timezone.utc)

        if (folder / "issues.csv").is_file():
            unavailable = _rows(folder / "issues.csv")
            if len(unavailable) > MAX_FETCH_LINES:
                issues.append(DQItem("warning", "GH_FETCH", f"{len(unavailable)} GitHub requests were unavailable when the extract ran; affected values are blank (see issues.csv)", file="github/issues.csv"))
            else:
                for r in unavailable:
                    issues.append(DQItem("warning", "GH_FETCH", f"GitHub request unavailable when the extract ran: {r.get('request', '')}: {r.get('detail', '')}", file="github/issues.csv"))
    except Exception as exc:  # noqa: BLE001 - an unreadable optional file is a warning
        return None, [DQItem("warning", "UNREADABLE", f"The GitHub extract could not be read: {exc}", file="github/")]
    return GithubRun(fetched_at=fetched_at, org=org, repos=repos, inputs=inputs, spec_issues=spec_issues, grants=grants, has_inputs=has_inputs, has_access=has_access, has_domain_sources=has_domain_sources,
        owners=owners, has_owners=has_owners, owner_heads=owner_heads, head_hashes=head_hashes,
    ), issues
