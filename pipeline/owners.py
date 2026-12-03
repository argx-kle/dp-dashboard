"""Data Product Owner per product (item 1.3). Rules: docs/metric-definitions.md, section "Owners".

Fetch side (`dp fetch-github`, github/owners.csv): each repository's owner as declared on the same branch as its spec
(GitHub.read_spec). Read, as text and never run:
  - .nxd-params.json EDP_OWNER_EMAIL (written by the onboarding workflow; what the spec's owner() control uses);
  - nextdata/spec.py: the string arguments of `owner().user(...)` (directly or through a module constant) and a
    `"data_product_owner": "<email>"` entry. Nothing else: never `data_product_access().user(...)`, consumer lists,
    admins, developers or CODEOWNERS.
The params value wins when both are emails and differ (user decision 2026-11-23); the difference is an
OWNER_MISMATCH item in the DQ report only. A value that is not one email address is never written: a GitHub login
(the onboarding falls back to the first admin's login when a team has no head) is `login_like`.
domain-owners.yaml of the onboarding repository (team -> head email) is read into memory only: an owner equal to the
head of any team is `default` in github/owners.csv. The build no longer treats it apart (user decision 2026-12-01: the
owner a repository declares is its DPO, also when it is the team head).
README.md "Data product owner:** Name (`email`)" (the onboarding template since 2026-11) gives the owner's display name,
kept only when its email is the owner declared in the parameter file or spec (owner_name).

Build side: precedence register -> NextData catalog -> repository (spec/params) -> none. An owner is shown by
display name, else (user decision 2026-11-23, CLAUDE.md guardrail exception) by the work email declared in the
repository or NextData. inbox/owner-names.yaml (optional) maps a role (product URN or repository name) to a display
name; an entry is used only while its email is still the owner declared this week (else OWNER_NAME_STALE), so no
name is ever carried forward from an earlier week.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import yaml

from pipeline.contracts import DQItem, SourceStatus

EMAIL_FULL = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
LOGIN = re.compile(r"(?<![A-Za-z0-9])argx-[A-Za-z0-9]", re.IGNORECASE)
PARAMS_KEY = "EDP_OWNER_EMAIL"
SPEC_KEY = "data_product_owner"
OWNER_NAMES = "owner-names.yaml"

# github/owners.csv status: declared, default (an email); login_like, not_email, empty, missing, no_spec (no owner).
EMAIL_STATUSES = ("declared", "default")
FETCH_STATUSES = ("declared", "default", "login_like", "not_email", "empty", "missing", "no_spec")
# Catalog owner values that name nobody.
PLACEHOLDERS = {"", "-", "–", "unassigned", "not assigned", "tbd", "n/a", "na", "none", "null", "unknown"}
# Validation owner statuses (pipeline/readers/validation.py matches them exactly, any case). Declared (or no status)
# shows a repository owner; the others hide it ("Owner not confirmed", PO decision C3), and so does any other value,
# which is also counted in VALIDATION_OWNER_STATUS_UNKNOWN (QA 2026-11-23: a substring match could read "Not declared").
NOT_CONFIRMED = {"Suspect", "Drift", "Unconfirmed", "Unresolved"}
KNOWN_VALIDATION_STATUSES = {"Declared", *NOT_CONFIRMED}


def is_email(value: str | None) -> bool:
    return bool(value) and bool(EMAIL_FULL.match(value.strip()))


def is_owner_email(value: str | None) -> bool:
    """One email address that is not a login with a domain (argx-...@...)."""
    return is_email(value) and not LOGIN.search(value)


def head_hash(email: str) -> str:
    """SHA-256 of the lower-cased, trimmed email: how the build knows the team heads without keeping their emails
    (github/owner_heads.csv, PO decision 2026-11-23)."""
    return hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Fetch side
# ---------------------------------------------------------------------------


def _owner_call(node) -> bool:
    """owner() or <chain>.owner()."""
    if not isinstance(node, ast.Call):
        return False
    f = node.func
    return (isinstance(f, ast.Attribute) and f.attr == "owner") or (isinstance(f, ast.Name) and f.id == "owner")


def spec_owner_values(text: str | None) -> list[str]:
    """The owner values a spec writes, in file order: string arguments of owner().user(...) (a module constant is
    followed) and "data_product_owner" dict entries or keywords. Held in memory only."""
    if not text:
        return []
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    consts: dict[str, str] = {}
    for node in tree.body:
        target = node.targets[0] if isinstance(node, ast.Assign) and len(node.targets) == 1 else getattr(node, "target", None) if isinstance(node, ast.AnnAssign) else None
        value = getattr(node, "value", None)
        if isinstance(target, ast.Name) and isinstance(value, ast.Constant) and isinstance(value.value, str):
            consts[target.id] = value.value
    found: list[tuple[int, int, str]] = []

    def add(n) -> None:
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            found.append((n.lineno, n.col_offset, n.value))
        elif isinstance(n, ast.Name) and n.id in consts:
            found.append((n.lineno, n.col_offset, consts[n.id]))

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute) and node.func.attr == "user" and _owner_call(node.func.value):
                for a in node.args:
                    add(a)
            for kw in node.keywords:
                if kw.arg == SPEC_KEY:
                    add(kw.value)
        elif isinstance(node, ast.Dict):
            for k, v in zip(node.keys, node.values):
                if isinstance(k, ast.Constant) and k.value == SPEC_KEY:
                    add(v)
    return [v for _, _, v in sorted(found)]


def params_owner_value(text: str | None) -> str | None:
    """EDP_OWNER_EMAIL of a .nxd-params.json, as written (None when absent or not a string). Held in memory only."""
    try:
        raw = json.loads(text) if text else {}
    except ValueError:
        return None
    v = raw.get(PARAMS_KEY) if isinstance(raw, dict) else None
    return v if isinstance(v, str) else None


def domain_heads(text: str | None) -> set[str] | None:
    """The head emails of domain-owners.yaml (team -> email), lower case; None when the file cannot be read.
    Held in memory only: the team ids and emails are never written."""
    if text is None:
        return None
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError:
        return None
    if not isinstance(raw, dict):
        return None
    return {v.strip().lower() for v in raw.values() if isinstance(v, str) and is_owner_email(v)}


def _kind(values: list[str]) -> str:
    """Why none of these values is an owner email."""
    if any(LOGIN.search(v) for v in values):
        return "login_like"
    if any(v.strip() for v in values):
        return "not_email"
    return "empty" if values else "missing"


README_OWNER = re.compile(r"Data product owner:\*{0,2}\s*([^`(\n]+?)\s*\(\s*`?([^`)\s]+)`?\s*\)")
DISPLAY_NAME = re.compile(r"^[^\W\d_][^\W\d_ .'-]*(?:[ .'-]+[^\W\d_][^\W\d_ .'-]*){1,4}$")


def readme_owner_name(text: str | None, email: str | None) -> str | None:
    """The display name the README gives the data product owner, only when the email beside it is `email`."""
    if not text or not email:
        return None
    m = README_OWNER.search(text)
    if not m or m.group(2).strip().lower() != email.strip().lower():
        return None
    name = " ".join(m.group(1).replace("*", "").split())
    return name if len(name) <= 60 and DISPLAY_NAME.match(name) and not LOGIN.search(name) else None


def owner_row(repo: str, ref: str, spec_text: str | None, params_text: str | None, heads: set[str] | None, readme_text: str | None = None) -> dict:
    """One github/owners.csv row. owner_email (and owner_name) are written only for a declared or default owner."""
    pv = params_owner_value(params_text)
    sv = spec_owner_values(spec_text)
    p_email = pv.strip() if is_owner_email(pv) else None  # a login with a domain is a login: never written
    s_email = next((v.strip() for v in sv if is_owner_email(v)), None)
    chosen = p_email or s_email
    row = {"repo_name": repo, "ref": ref, "source": None, "status": None, "owner_email": None, "owner_name": None, "mismatch": False}
    if chosen:
        row["owner_name"] = readme_owner_name(readme_text, chosen)
        row["source"] = "params" if p_email else "spec"
        row["owner_email"] = chosen
        row["status"] = "default" if heads and chosen.lower() in heads else "declared"
        row["mismatch"] = bool(p_email and s_email and p_email.lower() != s_email.lower())
    elif spec_text is None and pv is None:
        row["status"] = "no_spec"
    else:
        row["status"] = _kind(([pv] if pv is not None else []) + sv)
    return row


# ---------------------------------------------------------------------------
# Build side
# ---------------------------------------------------------------------------


@dataclass
class Owner:
    value: str | None  # display name or work email; None when no owner is shown
    source: str | None  # register | nextdata | spec | default
    status: str  # declared | default | missing | not_confirmed

    @property
    def named(self) -> bool:
        """Counts for "Owner named": declared, not the onboarding default."""
        return self.status == "declared"


def owner_of(pc) -> Owner:
    """The product's owner as dp check resolved it; from the register alone when no check ran (scripts, unit tests)."""
    if isinstance(getattr(pc, "owner", None), Owner):
        return pc.owner
    return Owner(pc.p.dpo, "register", "declared") if pc.p.dpo else Owner(None, None, "missing")


