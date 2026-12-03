"""Every *-dp-* repository of argenxDataAI with its team, domain and DPO, straight from the GitHub API (read-only GETs),
latest default branch, with the file and line each value comes from. Nothing from the local inbox, snapshot or
registry. A GitHub login is never written ("GitHub login (not shown)").
Output: out/dp-repos-from-github-api.csv (git-ignored, real data).

Run: python scripts/list_repo_owners.py (uses your `gh` login; about 400 GET calls). Added 2026-12-01 on user request.
"""
import base64
import json
import re
import subprocess
import csv
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import yaml

ORG = "argenxDataAI"
ONBOARDING = "edp-github-repo-onboarding"
OUT = Path("out/dp-repos-from-github-api.csv")
EMAIL = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
LOGIN = re.compile(r"(?<![A-Za-z0-9])argx-[A-Za-z0-9]", re.I)


def gh(path: str, paginate: bool = False):
    args = ["gh", "api", path] + (["--paginate"] if paginate else [])
    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
    if p.returncode or not p.stdout.strip():
        return None
    if paginate:  # concatenated JSON arrays
        return json.loads("[" + p.stdout.strip().replace("]\n[", ",").replace("][", ",").strip("[]") + "]")
    return json.loads(p.stdout)


def text(repo: str, path: str, ref: str):
    blob = gh(f"repos/{ORG}/{repo}/contents/{path}?ref={ref}")
    if not isinstance(blob, dict) or not blob.get("content"):
        return None
    return base64.b64decode(blob["content"]).decode("utf-8", "ignore")


def find(t, pattern):
    """(line number, line) of the first line matching pattern."""
    if not t:
        return None, None
    rx = re.compile(pattern)
    for i, line in enumerate(t.splitlines(), start=1):
        if rx.search(line):
            return i, line
    return None, None


def link(repo, ref, path, n):
    return f"https://github.com/{ORG}/{repo}/blob/{ref}/{path}" + (f"#L{n}" if n else "")


def owner_value(v):
    """(shown value, kind): an owner email is shown; a login or anything else is not."""
    if not isinstance(v, str) or not v.strip():
        return "", "empty"
    v = v.strip()
    if LOGIN.search(v) or not EMAIL.match(v):
        return ("GitHub login (not shown)", "login") if (LOGIN.search(v) or re.fullmatch(r"[A-Za-z0-9-]+", v)) else ("(not an email, not shown)", "other")
    return v, "email"


# Onboarding requests: repository -> (domain, file, line), only team, product and domain are read
info = gh(f"repos/{ORG}/{ONBOARDING}") or {}
req_ref = info.get("default_branch", "main")
tree = gh(f"repos/{ORG}/{ONBOARDING}/git/trees/{req_ref}?recursive=1") or {}
req_files = [e["path"] for e in tree.get("tree", []) if e.get("type") == "blob" and re.fullmatch(r"requests/data-product/[^/]+\.ya?ml", e.get("path", ""))]


def read_request(path):
    t = text(ONBOARDING, path, req_ref)
    try:
        doc = yaml.safe_load(t) if t else None
    except yaml.YAMLError:
        return None
    if not isinstance(doc, dict) or not isinstance(doc.get("team"), str) or not isinstance(doc.get("product"), str):
        return None
    repo = f"edp-{doc['team'].strip().lower()}-dp-{doc['product'].strip().lower().replace('-', '_')}"
    n, _ = find(t, r"^\s*domain\s*:")
    dom = doc.get("domain")
    return repo, (str(dom).strip() if dom not in (None, "") else ""), path, n


requests = {}
with ThreadPoolExecutor(6) as ex:
    for got in ex.map(read_request, req_files):
        if got:
            requests.setdefault(got[0], got[1:])

repos = [r for r in (gh(f"orgs/{ORG}/repos?type=all&per_page=100", paginate=True) or []) if "-dp-" in r["name"]]


