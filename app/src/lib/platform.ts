/* Platform facts per product, from the GitHub extract only (NextData is not connected, user decision 2026-12-01): how far a product has got on the promotion
   path (its platform stage) and what is failing now. Used in place of the governance-gate lifecycle while the
   register has no gate dates: the pipeline still computes the lifecycle, the app just does not show it. */

import type { ProductRow, Snapshot } from '@/types/snapshot';
import { C, type RingKind } from '@/lib/theme';

/* A derived view (one domain, a closed quarter) keeps the mode of the week it came from: a domain whose own
   products have no gate dates must not switch the page to platform mode. */
const MODE = new WeakMap<Snapshot, boolean>();

/** Gate-based views (quarter, lifecycle stages, flags, trend) show only once the register has gate dates. */
export const hasGates = (s: Snapshot): boolean => MODE.get(s) ?? s.products.some((p) => p.gates.length > 0);

/** Mark a view derived from `from` with the same mode, and return it. */
export function sameMode<T extends Snapshot>(view: T, from: Snapshot): T {
  if (view !== from) MODE.set(view, hasGates(from));
  return view;
}

export interface PathStep {
  id: string;
  label: string;
  prod: boolean;
}

const DEFAULT_PATH: PathStep[] = [
  { id: 'iac-apply-d', label: 'Dev', prod: false },
  { id: 'iac-apply-v', label: 'Validation', prod: false },
  { id: 'iac-apply-p', label: 'Production', prod: true },
];

/** The promotion path in order (registry/platform.yaml, via the Delivery section). */
export function promotionPath(s: Snapshot): PathStep[] {
  const path = s.delivery?.envs.filter((e) => e.path).map((e) => ({ id: e.id, label: e.label, prod: e.prod }));
  return path?.length ? path : DEFAULT_PATH;
}

export const envLabel = (s: Snapshot, id: string) => s.delivery?.envs.find((e) => e.id === id)?.label ?? id;

export interface PlatformStage {
  key: string; // 'none' | 'repository' | an environment id
  label: string;
  step: number; // -1 not on GitHub, 0 repository only, 1..steps the furthest environment reached
  steps: number;
  color: string;
  ring?: RingKind;
}

/* The lifecycle's green ramp (theme STAGES), brighter as the product gets closer to production. */
const RAMP = ['#52A077', '#5DB884', '#79D49B', '#A8F0BC'];
const NONE = { key: 'none', label: 'Not on GitHub', color: C.ink3, ring: 'thin' as RingKind };
const REPO = { key: 'repository', label: 'Not deployed yet', color: '#7F968B', ring: 'dotted' as RingKind };

/** Every platform stage in order: not on GitHub (only while some product has no repository: never once GitHub is
    the product list, so no empty "Not on GitHub" column), not deployed yet, then each step of the path. */
export function platformStages(s: Snapshot): PlatformStage[] {
  const path = promotionPath(s);
  const n = path.length;
  return [
    ...(s.products.some((p) => !p.github) ? [{ ...NONE, step: -1, steps: n }] : []),
    { ...REPO, step: 0, steps: n },
    ...path.map((e, i) => ({ key: e.id, label: e.label, step: i + 1, steps: n, color: RAMP[Math.round((i * (RAMP.length - 1)) / Math.max(1, n - 1))] })),
  ];
}

export function platformStage(s: Snapshot, p: ProductRow): PlatformStage {
  const all = platformStages(s);
  const n = promotionPath(s).length;
  if (!p.github) return { ...NONE, step: -1, steps: n };
  return all.find((st) => st.key === p.github!.reached) ?? all.find((st) => st.key === REPO.key)!;
}

/** Why a product is failing now, from GitHub: one reason per environment whose latest deployment failed. */
export function failingReasons(s: Snapshot, p: ProductRow): string[] {
  return (p.github?.failingNow ?? []).map((e) => `Latest ${envLabel(s, e)} deployment failed`);
}

/** Products failing now, the furthest along the path first (a broken production hurts most). */
export function failingProducts(s: Snapshot, domain?: string): ProductRow[] {
  return s.products
    .filter((p) => (!domain || p.domain === domain) && failingReasons(s, p).length > 0)
    .sort((a, b) => platformStage(s, b).step - platformStage(s, a).step || failingReasons(s, b).length - failingReasons(s, a).length || a.name.localeCompare(b.name));
}

export interface Milestone {
  repo: string;
  env: string;
  at: string;
  product?: ProductRow;
  stage: PlatformStage;
}

/** Repositories that got further along the path: their first success in a step after the first (validation,
    production), newest first. A domain keeps the milestones of its register products. */
export function pathMilestones(s: Snapshot, domain?: string): Milestone[] {
  const first = promotionPath(s)[0]?.id;
  const stages = platformStages(s);
  const byUrn = new Map(s.products.map((p) => [p.urn, p]));
  return (s.delivery?.milestones ?? [])
    .filter((m) => m.env !== first)
    .map((m) => ({ repo: m.repo, env: m.env, at: m.at, product: m.urn ? byUrn.get(m.urn) : undefined, stage: stages.find((st) => st.key === m.env)! }))
    .filter((m) => m.stage && (!domain || m.product?.domain === domain));
}

export interface EnvWindow {
  id: string;
  label: string;
  ok: number;
  failed: number;
}

/** A product's deployments in the window, per step of the promotion path (Dev, Validation, Production), from the
    Delivery row of its repository: succeeded and failed counts, never a share, so 1 of 2 never reads "50%". Steps
    with no deployment in the window are left out; an empty list means none. */
export function envWindow(s: Snapshot, p: ProductRow): EnvWindow[] {
  const repo = p.github?.repo;
  const row = repo ? s.delivery?.repos?.find((r) => r.name === repo) : undefined;
  if (!row) return [];
  return promotionPath(s)
    .map((step) => {
      const e = row.envs.find((x) => x.env === step.id);
      return { id: step.id, label: step.label, ok: e ? e.deploys30d - e.failed30d : 0, failed: e ? e.failed30d : 0 };
    })
    .filter((e) => e.ok + e.failed > 0);
}
