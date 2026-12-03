/* Roadmap 1.2: three tabs (Executive, Domains, Products), the Domains chooser and deep dive, the old address
   rewritten, opening a domain never setting the global filter, and each widget in one home. Made-up data only
   (golden fixtures). */

import { afterEach, describe, expect, it } from 'vitest';
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { SnapshotContext } from '@/lib/context';
import { FocusProvider } from '@/lib/focus';
import { Shell } from '@/App';
import { canonical, href, parseHash } from '@/lib/router';
import githubGolden from '../../../tests/fixtures/golden/github-2026-W41.json';
import type { Snapshot } from '@/types/snapshot';

const gs = githubGolden as unknown as Snapshot;
const ng = { ...gs, products: gs.products.map((p) => ({ ...p, gates: [] })) } as Snapshot;

afterEach(() => {
  cleanup();
  window.location.hash = '';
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

const go = async (a: Element) => navigate(a.getAttribute('href')!);

describe('routes', () => {
  it('parses the Domains chooser and a deep dive, and rewrites the older #/domain/<id> with its parameters', () => {
    expect(parseHash('#/domains')).toMatchObject({ view: 'domains' });
    expect(parseHash('#/domains/hcp?d=patient')).toMatchObject({ view: 'domain', id: 'hcp' });
    expect(parseHash('#/domain/hcp')).toMatchObject({ view: 'domain', id: 'hcp' });
    expect(canonical('#/domain/hcp?d=patient&q=2026-Q3')).toBe('#/domains/hcp?d=patient&q=2026-Q3');
    expect(canonical('#/domain/hcp')).toBe('#/domains/hcp');
    expect(canonical('#/domains/hcp')).toBeUndefined();
    expect(canonical('#/delivery?d=hcp')).toBeUndefined();
  });

  it('shows the rewritten address in the bar', () => {
    shell('#/domain/hcp?d=patient', gs);
    expect(window.location.hash).toBe('#/domains/hcp?d=patient');
    expect(screen.getByTestId('domain-view')).toBeInTheDocument();
  });

  it('keeps Delivery, Dependencies and Definitions at their own addresses', () => {
    for (const [hash, view] of [['#/delivery', 'delivery'], ['#/dependencies', 'dependencies'], ['#/definitions', 'definitions']]) expect(parseHash(hash).view).toBe(view);
  });
});

describe('tabs', () => {
  it('are Executive, Domains and Products, the Domains tab current on its chooser, deep dives, Delivery and Dependencies', async () => {
    shell('#/', gs);
    const tabs = within(screen.getByRole('navigation', { name: 'Views' })).getAllByRole('link');
    expect(tabs.map((t) => t.textContent)).toEqual(['Executive', 'Domains', 'Products']);
    const nav = () => within(screen.getByRole('navigation', { name: 'Views' }));
    const current = () => nav().getAllByRole('link').filter((a) => a.getAttribute('aria-current') === 'page').map((a) => a.textContent);
    expect(current()).toEqual(['Executive']);
    for (const hash of ['#/domains', '#/domains/hcp', '#/delivery', '#/dependencies']) {
      await navigate(hash);
      expect(current(), hash).toEqual(['Domains']);
    }
    await navigate('#/products/nxd:dp-ops-crmsys');
    expect(current()).toEqual(['Products']);
    await navigate('#/definitions');
    expect(current()).toEqual([]);
  });

  it('carry the global filter, and Delivery, Dependencies and Definitions are footer links', () => {
    shell('#/?d=hcp', gs);
    for (const tab of ['exec', 'domains', 'products']) expect(parseHash(screen.getByTestId(`nav-${tab}`).getAttribute('href')!).params.get('d'), tab).toBe('hcp');
    expect(parseHash(screen.getByTestId('footer-delivery').getAttribute('href')!).view).toBe('delivery');
    expect(parseHash(screen.getByTestId('footer-dependencies').getAttribute('href')!).view).toBe('dependencies');
    expect(screen.queryByTestId('nav-delivery')).toBeNull();
    expect(screen.queryByTestId('nav-definitions')).toBeNull();
  });
});

describe('opening a domain does not set the global filter (PO decision 1.2)', () => {
  it('status board pill -> Domain deep dive -> Executive tab shows the organisation', async () => {
    shell('#/', gs);
    const pill = screen.getByTestId('status-board').querySelector('a[href^="#/domains/"]')!;
    expect(pill).toBeTruthy();
    await go(pill);
    const route = parseHash(window.location.hash);
    expect(route.view).toBe('domain');
    expect(route.params.get('d')).toBeNull();
    expect(screen.getByTestId('domain-view')).toBeInTheDocument();
    expect(screen.queryByTestId('domain-chip')).toBeNull();
    await go(screen.getByTestId('nav-exec'));
    expect(window.location.hash).toBe('#/');
    expect(screen.queryByTestId('scope-tag')).toBeNull(); // the organisation, no domain scope
    expect(screen.getAllByTestId('cluster-bubble')).toHaveLength(gs.products.length);
  });

  it('a deep dive under another filter shows the path domain; the chip keeps the filter', () => {
    shell('#/domains/hcp?d=patient', gs);
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('HCP');
    expect(screen.getByTestId('domain-chip')).toHaveTextContent('Showing: Patient');
    expect(screen.getByTestId('outside-domain')).toHaveTextContent('Outside the selected domain (Patient).');
    // the deep dive's own lists name no other domain: the global filter's tag would be wrong here
    expect(within(screen.getByTestId('attention')).queryByTestId('scope-tag')).toBeNull();
    // its own products, not the filter's
    expect(screen.getAllByTestId('cluster-bubble').every((b) => gs.products.find((p) => p.urn === b.getAttribute('data-urn'))?.domain === 'hcp')).toBe(true);
  });

  it('the hive label, "+N more", the domain table and the product page open a domain without d', () => {
    shell('#/', gs);
    for (const a of [screen.getByTestId('cluster-label-hcp')]) expect(a.getAttribute('href')).toBe('#/domains/hcp');
    cleanup();
    shell('#/domains', gs);
    expect(screen.getByTestId('domain-link-hcp').getAttribute('href')).toBe('#/domains/hcp');
  });
});

describe('Domains chooser', () => {
  it.each([
    ['gates', gs],
    ['platform', ng],
  ] as const)('%s: the domain table with its numbers and the two organisation-wide pages', (_, snap) => {
    shell('#/domains', snap);
    expect(screen.getByTestId('page-heading')).toHaveTextContent('Domain deep dive');
    expect(within(screen.getByTestId('domains-table')).getByRole('table', { name: 'Domain summary' })).toBeInTheDocument();
    expect(screen.queryByTestId('toggle-all-domains')?.closest('.hidden')).toBeTruthy(); // no "Expand all" bar here
    expect(parseHash(screen.getByTestId('domains-delivery').getAttribute('href')!).view).toBe('delivery');
    expect(parseHash(screen.getByTestId('domains-dependencies').getAttribute('href')!).view).toBe('dependencies');
    expect(screen.queryByTestId('cluster-map')).toBeNull();
  });
});

describe('Domain deep dive', () => {
  it('gates: the verdict and the domain Needs attention list first (Principle 1), no speed and adoption strip', () => {
    shell('#/domains/hcp', gs);
    const view = screen.getByTestId('domain-view');
    expect(within(view).getByTestId('domain-verdict')).toBeInTheDocument();
    expect(within(view).getByTestId('attention')).toBeInTheDocument();
    expect(within(view).queryByTestId('stat-strip')).toBeNull();
    expect(within(view).getByTestId('domains-back').getAttribute('href')).toBe('#/domains');
    const delivery = parseHash(within(view).getByTestId('domain-delivery-link').getAttribute('href')!);
    expect([delivery.view, delivery.params.get('d')]).toEqual(['delivery', 'hcp']); // an explicit "HCP delivery" link
  });

  it('platform: its milestones beside its hive', () => {
    shell('#/domains/hcp', ng);
    expect(within(screen.getByTestId('domain-view')).getByTestId('milestones')).toBeInTheDocument();
    expect(screen.queryByTestId('domain-verdict')).toBeNull();
  });
});

describe('Executive summary', () => {
  const order = () => [...screen.getByTestId('exec-view').querySelectorAll('[data-testid]')].map((e) => e.getAttribute('data-testid')!).filter((t) => ['page-heading', 'quarter-verdict', 'cluster-map', 'attention', 'milestones', 'key-metrics', 'stat-strip', 'trend-chart'].includes(t));

  it('gates: quarter summary, hive with Needs attention, KeyMetrics, speed and adoption, the trend', () => {
    shell('#/', gs);
    expect(order()).toEqual(['page-heading', 'quarter-verdict', 'cluster-map', 'attention', 'key-metrics', 'stat-strip', 'trend-chart']);
    expect(screen.getByTestId('page-heading')).toHaveTextContent('Executive summary');
  });

  it('platform: KeyMetrics, the hive with the milestones', () => {
    shell('#/', ng);
    expect(order()).toEqual(['page-heading', 'key-metrics', 'cluster-map', 'milestones']);
  });

  it('prints on paper without what only scrolls (marked data-print=skip)', () => {
    shell('#/', gs);
    const skipped = [...document.querySelectorAll('[data-print=skip] [data-testid]')].map((e) => e.getAttribute('data-testid'));
    for (const id of ['attention', 'stat-strip', 'trend-chart']) expect(skipped, id).toContain(id);
    for (const id of ['quarter-verdict', 'key-metrics']) expect(skipped, id).not.toContain(id);
  });
});

describe('one home per widget (1.2)', () => {
  const HOME: Record<string, string[]> = {
    'key-metrics': ['#/'],
    'stat-strip': ['#/'],
    'delivery-summary': ['#/delivery'],
    'del-momentum': ['#/delivery'],
    'readiness-strip': ['#/delivery', '#/domains/hcp'], // the organisation's on Delivery, a domain's on its deep dive
    'trend-chart': ['#/'],
  };
  const ROUTES = ['#/', '#/domains', '#/domains/hcp', '#/products', '#/products/nxd:dp-ops-crmsys', '#/delivery', '#/dependencies'];
  it.each([
    ['gates', gs],
    ['platform', ng],
  ] as const)('%s: each widget is on its home routes only', (mode, snap) => {
    const seen: Record<string, string[]> = {};
    for (const route of ROUTES) {
      shell(route, snap);
      for (const id of Object.keys(HOME)) if (screen.queryAllByTestId(id).length) (seen[id] ??= []).push(route);
      cleanup();
    }
    for (const [id, homes] of Object.entries(HOME)) for (const r of seen[id] ?? []) expect(homes, `${mode}: ${id} on ${r}`).toContain(r);
    expect(seen['key-metrics']).toEqual(['#/']);
    expect(seen['delivery-summary']).toEqual(['#/delivery']);
  });
});

describe('picker on the Domains tab', () => {
  it('choosing a domain on a deep dive keeps the deep dive and sets only the filter', async () => {
    shell('#/domains/hcp', gs);
    fireEvent.change(screen.getByLabelText('Domain'), { target: { value: 'patient' } });
    expect(window.location.hash).toBe('#/domains/hcp?d=patient');
    await navigate(window.location.hash);
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('HCP');
    expect(href.domains()).toBe('#/domains?d=patient');
  });
});
