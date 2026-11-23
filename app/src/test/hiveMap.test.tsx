/* Roadmap 1.5 (hive) and 1.10 (product types per domain) in the components: the executive cap with "+N more", the
   full hive on the domain page, the three-line domain label, keyboard focus and both modes. Made-up data only. */

import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { SnapshotContext } from '@/lib/context';
import { FocusProvider } from '@/lib/focus';
import DomainHive from '@/components/DomainHive';
import HiveMap, { domainCounts, typeParts } from '@/components/HiveMap';
import DomainView from '@/views/DomainView';
import { EXEC_CAP } from '@/lib/hive';
import { parseHash } from '@/lib/router';
import golden from '../../../tests/fixtures/golden/2026-W41.json';
import githubGolden from '../../../tests/fixtures/golden/github-2026-W41.json';
import type { ProductRow, Snapshot } from '@/types/snapshot';

const s = golden as unknown as Snapshot;
const gs = githubGolden as unknown as Snapshot;
const ng = { ...gs, products: gs.products.map((p) => ({ ...p, gates: [] })) } as Snapshot;

const wrap = (ui: React.ReactElement, snap: Snapshot) =>
  render(
    <SnapshotContext.Provider value={snap}>
      <FocusProvider>{ui}</FocusProvider>
    </SnapshotContext.Provider>,
  );

afterEach(() => {
  cleanup();
  window.location.hash = '';
});

/** The golden week with `n` more made-up products in HCP, spread over the stages. */
function bigHcp(n: number, from: Snapshot = s): Snapshot {
  const tpl = from.products[0];
  const stages: ProductRow['lifecycle'][] = ['Live', 'In testing', 'In development', 'In design', 'Ideation'];
  const extra = Array.from({ length: n }, (_, i) => ({ ...tpl, urn: `urn:dp:test:hcp-${i}`, name: `Made Up ${i}`, domain: 'hcp', lifecycle: stages[i % 5], flags: [] }));
  return { ...from, products: [...from.products, ...extra] } as Snapshot;
}

describe('executive hive', () => {
  it('caps a large domain and links "+N more" to its domain page with the domain filter', () => {
    const big = bigHcp(40);
    const hcp = big.products.filter((p) => p.domain === 'hcp');
    wrap(<DomainHive />, big);
    const block = screen.getByTestId('hive-block-hcp');
    expect(within(block).getAllByTestId('cluster-bubble')).toHaveLength(EXEC_CAP - 1);
    const more = within(block).getByTestId('hive-more');
    expect(more).toHaveAttribute('data-count', String(hcp.length - (EXEC_CAP - 1)));
    const target = parseHash(more.getAttribute('href')!);
    expect(target.view).toBe('domain');
    expect(target.params.get('d')).toBe('hcp');
    expect(more).toHaveAccessibleName(`${hcp.length - (EXEC_CAP - 1)} more products in HCP. Open HCP.`);
    // The label counts every product, not the sample.
    expect(screen.getByTestId('hive-counts-hcp')).toHaveTextContent(`${hcp.length} products · ${hcp.filter((p) => p.lifecycle === 'Live').length} live`);
    expect(screen.getByTestId('hive-sample-note')).toHaveTextContent(`more than ${EXEC_CAP} products shows ${EXEC_CAP - 1}`);
    // Smaller domains are whole.
    expect(within(screen.getByTestId('hive-block-r-and-d')).getAllByTestId('cluster-bubble')).toHaveLength(s.products.filter((p) => p.domain === 'r-and-d').length);
    expect(within(screen.getByTestId('hive-block-r-and-d')).queryByTestId('hive-more')).toBeNull();
  });

  it('shows every product and no sample note while each domain fits the cap', () => {
    wrap(<DomainHive />, s);
    expect(screen.getAllByTestId('cluster-bubble')).toHaveLength(s.products.length);
    expect(screen.queryByTestId('hive-more')).toBeNull();
    expect(screen.queryByTestId('hive-sample-note')).toBeNull();
  });

  it('fills each block with the most advanced stage first', () => {
    wrap(<DomainHive />, bigHcp(40));
    const rank = ['Live', 'In testing', 'In development', 'In design', 'Ideation', 'Failed / retired'];
    for (const block of screen.getAllByTestId(/^hive-block-/)) {
      const order = within(block).queryAllByTestId('cluster-bubble').map((c) => rank.indexOf(c.getAttribute('data-stage')!));
      expect(order).toEqual([...order].sort((a, b) => a - b));
    }
  });

  it('works in platform mode: platform stages, fill level per step, no attention dot', () => {
    wrap(<DomainHive />, ng);
    const cells = screen.getAllByTestId('cluster-bubble');
    expect(cells).toHaveLength(ng.products.length);
    expect(cells.every((c) => !['Ideation', 'Live'].includes(c.getAttribute('data-stage')!))).toBe(true);
    expect(screen.queryAllByTestId('attention-dot')).toHaveLength(0);
    const prod = cells.find((c) => c.getAttribute('data-stage') === 'iac-apply-p')!;
    expect(prod.querySelector('[data-level]')).toHaveAttribute('data-level', '3');
    expect(prod.querySelector('[data-level]')).toHaveAttribute('data-steps', '3');
    expect(screen.getByRole('group', { name: /how far it has got on the promotion path/ })).toBeInTheDocument();
  });

  it('keyboard focus on a cell opens the preview card; leaving closes it', () => {
    wrap(<DomainHive />, s);
    const cell = screen.getAllByTestId('cluster-bubble')[0];
    fireEvent.focus(cell);
    const card = screen.getByTestId('product-preview');
    expect(card).toHaveTextContent(s.products.find((p) => p.urn === cell.getAttribute('data-urn'))!.name);
    expect(screen.getByTestId('hive-lift')).toBeInTheDocument();
    fireEvent.blur(cell);
    expect(screen.queryByTestId('hive-lift')).toBeNull();
  });

  it('the Table view stays the accessible equivalent', () => {
    wrap(<DomainHive />, s);
    fireEvent.click(screen.getByTestId('domains-view-table'));
    expect(screen.getByRole('table', { name: 'Domain summary' })).toBeInTheDocument();
  });
});

