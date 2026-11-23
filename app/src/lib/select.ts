/* Pure selectors over the snapshot. The UI never computes a metric; it only looks values up. */

import type { Delivery, DeliveryScope, DomainInfo, FlagDefinition, MetricDefinition, MetricValue, ProductRow, ReportingItem, Snapshot } from '@/types/snapshot';
import { CONFIDENTIALITY, TYPE, classKind, classLabel, matchesClass } from '@/lib/classification';
import { SIGNALS, STAGES, type Stage } from '@/lib/theme';
import { healthOf } from '@/lib/quarter';
import { failingProducts, platformStage, platformStages, sameMode } from '@/lib/platform';

export const ORG = 'org';

export function metricDef(s: Snapshot, id: string): MetricDefinition | undefined {
  return s.registry.metrics.find((m) => m.id === id);
}

export function metricValue(s: Snapshot, id: string, scope: string): MetricValue | undefined {
  return s.metrics.find((m) => m.id === id && m.scope === scope);
}

/** Data coverage for one kind of input in one scope; undefined when the snapshot has none (its source is absent). */
export function reportingItem(s: Snapshot, kind: string, scope: string): ReportingItem | undefined {
  return s.reporting?.find((r) => r.kind === kind && r.scope === scope);
}

/** The coverage behind a metric, only when it is incomplete. */
export function metricCoverage(s: Snapshot, id: string, scope: string): ReportingItem | undefined {
  const kind = metricDef(s, id)?.coverage;
  const r = kind ? reportingItem(s, kind, scope) : undefined;
  return r && r.of > 0 && r.have < r.of ? r : undefined;
}

export const COVERAGE: Record<string, { label: string; of: string; missing: string }> = {
  gates: { label: 'Gate dates', of: 'active products', missing: 'Products without gate dates' },
  plans: { label: 'Planned GA dates', of: 'products not yet certified', missing: 'Products without a planned GA date' },
  reviewed: { label: 'Reviewed by their owner', of: 'active products', missing: 'Products never reviewed by their owner' },
  dpo: { label: 'Owner named', of: 'active products', missing: 'Products without an owner' },
  usage: { label: 'Usage figures', of: 'live products', missing: 'Live products without a usage figure' },
  consumers: { label: 'First consumer dates', of: 'live products', missing: 'Live products without a first consumer date' },
  validation: { label: 'Validation score', of: 'active products', missing: 'Products without a validation score' },
  nextdata: { label: 'Found in NextData', of: 'active products', missing: 'Products not found in NextData' },
  github: { label: 'GitHub repository', of: 'active products', missing: 'Products without a GitHub repository' },
};

export function domainById(s: Snapshot, id: string): DomainInfo | undefined {
  return s.domains.find((d) => d.id === id);
}

export function domainName(s: Snapshot, id: string): string {
  return domainById(s, id)?.name ?? id;
}

/** The Unknown domain: products and repositories no rule placed in a business domain. */
export const isUnknownDomain = (d: DomainInfo) => d.id === 'unknown' || d.area === 'Unassigned';

/** A domain's name for filters and scope labels; Unknown says what it means. */
export function domainLabel(s: Snapshot, id: string): string {
  const d = domainById(s, id);
  if (!d) return id;
  return isUnknownDomain(d) ? `${d.name} (no domain assigned)` : d.name;
}

export interface DomainOption {
  id: string;
  label: string;
  products: number;
  /** Counted repositories in the GitHub extract; undefined when the week has no domain split. */
  repos?: number;
}

/** The domains the global filter offers, in display order: every domain with a product or a counted repository,
    and Unknown always, so how much is unassigned is one click away. */
export function domainOptions(s: Snapshot): DomainOption[] {
  const split = !!s.delivery?.byDomain;
  const repos = (id: string) => (split ? (s.delivery!.repos.filter((r) => !r.excluded && r.domain === id).length) : undefined);
  return s.domains
    .map((d) => ({ id: d.id, label: domainLabel(s, d.id), products: s.products.filter((p) => p.domain === d.id).length, repos: repos(d.id), unknown: isUnknownDomain(d) }))
    .filter((o) => o.products > 0 || (o.repos ?? 0) > 0 || o.unknown)
    .map(({ unknown: _, ...o }) => o);
}

