/* Roadmap 1.3, app side: one Data Product Owner per product, with its status (declared, default, missing, not
   confirmed). An email is plain text, never a mailto link. Privacy P4: no list is filtered or sorted by owner and
   search never matches an email. Fixtures: the made-up showcase week (a declared repository email, a default owner,
   a missing owner) and the same with the gate dates removed (platform mode). */

import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { SnapshotContext } from '@/lib/context';
import { FocusProvider } from '@/lib/focus';
import { Shell } from '@/App';
import { OWNER, ownerSearchText, ownerStatus, ownerText } from '@/components/Owner';
import ProductTable from '@/components/ProductTable';
import ReportingStrip from '@/components/Coverage';
import ProductView from '@/views/ProductView';
import DefinitionsView from '@/views/DefinitionsView';
import { filterProducts } from '@/lib/select';
import { productFields } from '@/lib/productSearch';
import { search } from '@/lib/search';
import { hasGates } from '@/lib/platform';
import showcase from '../../../tests/fixtures/showcase/2026-W47.json';
import type { ProductRow, Snapshot } from '@/types/snapshot';

const DECLARED_EMAIL = 'urn:dp:com:kol-network-graph'; // spec, kol.owner@example.test (made up)
const DEFAULT = 'urn:dp:com:speaker-programs'; // default, head.hcp@example.test (made up)
const MISSING = 'urn:dp:tq:maintenance-work-orders';
const REGISTER = 'urn:dp:com:caregiver-insights'; // register, a display name
const NOT_CONFIRMED = 'urn:dp:com:patient-master'; // made not confirmed below

/** The showcase with one repository owner the validation tool did not confirm (made up). */
const sc = {
  ...(showcase as unknown as Snapshot),
  products: (showcase as unknown as Snapshot).products.map((p) => (p.urn === NOT_CONFIRMED ? { ...p, dpo: undefined, dpoSource: undefined, ownerStatus: 'not_confirmed' } : p)),
} as Snapshot;
const ng = { ...sc, products: sc.products.map((p) => ({ ...p, gates: [] })) } as Snapshot;
const MODES = [['gates', sc], ['platform', ng]] as const;
const EMAILS = ['kol.owner@example.test', 'head.hcp@example.test'];

const wrap = (ui: React.ReactElement, snap: Snapshot) =>
  render(
    <SnapshotContext.Provider value={snap}>
      <FocusProvider>{ui}</FocusProvider>
    </SnapshotContext.Provider>,
  );
const shell = (hash: string, snap: Snapshot) => {
  window.location.hash = hash;
  return wrap(<Shell />, snap);
};
const product = (urn: string) => sc.products.find((p) => p.urn === urn)!;

afterEach(() => {
  cleanup();
  window.location.hash = '';
});

describe('1.3 fixture', () => {
  it('has every owner case', () => {
    expect(hasGates(sc)).toBe(true);
    expect(hasGates(ng)).toBe(false);
    expect([DECLARED_EMAIL, DEFAULT, MISSING, REGISTER, NOT_CONFIRMED].map((u) => [ownerStatus(product(u)), product(u).dpoSource ?? null])).toEqual([
      ['declared', 'spec'],
      ['default', 'default'],
      ['missing', null],
      ['declared', 'register'],
      ['not_confirmed', null],
    ]);
  });
});

describe('1.3 product page: the Owner fact, in both modes', () => {
  it.each(MODES)('shows each status in its words (%s mode)', (_mode, snap) => {
    const cases: [string, string, RegExp][] = [
      [DECLARED_EMAIL, 'declared', /^Owner kol\.owner@example\.test · from the repository$/],
      [REGISTER, 'declared', /^Owner Maya Okafor · from the register$/],
      [DEFAULT, 'default', /^Owner Default owner \(domain head\) · head\.hcp@example\.test$/],
      [MISSING, 'missing', /^Owner No owner recorded$/],
      [NOT_CONFIRMED, 'not_confirmed', /^Owner Owner not confirmed$/],
    ];
    for (const [urn, status, text] of cases) {
      const { container } = wrap(<ProductView urn={urn} />, snap);
      const fact = screen.getByTestId('owner-fact');
      expect(fact.textContent, urn).toMatch(text);
      const owner = within(fact).getByTestId('owner');
      expect(owner).toHaveAttribute('data-owner-status', status);
      if (status !== 'declared') {
        expect(owner).toHaveClass('text-ink-3'); // provisional or absent: muted
        expect(owner.getAttribute('title')).toBe(OWNER[status as keyof typeof OWNER].rule);
      }
      expect(container.querySelector('a[href^="mailto:"]'), urn).toBeNull();
      expect(within(fact).queryByRole('link')).toBeNull();
      cleanup();
    }
  });

  it('reads a week built before 2026-11-23 (no ownerStatus): an owner is declared, none is missing', () => {
    const old = { ...sc, products: sc.products.map(({ ownerStatus: _s, dpoSource: _d, ...p }) => p as ProductRow) } as Snapshot;
    wrap(<ProductView urn={REGISTER} />, old);
    expect(screen.getByTestId('owner-fact').textContent).toBe('Owner Maya Okafor');
    cleanup();
    wrap(<ProductView urn={MISSING} />, old);
    expect(screen.getByTestId('owner-fact').textContent).toBe('Owner No owner recorded');
  });
});