@dataclass
class OwnerNames:
    entries: dict[str, tuple[str, str]] = field(default_factory=dict)  # role -> (display name, email)
    issues: list[DQItem] = field(default_factory=list)
    source: SourceStatus | None = None


_ROLE = re.compile(r"^[A-Za-z0-9:._/-]+$")


def read_owner_names(inbox_dir: Path, screening) -> OwnerNames:
    """inbox/owner-names.yaml: products: {<product URN or repository>: {name: <display name>, email: <work email>}}.

    Fixed messages only: a YAML error can quote a line with an email, so its text is never passed on."""
    path = inbox_dir / OWNER_NAMES
    out = OwnerNames()
    if not path.is_file():
        return out
    as_of = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat(timespec="seconds")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (yaml.YAMLError, UnicodeDecodeError) as exc:
        mark = getattr(exc, "problem_mark", None)
        line = f" (line {mark.line + 1})" if mark else ""
        out.issues.append(DQItem("warning", "OWNER_NAMES", f"{OWNER_NAMES} is not valid YAML{line}; no display names are used", file=OWNER_NAMES))
        out.source = SourceStatus("Owner names", OWNER_NAMES, as_of, "missing", 0)
        return out
    products = raw.get("products") if isinstance(raw, dict) else None
    if not isinstance(products, dict):
        out.issues.append(DQItem("warning", "OWNER_NAMES", f"{OWNER_NAMES} has no products: mapping; no display names are used", file=OWNER_NAMES))
        products = {}
    for i, (key, entry) in enumerate(products.items(), start=1):
        role = str(key)
        if not _ROLE.match(role) or LOGIN.search(role):
            out.issues.append(DQItem("warning", "OWNER_NAMES", f"Entry {i} of {OWNER_NAMES} is not keyed by a product URN or repository name; it is ignored", file=OWNER_NAMES))
            continue
        name = entry.get("name") if isinstance(entry, dict) else None
        email = entry.get("email") if isinstance(entry, dict) else None
        if not isinstance(name, str) or not name.strip() or not is_email(email if isinstance(email, str) else None):
            out.issues.append(DQItem("warning", "OWNER_NAMES", f"{OWNER_NAMES}: the entry for {role} needs a name and the owner's email; it is ignored", file=OWNER_NAMES))
            continue
        hit = screening.match(name)
        if hit:
            out.issues.append(DQItem("blocker", "OWNER_SCREENING", f"{OWNER_NAMES}: the name for {role} matches screening rule ({hit}); display names only", file=OWNER_NAMES))
            continue
        out.entries[role] = (name.strip(), email.strip().lower())
    out.source = SourceStatus("Owner names", OWNER_NAMES, as_of, "ok", len(out.entries))
    return out


