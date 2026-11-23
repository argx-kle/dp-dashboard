/* QA for roadmap 1.1 (the global domain filter): tests that would fail if the filter showed a subset without saying
   so, lost d on a link, or showed numbers that differ from the unfiltered week restricted to the domain. Fixtures are
   the made-up golden snapshots only: gates (no domain split), GitHub (gates, Delivery.byDomain), the same without gate
   dates (platform mode), and that again without byDomain (a week built before 2026-11-20). */

import { afterEach, describe, expect, it } from 'vitest';
import { act, cleanup, render, screen } from '@testing-library/react';
import { SnapshotContext } from '@/lib/context';
import { FocusProvider } from '@/lib/focus';
import { Shell } from '@/App';
import { parseHash } from '@/lib/router';
import { domainName, domainOptions, metricValue } from '@/lib/select';
import { platformStage } from '@/lib/platform';
import golden from '../../../tests/fixtures/golden/2026-W41.json';
import githubGolden from '../../../tests/fixtures/golden/github-2026-W41.json';
import type { Snapshot } from '@/types/snapshot';

const s = golden as unknown as Snapshot;
const gs = githubGolden as unknown as Snapshot;
const ng = { ...gs, products: gs.products.map((p) => ({ ...p, gates: [] })) } as Snapshot;
const oldNg = { ...ng, delivery: { ...ng.delivery!, byDomain: undefined } } as Snapshot;
const oldGs = { ...gs, delivery: { ...gs.delivery!, byDomain: undefined } } as Snapshot;
const FIXTURES: [string, Snapshot][] = [
  ['gates', s],
  ['github gates', gs],
  ['platform', ng],
  ['platform, no split', oldNg],
];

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

const count = (testId: string) => Number(screen.getByTestId(testId).getAttribute('data-count'));

/** Every in-app link on the page that does not keep d=`dom`, unless it clears the filter or names the domain it
    moves the filter to. */
function linksLosingDomain(full: Snapshot, dom: string): string[] {
  const bad: string[] = [];
  for (const a of document.querySelectorAll<HTMLAnchorElement>('a[href^="#"]')) {
    const h = a.getAttribute('href')!;
    if (h === '#main') continue;
    const r = parseHash(h);
    const d = r.params.get('d');
    if (d === dom) continue;
    const text = `${a.textContent ?? ''} ${a.getAttribute('aria-label') ?? ''}`;
    if (!d && /Clear the domain filter|Show all domains/.test(text)) continue; // the clear controls
    if (!d && a.closest('[role=group][aria-label=Filters]') && a.textContent === 'All') continue; // Products: Domain "All"
    if (d && (r.view === 'domain' && r.id === d)) continue; // a domain page moves the filter to that domain
    if (d && text.includes(domainName(full, d))) continue; // a link that names the domain it sets
    bad.push(`${(a.textContent ?? '').trim().slice(0, 40)} -> ${h}`);
  }
  return bad;
}

describe('QA 1.1 / AC1: every link on every route keeps d', () => {
  const routes = [
    '#/?d=hcp',
    '#/?d=hcp&q=2026-Q3',
    '#/products?d=hcp',
    '#/products?d=hcp&stage=Live',
    '#/delivery?d=hcp',
    '#/definitions?d=hcp',
    '#/domain/hcp?d=hcp',
    '#/products/nxd%3Adp-hcp-hcp-master?d=hcp',
    '#/products/nxd%3Adp-patient-journey-insights?d=hcp',
  ];
  for (const [mode, snap] of FIXTURES) {
    it(`${mode}: no link drops or changes the domain by accident`, () => {
      const bad: string[] = [];
      for (const route of routes) {
        if (route.startsWith('#/products/') && !snap.products.some((p) => route.includes(encodeURIComponent(p.urn)))) continue;
        shell(route, snap);
        bad.push(...linksLosingDomain(snap, 'hcp').map((b) => `${route}: ${b}`));
        cleanup();
      }
      expect(bad).toEqual([]);
    });
  }

  it('links stay right after the domain is chosen on the page (no stale link from before the choice)', async () => {
    for (const snap of [gs, ng]) {
      shell('#/', snap);
      await navigate('#/?d=hcp');
      expect(linksLosingDomain(snap, 'hcp')).toEqual([]);
      await navigate('#/delivery?d=hcp');
      expect(linksLosingDomain(snap, 'hcp')).toEqual([]);
      cleanup();
    }
  });

  it('the not-found page keeps d on its way back', () => {
    shell('#/nowhere?d=hcp', gs);
    expect(linksLosingDomain(gs, 'hcp')).toEqual([]);
  });

  it('clearing removes d from every link on the page', async () => {
    shell('#/delivery?d=hcp', gs);
    await navigate(screen.getByTestId('domain-clear').getAttribute('href')!);
    expect(window.location.hash).toBe('#/delivery');
    const withD = [...document.querySelectorAll<HTMLAnchorElement>('a[href^="#"]')].filter((a) => parseHash(a.getAttribute('href')!).params.has('d'));
    // Only links that name their own domain set one.
    for (const a of withD) expect(`${a.textContent} ${a.getAttribute('aria-label') ?? ''}`).toContain(domainName(gs, parseHash(a.getAttribute('href')!).params.get('d')!));
    expect(screen.queryByTestId('scope-tag')).toBeNull();
  });
});

