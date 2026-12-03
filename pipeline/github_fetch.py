"""dp fetch-github: read the data product repositories of the GitHub org into inbox/github/ (read-only).

Connection: the token comes from GITHUB_TOKEN or GH_TOKEN, else from `gh auth token` (run `gh auth login`
once); it needs the repo and read:org scopes. Behind a TLS-inspecting proxy (Netskope) nothing extra is needed
on Windows: Python's default context loads the Windows certificate store, which holds the proxy's root CA.
Elsewhere set SSL_CERT_FILE to a PEM bundle that contains it.

Only GET requests and read-only GraphQL queries are sent. Deployment statuses come from GraphQL, 100
deployments per call (one REST call per deployment would use most of the hourly limit); a batch that fails
falls back to REST. What the files mean: docs/metric-definitions.md, sections "Platform sources" and "Dependencies".

Dependencies (added 2026-11-22): each repository's nextdata/spec.py on its default branch (main only when the
default branch has no spec), the modules of its nextdata folder that the spec imports names from, and
nextdata/.nxd-params.json are read as text and never run (pipeline/spec_inputs.py). Team access requests come
from the onboarding repository (github.access_repo in registry/platform.yaml). Fields read are allowlisted:
no `.user(...)` arguments, owner or consumer emails, admins, developers or CODEOWNERS reach the inbox.

Declared domain (added 2026-11-23, item 1.1): the onboarding requests of that repository (github.request_folder,
requests/data-product/*.yaml) give each repository's request_domain. Only team, product and domain are read from
a request (never developers, admins, consumer_okta_group_owners or the design owner); the request belongs to the
repository edp-<team>-dp-<product>, whatever the file is called. nxd_domain is EDP_DATA_PRODUCT_DOMAIN of the
repository's own nextdata/.nxd-params.json. pipeline/github.py (assign_domains) decides what they mean.

Owners (added 2026-11-23, item 1.3): github/owners.csv, each repository's declared owner from EDP_OWNER_EMAIL of its
.nxd-params.json and the owner().user(...) / "data_product_owner" values of its spec, on the same branch as the spec
(pipeline/owners.py). Only a value that is one email address is written; a GitHub login never is. The team heads of
domain-owners.yaml (github.domain_owners) stay in memory; github/owner_heads.csv keeps only their SHA-256 hashes, so
the build can tell the onboarding default from a chosen owner whichever source names it.
"""

from __future__ import annotations

import base64
import concurrent.futures as cf
import csv
import json
import os
import re
import ssl
import subprocess
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
import yaml

from pipeline import owners as owner_rules
from pipeline import spec_inputs

API = "https://api.github.com"
TLS_HINT = (
    "Python does not trust the certificate presented for api.github.com. On a corporate network "
    "(Netskope, Zscaler) export the proxy root CA to a PEM file and set SSL_CERT_FILE to it."
)

# Columns of each file in inbox/github/. pipeline/readers/github.py reads them.
TABLES = {
    "repositories": ["repo_id", "repo_name", "full_name", "html_url", "archived", "created_at", "data_product_urn", "data_product_urn_source", "dp_name", "request_domain", "nxd_domain"],
    "deployments": ["repo_name", "deployment_id", "environment", "production_environment", "sha", "created_at"],
    "deployment_statuses": ["repo_name", "deployment_id", "state", "created_at", "source"],
    "specs": ["repo_name", "ref", "path", "kind", "code", "term"],
    "inputs": ["consumer_repo", "producer_dp_name", "port", "input_name", "resolved_how", "ref", "line"],
    "spec_issues": ["repo", "ref", "file", "line", "code", "reason"],
    "access": ["requesting_team", "product", "port", "environments", "file"],
    "owners": ["repo_name", "ref", "source", "status", "owner_email", "owner_name", "mismatch"],
    "owner_heads": ["head_hash"],  # SHA-256 of each team head's lower-cased email; the emails are never written
    "issues": ["request", "detail"],
    # no login: who ran the extract is not kept (privacy, 2026-11-23); owner_heads: team heads read (blank: not read)
    "fetch": ["fetched_at", "org", "repos", "owner_heads"],
}

SPEC_PATH = spec_inputs.SPEC_PATH
REQUEST_FOLDER = "requests/data-product"
REQUEST_FIELDS = ("team", "product", "domain")  # the only fields of an onboarding request that are read
# Data control framework terms linked in a product's spec (glossary of edp-gov-dp-data_control_framework), e.g.
# confidentiality_C3_confidential. registry/platform.yaml (github.classification) names the codes.
SPEC_KINDS = ["data_product_type", "confidentiality", "consumer_type", "data_quality_integrity", "gxp_classification", "ai-act_tier", "security_integrity"]
_TERM = re.compile(r"(?<![A-Za-z0-9])(" + "|".join(re.escape(k) for k in SPEC_KINDS) + r")_([A-Za-z]+[0-9]+)_([a-z0-9_]+)")