describe('domain page', () => {
  it('shows the full hive: every product, no "+N more"', () => {
    const big = bigHcp(40);
    wrap(<DomainView id="hcp" />, big);
    const map = screen.getByTestId('domain-cluster-map');
    expect(within(map).getAllByTestId('cluster-bubble')).toHaveLength(big.products.filter((p) => p.domain === 'hcp').length);
    expect(within(map).queryByTestId('hive-more')).toBeNull();
  });
});

describe('domain label (1.10)', () => {
  const withType = (p: ProductRow, t?: string): ProductRow => ({ ...p, github: { ...(p.github ?? gs.products.find((q) => q.github)!.github!), classification: t ? { data_product_type: t } : undefined } });

  it('counts the product types from the spec, zeros included, and names those without one', () => {
    const base = gs.products.find((p) => p.github)!;
    const items = [withType(base, 'DPT1'), withType(base, 'DPT1'), withType(base, 'DPT3'), withType(base)];
    expect(typeParts(gs, items)).toEqual(['2 source', '0 aggregated', '1 consumer', 'type not in spec: 1']);
    expect(typeParts(gs, [withType(base, 'DPT2')])).toEqual(['0 source', '1 aggregated', '0 consumer']);
  });

  it('omits the line when no product has a type', () => {
    expect(typeParts(s, s.products)).toEqual([]);
    wrap(<DomainHive />, s);
    expect(screen.queryAllByTestId(/^hive-types-/)).toHaveLength(0);
  });

  it('says production in platform mode and live in gates mode', () => {
    const hcp = ng.products.filter((p) => p.domain === 'hcp');
    expect(domainCounts(ng, hcp, true)).toMatch(/^2 products · \d+ production$/);
    expect(domainCounts(s, s.products.filter((p) => p.domain === 'hcp'), false)).toMatch(/^\d+ products · \d+ live$/);
  });

  it('shows the type line above the block when the spec has types', () => {
    wrap(<HiveMap groups={[{ id: 'hcp', name: 'HCP', items: ng.products.filter((p) => p.domain === 'hcp') }]} ariaLabel="map" />, ng);
    const lines = screen.getAllByTestId('hive-types-hcp').map((l) => l.textContent).join(' · ');
    expect(lines).toMatch(/source · \d+ aggregated · \d+ consumer/);
  });
});