describe('QA 1.1 / AC1: an unknown d is ignored everywhere', () => {
  it('the products list shows every product, not an empty list without a chip', () => {
    shell('#/products?d=nowhere', gs);
    expect(screen.queryByTestId('domain-chip')).toBeNull();
    expect(count('products-count')).toBe(gs.products.length);
  });
  it('the tabs do not carry the unknown d to another view', () => {
    shell('#/?d=nowhere', gs);
    for (const tab of ['exec', 'products', 'delivery', 'definitions']) expect(parseHash(screen.getByTestId(`nav-${tab}`).getAttribute('href')!).params.get('d'), tab).toBeNull();
  });
  it('Delivery shows the organisation, with no scope tag', () => {
    shell('#/delivery?d=nowhere', gs);
    expect(screen.queryByTestId('scope-tag')).toBeNull();
    expect(screen.getByTestId('del-repo-table')).toHaveAttribute('data-count', String(gs.delivery!.repos.filter((r) => !r.excluded).length));
  });
});

describe('QA 1.1 / AC2: numbers under a filter equal the unfiltered week restricted to the domain', () => {
  const tiles = ['cycle_time_g1_g4', 'time_to_first_consumer', 'active_users_median', 'certified_qtd', 'no_prod_deploy', 'prod_deploy_frequency'];
  for (const [mode, snap] of FIXTURES) {
    it(`${mode}: every domain in the picker, on the overview and the products list`, () => {
      const gates = mode.includes('gates');
      for (const o of domainOptions(snap)) {
        const mine = snap.products.filter((p) => p.domain === o.id);
        shell(`#/?d=${o.id}`, snap);
        expect(screen.getByTestId('exec-view'), o.id).toBeTruthy();
        expect(screen.queryAllByTestId('cluster-bubble'), o.id).toHaveLength(mine.length);
        // stage legend: the count of each stage is the domain's own
        for (const el of document.querySelectorAll('[data-testid^=legend-count-]')) {
          const key = el.getAttribute('data-testid')!.slice('legend-count-'.length);
          const want = key === 'attention' ? mine.filter((p) => p.flags.length > 0).length : gates ? mine.filter((p) => p.lifecycle === key).length : mine.filter((p) => platformStage(snap, p).key === key).length;
          expect(Number(el.getAttribute('data-count')), `${o.id} ${key}`).toBe(want);
        }
        // Exec tiles: the products behind each tile are the domain's own
        for (const id of tiles) {
          const el = document.querySelector(`[data-testid=tile-link-${id}-org]`);
          if (!el) continue;
          expect(Number(el.getAttribute('data-count')), `${o.id} ${id}`).toBe(metricValue(snap, id, o.id)?.urns?.length ?? 0);
        }
        // Platform headline: repositories on the platform, from byDomain (or the organisation without a split)
        if (!gates) {
          const t = snap.delivery!.byDomain ? (snap.delivery!.byDomain[o.id]?.totals.onboarded ?? 0) : snap.delivery!.totals.onboarded;
          expect(count('key-onboarded'), o.id).toBe(t);
        }
        cleanup();
        shell(`#/products?d=${o.id}`, snap);
        expect(count('products-count'), o.id).toBe(mine.length);
        cleanup();
      }
    });
  }

  it('the domains in the picker add up to the organisation: products and counted repositories', () => {
    for (const [, snap] of FIXTURES) {
      const opts = domainOptions(snap);
      expect(opts.reduce((a, o) => a + o.products, 0)).toBe(snap.products.length);
      if (snap.delivery?.byDomain) expect(opts.reduce((a, o) => a + (o.repos ?? 0), 0)).toBe(snap.delivery.repos.filter((r) => !r.excluded).length);
    }
  });

  it('a closed quarter under a filter shows the domain as it stood then', () => {
    const q = s.quarters!.at(-1)!;
    shell(`#/?d=hcp&q=${q.quarter}`, s);
    expect(screen.getByTestId('exec-view')).toHaveAttribute('data-quarter', q.quarter);
    const want = q.metrics.find((m) => m.id === 'certified_qtd' && m.scope === 'hcp')?.urns?.length ?? 0;
    const shown = screen.getAllByTestId('tile-link-certified_qtd-org');
    for (const el of shown) expect(Number(el.getAttribute('data-count'))).toBe(want);
    expect(screen.getAllByTestId('scope-tag').length).toBeGreaterThan(0);
  });
});

