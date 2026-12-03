/* QA of roadmap 1.3 (app side): tests that would fail if the owner display or privacy P4 were wrong. Independent of
   owners.test.tsx. Fixture: the made-up showcase week (kol.owner@example.test declared from the repository,
   head.hcp@example.test the onboarding default), in gates and platform mode. */

import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { SnapshotContext } from '@/lib/context';
import { FocusProvider } from '@/lib/focus';
import { Shell } from '@/App';
import { OwnerCell, OwnerValue, ownerSearchText, ownerText } from '@/components/Owner';
import { productFields } from '@/lib/productSearch';
import { search } from '@/lib/search';
import showcase from '../../../tests/fixtures/showcase/2026-W47.json';
import type { ProductRow, Snapshot } from '@/types/snapshot';

const DECLARED_EMAIL = 'urn:dp:com:kol-network-graph';
const DEFAULT = 'urn:dp:com:speaker-programs';
const DECLARED = 'kol.owner@example.test';
const HEAD = 'head.hcp@example.test';

const sc = showcase as unknown as Snapshot;
const ng = { ...sc, products: sc.products.map((p) => ({ ...p, gates: [] })) } as Snapshot;
const MODES = [['gates', sc], ['platform', ng]] as const;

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

afterEach(() => {
  cleanup();
  window.location.hash = '';
});

describe('QA 1.3 search never matches an email or part of one', () => {
  const queries = [DECLARED, HEAD, 'kol.owner', 'kol.owner@', '@example.test', 'owner@example', 'example.test', 'head.hcp@', 'hcp@example'];
  /** The same week with every owner email taken out: what search would see if emails did not exist. */
  const noEmails = { ...sc, products: sc.products.map((p) => ((p.dpo ?? '').includes('@') ? { ...p, dpo: undefined } : p)) } as Snapshot;
  const find = (snap: Snapshot, q: string) => search(snap.products, q, (p) => productFields(snap, p)).map((h) => `${h.item.urn}:${h.score.toFixed(4)}`);

  it('ranks exactly as if no owner email existed', () => {
    for (const q of queries) expect(find(sc, q), q).toEqual(find(noEmails, q));
  });

  it('no product field holds an owner email or its user part', () => {
    for (const p of sc.products) {
      const text = productFields(sc, p).map((f) => f.text).join(' ').toLowerCase();
      expect(text, p.urn).not.toContain('@');
      for (const e of [DECLARED, HEAD]) expect(text, p.urn).not.toContain(e.split('@')[0]);
    }
  });

  it.each(MODES)('the Products search box finds nothing for an email (%s mode)', (_m, snap) => {
    for (const q of [DECLARED, 'kol.owner@example']) {
      const { container } = shell(`#/products?s=${encodeURIComponent(q)}`, snap);
      expect(container.querySelector(`tr[data-urn="${DECLARED_EMAIL}"]`), q).toBeNull();
      cleanup();
    }
    const { container } = shell(`#/products?s=${encodeURIComponent('kol network')}`, snap); // control: the name still finds it
    expect(container.querySelector(`tr[data-urn="${DECLARED_EMAIL}"]`)).not.toBeNull();
  });
});

describe('QA 1.3 an owner the status hides is never rendered', () => {
  /** A stray dpo next to a hiding status (a hand-edited or older pack): the app still shows only the status word. */
  const stray = (status: string): ProductRow => ({ ...sc.products.find((p) => p.urn === DECLARED_EMAIL)!, dpo: 'stray.owner@example.test', ownerStatus: status } as ProductRow);

  it.each(['missing', 'not_confirmed'])('%s: page, cell, short text and search show no owner', (status) => {
    const p = stray(status);
    const { container } = wrap(
      <>
        <OwnerValue product={p} />
        <OwnerCell product={p} />
        <span>{ownerText(p)}</span>
      </>,
      sc,
    );
    expect(container.textContent).not.toContain('stray.owner');
    expect(ownerSearchText(p)).not.toContain('stray.owner');
  });

  it('a week without ownerStatus whose dpo is an email: shown as the owner, never searchable', () => {
    const { ownerStatus: _s, dpoSource: _d, ...rest } = sc.products.find((p) => p.urn === DECLARED_EMAIL)!;
    const old = rest as ProductRow;
    expect(ownerSearchText(old)).toBe('');
    wrap(<OwnerValue product={old} />, sc);
    expect(screen.getByTestId('owner')).toHaveTextContent(DECLARED);
  });
});

describe('QA 1.3 an owner email is plain text everywhere, never a link; no login anywhere', () => {
  // User decision 2026-12-01: a team head the repository names is the owner, shown like any declared owner.
  const routes = ['#/', '#/products', '#/domain/hcp', '#/delivery', '#/dependencies', '#/definitions', `#/products/${DECLARED_EMAIL}`];
  it.each(MODES)('no route links an email or shows a login (%s mode)', (_m, snap) => {
    for (const route of routes) {
      const { container } = shell(route, snap);
      expect(container.querySelector('a[href^="mailto:"]'), route).toBeNull();
      expect(container.innerHTML, route).not.toMatch(/argx-/i);
      cleanup();
    }
    const { container } = shell(`#/products/${DEFAULT}`, snap);
    const owner = screen.getByTestId('owner');
    expect(owner.textContent).toBe(HEAD);
    expect(owner).toHaveAttribute('data-owner-status', 'declared');
    expect(owner.querySelector('a')).toBeNull();
    expect(container.querySelector('a[href^="mailto:"]')).toBeNull();
  });
});