/** Delivery for one domain: its totals, environments, weeks and teams (Delivery.byDomain; zero when it has no
    counted repository), and the organisation lists cut to its repositories. Without a domain split (weeks built
    before 2026-11-20) the organisation's delivery is kept; the views say so. */
export function domainDelivery(d: Delivery, id: string): Delivery {
  if (!d.byDomain) return d;
  const zero: DeliveryScope = {
    totals: { repos: 0, active30d: 0, deploys30d: 0, failed30d: 0, prodAttempts30d: 0, prodFailed30d: 0, reachedProd: 0, notInRegister: 0, brokenNow: 0, pathEnvs: 0, bypass30d: 0, prodCommits30d: 0, recoverySamples: 0, onboarded: 0, succeeded30d: 0 },
    envs: d.envs.map((e) => ({ ...e, repos: 0, deploys30d: 0, failed30d: 0 })),
    // Every count zeroed, the 1.4b step split too (kept absent for a week built before it, so the view falls back).
    weekly: d.weekly.map((w) => ({
      ...w,
      deploys: 0,
      failed: 0,
      prodSuccess: 0,
      firstDeploys: 0,
      succeeded: 0,
      ...(w.byStep ? { byStep: Object.fromEntries(Object.keys(w.byStep).map((k) => [k, 0])) } : {}),
      ...(w.succeededOther !== undefined ? { succeededOther: 0 } : {}),
    })),
    teams: [],
  };
  const scope = d.byDomain[id] ?? zero;
  const domainOf = new Map(d.repos.map((r) => [r.name, r.domain]));
  const mine = (x: { repo: string }) => domainOf.get(x.repo) === id;
  return {
    ...d,
    ...scope,
    repos: d.repos.filter((r) => r.domain === id),
    broken: d.broken.filter(mine),
    bypass: d.bypass.filter(mine),
    milestones: d.milestones.filter(mine),
  };
}

/** The snapshot as one domain sees it (the global domain filter): its products, its domain only, and every
    organisation figure (metrics, health, coverage, trend, weeks, delivery) replaced by that domain's. Views and
    selectors below read it without knowing it was filtered, as they do for a closed quarter. */
export function domainSnapshot(s: Snapshot, id: string): Snapshot {
  const scoped = <T extends { scope: string }>(xs: T[]): T[] => xs.filter((x) => x.scope === id).flatMap((x) => [x, { ...x, scope: ORG }]);
  return sameMode(
    {
      ...s,
      domains: s.domains.filter((d) => d.id === id),
      products: s.products.filter((p) => p.domain === id),
      metrics: scoped(s.metrics),
      reporting: s.reporting && scoped(s.reporting),
      health: s.health && scoped(s.health),
      trend: s.trend.filter((t) => t.domain === id),
      weekly: s.weekly?.map((w) => ({ ...w, certified: w.byDomain[id] ?? 0, byDomain: w.byDomain[id] ? { [id]: w.byDomain[id] } : {} })),
      quarters: s.quarters?.map((q) => ({ ...q, metrics: scoped(q.metrics) })),
      // Organisation-wide sentences; they would not hold for one domain.
      changes: [],
      delivery: s.delivery && domainDelivery(s.delivery, id),
    },
    s,
  );
}

export function flagDef(s: Snapshot, code: string): FlagDefinition | undefined {
  return s.registry.flags.find((f) => f.code === code);
}

export function productByUrn(s: Snapshot, urn: string): ProductRow | undefined {
  return s.products.find((p) => p.urn === urn);
}

export interface Area {
  name: string;
  domains: DomainInfo[];
}

/** Areas (Commercial, TechOps, R&D, G&A) in registry order, each with its domains that pass `keep`. Areas left
    with no domain are dropped, so an empty area never shows. */