/** The text of each section on the page, keyed by its test id, scope tags left out. */
function sections(): Map<string, { text: string; el: Element }> {
  const out = new Map<string, { text: string; el: Element }>();
  for (const el of document.querySelectorAll('main section[data-testid], main details[data-testid]')) {
    const c = el.cloneNode(true) as Element;
    c.querySelectorAll('[data-testid=scope-tag],[data-testid=scope-no-split]').forEach((t) => t.remove());
    out.set(el.getAttribute('data-testid')!, { text: c.textContent ?? '', el });
  }
  return out;
}

/** The scope tag that labels an element: its own, else the one of the nearest section around it. */
function nearestTag(el: Element | null): Element | null {
  if (!el) return null;
  return el.querySelector('[data-testid=scope-tag],[data-testid=scope-no-split]') ?? nearestTag(el.parentElement?.closest('section, details') ?? null);
}

describe('QA 1.1 / AC3: no section shows changed numbers without saying it is filtered', () => {
  for (const [mode, snap] of [...FIXTURES, ['github gates, no split', oldGs] as [string, Snapshot]]) {
    for (const route of ['#/', '#/delivery', '#/products']) {
      it(`${mode} ${route}`, () => {
        shell(route, snap);
        const before = sections();
        cleanup();
        shell(`${route}${route.includes('?') ? '&' : '?'}d=hcp`, snap);
        const after = sections();
        const untagged: string[] = [];
        for (const [id, { text, el }] of after) {
          const was = before.get(id);
          if (!was || was.text === text) continue;
          const tagged = (x: Element | null): boolean => !!x && (!!x.querySelector('[data-testid=scope-tag],[data-testid=scope-no-split]') || tagged(x.parentElement?.closest('section, details') ?? null));
          // The products list says its scope in the page title and the chip.
          if (route === '#/products') continue;
          if (!tagged(el)) untagged.push(id);
        }
        expect(untagged).toEqual([]);
        // The chip says the scope on every filtered page.
        expect(screen.getByTestId('domain-chip')).toHaveTextContent('Showing: HCP');
      });
    }
  }

  it('a week without a domain split never labels whole-organisation delivery figures with the domain', () => {
    for (const snap of [oldGs, oldNg]) {
      for (const route of ['#/?d=hcp', '#/delivery?d=hcp']) {
        shell(route, snap);
        for (const id of ['key-metrics', 'delivery-summary', 'del-momentum', 'del-weekly', 'del-teams', 'milestones']) {
          for (const el of screen.queryAllByTestId(id)) expect(nearestTag(el)?.getAttribute('data-testid'), `${route} ${id}`).toBe('scope-no-split');
        }
        cleanup();
      }
    }
  });
});
