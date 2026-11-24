/* QA for roadmap 1.5 (hive) and 1.10 (product types per domain): tests written to fail if a decision is wrong.
   Made-up data only (golden fixtures plus invented products). */

import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen, within } from '@testing-library/react';
import { SnapshotContext } from '@/lib/context';
import { FocusProvider } from '@/lib/focus';
import DomainHive from '@/components/DomainHive';
import { HexBody, typeParts } from '@/components/HiveMap';
import { EXEC_CAP, apportion, blockNames, gateCell, platformCell, stratifiedSample } from '@/lib/hive';
import { platformStage, platformStages } from '@/lib/platform';
import { TYPE, classCounts, classKind } from '@/lib/classification';
import { STAGES, type Stage } from '@/lib/theme';
import { parseHash } from '@/lib/router';
import golden from '../../../tests/fixtures/golden/2026-W41.json';
import githubGolden from '../../../tests/fixtures/golden/github-2026-W41.json';
import type { ProductRow, Snapshot } from '@/types/snapshot';

const s = golden as unknown as Snapshot;
const gs = githubGolden as unknown as Snapshot;
const ng = { ...gs, products: gs.products.map((p) => ({ ...p, gates: [] })) } as Snapshot;

const wrap = (snap: Snapshot) =>
  render(
    <SnapshotContext.Provider value={snap}>
      <FocusProvider>
        <DomainHive />
      </FocusProvider>
    </SnapshotContext.Provider>,
  );

afterEach(() => {
  cleanup();
  window.location.hash = '';
});

/** A seeded generator, so a failing mix can be repeated. */
function rng(seed: number) {
  let x = seed >>> 0;
  return () => {
    x = (x * 1664525 + 1013904223) >>> 0;
    return x / 2 ** 32;
  };
}

const GATE_STAGES: ProductRow['lifecycle'][] = ['Live', 'In testing', 'In development', 'In design', 'Ideation', 'Failed / retired'];

/** The golden week with HCP replaced by `n` made-up products in the given stage order (repeating). */
function hcpOf(n: number, from: Snapshot = s, stages: ProductRow['lifecycle'][] = GATE_STAGES, extra: (i: number, p: ProductRow) => Partial<ProductRow> = () => ({})): Snapshot {
  const tpl = from.products.find((p) => p.github) ?? from.products[0];
  const hcp = Array.from({ length: n }, (_, i) => {
    const p = { ...tpl, urn: `urn:dp:qa:hcp-${i}`, name: `Made Up ${String(i).padStart(3, '0')}`, domain: 'hcp', lifecycle: stages[i % stages.length], flags: [] } as ProductRow;
    return { ...p, ...extra(i, p) };
  });
  return { ...from, products: [...from.products.filter((p) => p.domain !== 'hcp'), ...hcp] } as Snapshot;
}

