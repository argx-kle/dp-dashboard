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
import os
import re
import ssl
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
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
    "repositories": ["repo_id", "repo_name", "full_name", "html_url", "archived", "data_product_urn", "data_product_urn_source", "dp_name", "request_domain", "nxd_domain"],
    "deployments": ["repo_name", "deployment_id", "environment", "production_environment", "sha", "created_at"],
    "deployment_statuses": ["repo_name", "deployment_id", "state", "created_at", "source"],
    "specs": ["repo_name", "ref", "path", "kind", "code", "term"],
    "inputs": ["consumer_repo", "producer_dp_name", "port", "input_name", "resolved_how", "ref", "line"],
    "spec_issues": ["repo", "ref", "file", "line", "code", "reason"],
    "access": ["requesting_team", "product", "port", "environments", "file"],
    "owners": ["repo_name", "ref", "source", "status", "owner_email", "mismatch"],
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

    def issue(self, request: str, detail: str) -> None:
        with self._lock:
            self.issues.append({"request": request, "detail": detail})

    # -- Transport ------------------------------------------------------------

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
        print(f"\n  rate limited, waiting {wait}s", flush=True)
        self.sleep(wait)
        return True

    def get(self, path: str, quiet404: bool = False, **params):
        """GET a REST path; parsed JSON, or None (and an issue) when unavailable."""
        why = None
        for attempt in range(8):
            try:
                r = self.session.get(self.api + path, params=params, timeout=60)
            except requests.exceptions.SSLError as exc:
                raise FetchError(f"TLS error: {exc}\n{TLS_HINT}") from exc
            except requests.exceptions.RequestException as exc:
                why = type(exc).__name__
                self.sleep(min(2**attempt, 30))
                continue
            if self._wait_for_rate_limit(r):
                continue
            if r.status_code in (500, 502, 503, 504):
                why = r.status_code
                self.sleep(min(2**attempt, 30))
                continue
            break
        else:
            self.issue(path, f"gave up after retries ({why})")
            return None
        if r.status_code >= 400:
            if not (quiet404 and r.status_code == 404):
                self.issue(path, f"HTTP {r.status_code}: {r.text[:150]}")
            return None
        return r.json()

    def all_pages(self, path: str, key: str | None = None, quiet404: bool = False, **params):
        """Every item of a paginated REST list (key: the list field of a wrapped response); None if unavailable."""
        out, page = [], 1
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
            try:
                r = self.session.post(self.graphql_url, json={"query": query, "variables": variables}, timeout=120)
            except requests.exceptions.SSLError as exc:
                raise FetchError(f"TLS error: {exc}\n{TLS_HINT}") from exc
            except requests.exceptions.RequestException:
                self.sleep(2**attempt)
                continue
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
        out["owners"] = [owner_rules.owner_row(name, ref, spec, params_text, self.heads)]  # the same branch as the spec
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

    def collect_repo(self, listed: dict) -> dict[str, list[dict]]:
        name = listed["name"]
        r = self.get(f"/repos/{self.org}/{name}") or listed  # the org listing carries the same fields
        out: dict[str, list[dict]] = {"repositories": [], "deployments": []}
        spec = self.read_spec(name, r.get("default_branch") or "main")
        meta = spec.pop("meta")[0]
        out["repositories"].append({"repo_id": r.get("id"), "repo_name": name, "full_name": r.get("full_name"), "html_url": r.get("html_url"), "archived": r.get("archived"), "dp_name": meta["dp_name"], "nxd_domain": meta["nxd_domain"]})
        out.update(spec)
        for d in self.all_pages(f"/repos/{self.org}/{name}/deployments") or []:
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
        return out

    def deployment_statuses(self, deployments: list[dict], progress: Callable[[], None] = lambda: None) -> list[dict]:
        """Statuses of every deployment: GraphQL in batches of 100, REST per deployment for a batch that fails."""
        rows = []
        for i in range(0, len(deployments), 100):
            batch = deployments[i : i + 100]
            data = self.graphql(STATUS_QUERY, ids=[d["_node_id"] for d in batch]) if all(d.get("_node_id") for d in batch) else None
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

    def urn_lookup(self, repo_names: list[str]) -> dict[str, tuple[str, str]]:
        """data_product_urn per repo: org custom properties, else each repo's properties, then a code search."""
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
            info = self.get(f"/repos/{self.org}/{repo}")
            if not info:
                self._trees[repo] = None
            else:
                ref = info.get("default_branch") or "main"
                tree = self.get(f"/repos/{self.org}/{repo}/git/trees/{ref}", recursive=1) or {}
                if tree.get("truncated"):
                    self.issue(f"/repos/{self.org}/{repo}/git/trees/{ref}", "the file list is truncated; some onboarding or access requests may be missing")
                self._trees[repo] = (ref, list(tree.get("tree") or []))
        return self._trees[repo]

    def domain_heads(self, repo: str, path: str) -> set[str] | None:
        """Team head emails of domain-owners.yaml in the onboarding repository, default branch; None when unavailable."""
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

    def fetch(self, pattern: str, only: list[str] | None = None, workers: int = 4, login: str | None = None, progress: Callable[[], None] = lambda: None, access_repo: str | None = None, access_folder: str = "DP-TO-DP-ACCESS", request_folder: str | None = REQUEST_FOLDER, domain_owners: str | None = "domain-owners.yaml") -> FetchResult:
        t0 = time.time()
        login = login or self.check_connection()["login"]
        self.heads = self.domain_heads(access_repo, domain_owners) if access_repo and domain_owners else None
        repos = self.list_repos(pattern)
        if only:
            repos = [r for r in repos if r["name"] in set(only)]
        tables: dict[str, list[dict]] = {t: [] for t in TABLES}

        def one(r: dict) -> dict[str, list[dict]]:
            part = self.collect_repo(r)
            progress()
            return part

        with cf.ThreadPoolExecutor(workers) as ex:
            for part in ex.map(one, repos):
                for t, rows in part.items():
                    tables[t] += rows
        tables["deployment_statuses"] = self.deployment_statuses(tables["deployments"], progress)
        urns = self.urn_lookup([r["name"] for r in repos])
        for row in tables["repositories"]:
            row["data_product_urn"], row["data_product_urn_source"] = urns.get(row["repo_name"], (None, None))
        if access_repo:
            rows, issues = self.access_requests(access_repo, access_folder)
            tables["access"] += rows
            tables["spec_issues"] += issues
            if request_folder:
                declared, issues = self.onboarding_requests(access_repo, request_folder)
                tables["spec_issues"] += issues
                for row in tables["repositories"]:
                    row["request_domain"] = declared.get(row["repo_name"])
        for t, n in (("repositories", 3), ("deployments", 3), ("deployment_statuses", 3), ("specs", 3), ("inputs", 4), ("spec_issues", 4), ("access", 4), ("owners", 1)):
            tables[t].sort(key=lambda row, t=t, n=n: [str(row.get(c) if row.get(c) is not None else "") for c in TABLES[t][:n]])  # stable: specs keep file order
        tables["issues"] = list(self.issues)
        fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        tables["fetch"] = [{"fetched_at": fetched_at, "org": self.org, "repos": len(repos), "owner_heads": len(self.heads) if self.heads is not None else None}]
        tables["owner_heads"] = sorted(({"head_hash": owner_rules.head_hash(h)} for h in self.heads or ()), key=lambda r: r["head_hash"])
        return FetchResult(tables=tables, login=login, rate_remaining=self.rate_remaining(), seconds=time.time() - t0, issues=list(self.issues))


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
