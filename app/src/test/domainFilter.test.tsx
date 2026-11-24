/* Roadmap 1.1: the global domain filter. d=<domain id> in the URL, carried by every href builder; one selector
   (domainSnapshot) cuts every filtered view; a labelled picker and a "Showing" chip in the header. Fixtures: the
   made-up golden snapshot (gates), the GitHub golden snapshot (gates, with Delivery.byDomain) and the same with the
   gate dates removed (platform mode). */

import { afterEach, describe, expect, it } from 'vitest';
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { SnapshotContext } from '@/lib/context';
import { FocusProvider } from '@/lib/focus';
import { Shell } from '@/App';
import { domainParam, href, parseHash, withDomain } from '@/lib/router';
import { domainDelivery, domainLabel, domainOptions, domainSnapshot, filterProducts, metricValue, ORG } from '@/lib/select';
import { hasGates } from '@/lib/platform';
import { healthOf, quarterSnapshot } from '@/lib/quarter';
import golden from '../../../tests/fixtures/golden/2026-W41.json';
import githubGolden from '../../../tests/fixtures/golden/github-2026-W41.json';
import type { Delivery, Snapshot } from '@/types/snapshot';

const s = golden as unknown as Snapshot;
const gs = githubGolden as unknown as Snapshot;
const ng = { ...gs, products: gs.products.map((p) => ({ ...p, gates: [] })) } as Snapshot;
/** A week built before 2026-11-20: no domain split in Delivery. */
const old = { ...gs, delivery: { ...gs.delivery!, byDomain: undefined } } as Snapshot;

afterEach(() => {
  cleanup();
  window.location.hash = '';
});

const at = (hash: string) => {
  window.location.hash = hash;
};

describe('router: d is carried by every href builder', () => {
  it('adds nothing when no domain is selected', () => {
    at('#/');
    expect(href.exec()).toBe('#/');
    expect(href.products({ stage: 'Live' })).toBe('#/products?stage=Live');
    expect(href.delivery()).toBe('#/delivery');
  });
  it('carries the current domain into every view', () => {
    at('#/delivery?d=hcp&team=ops');
    expect(href.exec()).toBe('#/?d=hcp');
    expect(href.exec('2026-Q3')).toBe('#/?d=hcp&q=2026-Q3');
    expect(href.products()).toBe('#/products?d=hcp');
    expect(href.products({ metric: 'certified_qtd', scope: ORG })).toBe('#/products?d=hcp&metric=certified_qtd&scope=org');
    expect(href.product('urn:dp:com:x')).toBe('#/products/urn%3Adp%3Acom%3Ax?d=hcp');
    expect(href.definitions()).toBe('#/definitions?d=hcp');
    expect(href.delivery({ env: 'iac-apply-p' })).toBe('#/delivery?d=hcp&env=iac-apply-p');
    // 1.2: a domain's deep dive is the path; the filter is carried as it is, never moved.
    expect(href.domain('patient')).toBe('#/domains/patient?d=hcp');
    expect(href.domains()).toBe('#/domains?d=hcp');
    for (const h of [href.exec(), href.products(), href.product('x'), href.definitions(), href.delivery()]) expect(parseHash(h).params.get('d')).toBe('hcp');
  });
  it('lets a link set or clear the domain; the older domain parameter sets d', () => {
    at('#/?d=hcp');
    expect(href.products({ domain: 'patient', stage: 'Live' })).toBe('#/products?d=patient&stage=Live');
    expect(href.products({ d: 'patient' })).toBe('#/products?d=patient');
    expect(href.products({ domain: '' })).toBe('#/products');
    expect(href.products({ domain: undefined })).toBe('#/products?d=hcp');
    at('#/');
    expect(href.domain('patient')).toBe('#/domains/patient');
  });
  it('reads d, or domain on older Products links', () => {
    expect(domainParam(new URLSearchParams('d=hcp'))).toBe('hcp');
    expect(domainParam(new URLSearchParams('domain=hcp'))).toBe('hcp');
    expect(domainParam(new URLSearchParams('d=hcp&domain=patient'))).toBe('hcp');
    expect(domainParam(new URLSearchParams('q=2026-Q3'))).toBeUndefined();
  });
  it('sets and clears the domain of any address, keeping its other parameters', () => {
    expect(withDomain('#/?q=2026-Q3', 'hcp')).toBe('#/?d=hcp&q=2026-Q3');
    expect(withDomain('#/products?domain=hcp&stage=Live', 'patient')).toBe('#/products?d=patient&stage=Live');
    expect(withDomain('#/delivery?d=hcp&team=ops', '')).toBe('#/delivery?team=ops');
    expect(withDomain('', 'hcp')).toBe('#/?d=hcp');
  });
  it('names the Products search s, so q stays the quarter', () => {
    at('#/');
    expect(href.products({ s: 'insights' })).toBe('#/products?s=insights');
  });
});