describe('QA 1.5: the executive cap', () => {
  it('a domain of exactly 12 shows all 12 and no "+N more"; 13 shows 11 and "+2 more"', () => {
    wrap(hcpOf(EXEC_CAP));
    let block = screen.getByTestId('hive-block-hcp');
    expect(within(block).getAllByTestId('cluster-bubble')).toHaveLength(EXEC_CAP);
    expect(within(block).queryByTestId('hive-more')).toBeNull();
    expect(screen.queryByTestId('hive-sample-note')).toBeNull();
    cleanup();
    wrap(hcpOf(EXEC_CAP + 1));
    block = screen.getByTestId('hive-block-hcp');
    expect(within(block).getAllByTestId('cluster-bubble')).toHaveLength(EXEC_CAP - 1);
    expect(within(block).getByTestId('hive-more')).toHaveAttribute('data-count', '2');
    expect(screen.getByTestId('hive-sample-note')).toBeInTheDocument();
  });

  it('never more than 12 cells in any block, at any domain size (1..300)', () => {
    for (const n of [1, 11, 12, 13, 14, 23, 24, 25, 99, 300]) {
      wrap(hcpOf(n));
      const block = screen.getByTestId('hive-block-hcp');
      const cells = within(block).queryAllByTestId('cluster-bubble').length;
      const more = within(block).queryByTestId('hive-more');
      expect(cells + (more ? 1 : 0)).toBeLessThanOrEqual(EXEC_CAP);
      expect(cells + Number(more?.getAttribute('data-count') ?? 0)).toBe(n);
      cleanup();
    }
  });

  it('the sample keeps every stage within one cell of its share: 3000 random mixes of up to 7 stages', () => {
    const r = rng(20261123);
    for (let t = 0; t < 3000; t++) {
      const k = 1 + Math.floor(r() * 7);
      const mix = Array.from({ length: k }, () => (r() < 0.25 ? Math.floor(r() * 3) : Math.floor(r() * 120)));
      const items = mix.flatMap((n, st) => Array.from({ length: n }, (_, i) => ({ st, i, flagged: r() < 0.2 })));
      const total = items.length;
      const { shown, more } = stratifiedSample(items, (x) => String(x.st), EXEC_CAP, (x) => x.flagged);
      if (total <= EXEC_CAP) {
        expect(shown).toHaveLength(total);
        continue;
      }
      expect(shown).toHaveLength(EXEC_CAP - 1);
      expect(more).toBe(total - shown.length);
      for (let st = 0; st < k; st++) {
        const got = shown.filter((x) => x.st === st).length;
        const share = (mix[st] * (EXEC_CAP - 1)) / total;
        expect(Math.abs(got - share), `mix ${mix.join('/')} stage ${st}`).toBeLessThanOrEqual(1);
        // flagged first within a stage
        const flaggedThere = items.filter((x) => x.st === st && x.flagged).length;
        expect(shown.filter((x) => x.st === st && x.flagged).length).toBe(Math.min(got, flaggedThere));
      }
      // shown keeps the given order
      const idx = shown.map((x) => items.indexOf(x));
      expect(idx).toEqual([...idx].sort((a, b) => a - b));
    }
  });

  it('apportion never hands out more or fewer cells than the slots', () => {
    const r = rng(7);
    for (let t = 0; t < 2000; t++) {
      const counts = Array.from({ length: 1 + Math.floor(r() * 8) }, () => Math.floor(r() * 60));
      const slots = 1 + Math.floor(r() * 15);
      const out = apportion(counts, slots);
      const total = counts.reduce((a, b) => a + b, 0);
      expect(out.reduce((a, b) => a + b, 0)).toBe(Math.min(total, slots));
      out.forEach((o, i) => expect(o).toBeLessThanOrEqual(counts[i]));
    }
  });

  it('in the DOM, platform mode: the shown cells keep each platform stage within one cell of its share', () => {
    const reached = ['iac-apply-p', 'iac-apply-v', 'iac-apply-d', null, 'none'];
    const snap = hcpOf(97, ng, undefined, (i, p) => {
      const r = reached[(i * 7) % 5];
      return r === 'none' ? { github: undefined } : { github: { ...p.github!, reached: r, failingNow: [] } as ProductRow['github'] };
    });
    const hcp = snap.products.filter((p) => p.domain === 'hcp');
    wrap(snap);
    const block = screen.getByTestId('hive-block-hcp');
    const shown = within(block).getAllByTestId('cluster-bubble').map((c) => c.getAttribute('data-stage'));
    expect(shown).toHaveLength(EXEC_CAP - 1);
    for (const st of platformStages(snap)) {
      const truth = hcp.filter((p) => platformStage(snap, p).key === st.key).length;
      const got = shown.filter((k) => k === st.key).length;
      expect(Math.abs(got - (truth * (EXEC_CAP - 1)) / hcp.length), st.key).toBeLessThanOrEqual(1);
    }
  });

  // 1.2 (PO decision): opening a domain does not set the global filter; the deep dive's domain is the path.
  it('"+N more" opens the domain deep dive, the domain in the path and the global filter left as it was', () => {
    wrap(hcpOf(40));
    const more = within(screen.getByTestId('hive-block-hcp')).getByTestId('hive-more');
    const t = parseHash(more.getAttribute('href')!);
    expect([t.view, t.view === 'domain' ? t.id : null, t.params.get('d')]).toEqual(['domain', 'hcp', null]);
    expect(more.getAttribute('href')).toBe('#/domains/hcp');
  });
});

