/* Roadmap 1.4b: "Successful deployments per week", split by the step of the promotion path where they ran, on the
   Delivery view (organisation or one domain, Delivery.byDomain) and on the product page (GithubSummary.weeklyByStep).
   A week built before 2026-11-23 has no split and keeps the earlier chart with a note. Fixtures: the made-up GitHub
   golden snapshot (gates mode) and the same with the gate dates removed (platform mode). */

import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { SnapshotContext } from '@/lib/context';
import { FocusProvider } from '@/lib/focus';
import { Shell } from '@/App';
import { domainDelivery } from '@/lib/select';
import { deliveryStepWeeks, productStepWeeks } from '@/components/StepWeekChart';
import DeliveryView from '@/views/DeliveryView';
import ProductView from '@/views/ProductView';
import githubGolden from '../../../tests/fixtures/golden/github-2026-W41.json';
import type { Delivery, DeliveryWeek, Snapshot } from '@/types/snapshot';

const gs = githubGolden as unknown as Snapshot;
const ng = { ...gs, products: gs.products.map((p) => ({ ...p, gates: [] })) } as Snapshot;
const MODES = [['gates', gs], ['platform', ng]] as const;
const STEPS = ['iac-apply-d', 'iac-apply-v', 'iac-apply-p'];
const NOTE = 'Split by step is not available for this week.';

/** The same week as built before 2026-11-23: no byStep, succeededOther or weeklyByStep anywhere. */
const strip = (w: DeliveryWeek): DeliveryWeek => {
  const { byStep: _b, succeededOther: _o, ...rest } = w;
  return rest;
};
const oldWeek = (snap: Snapshot): Snapshot => {
  const d = snap.delivery!;
  return {
    ...snap,
    delivery: {
      ...d,
      weekly: d.weekly.map(strip),
      byDomain: Object.fromEntries(Object.entries(d.byDomain!).map(([k, v]) => [k, { ...v, weekly: v.weekly.map(strip) }])),
    },
    products: snap.products.map((p) => (p.github ? { ...p, github: { ...p.github, weeklyByStep: undefined, weeklySucceededOther: undefined } } : p)),
  } as Snapshot;
};

/** One made-up success off the promotion path, in the last week, for the organisation, HCP and crmsys. */
const withOther = (snap: Snapshot): Snapshot => {
  const d = snap.delivery!;
  const bump = (ws: DeliveryWeek[]) => ws.map((w, i) => (i === ws.length - 1 ? { ...w, succeeded: w.succeeded + 1, succeededOther: 1 } : w));
  return {
    ...snap,
    delivery: { ...d, weekly: bump(d.weekly), byDomain: { ...d.byDomain!, hcp: { ...d.byDomain!.hcp, weekly: bump(d.byDomain!.hcp.weekly) } } },
    products: snap.products.map((p) => (p.urn === 'nxd:dp-ops-crmsys' ? { ...p, github: { ...p.github!, weeklySucceededOther: p.github!.weeklySucceededOther!.map((v, i) => (i === 11 ? v + 1 : v)) } } : p)),
  } as Snapshot;
};

const wrap = (ui: React.ReactElement, snap: Snapshot) =>
  render(
    <SnapshotContext.Provider value={snap}>
      <FocusProvider>{ui}</FocusProvider>
    </SnapshotContext.Provider>,
  );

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

afterEach(() => {
  cleanup();
  window.location.hash = '';
});

/** Per drawn week: its total and its segments bottom to top. */
function bars(root: HTMLElement, testId: string) {
  return [...root.querySelectorAll<SVGGElement>(`[data-testid=${testId}-week]`)].map((g) => ({
    total: Number(g.dataset.total),
    segs: [...g.querySelectorAll<SVGRectElement>('rect[data-step]')].map((r) => ({ step: r.dataset.step!, value: Number(r.dataset.value), fill: r.style.fill, y: Number(r.getAttribute('y')) })),
  }));
}

const tableRows = (root: HTMLElement, testId: string) =>
  [...root.querySelectorAll(`[data-testid=${testId}-table] tbody tr`)].map((tr) => [...tr.querySelectorAll('th, td')].map((c) => c.textContent));