@dataclass
class OwnerResult:
    owners: dict[str, Owner]  # urn -> owner
    issues: list[DQItem]
    emails: set[str]  # owner emails the pipeline put in the snapshot (the privacy scan's allowlist), lower case


def resolve_owners(products: list, run, match, names: OwnerNames, screening, has_catalog: bool = False) -> OwnerResult:
    """products: ProductCtx list (platform and repository attached); run: GithubRun or None; match: GithubMatch or None."""
    issues: list[DQItem] = []
    owners: dict[str, Owner] = {}
    emails: set[str] = set()
    used: set[str] = set()
    rows = run.owners if run is not None else {}
    catalog_logins = 0
    unknown_status = 0

    def shown(pc, value: str, readme_name: str | None = None) -> str:
        """The display name of owner-names.yaml when its email is the owner's, else the name the repository's README
        gives that owner, else the email itself. An owner equal to a team head is no longer told apart: the owner a
        repository declares is its DPO (user decision 2026-12-01)."""
        roles = [pc.urn] + ([pc.github.name] if pc.github is not None else [])
        for role in roles:
            if role in names.entries:
                used.add(role)
                name, email = names.entries[role]
                if email == value.lower():
                    return name
                issues.append(DQItem("warning", "OWNER_NAME_STALE", f"{OWNER_NAMES}: the entry for {role} names another owner than this week's; the declared owner is shown", urn=pc.urn, file=OWNER_NAMES))
                return value
        if readme_name:
            hit = screening.match(readme_name)
            if not hit:
                return readme_name
            issues.append(DQItem("warning", "OWNER_SCREENING", f"The owner name in the README of {pc.github.name} matches screening rule ({hit}); the work email is shown", urn=pc.urn, file="github/owners.csv"))
        return value

    for pc in products:
        owner = Owner(None, None, "missing")
        dpo = (pc.p.dpo or "").strip()
        catalog = (getattr(pc.platform, "catalog_owner", None) or "").strip()
        catalog = "" if catalog.lower() in PLACEHOLDERS else catalog
        row = rows.get(pc.github.name) if pc.github is not None else None
        if dpo:
            hit = screening.match(dpo)
            if hit:
                issues.append(DQItem("blocker", "OWNER_SCREENING", f"The register owner (dpo) matches screening rule ({hit}); the register takes display names only", urn=pc.urn, file="Products", row=pc.p.row))
            owner = Owner(dpo, "register", "declared")
        elif catalog and not LOGIN.search(catalog):
            hit = screening.match(catalog, skip=("email",) if is_email(catalog) else ())
            if hit:
                issues.append(DQItem("blocker", "OWNER_SCREENING", f"The NextData catalog owner matches screening rule ({hit}); it is not shown", urn=pc.urn, file="nextdata"))
            elif is_email(catalog):
                owner = Owner(shown(pc, catalog), "nextdata", "declared")
                if owner.value == catalog:
                    emails.add(catalog.lower())
            else:
                owner = Owner(catalog, "nextdata", "declared")
        elif row is not None and row.status in EMAIL_STATUSES and row.email:
            if catalog:
                catalog_logins += 1
            hit = screening.match(row.email, skip=("email",))
            if hit:
                issues.append(DQItem("blocker", "OWNER_SCREENING", f"The owner declared in {pc.github.name} matches screening rule ({hit}); it is not shown", urn=pc.urn, file="github/owners.csv"))
            else:
                source = "spec"
                rec = getattr(pc.platform, "validation", None)
                vstatus = getattr(rec, "owner_status", None)
                if vstatus is not None and vstatus not in KNOWN_VALIDATION_STATUSES:
                    unknown_status += 1
                if vstatus is not None and vstatus != "Declared":
                    owner = Owner(None, source, "not_confirmed")
                else:
                    owner = Owner(shown(pc, row.email, row.name), source, "declared")
                    if owner.value == row.email:
                        emails.add(row.email.lower())
        elif catalog:
            catalog_logins += 1
        owners[pc.urn] = owner

    if unknown_status:
        many = unknown_status != 1
        issues.append(DQItem("info", "VALIDATION_OWNER_STATUS_UNKNOWN", f"The validation tool gives {unknown_status} product{'s' if many else ''} an owner status that is not Declared, Suspect, Drift, Unconfirmed or Unresolved; {'their' if many else 'its'} repository owner is shown as not confirmed"))
    for role in sorted(set(names.entries) - used):
        issues.append(DQItem("warning", "OWNER_NAME_STALE", f"{OWNER_NAMES}: the entry for {role} matches no product with a declared owner this week; it is not used", file=OWNER_NAMES))
    if run is not None and run.has_owners:
        counted = [r for r in rows.values() if match is None or r.repo not in match.ignored]
        logins = sum(1 for r in counted if r.status == "login_like") + catalog_logins
        if logins:
            issues.append(DQItem("warning", "OWNER_LOGIN_VALUE", f"{logins} counted repositor{'ies name' if logins != 1 else 'y names'} a GitHub login, not an email, as owner (EDP_OWNER_EMAIL or the spec); a login is never shown", file="github/owners.csv"))
        for r in sorted(counted, key=lambda r: r.repo):
            if r.mismatch:
                issues.append(DQItem("warning", "OWNER_MISMATCH", f"{r.repo}: nextdata/spec.py and .nxd-params.json name different owners; EDP_OWNER_EMAIL of .nxd-params.json is used", file="github/owners.csv", report_only=True))
    if (run is not None and run.has_owners) or has_catalog:
        missing = [pc for pc in products if owners[pc.urn].status == "missing"]
        if missing:
            where = ["the register"] + (["the NextData catalog"] if has_catalog else []) + (["the repository"] if run is not None and run.has_owners else [])
            places = ", ".join(where[:-1]) + f" or {where[-1]}"
            login = "; a GitHub login is not an owner" if run is not None and run.has_owners else ""
            issues.append(DQItem("warning", "OWNER_MISSING", f"No owner recorded for {len(missing)} of {len(products)} products (none in {places}{login})"))
    return OwnerResult(owners=owners, issues=issues + names.issues, emails=emails)
