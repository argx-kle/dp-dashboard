"""The privacy scan of a pack (item 1.3, PO decision B1): no email address, @ sign or GitHub login leaves the pipeline,
except the owner emails the pipeline itself put in the owner fields.

What is allowed: products[i].dpo when it is one email address, its ownerStatus is declared or default and its
dpoSource is nextdata, spec or default (the work email of an owner declared in a repository or NextData, user
decision 2026-11-23). During `dp build` the allowlist is also the set of emails the owner rules placed
(pipeline/owners.py); `dp approve` and `dp publish` check the same structure from the snapshot itself.
Everything else is scanned: every string and key of the snapshot for "@" and argx- logins, and the HTML around the
embedded snapshot for email addresses and logins (the app template has none). A finding names the place and the
kind, never the value. Any finding blocks dp build, dp approve and dp publish.
"""

from __future__ import annotations

import json
import re

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
EMAIL_FULL = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
LOGIN = re.compile(r"(?<![A-Za-z0-9])argx-[A-Za-z0-9]", re.IGNORECASE)
SNAPSHOT_RE = re.compile(r'(<script[^>]*id="snapshot"[^>]*>)([\s\S]*?)(</script>)')
OWNER_SOURCES = {"nextdata", "spec", "default"}
OWNER_STATUSES = {"declared", "default"}


class PrivacyError(RuntimeError):
    """The pack carries an email address, @ sign or login outside the owner fields."""


def _owner_email_ok(product: dict, allowed: set[str] | None) -> bool:
    value = product.get("dpo")
    if not isinstance(value, str) or not EMAIL_FULL.match(value) or LOGIN.search(value):
        return False
    if product.get("ownerStatus") not in OWNER_STATUSES or product.get("dpoSource") not in OWNER_SOURCES:
        return False
    return allowed is None or value.lower() in allowed


def _kind(text: str) -> str | None:
    if LOGIN.search(text):
        return "login"
    if EMAIL.search(text):
        return "email"
    if "@" in text:
        return "@ sign"
    return None


def snapshot_findings(data: dict, allowed: set[str] | None = None) -> list[str]:
    """Places in the snapshot with an email, @ sign or login that is not an allowed owner email.

    allowed: the owner emails the build placed (lower case); None checks the owner fields by their structure only."""
    findings: list[str] = []

    def walk(value, path: str) -> None:
        if isinstance(value, dict):
            for k, v in value.items():
                kind = _kind(str(k))
                if kind:
                    findings.append(f"{path}: a key with an {kind}")
                walk(v, f"{path}/{k}")
        elif isinstance(value, list):
            for i, v in enumerate(value):
                walk(v, f"{path}/{i}")
        elif isinstance(value, str):
            kind = _kind(value)
            if kind:
                findings.append(f"{path}: {kind}")

    for key, value in data.items():
        if key != "products" or not isinstance(value, list):
            walk(value, key)
            continue
        for i, product in enumerate(value):
            if not isinstance(product, dict):
                walk(product, f"products/{i}")
                continue
            for k, v in product.items():
                kind = _kind(str(k))
                if kind:
                    findings.append(f"products/{i}: a key with an {kind}")
                if k == "dpo" and _owner_email_ok(product, allowed):
                    continue
                walk(v, f"products/{i}/{k}")
    return findings


def html_findings(html: str, allowed: set[str] | None = None) -> list[str]:
    """The embedded snapshot (as above) and the page around it: no email address or login outside the snapshot."""
    findings: list[str] = []
    m = SNAPSHOT_RE.search(html)
    outside = html
    if m:
        outside = html[: m.start(2)] + html[m.end(2) :]
        text = m.group(2).strip()
        if text:
            try:
                data = json.loads(text)
            except ValueError:
                data = None
                findings.append("index.html: the embedded snapshot is not valid JSON")
            if isinstance(data, dict):
                findings += [f"index.html snapshot {f}" for f in snapshot_findings(data, allowed)]
    if LOGIN.search(outside):
        findings.append("index.html outside the snapshot: login")
    if EMAIL.search(outside):
        findings.append("index.html outside the snapshot: email")
    return findings


def check(data: dict | None = None, html: str | None = None, allowed: set[str] | None = None) -> None:
    """Raise PrivacyError listing every finding (places and kinds only)."""
    findings = (snapshot_findings(data, allowed) if data is not None else []) + (html_findings(html, allowed) if html is not None else [])
    if findings:
        shown = "; ".join(findings[:10]) + (f"; and {len(findings) - 10} more" if len(findings) > 10 else "")
        raise PrivacyError(f"Privacy scan: {len(findings)} place(s) carry an email address, @ sign or login outside the owner fields ({shown})")