def spec_terms(text: str) -> list[tuple[str, str, str]]:
    """(kind, code, term) of the first classification term of each kind, in file order; commented lines are skipped."""
    seen: dict[str, tuple[str, str, str]] = {}
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        for m in _TERM.finditer(line):
            seen.setdefault(m.group(1), (m.group(1), m.group(2), m.group(0)))
    return list(seen.values())


STATUS_QUERY = """query($ids: [ID!]!) { nodes(ids: $ids) { ... on Deployment {
  databaseId statuses(first: 100) { nodes { state createdAt } } } } }"""


class FetchError(RuntimeError):
    """The extract cannot run: no token, no access or an untrusted certificate."""


class BudgetExceeded(FetchError):
    """The hourly API budget is nearly used: the run stops and keeps the previous extract."""


def github_token() -> tuple[str, str]:
    """(token, where it came from)."""
    for var in ("GITHUB_TOKEN", "GH_TOKEN"):
        if os.environ.get(var, "").strip():
            return os.environ[var].strip(), var
    try:
        tok = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        tok = ""
    if not tok:
        raise FetchError("No GitHub token found: run `gh auth login` or set GITHUB_TOKEN")
    return tok, "gh auth token"


def _ssl_context() -> ssl.SSLContext:
    # create_default_context() loads the OS trust store on Windows, which holds the corporate proxy CA.
    ctx = ssl.create_default_context(cafile=os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE"))
    ctx.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)  # proxy CAs often lack key usage (Python 3.13+)
    return ctx


class _Adapter(requests.adapters.HTTPAdapter):
    def init_poolmanager(self, *a, **kw):
        kw["ssl_context"] = _ssl_context()
        return super().init_poolmanager(*a, **kw)

    def proxy_manager_for(self, *a, **kw):
        kw["ssl_context"] = _ssl_context()
        return super().proxy_manager_for(*a, **kw)


class ReadOnlySession(requests.Session):
    """Refuses anything but GET, and POST to the GraphQL endpoint (used only for read queries)."""

    def __init__(self, graphql_url: str):
        super().__init__()
        self.graphql_url = graphql_url

    def request(self, method, url, *a, **kw):
        if method.upper() != "GET" and not (method.upper() == "POST" and url == self.graphql_url):
            raise RuntimeError(f"blocked non-read request: {method} {url}")
        return super().request(method, url, *a, **kw)


def default_session(api: str = API) -> ReadOnlySession:
    s = ReadOnlySession(api + "/graphql")
    s.mount("https://", _Adapter(pool_maxsize=16))
    return s


@dataclass
class FetchResult:
    tables: dict[str, list[dict]]
    login: str
    rate_remaining: object = "?"
    seconds: float = 0.0
    issues: list[dict] = field(default_factory=list)
    sync: dict = field(default_factory=dict)  # what this run saw of each repository, for the next incremental run
    stats: dict = field(default_factory=dict)  # mode, API calls, calls answered "not modified", repositories read again


def _declared(v) -> str | None:
    """A declared domain as written, or None. A value that holds an email address or a login is not kept."""
    if not isinstance(v, str) or not v.strip():
        return None
    v = v.strip()
    return None if spec_inputs.scrub(v) != v or "@" in v else v


def request_repo(team: str, product: str) -> str:
    """The repository an onboarding request is for: team cmc, product batch-record -> edp-cmc-dp-batch_record."""
    return f"edp-{team.strip().lower()}-dp-{product.strip().lower().replace('-', '_')}"


def _joined(v) -> str | None:
    if v is None or v == "":
        return None
    return "; ".join(str(x) for x in v) if isinstance(v, list) else str(v)