describe('QA 1.5: domain label counts every product', () => {
  it('the counts line is computed over the whole domain, not the sample', () => {
    // 100 products, 40 live: the 11-cell sample holds 4 or 5 live cells.
    const stages = [...Array(40).fill('Live'), ...Array(60).fill('In design')] as ProductRow['lifecycle'][];
    const snap = hcpOf(100, s, stages);
    wrap(snap);
    expect(screen.getByTestId('hive-counts-hcp')).toHaveTextContent(/^100 products$/);
    const live = within(screen.getByTestId('hive-block-hcp')).getAllByTestId('cluster-bubble').filter((c) => c.getAttribute('data-stage') === 'Live').length;
    expect(Math.abs(live - 4.4)).toBeLessThanOrEqual(1);
  });
});

describe('QA 1.10: the product-type line matches classCounts', () => {
  const nums = (parts: string[]) =>
    Object.fromEntries(
      parts.map((p) => {
        const m = p.match(/^type not in spec: (\d+)$/) ?? p.match(/^(\d+) (.+)$/);
        return p.startsWith('type not in spec') ? ['none', Number(m![1])] : [m![2], Number(m![1])];
      }),
    );
  const short = (label: string) => label.toLowerCase().replace(/-aligned$/, '');

  function check(snap: Snapshot, items: ProductRow[]) {
    const parts = typeParts(snap, items);
    // PO decision 2026-11-23: counted over products with a repository, as on the Products page.
    const counts = classCounts(snap, TYPE, items.filter((p) => p.github).map((p) => p.github?.classification ?? undefined));
    if (counts.codes.length === 0) {
      expect(parts).toEqual([]); // omitted when no product has a type
      return;
    }
    const got = nums(parts);
    // registry codes by their short label ("source"), codes the registry does not know as written ("DPT9")
    const known = new Set((classKind(snap, TYPE)?.codes ?? []).map((c) => c.code));
    for (const c of counts.codes) expect(got[known.has(c.code) ? short(c.label) : c.label], c.code).toBe(c.n);
    expect(got.none ?? 0).toBe(counts.none);
    // every product is counted exactly once
    expect(Object.values(got).reduce((a, b) => a + b, 0)).toBe(items.filter((p) => p.github).length);
  }

  it('for every domain of the GitHub golden week', () => {
    for (const d of gs.domains) check(gs, gs.products.filter((p) => p.domain === d.id));
  });

  it('with an unknown code, products without GitHub and products with an empty classification', () => {
    const tpl = gs.products.find((p) => p.github)!;
    const mk = (i: number, cls: Record<string, string> | undefined | null, github = true): ProductRow => ({ ...tpl, urn: `urn:qa:t${i}`, name: `T ${i}`, github: github ? { ...tpl.github!, classification: cls ?? undefined } : undefined }) as ProductRow;
    const items = [mk(1, { data_product_type: 'DPT1' }), mk(2, { data_product_type: 'DPT9' }), mk(3, {}), mk(4, undefined), mk(5, null, false), mk(6, { confidentiality: 'C2' })];
    check(gs, items);
    expect(typeParts(gs, items)).toContain('1 DPT9');
  });

  it('is left out when no product has a type, also in the rendered label', () => {
    const none = { ...gs, products: gs.products.map((p) => ({ ...p, github: p.github ? { ...p.github, classification: undefined } : p.github })) } as Snapshot;
    expect(gs.domains.every((d) => typeParts(none, none.products.filter((p) => p.domain === d.id)).length === 0)).toBe(true);
    wrap(none);
    expect(screen.queryAllByTestId(/^hive-types-/)).toHaveLength(0);
  });

  it('"type not in spec" on the hive equals "Not in spec" on the Products page for the same domain', () => {
    // ProductsView.tsx counts only products with a repository (s.products.filter((p) => p.github)); the hive counts
    // every product of the domain. A domain with a product not on GitHub then shows two different numbers.
    const tpl = gs.products.find((p) => p.domain === 'hcp' && p.github)!;
    const snap = { ...gs, products: [...gs.products, { ...tpl, urn: 'urn:qa:no-repo', name: 'No Repo Yet', github: undefined }] } as Snapshot;
    const hcp = snap.products.filter((p) => p.domain === 'hcp');
    const hive = nums(typeParts(snap, hcp)).none ?? 0;
    const productsPage = classCounts(snap, TYPE, hcp.filter((p) => p.github).map((p) => p.github!.classification ?? undefined)).none;
    expect(classKind(snap, TYPE)).toBeTruthy();
    expect(hive).toBe(productsPage);
  });
});