describe('select: one domain', () => {
  it('keeps the products of the domain only and replaces every organisation figure by the domain', () => {
    const v = domainSnapshot(s, 'hcp');
    expect(v.products.length).toBe(s.products.filter((p) => p.domain === 'hcp').length);
    expect(v.products.every((p) => p.domain === 'hcp')).toBe(true);
    expect(v.domains.map((d) => d.id)).toEqual(['hcp']);
    for (const id of ['certified_qtd', 'cycle_time_g1_g4', 'live_count']) {
      expect(metricValue(v, id, ORG)).toEqual({ ...metricValue(s, id, 'hcp'), scope: ORG });
      expect(metricValue(v, id, 'hcp')).toEqual(metricValue(s, id, 'hcp'));
    }
    expect(healthOf(v, ORG)).toEqual({ ...healthOf(s, 'hcp'), scope: ORG });
    expect(v.trend.every((t) => t.domain === 'hcp')).toBe(true);
    expect(v.weekly!.map((w) => w.certified)).toEqual(s.weekly!.map((w) => w.byDomain.hcp ?? 0));
    expect(v.reporting!.filter((r) => r.scope === ORG).map((r) => r.have)).toEqual(s.reporting!.filter((r) => r.scope === 'hcp').map((r) => r.have));
  });
  it('keeps the mode of the week, even for a domain with no gate dates of its own', () => {
    const empty = domainSnapshot(s, 'unknown');
    expect(empty.products).toHaveLength(0);
    expect(hasGates(empty)).toBe(true);
    expect(hasGates(quarterSnapshot(empty, '2026-Q3'))).toBe(true);
    expect(hasGates(domainSnapshot(ng, 'hcp'))).toBe(false);
  });
  it('filters the products list the same way, titled by the domain', () => {
    const v = domainSnapshot(s, 'hcp');
    const f = filterProducts(v, new URLSearchParams('d=hcp'));
    expect(f.products).toHaveLength(5);
    expect(f.title).toBe('HCP products');
    const metric = filterProducts(v, new URLSearchParams('d=hcp&metric=certified_qtd&scope=org'));
    expect(metric.products.map((p) => p.urn).sort()).toEqual([...(metricValue(s, 'certified_qtd', 'hcp')!.urns ?? [])].sort());
  });
  it('cuts delivery to the domain: byDomain totals, its repositories and its lists', () => {
    const d = gs.delivery!;
    for (const id of Object.keys(d.byDomain!)) {
      const v = domainDelivery(d, id);
      expect(v.totals).toEqual(d.byDomain![id].totals);
      expect(v.weekly).toEqual(d.byDomain![id].weekly);
      expect(v.envs).toEqual(d.byDomain![id].envs);
      expect(v.teams).toEqual(d.byDomain![id].teams);
      const repos = new Set(d.repos.filter((r) => r.domain === id).map((r) => r.name));
      expect(v.repos.every((r) => r.domain === id)).toBe(true);
      for (const list of [v.broken, v.bypass, v.milestones]) expect(list.every((x) => repos.has(x.repo))).toBe(true);
    }
    // The integer totals of the domains add up to the organisation's.
    const sum = Object.values(d.byDomain!).reduce((a, x) => a + x.totals.repos, 0);
    expect(sum).toBe(d.totals.repos);
  });
  it('shows zero for a domain with no counted repository, and the organisation when the week has no split', () => {
    const z = domainDelivery(gs.delivery!, 'logistics');
    expect(z.totals.repos).toBe(0);
    expect(z.repos).toHaveLength(0);
    expect(z.envs.map((e) => e.id)).toEqual(gs.delivery!.envs.map((e) => e.id));
    expect(domainDelivery(old.delivery as Delivery, 'hcp')).toBe(old.delivery);
  });
  it('offers every domain with something in it, and Unknown with its meaning and counts', () => {
    const opts = domainOptions(gs);
    expect(opts.map((o) => o.id)).toEqual(['patient', 'hcp', 'market-access', 'revenue-vials', 'unknown']);
    const unknown = opts.find((o) => o.id === 'unknown')!;
    expect(unknown.label).toBe('Unknown (no domain assigned)');
    expect(unknown.products).toBe(1);
    expect(unknown.repos).toBe(gs.delivery!.repos.filter((r) => !r.excluded && r.domain === 'unknown').length);
    expect(domainLabel(gs, 'hcp')).toBe('HCP');
    // Gates golden: Unknown has nothing and is still offered; no repositories counted without a split.
    const g = domainOptions(s);
    expect(g.at(-1)).toMatchObject({ id: 'unknown', products: 0, repos: undefined });
  });
});

