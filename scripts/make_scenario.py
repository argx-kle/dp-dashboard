"""The consumption scenario: the real platform files with a made-up register, so every metric has a value.

  python scripts/make_scenario.py generate --inbox inbox   # -> out/scenario-2026-W46/inbox/
  python scripts/make_scenario.py build                    # -> out/2026-W46/demo-scenario.html (needs app/dist/template.html)

`generate` copies the real GitHub extract, NextData export, validation results and crosswalk unchanged, and writes a
register (products, gate events, targets, capacity) for the same products, under their real names and domains.
The register values are invented with a fixed seed: gate dates, plans, owners, and consumption (active users, named
consumers, first consumer, which products feed which). It shows a fuller future state: about a third of the
products live and used. Products are ranked by how far their repository really got (production, validation, dev,
repository, none), source systems first, and the furthest get the most mature stages; a real first production
deployment in this quarter becomes the certification date. The live count is still larger than what GitHub shows
in production today, so the pack carries a notice in its header.

Everything is written under out/ (git ignores it): the inbox holds the real GitHub extract.

`build` builds and approves weeks 44 and 45 first, so plan slips and "what changed" are real pipeline results, then
builds week 46 with the notice.
"""

from __future__ import annotations

import argparse
import random
import re
import shutil
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.build import run_build  # noqa: E402
from pipeline.readers.register import SPECS  # noqa: E402
from scripts.make_named_demo import OWNERS, _forecast, _write, build_weeks  # noqa: E402

WEEK, AS_OF = "2026-W46", date(2026, 11, 13)
HISTORY = [("2026-W44", date(2026, 10, 30), 21), ("2026-W45", date(2026, 11, 6), 14)]  # week, as of, days earlier the slipping GA was planned
BASE = ROOT / "out" / f"scenario-{WEEK}"
DEMO = ROOT / "out" / WEEK / "demo-scenario.html"
SEED = 46
QUARTER_START, QUARTER_END = date(2026, 10, 1), date(2026, 12, 31)
NOTICE = "Scenario: illustrative register, real platform data"
REACH = {"iac-apply-p": 4, "iac-apply-v": 3, "iac-apply-d": 2}
COMMENTS = [
    "Two more consuming teams onboarding next sprint.",
    "Usage up after the field-force dashboard launch.",
    "Certification evidence pack in review.",
    "Contract agreed with consumers; build on track.",
    "Waiting on the upstream refresh before validation.",
    "Scope trimmed to the first two use cases.",
]
# Share of the products per profile, most mature first; retired and cancelled come from the least advanced.
SHARES = [("live", 18 / 51), ("cert", 6 / 51), ("build", 14 / 51)]


def _d(rng: random.Random, start: date, lo: int, hi: int) -> date:
    return start + timedelta(days=rng.randint(lo, hi))


def _real(inbox: Path) -> dict:
    """The real week, built from the inbox: products (URN, name, domain, platform reach) and GitHub milestones."""
    with tempfile.TemporaryDirectory() as tmp:
        res = run_build(inbox, WEEK, Path(tmp) / "out", Path(tmp) / "state", template_path=Path(tmp) / "none")
    if not res.built:
        raise RuntimeError("; ".join(i.message for i in res.check.blockers))
    return res.snapshot


def _profiles(ranked: list[dict], rng: random.Random) -> dict[str, str]:
    n = len(ranked)
    out: dict[str, str] = {}
    i = 0
    for name, share in SHARES:
        for p in ranked[i : i + round(share * n)]:
            out[p["urn"]] = name
        i += round(share * n)
    rest = ranked[i:]
    tail = ["retired", "cancelled", "inception", "inception", "inception"]
    for p, prof in zip(reversed(rest), tail):
        out[p["urn"]] = prof
    for p in rest:
        out.setdefault(p["urn"], "design")
    return out