describe('QA 1.5: names inside cells, the optional share rule', () => {
  it('with a share, names a block only when that share fits whole at 12 px or larger; by default every cell is named (2026-11-24)', () => {
    const r = rng(42);
    const words = ['Patient', 'Journey', 'Claims', 'Market', 'Access', 'Insights', 'Pharmacovigilance', 'Supply', 'Forecast', 'Genealogy', 'Specialty', 'Pharmacy'];
    for (let t = 0; t < 300; t++) {
      const R = 20 + r() * 36;
      const n = 1 + Math.floor(r() * 12);
      const cells = Array.from({ length: n }, () => ({ name: Array.from({ length: 1 + Math.floor(r() * 4) }, () => words[Math.floor(r() * words.length)]).join(' '), dot: r() < 0.3 }));
      const plans = blockNames(cells, R, 0.8);
      const whole = blockNames(cells, R); // with share 0: every cell's own plan
      const fitWhole = whole!.filter((p) => p && !p.truncated).length;
      if (plans === null) {
        expect(fitWhole, `R ${R.toFixed(1)} ${JSON.stringify(cells)}`).toBeLessThan(0.8 * n);
        continue;
      }
      expect(fitWhole).toBeGreaterThanOrEqual(0.8 * n);
      expect(plans).toHaveLength(n);
      for (const p of plans) {
        expect(p).not.toBeNull(); // all or nothing: every cell named
        expect(p!.size).toBeGreaterThanOrEqual(11);
      }
      expect(whole!.every(Boolean)).toBe(true); // the default names every cell
    }
  });
});

describe('QA 1.5: the stage reads without colour', () => {
  /** What a cell draws, colour left out: fill level, level line, outline style. */
  function shape(st: ReturnType<typeof gateCell>) {
    const { container } = render(
      <svg>
        <HexBody st={{ ...st, color: '#000000' }} R={30} />
      </svg>,
    );
    const g = container.querySelector('.hive-cell')!;
    const sig = [
      g.getAttribute('data-level'),
      g.getAttribute('data-steps'),
      g.querySelectorAll('[data-testid=hex-fill]').length,
      g.querySelectorAll('line').length,
      g.querySelectorAll('path').length,
      [...g.querySelectorAll('path')].map((p) => `${p.getAttribute('stroke-dasharray') ?? ''}|${p.getAttribute('stroke-width') ?? ''}`).join(','),
    ].join(' ');
    cleanup();
    return sig;
  }

  it('every lifecycle stage draws a different shape', () => {
    const sigs = (Object.keys(STAGES) as Stage[]).map((st) => shape(gateCell(st)));
    expect(new Set(sigs).size).toBe(sigs.length);
  });

  it('every platform stage draws a different shape', () => {
    const sigs = platformStages(ng).map((st) => shape(platformCell(st)));
    expect(new Set(sigs).size).toBe(sigs.length);
  });

  it('a partly filled cell has a level line; a full cell and an outline-only cell do not', () => {
    const count = (st: ReturnType<typeof gateCell>) => {
      const { container } = render(
        <svg>
          <HexBody st={st} R={30} />
        </svg>,
      );
      const n = container.querySelectorAll('line').length;
      cleanup();
      return n;
    };
    expect(count(gateCell('In design'))).toBe(1);
    expect(count(gateCell('In testing'))).toBe(1);
    expect(count(gateCell('Live'))).toBe(0);
    expect(count(gateCell('Ideation'))).toBe(0);
  });
});