def row(r):
    name, ref = r["name"], r.get("default_branch") or "main"
    params = text(name, "nextdata/.nxd-params.json", ref)
    default_yaml = text(name, "config/default.yaml", ref)
    readme = text(name, "README.md", ref)
    out = {"repository": name, "archived": r.get("archived"), "default_branch": ref, "created": (r.get("created_at") or "")[:10], "last_push": (r.get("pushed_at") or "")[:10]}

    # Team: config/default.yaml product_identity.team, else the repository name
    n, line = find(default_yaml, r"^\s+team\s*:")
    if n:
        out.update(team=line.split(":", 1)[1].strip().strip("\"'"), team_file="config/default.yaml (product_identity.team)", team_line=n, team_link=link(name, ref, "config/default.yaml", n))
    else:
        m = re.match(r"edp-([a-z0-9]+)-dp-", name)
        out.update(team=m.group(1) if m else "", team_file="repository name (edp-<team>-dp-<product>)", team_line="", team_link="")

    # Domain: EDP_DATA_PRODUCT_DOMAIN of nextdata/.nxd-params.json, and the onboarding request's domain
    try:
        pj = json.loads(params) if params else {}
    except ValueError:
        pj = {}
    n, _ = find(params, r'"EDP_DATA_PRODUCT_DOMAIN"')
    out.update(domain_params=str(pj.get("EDP_DATA_PRODUCT_DOMAIN") or ""), domain_params_file="nextdata/.nxd-params.json (EDP_DATA_PRODUCT_DOMAIN)" if n else "", domain_params_line=n or "", domain_params_link=link(name, ref, "nextdata/.nxd-params.json", n) if n else "")
    req = requests.get(name)
    out.update(domain_request=req[0] if req else "", domain_request_file=f"{ONBOARDING}/{req[1]} (domain)" if req else "", domain_request_line=(req[2] or "") if req else "", domain_request_link=link(ONBOARDING, req_ref, req[1], req[2]) if req else "")

    # DPO: EDP_OWNER_EMAIL of nextdata/.nxd-params.json (what the spec's owner() control uses), else nextdata/spec.py;
    # the README's "Data product owner" line gives a name
    n, _ = find(params, r'"EDP_OWNER_EMAIL"')
    shown, kind = owner_value(pj.get("EDP_OWNER_EMAIL"))
    if n:
        out.update(dpo_email=shown, dpo_kind=kind, dpo_file="nextdata/.nxd-params.json (EDP_OWNER_EMAIL)", dpo_line=n, dpo_link=link(name, ref, "nextdata/.nxd-params.json", n))
    else:
        spec = text(name, "nextdata/spec.py", ref)
        n, line = find(spec, r"data_product_owner|owner\(\)\.user\(")
        val = re.search(r"[\"']([^\"']+)[\"']\s*\)?\s*,?\s*$", line or "")
        shown, kind = owner_value(val.group(1) if val else None)
        out.update(dpo_email=shown, dpo_kind=kind if n else "none", dpo_file="nextdata/spec.py" if n else "", dpo_line=n or "", dpo_link=link(name, ref, "nextdata/spec.py", n) if n else "")
    n, line = find(readme, r"Data product owner:")
    name_ = ""
    if line:
        m = re.search(r"Data product owner:\**\s*([^`(]+?)\s*\(", line)
        name_ = m.group(1).strip() if m and not LOGIN.search(m.group(1)) else ""
    out.update(dpo_name=name_, dpo_name_file="README.md (Data product owner)" if n else "", dpo_name_line=n or "", dpo_name_link=link(name, ref, "README.md", n) if n else "")
    for k, v in out.items():  # never a login in any cell
        if isinstance(v, str) and LOGIN.search(v):
            out[k] = "(login removed)"
    return out


with ThreadPoolExecutor(6) as ex:
    rows = list(ex.map(row, repos))
rows.sort(key=lambda x: (str(x["domain_params"] or x["domain_request"]).lower(), x["team"].lower(), x["repository"]))
OUT.parent.mkdir(parents=True, exist_ok=True)
with OUT.open("w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
print(OUT, len(rows), "repositories, read", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
from collections import Counter
print("dpo:", Counter(r["dpo_kind"] for r in rows))
print("README name:", sum(1 for r in rows if r["dpo_name"]))
print("domain in params:", sum(1 for r in rows if r["domain_params"]), "| in request:", sum(1 for r in rows if r["domain_request"]))