class GitHub:
    """Read-only client for one org. Unavailable requests are recorded in `issues`; they never stop the run."""

    def __init__(self, token: str, org: str, session: requests.Session | None = None, api: str = API, sleep: Callable[[float], None] = time.sleep):
        self.org = org
        self.api = api
        self.graphql_url = api + "/graphql"
        self.session = session or default_session(api)
        self.session.headers.update({"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "Authorization": f"Bearer {token}"})
        self.sleep = sleep
        self.issues: list[dict] = []
        self._lock = threading.Lock()
        self._trees: dict[str, tuple[str, list[dict]] | None] = {}
        self.heads: set[str] | None = None  # team head emails (domain-owners.yaml), in memory only
        self._infos: dict[str, dict | None] = {}
        self.reserve = 0  # stop when fewer API calls than this are left in the hour (0: no limit kept)
        self.max_wait: int | None = None  # never sleep longer than this for the rate limit (None: wait it out)
        self.left: dict[str, int] = {}  # calls left per rate-limit resource (core, graphql), from the response headers
        self.calls = 0
        self.not_modified = 0

    def issue(self, request: str, detail: str) -> None:
        with self._lock:
            self.issues.append({"request": request, "detail": detail})

    # -- Transport ------------------------------------------------------------

    def _note(self, r: requests.Response) -> None:
        left = r.headers.get("x-ratelimit-remaining")
        with self._lock:
            self.calls += 1
            if r.status_code == 304:
                self.not_modified += 1
            if left is not None and str(left).isdigit():
                self.left[r.headers.get("x-ratelimit-resource") or "core"] = int(left)

    def _guard(self, resource: str) -> None:
        left = self.left.get(resource)
        if self.reserve and left is not None and left < self.reserve:
            raise BudgetExceeded(f"stopped: {left} {resource} API calls left this hour, below the reserve of {self.reserve}; the previous extract is kept")

    def _wait_for_rate_limit(self, r: requests.Response) -> bool:
        if r.status_code not in (403, 429):
            return False
        if r.headers.get("retry-after"):
            wait = int(r.headers["retry-after"])
        elif r.headers.get("x-ratelimit-remaining") == "0":
            wait = int(r.headers.get("x-ratelimit-reset", time.time() + 60)) - int(time.time())
        else:
            return False
        wait = min(max(wait, 1) + 1, 3700)
        if self.max_wait is not None and wait > self.max_wait:
            raise BudgetExceeded(f"rate limited for {wait}s; the previous extract is kept")
        print(f"\n  rate limited, waiting {wait}s", flush=True)
        self.sleep(wait)
        return True

    def _rest(self, path: str, params: dict, headers: dict | None = None) -> requests.Response | None:
        """One REST GET with retries: the response, or None when it gave up (an issue is recorded)."""
        why = None
        for attempt in range(8):
            self._guard("core")
            try:
                r = self.session.get(self.api + path, params=params, timeout=60, **({"headers": headers} if headers else {}))
            except requests.exceptions.SSLError as exc:
                raise FetchError(f"TLS error: {exc}\n{TLS_HINT}") from exc
            except requests.exceptions.RequestException as exc:
                why = type(exc).__name__
                self.sleep(min(2**attempt, 30))
                continue
            self._note(r)
            if self._wait_for_rate_limit(r):
                continue
            if r.status_code in (500, 502, 503, 504):
                why = r.status_code
                self.sleep(min(2**attempt, 30))
                continue
            return r
        self.issue(path, f"gave up after retries ({why})")
        return None

    def get(self, path: str, quiet404: bool = False, **params):
        """GET a REST path; parsed JSON, or None (and an issue) when unavailable."""
        r = self._rest(path, params)
        if r is None:
            return None
        if r.status_code >= 400:
            if not (quiet404 and r.status_code == 404):
                self.issue(path, f"HTTP {r.status_code}: {r.text[:150]}")
            return None
        return r.json()

    def get_cond(self, path: str, etag: str | None, **params) -> tuple[str, object, str | None]:
        """A conditional GET: ("unchanged", None, etag) on 304 (which GitHub does not count against the limit),
        ("ok", json, new etag), or ("error", None, etag)."""
        r = self._rest(path, params, {"If-None-Match": etag} if etag else None)
        if r is None:
            return "error", None, etag
        if r.status_code == 304:
            return "unchanged", None, etag
        if r.status_code >= 400:
            self.issue(path, f"HTTP {r.status_code}: {r.text[:150]}")
            return "error", None, etag
        return "ok", r.json(), r.headers.get("etag")

    def all_pages(self, path: str, key: str | None = None, quiet404: bool = False, start: int = 1, **params):
        """Every item of a paginated REST list from page `start` (key: the list field of a wrapped response); None if unavailable."""
        out, page = [], start
        while True:
            d = self.get(path, quiet404=quiet404, per_page=100, page=page, **params)
            items = (d or {}).get(key) if key and isinstance(d, dict) else d
            if not isinstance(items, list):
                return out if page > 1 else None
            out += items
            if len(items) < 100:
                return out
            page += 1

    def graphql(self, query: str, **variables):
        assert not query.lstrip().startswith("mutation"), "read-only: mutations are not allowed"
        for attempt in range(5):
            self._guard("graphql")
            try:
                r = self.session.post(self.graphql_url, json={"query": query, "variables": variables}, timeout=120)
            except requests.exceptions.SSLError as exc:
                raise FetchError(f"TLS error: {exc}\n{TLS_HINT}") from exc
            except requests.exceptions.RequestException:
                self.sleep(2**attempt)
                continue
            self._note(r)
            if self._wait_for_rate_limit(r):
                continue
            if r.status_code in (500, 502, 503, 504):
                self.sleep(2**attempt)
                continue
            break
        else:
            self.issue("graphql", "gave up after retries")
            return None
        body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code >= 400 or body.get("errors"):
            self.issue("graphql", f"HTTP {r.status_code}: {str(body.get('errors') or r.text)[:150]}")
        return body.get("data")

    # -- Connection -----------------------------------------------------------

    def check_connection(self) -> dict:
        """login, org membership state and role, REST rate limit. Raises FetchError when the token is refused."""
        user = self.get("/user")
        if not user:
            raise FetchError(f"Cannot authenticate to GitHub: {self.issues[-1]['detail'] if self.issues else 'no response'}")
        member = self.get(f"/user/memberships/orgs/{self.org}") or {}
        core = ((self.get("/rate_limit") or {}).get("resources") or {}).get("core", {})
        return {
            "login": user["login"],
            "state": member.get("state", "unknown"),
            "role": member.get("role", "unknown"),
            "remaining": core.get("remaining", "?"),
            "limit": core.get("limit", "?"),
        }

    def rate_remaining(self):
        return ((self.get("/rate_limit") or {}).get("resources") or {}).get("core", {}).get("remaining", "?")

    # -- Data -----------------------------------------------------------------

    def list_repos(self, pattern: str) -> list[dict]:
        return [r for r in self.all_pages(f"/orgs/{self.org}/repos", type="all") or [] if pattern in r["name"]]

    def text(self, repo: str, path: str, ref: str) -> str | None:
        """A file's text on a branch; None when it is not there (or is a folder). Held in memory only."""
        blob = self.get(f"/repos/{self.org}/{repo}/contents/{path}", quiet404=True, ref=ref)
        if not isinstance(blob, dict) or blob.get("type", "file") != "file" or not blob.get("content"):
            return None
        return base64.b64decode(blob["content"]).decode("utf-8", "ignore")

    def read_spec(self, name: str, default: str) -> dict[str, list[dict]]:
        """Classification, inputs and spec issues of one repository, its data product name and declared domain.

        Everything comes from the default branch (where the teams work); main only when the default branch has no
        nextdata/spec.py at all. Classification: the terms the spec links, then EDP_DESIGN in .nxd-params.json for
        the kinds the spec does not link (repositories whose spec builds the product with edp.data_product()).
        """
        out: dict[str, list[dict]] = {"specs": [], "inputs": [], "spec_issues": [], "meta": [], "owners": []}
        ref, spec = default, self.text(name, SPEC_PATH, default)
        if spec is None and default != "main":
            fallback = self.text(name, SPEC_PATH, "main")
            if fallback is not None:
                ref, spec = "main", fallback
        params_text = self.text(name, spec_inputs.PARAMS_PATH, ref)
        readme = self.text(name, "README.md", ref)  # the owner's display name (onboarding template since 2026-11)
        out["owners"] = [owner_rules.owner_row(name, ref, spec, params_text, self.heads, readme)]  # the same branch as the spec
        del readme
        params = spec_inputs.parse_params(params_text)
        del params_text
        out["meta"] = [{"dp_name": params.dp_name or spec_inputs.literal_name(spec), "nxd_domain": _declared(params.values.get("EDP_DATA_PRODUCT_DOMAIN"))}]
        terms = spec_terms(spec or "")
        out["specs"] += [{"repo_name": name, "ref": ref, "path": SPEC_PATH, "kind": k, "code": c, "term": t} for k, c, t in terms]
        have = {k for k, _, _ in terms}
        if params.design and len(have) < len(SPEC_KINDS):
            fields = spec_inputs.design_fields(self.text(name, spec_inputs.DESIGN_RULES_PATH, ref))
            for term in spec_inputs.design_terms(params.design, fields):
                for k, c, t in spec_terms(term):
                    if k not in have:
                        have.add(k)
                        out["specs"].append({"repo_name": name, "ref": ref, "path": spec_inputs.PARAMS_PATH, "kind": k, "code": c, "term": t})
        if spec is None:
            where = default if default == "main" else f"{default} or main"
            out["spec_issues"].append({"repo": name, "ref": default, "file": SPEC_PATH, "line": None, "code": "SPEC_MISSING", "reason": f"no {SPEC_PATH} on {where}"})
            return out

        def module(mod: str) -> str | None:
            return self.text(name, f"nextdata/{mod.replace('.', '/')}.py", ref)

        inputs, issues = spec_inputs.scan_spec(spec, module, params.values)
        out["inputs"] += [
            {"consumer_repo": name, "producer_dp_name": i.producer, "port": i.port, "input_name": i.input_name, "resolved_how": i.how, "ref": ref, "line": i.line}
            for i in inputs
        ]
        out["spec_issues"] += [{"repo": name, "ref": ref, "file": SPEC_PATH, "line": i.line, "code": "SPEC_UNPARSED", "reason": i.reason} for i in issues]
        return out

    def collect_repo(self, listed: dict, cached: dict | None = None, stamp: dict | None = None, reuse_spec: bool = True) -> tuple[dict[str, list[dict]], dict, bool]:
        """One repository's rows, its stamp for the next run, and whether its specification was read again.

        Incremental run (cached: the repository's rows of the previous extract; stamp: what that run saw):
        the specification is read again only when the repository was pushed to since (`pushed_at`), and the
        deployments only when the conditional request (ETag) says the list changed; a 304 is free of the rate limit.
        """
        name = listed["name"]
        pushed = listed.get("pushed_at")
        same = bool(reuse_spec and cached is not None and stamp and pushed and stamp.get("pushed_at") == pushed)
        out: dict[str, list[dict]] = {"repositories": [], "deployments": []}
        if same:
            r = listed
            spec = {t: [dict(x) for x in cached[t]] for t in SPEC_TABLES}
            meta = {"dp_name": cached["dp_name"], "nxd_domain": cached["nxd_domain"]}
        else:
            r = self.get(f"/repos/{self.org}/{name}") or listed  # the org listing carries the same fields
            spec = self.read_spec(name, r.get("default_branch") or "main")
            meta = spec.pop("meta")[0]
        out["repositories"].append({"repo_id": r.get("id"), "repo_name": name, "full_name": r.get("full_name"), "html_url": r.get("html_url"), "archived": r.get("archived"), "created_at": r.get("created_at"), "dp_name": meta["dp_name"], "nxd_domain": meta["nxd_domain"]})
        out.update(spec)
        path = f"/repos/{self.org}/{name}/deployments"
        etag = (stamp or {}).get("dep_etag") if cached is not None else None
        status, first, new_etag = self.get_cond(path, etag, per_page=100, page=1)
        if status == "unchanged":
            out["deployments"] = [dict(x) for x in cached["deployments"]]
        elif status == "ok" and isinstance(first, list):
            items = list(first)
            if len(items) >= 100:
                items += self.all_pages(path, start=2) or []
            for d in items:
                out["deployments"].append(
                    {
                        "repo_name": name,
                        "deployment_id": d["id"],
                        "environment": d.get("environment"),
                        "production_environment": d.get("production_environment"),
                        "sha": d.get("sha"),
                        "created_at": d.get("created_at"),
                        "_node_id": d.get("node_id"),
                    }
                )
        else:  # unavailable: keep what the previous run had, and do not trust the stamp
            out["deployments"] = [dict(x) for x in (cached or {}).get("deployments", [])]
            new_etag = None
        with self._lock:
            failed = any(f"/{name}/" in i["request"] or i["request"].endswith(f"/{name}") for i in self.issues)
        return out, {"pushed_at": None if failed else pushed, "dep_etag": new_etag}, not same

    def deployment_statuses(self, deployments: list[dict], progress: Callable[[], None] = lambda: None) -> list[dict]:
        """Statuses of every deployment: GraphQL in batches of 100, REST per deployment for a batch that fails."""
        rows = []
        for i in range(0, len(deployments), 100):
            batch = deployments[i : i + 100]
            ids = [d["_node_id"] for d in batch if d.get("_node_id")]  # a deployment kept from the previous extract has no node id: REST
            data = self.graphql(STATUS_QUERY, ids=ids) if ids else None
            nodes = {n["databaseId"]: n for n in (data or {}).get("nodes") or [] if n}
            for d in batch:
                n = nodes.get(d["deployment_id"])
                if n:
                    sts = [{"state": s["state"].lower(), "created_at": s["createdAt"], "source": "GraphQL"} for s in n["statuses"]["nodes"]]
                else:
                    path = f"/repos/{self.org}/{d['repo_name']}/deployments/{d['deployment_id']}/statuses"
                    sts = [{"state": s.get("state"), "created_at": s.get("created_at"), "source": "REST"} for s in self.all_pages(path) or []]
                rows += [{"repo_name": d["repo_name"], "deployment_id": d["deployment_id"], **s} for s in sts]
            progress()
        return rows

    def urn_lookup(self, repo_names: list[str], search_only: set[str] | None = None) -> dict[str, tuple[str, str]]:
        """data_product_urn per repo: org custom properties, else each repo's properties, then a code search
        (search_only: only for these repositories; an incremental run leaves the ones it already knows alone)."""
        found: dict[str, tuple[str, str]] = {}
        org_vals = self.all_pages(f"/orgs/{self.org}/properties/values")
        if org_vals is not None:
            for r in org_vals:
                for p in r.get("properties") or []:
                    if p.get("property_name") == "data_product_urn" and p.get("value"):
                        found[r["repository_name"]] = (_joined(p["value"]), "org custom property")
        else:
            for name in repo_names:
                for p in self.get(f"/repos/{self.org}/{name}/properties/values") or []:
                    if p.get("property_name") == "data_product_urn" and p.get("value"):
                        found[name] = (_joined(p["value"]), "repo custom property")
        missing = set(repo_names) - set(found)
        if search_only is not None:
            missing &= search_only
        if missing:
            hits = self.get("/search/code", q=f"data_product_urn org:{self.org}") or {}
            for item in hits.get("items") or []:
                name = item["repository"]["name"]
                if name not in missing or name in found:
                    continue
                blob = self.get(f"/repos/{self.org}/{name}/contents/{item['path']}") or {}
                text = base64.b64decode(blob.get("content") or "").decode("utf-8", "ignore")
                m = re.search(r"data_product_urn[\"']?\s*[:=]\s*[\"']?([^\s\"'#,]+)", text)
                if m:
                    found[name] = (m.group(1), f"code: {item['path']}")
        return found

    def access_requests(self, repo: str, folder: str) -> tuple[list[dict], list[dict]]:
        """Team access requests: <folder>/<owner team>/<product>.yaml in the onboarding repository, default branch.

        Only requesting_team, port and environments are read from each request. Returns (access rows, spec issues).
        """
        got = self._tree(repo)
        if got is None:
            return [], []
        ref, entries = got
        rows, issues = [], []
        for entry in entries:
            path = str(entry.get("path") or "")
            parts = path.split("/")
            if entry.get("type") != "blob" or len(parts) != 3 or parts[0] != folder or not parts[2].endswith((".yaml", ".yml")):
                continue
            team, product = parts[1], parts[2].rsplit(".", 1)[0]
            text = self.text(repo, path, ref)
            if text is None:
                continue
            try:
                doc = yaml.safe_load(text) or {}
            except yaml.YAMLError as exc:
                mark = getattr(exc, "problem_mark", None)
                issues.append({"repo": repo, "ref": ref, "file": path, "line": mark.line + 1 if mark else None, "code": "SPEC_UNPARSED", "reason": "the access request file is not valid YAML"})
                continue
            requests_ = doc.get("requests") if isinstance(doc, dict) else None
            for req in requests_ or []:
                if not isinstance(req, dict) or not req.get("requesting_team") or not req.get("port"):
                    issues.append({"repo": repo, "ref": ref, "file": path, "line": None, "code": "SPEC_UNPARSED", "reason": "an access request without requesting_team or port"})
                    continue
                envs = req.get("environments")
                envs = [str(e) for e in envs] if isinstance(envs, list) else [str(envs)] if envs else []
                rows.append({"requesting_team": str(req["requesting_team"]), "product": f"edp-{team.lower()}-dp-{product}", "port": str(req["port"]), "environments": ";".join(envs), "file": path})
        return rows, issues

    def _tree(self, repo: str) -> tuple[str, list[dict]] | None:
        """(default branch, every file entry) of a repository, read once; None when the repository is unavailable."""
        if repo not in self._trees:
            info = self._info(repo)
            if not info:
                self._trees[repo] = None
            else:
                ref = info.get("default_branch") or "main"
                tree = self.get(f"/repos/{self.org}/{repo}/git/trees/{ref}", recursive=1) or {}
                if tree.get("truncated"):
                    self.issue(f"/repos/{self.org}/{repo}/git/trees/{ref}", "the file list is truncated; some onboarding or access requests may be missing")
                self._trees[repo] = (ref, list(tree.get("tree") or []))
        return self._trees[repo]

    def _info(self, repo: str) -> dict | None:
        """The repository's own record (default branch, pushed_at), read once."""
        if repo not in self._infos:
            self._infos[repo] = self.get(f"/repos/{self.org}/{repo}")
        return self._infos[repo]

    def domain_heads(self, repo: str, path: str, light: bool = False) -> set[str] | None:
        """Team head emails of domain-owners.yaml in the onboarding repository, default branch; None when unavailable.
        light: skip the file list (an incremental run reads it only when the repository changed)."""
        if light:
            info = self._info(repo)
            if not info:
                return None
            return owner_rules.domain_heads(self.text(repo, path, info.get("default_branch") or "main"))
        got = self._tree(repo)
        if got is None:
            return None
        return owner_rules.domain_heads(self.text(repo, path, got[0]))

    def onboarding_requests(self, repo: str, folder: str = REQUEST_FOLDER) -> tuple[dict[str, str | None], list[dict]]:
        """Declared domain per repository from the onboarding requests <folder>/*.yaml, default branch.

        Only team, product and domain are read (REQUEST_FIELDS); the request belongs to edp-<team>-dp-<product>, not
        to the file name. Returns ({repository: domain or None}, spec issues with code REQUEST_UNPARSED).
        """
        got = self._tree(repo)
        if got is None:
            return {}, []
        ref, entries = got
        folder = folder.strip("/")
        found: dict[str, tuple[str | None, str]] = {}
        issues: list[dict] = []

        def problem(path: str, reason: str, line: int | None = None) -> None:
            issues.append({"repo": repo, "ref": ref, "file": path, "line": line, "code": "REQUEST_UNPARSED", "reason": reason})

        for entry in sorted(entries, key=lambda e: str(e.get("path") or "")):
            path = str(entry.get("path") or "")
            where, _, file = path.rpartition("/")
            if entry.get("type") != "blob" or where != folder or not file.endswith((".yaml", ".yml")):
                continue
            text = self.text(repo, path, ref)
            if text is None:
                continue
            try:
                doc = yaml.safe_load(text)
            except yaml.YAMLError as exc:
                mark = getattr(exc, "problem_mark", None)
                problem(path, "the onboarding request file is not valid YAML", mark.line + 1 if mark else None)
                continue
            kept = {k: doc.get(k) for k in REQUEST_FIELDS} if isinstance(doc, dict) else {}
            del doc, text  # nothing but the allowlisted fields is kept
            team, product = kept.get("team"), kept.get("product")
            if not isinstance(team, str) or not isinstance(product, str) or not team.strip() or not product.strip():
                problem(path, "an onboarding request without team or product")
                continue
            name = request_repo(team, product)
            domain = _declared(kept.get("domain"))
            if name in found and found[name][0] != domain:
                problem(path, f"a second onboarding request for {name} with another domain; the one in {found[name][1]} is used")
                continue
            found.setdefault(name, (domain, path))
        return {name: d for name, (d, _) in found.items()}, issues

    def fetch(self, pattern: str, only: list[str] | None = None, workers: int = 4, login: str | None = None, progress: Callable[[], None] = lambda: None, access_repo: str | None = None, access_folder: str = "DP-TO-DP-ACCESS", request_folder: str | None = REQUEST_FOLDER, domain_owners: str | None = "domain-owners.yaml", prev: dict[str, list[dict]] | None = None, prev_sync: dict | None = None, reserve: int = 0, max_wait: int | None = None) -> FetchResult:
        """The extract. With prev (the previous tables) and prev_sync (their stamps) the run is incremental: see
        docs/metric-definitions.md, "Keeping the extract fresh". reserve: stop (BudgetExceeded) when fewer API calls
        than this are left in the hour. max_wait: never sleep longer than this for the rate limit."""
        t0 = time.time()
        self.reserve, self.max_wait = reserve, max_wait
        login = login or self.check_connection()["login"]
        inc = bool(prev is not None and prev_sync and prev_sync.get("version") == SYNC_VERSION and prev_sync.get("org") == self.org and not only)
        # Org level: the onboarding repository. Its team heads are read every run (two calls); the request and access
        # files only when the repository was pushed to since the last run.
        org_pushed = (self._info(access_repo) or {}).get("pushed_at") if access_repo else None
        org_same = bool(inc and access_repo and org_pushed and prev_sync.get("org_pushed_at") == org_pushed)
        self.heads = self.domain_heads(access_repo, domain_owners, light=org_same) if access_repo and domain_owners else None
        heads_key = sorted(owner_rules.head_hash(h) for h in self.heads) if self.heads is not None else None
        reuse_spec = inc and heads_key == prev_sync.get("heads_key")  # the owner rule reads the heads: a change reads everything again
        repos = self.list_repos(pattern)
        if only:
            repos = [r for r in repos if r["name"] in set(only)]
        tables: dict[str, list[dict]] = {t: [] for t in TABLES}
        cached = _by_repo(prev) if inc else {}
        stamps: dict[str, dict] = {}
        read_again: set[str] = set()

        def one(r: dict) -> dict[str, list[dict]]:
            name = r["name"]
            part, stamp, read = self.collect_repo(r, cached.get(name), (prev_sync or {}).get("repos", {}).get(name) if inc else None, reuse_spec)
            with self._lock:
                stamps[name] = stamp
                if read:
                    read_again.add(name)
            progress()
            return part

        with cf.ThreadPoolExecutor(workers) as ex:
            for part in ex.map(one, repos):
                for t, rows in part.items():
                    tables[t] += rows
        # Statuses: GraphQL only for deployments whose latest status can still change (or that are new); a settled
        # deployment keeps the statuses of the previous extract.
        old_status: dict[object, list[dict]] = defaultdict(list)
        for row in (prev or {}).get("deployment_statuses", []) if inc else []:
            old_status[row["deployment_id"]].append(row)
        keep, todo = [], []
        old_nodes = (prev_sync or {}).get("nodes", {}) if inc else {}
        known = {row["deployment_id"] for row in (prev or {}).get("deployments", [])} if inc else set()  # a new deployment always gets its statuses
        for d in tables["deployments"]:
            if not d.get("_node_id"):
                d["_node_id"] = old_nodes.get(str(d["deployment_id"]))  # kept from the previous run for a deployment still in progress
            sts = old_status.get(d["deployment_id"])
            if inc and d["deployment_id"] in known and _settled(sts, d):
                keep += [dict(x) for x in sts or []]
            else:
                todo.append(d)
        fresh = self.deployment_statuses(todo, progress)
        tables["deployment_statuses"] = keep + fresh
        by_id: dict[object, list[dict]] = defaultdict(list)
        for row in fresh:
            by_id[row["deployment_id"]].append(row)
        nodes = {str(d["deployment_id"]): d["_node_id"] for d in todo if d.get("_node_id") and not _settled(by_id.get(d["deployment_id"]), d)}
        prev_urn = {row["repo_name"]: (row["data_product_urn"], row["data_product_urn_source"]) for row in (prev or {}).get("repositories", []) if row.get("data_product_urn")} if inc else {}
        urns = self.urn_lookup([r["name"] for r in repos], search_only=read_again if inc else None)
        for row in tables["repositories"]:
            row["data_product_urn"], row["data_product_urn_source"] = urns.get(row["repo_name"]) or prev_urn.get(row["repo_name"], (None, None))
        org_issues: list[dict] = []
        if access_repo and org_same:
            tables["access"] = [dict(x) for x in prev["access"]]
            org_issues = [dict(x) for x in prev_sync.get("org_issues", [])]
            declared = {row["repo_name"]: row["request_domain"] for row in prev["repositories"]}
            for row in tables["repositories"]:
                row["request_domain"] = declared.get(row["repo_name"])
        elif access_repo:
            rows, issues = self.access_requests(access_repo, access_folder)
            tables["access"] += rows
            org_issues += issues
            if request_folder:
                declared, issues = self.onboarding_requests(access_repo, request_folder)
                org_issues += issues
                for row in tables["repositories"]:
                    row["request_domain"] = declared.get(row["repo_name"])
        tables["spec_issues"] += org_issues
        for t, n in (("repositories", 3), ("deployments", 3), ("deployment_statuses", 3), ("specs", 3), ("inputs", 4), ("spec_issues", 4), ("access", 4), ("owners", 1)):
            tables[t].sort(key=lambda row, t=t, n=n: [str(row.get(c) if row.get(c) is not None else "") for c in TABLES[t][:n]])  # stable: specs keep file order
        tables["issues"] = list(self.issues)
        fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        tables["fetch"] = [{"fetched_at": fetched_at, "org": self.org, "repos": len(repos), "owner_heads": len(self.heads) if self.heads is not None else None}]
        tables["owner_heads"] = sorted(({"head_hash": owner_rules.head_hash(h)} for h in self.heads or ()), key=lambda r: r["head_hash"])
        sync = {"version": SYNC_VERSION, "org": self.org, "fetched_at": fetched_at, "org_pushed_at": org_pushed, "heads_key": heads_key, "org_issues": org_issues, "nodes": nodes, "repos": stamps}
        stats = {"mode": "incremental" if inc else "full", "repos": len(repos), "read_again": len(read_again), "calls": self.calls, "not_modified": self.not_modified, "deployments_checked": len(todo)}
        return FetchResult(tables=tables, login=login, rate_remaining=self.rate_remaining(), seconds=time.time() - t0, issues=list(self.issues), sync=sync, stats=stats)


# -- The previous extract and its stamps (incremental runs) -----------------------------------------------------------

SYNC_FILE = ".sync.json"
SYNC_VERSION = 1
SPEC_TABLES = ("specs", "inputs", "spec_issues", "owners")  # per repository, from its specification
TERMINAL = {"success", "failure", "error", "inactive"}  # a deployment whose latest status is one of these is settled
_INT_COLS = {"repo_id", "deployment_id", "line"}


def _cell(col: str, v: str | None):
    if v is None or v == "":
        return None
    return int(v) if col in _INT_COLS and v.lstrip("-").isdigit() else v


def read_tables(folder: Path) -> dict[str, list[dict]] | None:
    """The previous extract of inbox/github/, or None when a file is missing or has other columns than this version writes."""
    out: dict[str, list[dict]] = {}
    for t, cols in TABLES.items():
        path = folder / f"{t}.csv"
        if not path.exists():
            return None
        with open(path, newline="", encoding="utf-8-sig") as fh:
            rd = csv.DictReader(fh)
            if list(rd.fieldnames or []) != cols:
                return None
            out[t] = [{c: _cell(c, row.get(c)) for c in cols} for row in rd]
    return out


def read_sync(folder: Path) -> dict | None:
    try:
        return json.loads((folder / SYNC_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_sync(sync: dict, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / SYNC_FILE
    path.write_text(json.dumps(sync, sort_keys=True, indent=1), encoding="utf-8")
    return path


def _by_repo(prev: dict[str, list[dict]]) -> dict[str, dict]:
    """The previous extract regrouped per repository: its meta, specification rows and deployments."""
    out: dict[str, dict] = {}
    for row in prev["repositories"]:
        out[row["repo_name"]] = {"dp_name": row["dp_name"], "nxd_domain": row["nxd_domain"], **{t: [] for t in SPEC_TABLES}, "deployments": []}
    for t, key in (("specs", "repo_name"), ("inputs", "consumer_repo"), ("spec_issues", "repo"), ("owners", "repo_name"), ("deployments", "repo_name")):
        for row in prev[t]:
            if row[key] in out:
                out[row[key]][t].append(row)
    return out


def _settled(statuses: list[dict] | None, deployment: dict) -> bool:
    """True when the previous statuses of a deployment cannot change any more: the latest is final, or it never
    got one and is more than a day old."""
    if statuses:
        latest = max(str(s.get("created_at") or "") for s in statuses)
        # several statuses can share the latest second (in_progress and success): a final one among them settles it
        return any(str(s.get("state") or "").lower() in TERMINAL for s in statuses if str(s.get("created_at") or "") == latest)
    created = str(deployment.get("created_at") or "")
    try:
        return datetime.fromisoformat(created.replace("Z", "+00:00")) < datetime.now(timezone.utc) - timedelta(days=1)
    except ValueError:
        return False


def write_tables(tables: dict[str, list[dict]], folder: Path) -> list[Path]:
    """One CSV per table in folder (inbox/github/), replacing the previous extract."""
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for t, cols in TABLES.items():
        path = folder / f"{t}.csv"
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(cols)
            w.writerows(["" if row.get(c) is None else row.get(c) for c in cols] for row in tables.get(t, []))
        written.append(path)
    return written