describe('1.3 products list: an Owner column that cannot be sorted', () => {
  it.each(MODES)('shows the declared owner or the status word, never the default\'s email (%s mode)', (_mode, snap) => {
    const { container } = wrap(<ProductTable products={snap.products} />, snap);
    const header = screen.getByRole('columnheader', { name: 'Owner' });
    expect(header.querySelector('button')).toBeNull();
    expect(header).not.toHaveAttribute('aria-sort');
    const col = [...header.parentElement!.children].indexOf(header);
    const cell = (urn: string) => container.querySelector(`tr[data-urn="${urn}"]`)!.children[col] as HTMLElement;
    expect(cell(DECLARED_EMAIL).textContent).toBe('kol.owner@example.test');
    expect(cell(REGISTER).textContent).toBe('Maya Okafor');
    expect(cell(DEFAULT).textContent).toBe('Default owner (domain head)');
    expect(cell(MISSING).textContent).toBe('No owner recorded');
    expect(cell(NOT_CONFIRMED).textContent).toBe('Owner not confirmed');
    expect(container.textContent).not.toContain('head.hcp@example.test');
    expect(container.querySelector('a[href^="mailto:"]')).toBeNull();
    // Clicking the header changes nothing: the order stays as given.
    const before = [...container.querySelectorAll('tbody tr[data-urn]')].map((r) => r.getAttribute('data-urn'));
    fireEvent.click(header);
    expect([...container.querySelectorAll('tbody tr[data-urn]')].map((r) => r.getAttribute('data-urn'))).toEqual(before);
    // Every other column still sorts.
    expect(screen.getAllByRole('columnheader').filter((h) => h !== header).every((h) => h.querySelector('button'))).toBe(true);
  });
});

describe('1.3 privacy P4: no owner filter, no search by email', () => {
  it('ignores a dpo parameter: no filter and no chip', () => {
    for (const value of ['Maya Okafor', 'kol.owner@example.test']) {
      const f = filterProducts(sc, new URLSearchParams(`dpo=${encodeURIComponent(value)}`));
      expect(f.products).toHaveLength(sc.products.length);
      expect(f.chips.map((c) => c.key)).not.toContain('dpo');
    }
  });

  it.each(MODES)('builds no dpo parameter in any link (%s mode)', (_mode, snap) => {
    for (const route of ['#/', '#/products', `#/products/${DECLARED_EMAIL}`, `#/products/${DEFAULT}`, '#/domain/hcp', '#/definitions']) {
      const { container } = shell(route, snap);
      const hrefs = [...container.querySelectorAll('a[href]')].map((a) => a.getAttribute('href')!);
      expect(hrefs.length, route).toBeGreaterThan(0);
      for (const h of hrefs) {
        expect(h, route).not.toMatch(/[?&]dpo=/);
        expect(h, route).not.toMatch(/^mailto:/);
      }
      cleanup();
    }
  });

  it('never matches an email in search; matches a declared name and the status words', () => {
    const find = (q: string) => search(sc.products, q, (p) => productFields(sc, p)).map((h) => h.item.urn);
    for (const q of ['kol.owner@example.test', 'kol.owner', 'head.hcp@example.test', 'example.test']) expect(find(q), q).toEqual([]);
    expect(find('maya okafor')).toContain(REGISTER);
    expect(find('default owner')).toContain(DEFAULT);
    expect(find('no owner recorded')).toContain(MISSING);
    for (const p of sc.products) expect(ownerSearchText(p)).not.toContain('@');
  });

  it('keeps the default owner\'s email out of the short owner text (lists, previews, Needs attention)', () => {
    expect(ownerText(product(DEFAULT))).toBe('Default owner (domain head)');
    expect(ownerText(product(DECLARED_EMAIL))).toBe('kol.owner@example.test');
    expect(ownerText(product(NOT_CONFIRMED))).toBe('Owner not confirmed');
  });
});

describe('1.3 Owner named coverage, both modes', () => {
  /** Made-up coverage: 3 of 10 products with an owner named, so the strip shows. */
  const low = (snap: Snapshot) =>
    ({ ...snap, reporting: snap.reporting!.map((r) => (r.kind === 'dpo' && (r.scope === 'org' || r.scope === 'hcp') ? { ...r, have: 3, of: 10 } : r)) }) as Snapshot;
  it.each(MODES)('shows "Owner named: N of M" on the overview and the domain page (%s mode)', (_mode, snap) => {
    for (const scope of ['org', 'hcp']) {
      wrap(<ReportingStrip scope={scope} />, low(snap));
      const fig = screen.getByTestId('coverage-dpo');
      expect(fig).toHaveTextContent('3');
      expect(fig.closest('li')).toHaveTextContent('Owner named3of 10 active products');
      expect(fig).toHaveAttribute('href', expect.stringContaining('missing=dpo'));
      cleanup();
    }
  });
});

describe('1.3 Definitions page', () => {
  it.each(MODES)('lists the four owner statuses and the privacy note (%s mode)', (_mode, snap) => {
    wrap(<DefinitionsView />, snap);
    const section = screen.getByRole('region', { name: 'Owners' });
    expect(within(section).getAllByRole('term').map((t) => t.textContent)).toEqual(['Owner named', 'Default owner (domain head)', 'No owner recorded', 'Owner not confirmed']);
    expect(within(section).getByTestId('owner-privacy')).toHaveTextContent("only a declared owner's work email is shown; never logins");
    for (const e of EMAILS) expect(section.textContent).not.toContain(e);
  });
});