def generate(inbox: Path, base: Path = BASE) -> None:
    out = base / "inbox"
    snap = _real(inbox)
    rng = random.Random(SEED)
    domain_name = {d["id"]: d["name"] for d in snap["domains"]}
    team = {p["urn"]: (re.match(r"nxd:dp-([a-z]+)-", p["urn"]) or [None, ""])[1] for p in snap["products"]}
    first_prod: dict[str, date] = {}
    for m in snap.get("delivery", {}).get("milestones", []):
        if m["env"] == "iac-apply-p" and m.get("urn"):
            first_prod[m["urn"]] = min(first_prod.get(m["urn"], date.max), date.fromisoformat(m["at"]))

    def reach(p: dict) -> int:
        g = p.get("github")
        return REACH.get(g.get("reached"), 1) if g else 0

    jitter = {p["urn"]: rng.random() for p in snap["products"]}
    ranked = sorted(snap["products"], key=lambda p: (-reach(p), team[p["urn"]] != "ops", jitter[p["urn"]]))
    profile = _profiles(ranked, rng)
    # Live products whose real first production deployment is in this quarter were certified this quarter; two more
    # live products are, so the quarter has deliveries to show; one live product is in a revision (G5).
    live = [p["urn"] for p in ranked if profile[p["urn"]] == "live"]
    qtd = [u for u in live if first_prod.get(u, date.min) >= QUARTER_START]
    qtd += [u for u in live if u not in qtd and u not in first_prod][: max(0, 4 - len(qtd))]
    for u in qtd:
        profile[u] = "certified_qtd"
    revision = next((u for u in reversed(live) if profile[u] == "live"), None)
    if revision:
        profile[revision] = "revision"

    rows, gates = [], []
    for p in ranked:
        urn, prof = p["urn"], profile[p["urn"]]
        rec = {"urn": urn, "name": p["name"], "domain": domain_name.get(p["domain"], "Unknown"), "dpo": rng.choice(OWNERS), "reviewed_on": (AS_OF - timedelta(days=rng.randint(0, 9))).isoformat()}
        g: list[tuple[str, date, str]] = []
        if prof in ("live", "certified_qtd", "revision", "retired"):
            if prof == "certified_qtd":
                g4 = first_prod.get(urn) or _d(rng, QUARTER_START, 5, 35)
            else:
                g4 = first_prod.get(urn) if urn in first_prod and first_prod[urn] < QUARTER_START else _d(rng, date(2026, 4, 20), 0, 150)
            g3 = g4 - timedelta(days=rng.randint(25, 55))
            g2 = g3 - timedelta(days=rng.randint(35, 70))
            g1 = g2 - timedelta(days=rng.randint(30, 60))
            g = [("G1", g1, ""), ("G2", g2, ""), ("G3", g3, ""), ("G4", g4, "")]
            rec["planned_ga_date"] = g4.isoformat()
            rec["named_consumers"] = rng.randint(1, 6)
            rec["active_users_30d"] = int(8 + 172 * rng.random() ** 2)
            rec["first_consumer_date"] = min(_d(rng, g4, 5, 40), AS_OF).isoformat()
            if prof == "revision":
                g.append(("G5", min(_d(rng, g4, 20, 50), AS_OF - timedelta(days=5)), "scope change"))
                rec["planned_next_gate_date"] = _d(rng, AS_OF, 20, 50).isoformat()
            if prof == "retired":
                g = [(gate, when - timedelta(days=200), path) for gate, when, path in g]
                g.append(("G6", g[-1][1] + timedelta(days=rng.randint(60, 120)), ""))
                rec.pop("active_users_30d")
                rec["first_consumer_date"] = (g[3][1] + timedelta(days=10)).isoformat()
        elif prof in ("cert", "build", "design"):
            g1 = _d(rng, date(2026, 3, 1), 0, 150)
            g = [("G1", g1, "")]
            if prof in ("cert", "build"):
                g.append(("G2", min(_d(rng, g1, 30, 60), AS_OF - timedelta(days=20)), ""))
            if prof == "cert":
                g.append(("G3", min(_d(rng, g[-1][1], 30, 60), AS_OF - timedelta(days=5)), ""))
                ga = _d(rng, AS_OF, 7, (QUARTER_END - AS_OF).days)
                rec["planned_next_gate_date"] = ga.isoformat()
                rec["named_consumers"] = rng.randint(1, 3)
            else:
                ga = _d(rng, date(2027, 1, 10), 0, 120)
                rec["planned_next_gate_date"] = _d(rng, AS_OF, 10, 60).isoformat()
                rec["named_consumers"] = rng.randint(0, 2)
            rec["planned_ga_date"] = ga.isoformat()
        elif prof == "cancelled":
            g1 = date(2026, 3, 2) + timedelta(days=rng.randint(0, 20))
            g = [("G1", g1, ""), ("G2", g1 + timedelta(days=45), "")]
            rec["cancelled_on"] = (g1 + timedelta(days=120)).isoformat()
        else:  # inception: registered, nothing yet, never reviewed
            rec.pop("reviewed_on")
        for gate, when, path in sorted(g, key=lambda x: x[1]):
            gates.append({"urn": urn, "gate": gate, "date_passed": when.isoformat(), "g5_path": path, "evidence_url": f"https://evidence.example/{urn[4:]}/{gate}"})
        rec["_profile"] = prof
        rows.append(rec)

    by = {r["urn"]: r for r in rows}

    def pick(prof: str, k: int, exclude: set[str]) -> list[str]:
        pool = [r["urn"] for r in rows if r["_profile"] == prof and r["urn"] not in exclude]
        return rng.sample(pool, min(k, len(pool)))

    # Few flags, so the story stays on delivery and use: one each of overdue, slipping, no owner, not updated, unused x2.
    used: set[str] = set()
    for urn in pick("build", 1, used):
        by[urn]["planned_next_gate_date"] = (AS_OF - timedelta(days=rng.randint(20, 30))).isoformat()  # OVERDUE
        used.add(urn)
    slipping = pick("cert", 1, used)
    for urn in slipping:
        by[urn]["planned_ga_date"] = date(2027, 1, 22).isoformat()  # slips out of the quarter (history weeks had it earlier)
        by[urn]["planned_next_gate_date"] = by[urn]["planned_ga_date"]
        used.add(urn)
    for urn in pick("design", 1, used):
        by[urn].pop("dpo")  # NO_DPO
        used.add(urn)
    for urn in pick("build", 1, used):
        by[urn]["reviewed_on"] = (AS_OF - timedelta(days=rng.randint(20, 35))).isoformat()  # NOT_UPDATED
        used.add(urn)
    old_live = [r["urn"] for r in rows if r["_profile"] == "live" and r["urn"] not in first_prod and r["urn"] not in used]
    unused = [u for u in old_live if (AS_OF - date.fromisoformat(by[u]["planned_ga_date"])).days >= 60][:2]
    for urn in unused:  # UNUSED: live 60+ days, no users, no consuming product
        by[urn]["active_users_30d"] = 0
        by[urn]["named_consumers"] = 0
        by[urn].pop("first_consumer_date", None)
        used.add(urn)

    # Consumption between products: live source systems feed the team products of their domain (or any domain).
    feeders: dict[str, list[str]] = {}
    for r in rows:
        if team[r["urn"]] == "ops" and r["_profile"] in ("live", "certified_qtd", "revision") and r["urn"] not in unused:
            feeders.setdefault(r["domain"], []).append(r["urn"])
    every = [u for v in feeders.values() for u in v]
    for r in rows:
        if team[r["urn"]] == "ops" or r["_profile"] in ("inception", "cancelled", "retired"):
            continue
        pool = feeders.get(r["domain"]) or every
        if pool:
            r["input_products"] = ";".join(rng.sample(pool, min(len(pool), rng.randint(1, 2))))
    for r in rng.sample(rows, 8):
        if r["_profile"] not in ("inception", "cancelled", "retired"):
            r["dpo_comment"] = rng.choice(COMMENTS)

    # Targets: past quarters near what was certified; this quarter set so that one domain falls behind.
    domains = sorted({r["domain"] for r in rows} - {"Unknown"})
    first_g4 = {e["urn"]: date.fromisoformat(e["date_passed"]) for e in gates if e["gate"] == "G4"}
    dom_of = {r["urn"]: r["domain"] for r in rows}
    behind = set(rng.sample(domains, 1))
    targets = []
    quarters = [(date(2026, 1, 1), date(2026, 3, 31)), (date(2026, 4, 1), date(2026, 6, 30)), (date(2026, 7, 1), date(2026, 9, 30)), (QUARTER_START, QUARTER_END)]
    for q, (start, end) in enumerate(quarters, start=1):
        for dom in domains:
            done = sum(1 for u, d in first_g4.items() if dom_of[u] == dom and start <= d <= end)
            if q < 4:
                t = max(0, done + rng.choice([-1, 0, 0, 1]))
            else:
                t = done + sum(1 for r in rows if r["domain"] == dom and _forecast(r, end, AS_OF)) + (1 if dom in behind else 0)
            targets.append({"domain": dom, "quarter": f"2026-Q{q}", "certification_target": t})
    capacity = [{"domain": dom, "week": WEEK, "onboarded": 3 + 2 * n, "enrolled": 2 + n, "qualified": 1 + n // 2} for dom in domains for n in [sum(1 for r in rows if r["domain"] == dom)]]

    # Written in place (files overwritten, folders kept): a sync client such as OneDrive can hold a folder open.
    out.mkdir(parents=True, exist_ok=True)
    for part in ("github", "nextdata", "validation"):
        if (inbox / part).is_dir():
            shutil.copytree(inbox / part, out / part, dirs_exist_ok=True)
    if (inbox / "crosswalk.csv").exists():
        shutil.copy(inbox / "crosswalk.csv", out / "crosswalk.csv")
    _write(out / "products.csv", SPECS["products"].columns, rows)
    _write(out / "gate_events.csv", SPECS["gate_events"].columns, sorted(gates, key=lambda e: (e["urn"], e["date_passed"])))
    _write(out / "targets.csv", SPECS["targets"].columns, targets)
    _write(out / "capacity.csv", SPECS["capacity"].columns, capacity)
    (out / "slipping.txt").write_text("\n".join(slipping) + "\n", encoding="utf-8")
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["_profile"]] = counts.get(r["_profile"], 0) + 1
    print(f"wrote {out}: {len(rows)} products {counts}, {len(gates)} gate events")


def build_scenario(work: Path, base: Path = BASE, template_path: Path | None = None):
    """In the empty folder work: build and approve weeks 44 and 45 of the scenario inbox, then build week 46 with
    the notice. Returns the week-46 BuildResult; its pack is in work/out/2026-W46/."""
    if not (base / "inbox").exists():
        raise SystemExit(f"No scenario inbox at {base / 'inbox'}; run `python scripts/make_scenario.py generate --inbox inbox` first.")
    return build_weeks(work, template_path=template_path, inbox_dir=base / "inbox", week_id=WEEK, history=HISTORY, notice=NOTICE)


def build() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        build_scenario(Path(tmp))
        DEMO.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(Path(tmp) / "out" / WEEK / "index.html", DEMO)
        shutil.copy(Path(tmp) / "out" / WEEK / "snapshot.json", DEMO.with_name("scenario-snapshot.json"))
    print(f"wrote {DEMO}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["generate", "build"])
    ap.add_argument("--inbox", type=Path, default=ROOT / "inbox")
    args = ap.parse_args()
    generate(args.inbox) if args.command == "generate" else build()


if __name__ == "__main__":
    main()
