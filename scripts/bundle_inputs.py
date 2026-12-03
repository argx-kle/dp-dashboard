"""Zip the inputs that are not on GitHub, for the automatic refresh (.github/workflows/refresh.yml).

    python scripts/bundle_inputs.py [--inbox inbox] [--state state] [--out inputs.zip]

The zip holds inbox/crosswalk.csv, inbox/validation/ and, with --state, the approved snapshots of
state/. Never inbox/github/ (the refresh reads that from GitHub itself) and never a register or a backup file.
Upload it to a private place the platform team provides and give the workflow a short-lived link as the secret
DP_INPUTS_URL. The zip holds real product names: keep it out of git, mail and chat.
"""

from __future__ import annotations

import argparse
import zipfile
from pathlib import Path

WANTED = ("crosswalk.csv", "validation")  # no nextdata: not connected (user decision 2026-12-01)


def bundle(inbox: Path, state: Path | None, out: Path) -> list[str]:
    names: list[str] = []
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in WANTED:
            path = inbox / name
            files = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file()) if path.is_dir() else []
            for f in files:
                z.write(f, Path("inbox") / f.relative_to(inbox))
                names.append(str(Path("inbox") / f.relative_to(inbox)))
        if state is not None and state.is_dir():
            for f in sorted(p for p in state.rglob("*") if p.is_file()):
                z.write(f, Path("state") / f.relative_to(state))
                names.append(str(Path("state") / f.relative_to(state)))
    return names


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--inbox", type=Path, default=Path("inbox"))
    ap.add_argument("--state", type=Path, default=None, help="also include the approved snapshots of this folder")
    ap.add_argument("--out", type=Path, default=Path("inputs.zip"))
    a = ap.parse_args()
    names = bundle(a.inbox, a.state, a.out)
    if not any(n.endswith("crosswalk.csv") for n in names):
        print("warning: no crosswalk.csv in the inbox: the domain decisions would be missing")
    print(f"{a.out}: {len(names)} files")
    for n in names:
        print("  ", n)


if __name__ == "__main__":
    main()
