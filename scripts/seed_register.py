"""Seed register.xlsx from the platform files: one Products row per counted product, everything else empty.

Prefilled: urn (nxd:<product>), name and domain. dpo stays empty, unless the optional inbox/owner-names.yaml gives a
display name for the product (by URN, product key or repository name) whose email is the owner the repository declares
today. No part of an email is ever written: a user name is not a display name, and the owner screening cannot catch it
(privacy decision 2026-11-23). Gate dates, plans, usage, targets and capacity stay empty for DPOs and the program lead.
A Provenance sheet records where each prefilled value came from.

Usage
  python scripts/seed_register.py --inbox inbox             # writes inbox/register.xlsx (refuses to overwrite without --force)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Font

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline.owners import OWNER_NAMES, read_owner_names  # noqa: E402
from pipeline.platform import load_platform, resolve  # noqa: E402
from pipeline.readers.register import SPECS  # noqa: E402
from pipeline.registry import load_domains, load_platform_config, load_screening  # noqa: E402
from scripts.make_register import template  # noqa: E402

OWNER_STATUSES = {"Declared"}  # Drift is hidden by the build (not_confirmed), so it is not seeded either (QA 2026-11-23)


def _repo_name(git: str | None) -> str | None:
    """The repository name at the end of a git URL or path, without .git."""
    tail = (git or "").strip().rstrip("/").rsplit("/", 1)[-1]
    return (tail[:-4] if tail.endswith(".git") else tail) or None


def seed_rows(inbox: Path) -> tuple[list[dict], list[tuple[str, str, str, str]], list[str]]:
    """Returns (product rows, provenance rows, warnings)."""
    cfg = load_platform_config()
    domains = load_domains()
    src = load_platform(inbox)
    if not src.present:
        raise SystemExit(f"No platform files under {inbox}/nextdata or {inbox}/validation")
    res = resolve(src, cfg)
    names = read_owner_names(inbox, load_screening())  # screened display names; fixed messages, no emails
    rows, prov, warnings = [], [], [i.message for i in names.issues]
    unnamed = 0
    order = {d.id: i for i, d in enumerate(domains.domains)}
    for p in res.included:
        urn = f"nxd:{p.key}"
        dom = domains.resolve(p.domain)
        if dom is None:
            warnings.append(f"{urn}: domain {p.domain!r} is unknown; using {cfg.default_domain}")
            dom = domains.resolve(cfg.default_domain)
        row = {"urn": urn, "name": p.display_name, "domain": dom.name}
        prov.append((urn, "urn", urn, "NextData name" if p.names else "validation keyid (not in NextData)"))
        prov.append((urn, "name", p.display_name, "crosswalk, repository business name or the technical name"))
        prov.append((urn, "domain", dom.name, {"product-domains.yaml": "registry/product-domains.yaml", "name rule": "name rule (registry/platform.yaml)", "team": "team of the name prefix", "default": "no rule matched: Unknown"}.get(p.domain_rule, p.domain_rule)))
        rec = p.validation
        if rec and rec.owner_email and rec.owner_status in OWNER_STATUSES:
            roles = [urn, p.key, _repo_name(rec.git)]
            entry = next((names.entries[r] for r in roles if r and r in names.entries), None)
            if entry is not None and entry[1] == rec.owner_email.strip().lower():
                row["dpo"] = entry[0]
                prov.append((urn, "dpo", entry[0], f"{OWNER_NAMES}, for the repository owner ({rec.owner_status})"))
            else:
                unnamed += 1
                prov.append((urn, "dpo", "", f"the repository declares an owner ({rec.owner_status}); enter the person's name, or add it to {OWNER_NAMES}"))
        rows.append(row)
    if unnamed:
        warnings.append(f"{unnamed} products declare an owner with no display name in {OWNER_NAMES}; their dpo is left empty")
    rows.sort(key=lambda r: (order[domains.resolve(r["domain"]).id], r["name"].lower()))
    return rows, prov, warnings


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inbox", type=Path, default=Path("inbox"))
    ap.add_argument("--out", type=Path)
    ap.add_argument("--force", action="store_true", help="overwrite an existing register")
    args = ap.parse_args()
    out = args.out or args.inbox / "register.xlsx"
    if out.exists() and not args.force:
        sys.exit(f"{out} exists; pass --force to overwrite it (DPO entries would be lost)")

    rows, prov, warnings = seed_rows(args.inbox)
    template(out)
    wb = load_workbook(out)
    ws = wb["Products"]
    cols = SPECS["products"].columns
    for r, rec in enumerate(rows, start=2):
        for c, col in enumerate(cols, start=1):
            if rec.get(col):
                ws.cell(row=r, column=c, value=rec[col])
    pv = wb.create_sheet("Provenance")
    for c, h in enumerate(["urn", "field", "value", "source"], start=1):
        pv.cell(row=1, column=c, value=h).font = Font(bold=True)
    for r, line in enumerate(prov, start=2):
        for c, v in enumerate(line, start=1):
            pv.cell(row=r, column=c, value=v)
    pv.column_dimensions["A"].width = 44
    pv.column_dimensions["D"].width = 60
    wb.save(out)
    print(f"wrote {out}: {len(rows)} products seeded; gate dates, plans and usage are left for the DPOs")
    for w in warnings:
        print("  warning:", w)


if __name__ == "__main__":
    main()
