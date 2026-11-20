# ADR-001: App stack, animation library and size budget

Date: 2026-10-05 · Status: accepted · Decided by: product owner (@K) with A1

## Context

The engineering plan (section 11) names React, TypeScript, Vite with a single-file plugin, TanStack Table and "Recharts or Tremor", with a template budget of 400 KB and a 2-second open time. The product owner asked for UI built from react-bits components (MIT + Commons Clause), chosen for a restrained executive look.

Measured with esbuild (minified, uncompressed, which is what a `file://` open pays):

| Layer | KB |
| --- | --- |
| React + ReactDOM 19 | 217 |
| motion (tree-shaken subset used by react-bits) | 144 |
| Recharts, one composed chart | 411 |
| TanStack Table | 60 |
| gsap | 69 |

React alone is more than half of the 400 KB figure, which was set before anything was measured.

## Decision

1. Stack: React 19, TypeScript, Vite 6 + `vite-plugin-singlefile`, Tailwind 4 (build-time only), `motion` as the single animation runtime. No gsap, no react-router (a small hash router instead, about 70 lines). TanStack Table was dropped on 2026-10-07 for a small in-house table (`app/src/lib/table.ts`), saving about 60 KB.
2. Charts are hand-written SVG components animated with `motion`. Recharts is not used.
3. react-bits components are vendored into `app/src/components/reactbits/` with attribution, restyled with brand tokens. Used: CountUp, Stepper, GlareHover (SpotlightCard and GooeyNav were removed on 2026-10-06, see ADR-002; AnimatedList on 2026-11-03, unused since ADR-003). No background effects.
4. Budget (720 KiB since 2026-11-20, see the revision below): template HTML ≤ 640 KB before snapshot injection (raised from 600 KB on 2026-10-07 by the product owner, for the grouped domain table, rather than trimming code). The hard rule stays the 2-second open from `file://` on a standard laptop, measured by the end-to-end suite.
5. All motion respects `prefers-reduced-motion` and is disabled in print.

## Revision 2026-11-20: 720 KiB for Phase 1

Decided by the product owner (user's choice) through the agent team (`docs/agent-team.md`, item 0). The template was
653,981 B of 655,360 B with Phase 1 (domain filter, tabs, ownership, hive map, interaction map, banner) still to come.

- Budget: template HTML ≤ 720 KiB (`SIZE_BUDGET` in `tests/e2e/test_dashboard.py`; units are KiB from now on).
- Inria Serif italic is embedded as a subset of the characters it sets ("Delivery"): 22,016 → 3,272 B
  (`scripts/subset_fonts.py`, full font in `app/src/assets/fonts/source/`, guarded by `tests/acceptance/test_fonts.py`).
- Governance: every Phase 1 item reports its template delta in its test result. If the running total would pass 720 KiB,
  an item is deferred instead of raising the budget again. Next fallbacks, in order: `LazyMotion` + `domAnimation`
  (about −47 KB, needs the two `layoutId` pills as CSS transitions), a tighter Instrument Sans subset (about −10 KB,
  glyph audit first).
- Open time: the end-to-end suite times the golden week and the showcase pack (60 products, every source), both < 2 s
  from `file://`. Platform & Release times the showcase pack at 4x CPU throttling and through the CDP app once per phase
  and records it below.

Layers on 2026-11-20 (minified, uncompressed):

| Layer | KB |
| --- | --- |
| React + ReactDOM + scheduler | 217 |
| motion (motion-dom, framer-motion, motion-utils) | 127 |
| App code (`app/src`) | 192 |
| CSS without fonts | 36 |
| Fonts, base64 (Instrument Sans 44, Inria Serif 29 before the subset) | 73 |
| Wordmark | 8 |

Open time, 2026-11-20, local `file://`: real week 2026-W46 (1.23 MB pack) 0.30–0.35 s, showcase (1.36 MB) 0.29–0.30 s;
at 4x CPU throttling 1.35–1.72 s and 1.51–1.82 s. Through the CDP app: not yet timed.

Dissent recorded (Critic): open time and size are proven only for local `file://` opens and packs up to 1.36 MB, while
Phase 1 will ship packs of about 1.45 MB or more that executives open through the CDP app.

## Consequences

- One runtime animation dependency (motion), approved here as required by the plan's guardrails.
- The quarterly chart is ~3 KB of our own code instead of 411 KB; it needs its own tests.
- react-bits updates are manual copies; the vendored file header records the source version.
- The Commons Clause forbids reselling the components themselves, not using them in this app.