export function areas(s: Snapshot, keep: (d: DomainInfo) => boolean = () => true): Area[] {
  const out: Area[] = [];
  for (const d of s.domains) {
    if (!keep(d)) continue;
    const area = d.area ?? 'Commercial';
    const a = out.find((x) => x.name === area);
    if (a) a.domains.push(d);
    else out.push({ name: area, domains: [d] });
  }
  return out;
}

/** Areas for display: an area that is just one domain of the same name (TechOps, R&D, G&A today) needs no
    heading of its own; those domains share one unlabelled group, each still a separate domain. */
export function displayAreas(s: Snapshot, keep: (d: DomainInfo) => boolean = () => true): Area[] {
  const out: Area[] = [];
  const solo: Area[] = [];
  for (const a of areas(s, keep)) (a.domains.length === 1 && a.domains[0].name === a.name ? solo : out).push(a);
  // Separate domains sharing a row; the empty name means "no heading", each cluster names itself.
  if (solo.length) out.push({ name: '', domains: solo.flatMap((a) => a.domains) });
  return out;
}

export const hasProducts = (s: Snapshot) => (d: DomainInfo) => s.products.some((p) => p.domain === d.id);

/** Domains worth a line in the quarter summary: with products, or with a target to meet. */
export const inPlay = (s: Snapshot) => (d: DomainInfo) => hasProducts(s)(d) || (healthOf(s, d.id)?.target ?? 0) > 0;

/** Domains behind this quarter (off track or at risk; below target once closed), most severe first. */
export function domainsNotOnTrack(s: Snapshot): { id: string; status: string }[] {
  const rank: Record<string, number> = { 'off-track': 0, 'below-target': 0, 'at-risk': 1 };
  return s.domains
    .map((d) => ({ id: d.id, status: healthOf(s, d.id)?.status ?? '' }))
    .filter((x) => x.status in rank)
    .sort((a, b) => rank[a.status] - rank[b.status]);
}

/** Products with at least one flag: most severe signal first, then most days overdue, then name. */
export function flaggedProducts(s: Snapshot, domain?: string): ProductRow[] {
  return s.products
    .filter((p) => p.flags.length > 0 && (!domain || p.domain === domain))
    .sort(
      (a, b) =>
        SIGNALS[b.signal].rank - SIGNALS[a.signal].rank ||
        (b.nextGate?.overdueDays ?? -999) - (a.nextGate?.overdueDays ?? -999) ||
        a.name.localeCompare(b.name),
    );
}

export interface Filter {
  products: ProductRow[];
  chips: { key: string; label: string }[];
  title: string;
}