describe('1.4b Delivery view: successful deployments per week, by step', () => {
  it.each(MODES)('stacks the steps so each week adds up to its successful deployments (%s mode)', (_mode, snap) => {
    wrap(<DeliveryView params={new URLSearchParams()} />, snap);
    const block = screen.getByTestId('del-weekly');
    expect(within(block).getByRole('heading', { level: 2 })).toHaveTextContent(/^Successful deployments per week$/);
    expect(block).toHaveAttribute('data-split', 'step');
    expect(within(block).queryByTestId('del-weekly-note')).toBeNull();
    const weeks = bars(block, 'del-weekly-chart');
    expect(weeks).toHaveLength(12);
    snap.delivery!.weekly.forEach((w, i) => {
      expect(weeks[i].total, w.week).toBe(w.succeeded);
      expect(weeks[i].segs.reduce((a, s) => a + s.value, 0), w.week).toBe(w.succeeded);
      expect(Object.values(w.byStep!).reduce((a, n) => a + n, 0) + w.succeededOther!).toBe(w.succeeded);
    });
    // Failed and still running are not drawn: the made-up week of 28 Sep has 5 deployments, 3 successful.
    expect(weeks[10].total).toBe(3);
  });

  it('draws the steps bottom to top in path order, Production in the strongest tone, as the legend reads', () => {
    wrap(<DeliveryView params={new URLSearchParams()} />, gs);
    const block = screen.getByTestId('del-weekly');
    const legend = [...within(block).getByTestId('del-weekly-legend').querySelectorAll('li')];
    expect(legend.map((l) => l.textContent)).toEqual(['Dev', 'Validation', 'Production']);
    expect(legend.map((l) => l.dataset.step)).toEqual(STEPS);
    const w40 = bars(block, 'del-weekly-chart')[10]; // Dev 2, Production 1
    expect(w40.segs.map((s) => [s.step, s.value])).toEqual([['iac-apply-d', 2], ['iac-apply-p', 1]]);
    expect(w40.segs[1].y).toBeLessThan(w40.segs[0].y); // Production sits above Dev
    expect(w40.segs.map((s) => s.fill)).toEqual(['var(--chart-step-1)', 'var(--chart-step-3)']);
    // No signal colours: the bars take the data tonal variables only.
    for (const w of bars(block, 'del-weekly-chart')) for (const s of w.segs) expect(s.fill).toMatch(/^var\(--chart-step-/);
  });

  it('lists every week by step in the table, with the week total', () => {
    wrap(<DeliveryView params={new URLSearchParams()} />, gs);
    const block = screen.getByTestId('del-weekly');
    const table = within(block).getByTestId('del-weekly-chart-table');
    expect(within(table).getByText('Show as a table')).toBeInTheDocument();
    expect([...table.querySelectorAll('thead th')].map((th) => th.textContent)).toEqual(['Week', 'Dev', 'Validation', 'Production', 'Total']);
    const rows = tableRows(block, 'del-weekly-chart');
    expect(rows).toHaveLength(12);
    expect(rows[10]).toEqual(['Week of 28 Sep', '2', '0', '1', '3']);
    gs.delivery!.weekly.forEach((w, i) => expect(rows[i].at(-1)).toBe(String(w.succeeded)));
  });

  it('shows the week total and each step in the tooltip on hover and on keyboard focus', () => {
    wrap(<DeliveryView params={new URLSearchParams()} />, gs);
    const block = screen.getByTestId('del-weekly');
    const week = block.querySelectorAll<SVGGElement>('[data-testid=del-weekly-chart-week]')[10];
    expect(week).toHaveAttribute('aria-label', 'Week of 28 Sep: 3 successful deployments; Dev 2, Validation 0, Production 1');
    fireEvent.focus(week);
    const tip = within(block).getByRole('tooltip');
    expect(tip).toHaveTextContent('Week of 28 Sep');
    expect(tip).toHaveTextContent('3 successful deployments');
    expect([...tip.querySelectorAll('li')].map((l) => l.textContent)).toEqual(['Dev: 2', 'Validation: 0', 'Production: 1']);
    fireEvent.blur(week);
    expect(within(block).queryByRole('tooltip')).toBeNull();
  });

  it('adds "Other environments" on top, in grey, only when a week has one', () => {
    wrap(<DeliveryView params={new URLSearchParams()} />, withOther(gs));
    const block = screen.getByTestId('del-weekly');
    expect([...within(block).getByTestId('del-weekly-legend').querySelectorAll('li')].map((l) => l.textContent)).toEqual(['Dev', 'Validation', 'Production', 'Other environments']);
    expect(within(block).getByTestId('del-weekly-scope')).toHaveTextContent('All counted repositories; Dev, Validation, Production and other environments; failed and running deployments not counted.');
    const last = bars(block, 'del-weekly-chart')[11];
    expect(last.total).toBe(gs.delivery!.weekly[11].succeeded + 1);
    expect(last.segs.at(-1)).toMatchObject({ step: 'other', value: 1, fill: 'var(--chart-step-other)' });
    expect(tableRows(block, 'del-weekly-chart')[11].slice(-2)).toEqual(['1', String(last.total)]);
  });

  it.each(MODES)('with a domain filter, draws that domain\'s weeks from Delivery.byDomain (%s mode)', (_mode, snap) => {
    shell('#/delivery?d=hcp', snap);
    const block = screen.getByTestId('del-weekly');
    const hcp = snap.delivery!.byDomain!.hcp.weekly;
    const weeks = bars(block, 'del-weekly-chart');
    hcp.forEach((w, i) => {
      expect(weeks[i].total, w.week).toBe(w.succeeded);
      expect(Object.fromEntries(weeks[i].segs.map((s) => [s.step, s.value])), w.week).toEqual(Object.fromEntries(Object.entries(w.byStep!).filter(([, n]) => n > 0)));
    });
    // HCP is not the organisation: the week of 28 Sep has 1 success in HCP, 3 in all counted repositories.
    expect(weeks[10].total).toBe(1);
    expect(snap.delivery!.weekly[10].succeeded).toBe(3);
    expect(within(block).getByTestId('del-weekly-scope')).toHaveTextContent(/^Counted HCP repositories; /);
  });

  it('shows zeros, not the organisation\'s split, for a domain with no repositories', () => {
    // market-access is in the register but, here, has no entry in Delivery.byDomain: the zero scope is used.
    const d = gs.delivery!;
    const { 'market-access': _gone, ...rest } = d.byDomain!;
    const snap = { ...gs, delivery: { ...d, byDomain: rest } } as Snapshot;
    shell('#/delivery?d=market-access', snap);
    const block = screen.getByTestId('del-weekly');
    const weeks = bars(block, 'del-weekly-chart');
    expect(weeks).toHaveLength(12);
    expect(weeks.every((w) => w.total === 0 && w.segs.length === 0)).toBe(true);
    for (const row of tableRows(block, 'del-weekly-chart')) expect(row.slice(1)).toEqual(['0', '0', '0', '0']);
  });

  it.each(MODES)('falls back to the earlier chart with a note for a week built before the split (%s mode)', (_mode, snap) => {
    const old = oldWeek(snap);
    wrap(<DeliveryView params={new URLSearchParams()} />, old);
    const block = screen.getByTestId('del-weekly');
    expect(within(block).getByTestId('del-weekly-note')).toHaveTextContent(NOTE);
    expect(within(block).getByRole('heading', { level: 2 })).toHaveTextContent(/^Deployments per week$/);
    expect(within(block).getByTestId('del-weekly-scope')).toHaveTextContent('All counted repositories, all environments, any result.');
    expect(block.querySelectorAll('[data-testid=del-week]')).toHaveLength(12);
    expect(within(block).queryByTestId('del-weekly-chart')).toBeNull();
    cleanup();
    shell('#/delivery?d=hcp', old);
    expect(screen.getByTestId('del-weekly-note')).toHaveTextContent(NOTE);
  });
});

describe('1.4b zero scope: domainDelivery for a domain with no entry in byDomain', () => {
  const d = gs.delivery!;
  it('zeroes byStep and succeededOther with every other count, keeping every step', () => {
    const z = domainDelivery(d, 'no-such-domain');
    expect(z.weekly).toHaveLength(d.weekly.length);
    expect(d.weekly.some((w) => w.succeeded > 0 && Object.values(w.byStep!).some((n) => n > 0))).toBe(true); // the organisation has some
    for (const w of z.weekly) {
      expect(w.byStep).toEqual({ 'iac-apply-d': 0, 'iac-apply-v': 0, 'iac-apply-p': 0 });
      expect(Object.keys(w.byStep!)).toEqual(STEPS);
      expect(w.succeededOther).toBe(0);
      expect([w.deploys, w.succeeded, w.prodSuccess]).toEqual([0, 0, 0]);
    }
    expect(deliveryStepWeeks(z)!.totals).toEqual(Array(12).fill(0));
  });
  it('leaves the split absent for a week built before it, so the view still falls back', () => {
    const old = { ...d, weekly: d.weekly.map(strip) } as Delivery;
    const z = domainDelivery(old, 'no-such-domain');
    for (const w of z.weekly) expect('byStep' in w || 'succeededOther' in w).toBe(false);
    expect(deliveryStepWeeks(z)).toBeUndefined();
  });
});

describe('1.4b product page: successful deployments per week in this repository, by step', () => {
  it.each(MODES)('stacks the repository\'s steps, adding up to its successes (%s mode)', (_mode, snap) => {
    wrap(<ProductView urn="nxd:dp-ops-crmsys" />, snap);
    const block = screen.getByTestId('platform-github');
    expect(within(block).getByRole('heading', { level: 3, name: 'Successful deployments per week' })).toBeInTheDocument();
    expect(within(block).getByTestId('delivery-weeks-scope')).toHaveTextContent('This repository; Dev, Validation and Production; failed and running deployments not counted.');
    expect([...within(block).getByTestId('delivery-weeks-legend').querySelectorAll('li')].map((l) => l.textContent)).toEqual(['Dev', 'Validation', 'Production']);
    const g = snap.products.find((p) => p.urn === 'nxd:dp-ops-crmsys')!.github!;
    const expected = g.weekly.map((_, i) => STEPS.reduce((a, e) => a + g.weeklyByStep![e][i], 0) + g.weeklySucceededOther![i]);
    const weeks = bars(block, 'delivery-weeks');
    expect(weeks.map((w) => w.total)).toEqual(expected);
    expect(weeks.map((w) => w.total)).toEqual([0, 1, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1]);
    // The earlier count of every deployment is larger: failed and running deployments are not in the chart.
    expect(g.weekly).toEqual([0, 1, 0, 0, 0, 0, 0, 0, 0, 1, 2, 2]);
    expect(weeks[10].segs.map((s) => s.step)).toEqual(['iac-apply-d']);
    expect(weeks[11].segs.map((s) => [s.step, s.fill])).toEqual([['iac-apply-p', 'var(--chart-step-3)']]);
    expect(tableRows(block, 'delivery-weeks')[11]).toEqual(['Week of 5 Oct', '0', '0', '1', '1']);
    expect(within(block).queryByTestId('delivery-weeks-note')).toBeNull();
  });

  it('aligns the product weeks with the Delivery view\'s weeks', () => {
    const data = productStepWeeks(gs.delivery, gs.products.find((p) => p.urn === 'nxd:dp-ops-crmsys')!.github!)!;
    expect(data.starts).toEqual(gs.delivery!.weekly.map((w) => w.start));
  });

  it('adds "Other environments" for the repository only when it has one', () => {
    wrap(<ProductView urn="nxd:dp-ops-crmsys" />, withOther(gs));
    const block = screen.getByTestId('platform-github');
    expect([...within(block).getByTestId('delivery-weeks-legend').querySelectorAll('li')].map((l) => l.textContent)).toEqual(['Dev', 'Validation', 'Production', 'Other environments']);
    expect(bars(block, 'delivery-weeks')[11].total).toBe(2);
    cleanup();
    wrap(<ProductView urn="nxd:dp-hcp-hcp-master" />, withOther(gs));
    expect(within(screen.getByTestId('delivery-weeks-legend')).queryByText('Other environments')).toBeNull();
  });

  it.each(MODES)('falls back to the earlier bars with a note for a week built before the split (%s mode)', (_mode, snap) => {
    wrap(<ProductView urn="nxd:dp-ops-crmsys" />, oldWeek(snap));
    const block = screen.getByTestId('platform-github');
    expect(within(block).getByTestId('delivery-weeks-note')).toHaveTextContent(NOTE);
    expect(within(block).getByRole('heading', { level: 3, name: 'Deployments per week' })).toBeInTheDocument();
    expect(within(block).getByTestId('delivery-weeks')).toHaveAttribute('aria-label', 'Deployments per week in this repository, last 12 weeks: 0, 1, 0, 0, 0, 0, 0, 0, 0, 1, 2, 2');
  });
});