const shell = (hash: string, snap: Snapshot) => {
  window.location.hash = hash;
  return render(
    <SnapshotContext.Provider value={snap}>
      <FocusProvider>
        <Shell />
      </FocusProvider>
    </SnapshotContext.Provider>,
  );
};

const navigate = async (hash: string) => {
  await act(async () => {
    window.location.hash = hash;
    window.dispatchEvent(new HashChangeEvent('hashchange'));
  });
};

describe('picker and chip', () => {
  it('is a labelled select listing All domains and every domain, with no chip while nothing is selected', () => {
    shell('#/', gs);
    const picker = screen.getByLabelText('Domain') as HTMLSelectElement;
    expect(picker.tagName).toBe('SELECT');
    expect(picker.value).toBe('');
    const options = [...picker.options].map((o) => o.textContent);
    expect(options[0]).toBe('All domains');
    // One format every week, products only (repositories are a platform word).
    expect(options).toContain('Unknown (no domain assigned) · 1 product');
    expect(options).toContain('HCP · 2 products');
    expect(options.every((o) => !/repositor/.test(o!))).toBe(true);
    expect(screen.queryByTestId('domain-chip')).toBeNull();
    expect(screen.queryByTestId('scope-tag')).toBeNull();
  });
  it('choosing a domain puts it in the URL; the chip, the tabs and the headings follow', async () => {
    shell('#/', gs);
    fireEvent.change(screen.getByLabelText('Domain'), { target: { value: 'hcp' } });
    expect(window.location.hash).toBe('#/?d=hcp');
    await navigate(window.location.hash);
    expect(screen.getByTestId('domain-chip')).toHaveTextContent('Showing: HCP');
    expect((screen.getByLabelText('Domain') as HTMLSelectElement).value).toBe('hcp');
    expect(screen.getByTestId('domain-picker')).toHaveAccessibleName('Domain');
    for (const tab of ['exec', 'domains', 'products']) expect(parseHash(screen.getByTestId(`nav-${tab}`).getAttribute('href')!).params.get('d')).toBe('hcp');
    expect(screen.getAllByTestId('scope-tag').length).toBeGreaterThan(2);
    expect(screen.getAllByTestId('cluster-bubble')).toHaveLength(2);
    // The clear control goes back to every domain.
    const clear = screen.getByTestId('domain-clear');
    expect(clear).toHaveAccessibleName('Clear the domain filter, show all domains');
    expect(clear.getAttribute('href')).toBe('#/');
  });
  it('filters the products list, keeps the search in s and still reads an older q', async () => {
    shell('#/products?domain=hcp&q=master', gs);
    expect(screen.getByTestId('products-count')).toHaveAttribute('data-count', '1');
    expect(screen.getByTestId('domain-chip')).toHaveTextContent('Showing: HCP');
    expect(window.location.hash).toBe('#/products?d=hcp&s=master');
    expect(screen.queryByTestId('products-clear')).not.toBeNull(); // the search is a filter of its own
  });
  it('Delivery shows the byDomain totals and only the domain repositories', () => {
    shell('#/delivery?d=hcp', gs);
    const t = gs.delivery!.byDomain!.hcp.totals;
    expect(within(screen.getAllByTestId('del-teams')[0]).getByText(String(gs.delivery!.byDomain!.hcp.teams.length))).toBeTruthy();
    expect(within(screen.getByTestId('del-deploys')).getByText(String(t.succeeded30d))).toBeTruthy();
    expect(screen.getByTestId('del-repo-table')).toHaveAttribute('data-count', String(gs.delivery!.repos.filter((r) => r.domain === 'hcp' && !r.excluded).length));
    expect(screen.queryByTestId('scope-no-split')).toBeNull();
  });
  it('an older week without a domain split keeps the organisation delivery and says so', () => {
    shell('#/delivery?d=hcp', old);
    expect(within(screen.getByTestId('del-deploys')).getByText(String(old.delivery!.totals.succeeded30d))).toBeTruthy();
    expect(screen.getAllByTestId('scope-no-split')[0]).toHaveTextContent('All domains: domain split not available for this week');
  });
  it('works in platform mode', () => {
    shell('#/?d=hcp', ng);
    expect(screen.getByTestId('exec-view')).toHaveAttribute('data-mode', 'platform');
    expect(screen.getByTestId('key-onboarded')).toHaveAttribute('data-count', String(gs.delivery!.byDomain!.hcp.totals.onboarded));
    expect(screen.getAllByTestId('cluster-bubble')).toHaveLength(2);
  });
  it('a product outside the filter still opens, with a quiet note; Definitions are not filtered', async () => {
    shell('#/products/nxd%3Adp-patient-journey-insights?d=hcp', gs);
    expect(screen.getByTestId('product-view')).toBeTruthy();
    expect(screen.getByTestId('outside-domain')).toHaveTextContent('Outside the selected domain (HCP).');
    await navigate('#/products/nxd%3Adp-hcp-hcp-master?d=hcp');
    expect(screen.queryByTestId('outside-domain')).toBeNull();
    await navigate('#/definitions?d=hcp');
    expect(screen.getByTestId('definitions-view')).toBeTruthy();
    expect(screen.queryByTestId('scope-tag')).toBeNull();
  });
  it('names Unknown short on the chip and in full on the headings', () => {
    shell('#/?d=unknown', gs);
    expect(screen.getByTestId('domain-chip')).toHaveTextContent(/^Showing: Unknown$/);
    expect(screen.getAllByTestId('scope-tag')[0]).toHaveTextContent('Domain: Unknown (no domain assigned)');
  });
  it('says "no products yet" for a domain with repositories but no product', () => {
    const noProduct = { ...gs, products: gs.products.filter((p) => p.domain !== 'unknown') } as Snapshot;
    shell('#/', noProduct);
    expect([...(screen.getByLabelText('Domain') as HTMLSelectElement).options].map((o) => o.textContent)).toContain('Unknown (no domain assigned) · no products yet');
  });
  it('Successful deployments per week says whose repositories it counts', () => {
    shell('#/delivery?d=hcp', gs);
    expect(screen.getByTestId('del-weekly-scope')).toHaveTextContent('Counted HCP repositories; Dev, Validation and Production; failed and running deployments not counted.');
    expect(screen.getByRole('group', { name: 'Successful deployments per week in counted HCP repositories, by step' })).toBeTruthy();
    cleanup();
    shell('#/delivery?d=unknown', gs);
    expect(screen.getByTestId('del-weekly-scope')).toHaveTextContent('Counted repositories with no domain assigned');
    cleanup();
    shell('#/delivery?d=hcp', old);
    expect(screen.getByTestId('del-weekly-scope')).toHaveTextContent('All counted repositories; Dev, Validation and Production; failed and running deployments not counted.');
  });
  it('an empty filtered list keeps the domain and says so; an empty domain offers every domain', () => {
    shell('#/products?d=hcp&stage=Ideation', s);
    const keep = screen.getByRole('link', { name: 'Show all HCP products' });
    expect(keep.getAttribute('href')).toBe('#/products?d=hcp');
    cleanup();
    shell('#/products?d=unknown', s);
    expect(screen.getByRole('link', { name: 'Show all domains' }).getAttribute('href')).toBe('#/products');
  });
  it('ignores an unknown domain id', () => {
    shell('#/?d=nowhere', s);
    expect(screen.queryByTestId('domain-chip')).toBeNull();
    expect(href.products()).toBe('#/products'); // not carried on
    expect(screen.getAllByTestId('cluster-bubble')).toHaveLength(s.products.length);
  });
});