/** Resolve #/products?… parameters into a product list. Every parameter narrows the list. */
export function filterProducts(s: Snapshot, params: URLSearchParams): Filter {
  let products = s.products;
  const chips: { key: string; label: string }[] = [];
  let title = 'All products';

  const metricId = params.get('metric');
  const scope = params.get('scope') ?? ORG;
  if (metricId) {
    const mv = metricValue(s, metricId, scope);
    const def = metricDef(s, metricId);
    const urns = new Set(mv?.urns ?? []);
    products = products.filter((p) => urns.has(p.urn));
    title = `${def?.label ?? metricId}${scope === ORG ? '' : `, ${domainName(s, scope)}`}`;
    chips.push({ key: 'metric', label: def?.shortLabel ?? metricId });
    if (scope !== ORG) chips.push({ key: 'scope', label: domainName(s, scope) });
  }
  // The global domain filter (d) or the older Products parameter (domain). On a filtered page the snapshot is
  // already one domain (domainSnapshot); this still names it in the title.
  const asked = params.get('d') || params.get('domain');
  const domain = asked && domainById(s, asked) ? asked : null; // an unknown domain is no filter, as in the Shell
  if (domain) {
    products = products.filter((p) => p.domain === domain);
    chips.push({ key: 'domain', label: domainLabel(s, domain) });
    if (!metricId) title = `${domainLabel(s, domain)} products`;
  }
  const status = params.get('status');
  if (status) {
    products = products.filter((p) => p.status === status);
    chips.push({ key: 'status', label: status });
    if (!metricId) title = `${status} products`;
  }
  const stage = params.get('stage') as Stage | null;
  if (stage && STAGES[stage]) {
    products = products.filter((p) => p.lifecycle === stage);
    chips.push({ key: 'stage', label: stage });
    if (!metricId && !status) title = `${stage} products`;
  }
  const pstage = params.get('pstage');
  const pst = pstage ? platformStages(s).find((x) => x.key === pstage) : undefined;
  if (pst) {
    products = products.filter((p) => platformStage(s, p).key === pst.key);
    chips.push({ key: 'pstage', label: pst.label });
    if (!metricId) title = pst.step < 0 ? 'Products not on GitHub' : pst.step === 0 ? 'Products never deployed successfully' : `Products that got as far as ${pst.label}`;
  }
  if (params.get('failing')) {
    const order = new Map(failingProducts(s).map((p, i) => [p.urn, i]));
    products = products.filter((p) => order.has(p.urn)).sort((a, b) => order.get(a.urn)! - order.get(b.urn)!);
    chips.push({ key: 'failing', label: 'Failing now' });
    if (!metricId) title = 'Products failing now';
  }
  const late = params.get('late');
  if (late) {
    const urns = new Set(healthOf(s, late)?.lateUrns ?? []);
    products = products.filter((p) => urns.has(p.urn));
    chips.push({ key: 'late', label: 'Late, could still go live this quarter' });
    if (late !== ORG) chips.push({ key: 'scope', label: domainName(s, late) });
    if (!metricId) title = `Late products${late === ORG ? '' : `, ${domainName(s, late)}`}`;
  }
  if (params.get('flagged')) {
    const order = new Map(flaggedProducts(s).map((p, i) => [p.urn, i]));
    products = products.filter((p) => order.has(p.urn)).sort((a, b) => order.get(a.urn)! - order.get(b.urn)!);
    chips.push({ key: 'flagged', label: 'Needs attention' });
    if (!metricId) title = 'Products needing attention';
  }
  const flag = params.get('flag');
  if (flag) {
    products = products.filter((p) => p.flags.some((f) => f.code === flag));
    chips.push({ key: 'flag', label: flagDef(s, flag)?.label ?? flag });
    if (!metricId) title = `${flagDef(s, flag)?.label ?? flag} products`;
  }
  const dpo = params.get('dpo');
  if (dpo) {
    products = products.filter((p) => p.dpo === dpo);
    chips.push({ key: 'dpo', label: dpo });
  }
  const missing = params.get('missing');
  if (missing && COVERAGE[missing]) {
    const urns = new Set(reportingItem(s, missing, 'org')?.missing ?? []);
    products = products.filter((p) => urns.has(p.urn));
    chips.push({ key: 'missing', label: COVERAGE[missing].missing });
    if (!metricId) title = COVERAGE[missing].missing;
  }
  // Classification from the repository's spec: product type (ptype) and data classification (conf); "none" = not linked.
  for (const [param, kind] of [['ptype', TYPE], ['conf', CONFIDENTIALITY]] as const) {
    const want = params.get(param);
    if (!want) continue;
    products = products.filter((p) => matchesClass(p.github?.classification ?? undefined, kind, want));
    const name = want === 'none' ? `No ${(classKind(s, kind)?.label ?? kind).toLowerCase()}` : classLabel(s, kind, want) ?? want;
    chips.push({ key: param, label: name });
    if (!metricId) title = want === 'none' ? `Products with no ${(classKind(s, kind)?.label ?? kind).toLowerCase()} in the spec` : kind === TYPE ? `${name} products` : `${name} products (${want})`;
  }
  const runtime = params.get('runtime');
  if (runtime) {
    products = products.filter((p) => (p.nextdata?.runtime ?? 'Not in NextData') === runtime);
    chips.push({ key: 'runtime', label: runtime });
    if (!metricId) title = runtime === 'Not deployed' || runtime === 'Not in NextData' ? `${runtime} products` : `Products ${runtime.toLowerCase()} in NextData`;
  }
  return { products, chips, title };
}

export const STATUS_ORDER: ProductRow['status'][] = ['In design', 'In build', 'In certification', 'Live', 'Live · in revision', 'Retired', 'Cancelled'];
