/* Independent QA of roadmap 1.4b (successful deployments per week by step) and 1.9 (health in three states).
   Each test would fail if the decision were implemented wrongly. Made-up fixtures only: the GitHub golden snapshot
   and the showcase week, plus edits made here. */

import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { SnapshotContext } from '@/lib/context';
import { FocusProvider } from '@/lib/focus';
import { Shell } from '@/App';
import { domainDelivery } from '@/lib/select';
import { deliveryStepWeeks } from '@/components/StepWeekChart';
import DeliveryView from '@/views/DeliveryView';
import QuarterSummary from '@/components/QuarterSummary';
import { healthOf, healthState } from '@/lib/quarter';
import { HEALTH, healthLabel, type Health } from '@/lib/theme';
import githubGolden from '../../../tests/fixtures/golden/github-2026-W41.json';
import showcase from '../../../tests/fixtures/showcase/2026-W47.json';
import type { DeliveryWeek, HealthItem, Snapshot } from '@/types/snapshot';

const gs = githubGolden as unknown as Snapshot;
const sc = showcase as unknown as Snapshot;
const SNAPS = [['github golden', gs], ['showcase', sc]] as const;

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

const LABEL: Record<string, string> = { 'iac-apply-d': 'Dev', 'iac-apply-v': 'Validation', 'iac-apply-p': 'Production', other: 'Other environments' };

/** What a week must show, from the snapshot alone: every step in path order, then other when the scope has any. */
function expectedWeek(w: DeliveryWeek, withOther: boolean): [string, number][] {
  const rows: [string, number][] = Object.entries(w.byStep!).map(([k, v]) => [k, v]);
  if (withOther) rows.push(['other', w.succeededOther ?? 0]);
  return rows;
}

// --- 1.4b ---------------------------------------------------------------------------------------------------------

describe('QA 1.4b every scope, every week: bars, tooltip and table equal the snapshot', () => {
  it.each(SNAPS)('organisation and each domain (%s)', (_n, snap) => {
    const d = snap.delivery!;
    const scopes: [string, DeliveryWeek[]][] = [['', d.weekly], ...Object.entries(d.byDomain!).map(([k, v]) => [k, v.weekly] as [string, DeliveryWeek[]])];
    for (const [dom, weeks] of scopes) {
      shell(dom ? `#/delivery?d=${dom}` : '#/delivery', snap);
      const block = screen.getByTestId('del-weekly');
      const withOther = weeks.some((w) => (w.succeededOther ?? 0) > 0);
      const legend = [...within(block).getByTestId('del-weekly-legend').querySelectorAll('li')].map((l) => l.dataset.step);
      expect(legend, dom).toEqual([...Object.keys(weeks[0].byStep!), ...(withOther ? ['other'] : [])]);
      const gs_ = [...block.querySelectorAll<SVGGElement>('[data-testid=del-weekly-chart-week]')];
      expect(gs_).toHaveLength(12);
      const rows = [...block.querySelectorAll('[data-testid=del-weekly-chart-table] tbody tr')];
      weeks.forEach((w, i) => {
        const want = expectedWeek(w, withOther);
        const total = want.reduce((a, [, v]) => a + v, 0);
        expect(total, `${dom} ${w.week}`).toBe(w.succeeded);
        // segments: the non-zero steps, bottom (largest y) to top in legend order
        const segs = [...gs_[i].querySelectorAll<SVGRectElement>('rect[data-step]')]
          .map((r) => ({ step: r.dataset.step!, value: Number(r.dataset.value), y: Number(r.getAttribute('y')) }))
          .sort((a, b) => b.y - a.y);
        expect(segs.map((s) => [s.step, s.value]), `${dom} ${w.week}`).toEqual(want.filter(([, v]) => v > 0));
        expect(Number(gs_[i].dataset.total)).toBe(total);
        // tooltip
        fireEvent.focus(gs_[i]);
        const tip = within(block).getByRole('tooltip');
        expect([...tip.querySelectorAll('li')].map((l) => l.textContent), `${dom} ${w.week}`).toEqual(want.map(([k, v]) => `${LABEL[k]}: ${v}`));
        expect(tip).toHaveTextContent(`${total} successful ${total === 1 ? 'deployment' : 'deployments'}`);
        fireEvent.blur(gs_[i]);
        // table
        const cells = [...rows[i].querySelectorAll('td')].map((c) => Number(c.textContent));
        expect(cells, `${dom} ${w.week}`).toEqual([...want.map(([, v]) => v), total]);
      });
      cleanup();
    }
  }, 60000);

  it.each(SNAPS)('the domains add up to the organisation, per step and per week (%s)', (_n, snap) => {
    const d = snap.delivery!;
    const org = deliveryStepWeeks(d)!;
    const parts = snap.domains.map((dom) => deliveryStepWeeks(domainDelivery(d, dom.id))!);
    const counted = new Set(d.repos.filter((r) => !r.excluded).map((r) => r.domain));
    for (const dom of snap.domains) if (!counted.has(dom.id)) expect(deliveryStepWeeks(domainDelivery(d, dom.id))!.totals, dom.id).toEqual(Array(12).fill(0));
    // 'unknown' may be a byDomain key that is not a register domain
    for (const k of Object.keys(d.byDomain!)) if (!snap.domains.some((x) => x.id === k)) parts.push(deliveryStepWeeks(domainDelivery(d, k))!);
    for (const s of org.series) {
      const sum = org.starts.map((_, i) => parts.reduce((a, p) => a + (p.series.find((x) => x.id === s.id)?.values[i] ?? 0), 0));
      expect(sum, s.id).toEqual(s.values);
    }
  });

  // Known defect (QA 2026-11-23, reported to the PO): MIN_SEG lifts small segments to 4px, so a full bar overshoots
  // the top tick by about 4.7px here. it.fails keeps the suite green and turns red once the chart is fixed; then make
  // this a plain it().
  it('keeps every bar inside the plot, even with a small step under a full one', () => {
    // Made up: in the last week Dev 1, Validation 1, Production 98 (the axis tops at 100).
    const d = gs.delivery!;
    const weekly = d.weekly.map((w, i) => (i === 11 ? { ...w, succeeded: 100, prodSuccess: 98, byStep: { 'iac-apply-d': 1, 'iac-apply-v': 1, 'iac-apply-p': 98 }, succeededOther: 0 } : w));
    wrap(<DeliveryView params={new URLSearchParams()} />, { ...gs, delivery: { ...d, weekly } } as Snapshot);
    const week = screen.getAllByTestId('del-weekly-chart-week')[11];
    const tops = [...week.querySelectorAll('rect[data-step]')].map((r) => Number(r.getAttribute('y')));
    const grid = [...screen.getByTestId('del-weekly-chart').querySelectorAll('line')].map((l) => Number(l.getAttribute('y1')));
    const plotTop = Math.min(...grid); // the top tick (100)
    expect(Math.min(...tops)).toBeGreaterThanOrEqual(plotTop - 0.5);
  });

  it('says nothing about "any result" on any page of a week with the split', () => {
    const urn = gs.products.find((p) => p.github)!.urn;
    for (const hash of ['#/', '#/delivery', '#/delivery?d=hcp', `#/products/${urn}`, '#/definitions']) {
      shell(hash, gs);
      const text = document.body.textContent ?? '';
      expect(text, hash).not.toMatch(/any result/i);
      expect(text, hash).not.toMatch(/(^|[^l] )Deployments per week/); // only "Successful deployments per week"
      cleanup();
    }
  });
});

// Colour contrast (3:1, Production strongest, screen and print) is in tests/acceptance/test_qa_steps_health.py,
// which reads tokens.css directly; AT-E2E-67 checks the computed colours in the browser.

// --- 1.9 ----------------------------------------------------------------------------------------------------------

/** The decision from its words (exact arithmetic): expected = round half up of target x day / days. */
function firstPrinciples(certified: number, target: number, day: number, days: number): { status: Health; ahead: boolean } {
  const twice = 2 * target * day; // expected = floor(target*day/days + 1/2) = floor((2*target*day + days) / (2*days))
  const expected = Math.floor((twice + days) / (2 * days));
  if (expected === 0) return { status: 'on-track', ahead: certified > 0 };
  const status: Health = certified * 10 >= expected * 9 ? 'on-track' : certified * 10 >= expected * 7 ? 'at-risk' : 'off-track';
  return { status, ahead: certified * 10 >= expected * 11 };
}

describe('QA 1.9 the app shows the words the decision gives, over a grid', () => {
  it('current and legacy items read as three states, "(ahead of pace)" only on On track', () => {
    const allowed = new Set(['On track', 'On track (ahead of pace)', 'At risk', 'Off track']);
    for (const days of [90, 91, 92])
      for (let day = 1; day <= days; day += 3)
        for (let target = 1; target <= 30; target++)
          for (let certified = 0; certified <= target + 3; certified++) {
            const { status, ahead } = firstPrinciples(certified, target, day, days);
            const word = `${HEALTH[status].label}${ahead ? ' (ahead of pace)' : ''}`;
            const item = { quarter: '2026-Q4', scope: 'x', status, ahead, certified, target } as unknown as HealthItem;
            expect(healthLabel(healthState(item))).toBe(word);
            // the same verdict as written before 2026-11-23
            const legacy = { ...item, status: ahead && status === 'on-track' ? 'ahead' : status, ahead: undefined } as unknown as HealthItem;
            expect(healthLabel(healthState(legacy))).toBe(word);
            expect(allowed.has(word)).toBe(true);
          }
  });
});

const legacy = (snap: Snapshot): Snapshot =>
  ({
    ...snap,
    health: snap.health!.map((h) => {
      if (h.quarter !== snap.quarter || !h.ahead) return h;
      const { ahead: _a, ...rest } = h;
      return { ...rest, status: 'ahead' };
    }),
  }) as Snapshot;

describe('QA 1.9 board, summary and wording', () => {
  it.each([['current', sc], ['legacy', legacy(sc)]] as const)('three columns, worst first; each domain in the column of its recomputed health (%s)', (_k, snap) => {
    wrap(<QuarterSummary />, snap);
    const cols = [...screen.getByTestId('status-board').querySelectorAll('section')].map((s) => s.dataset.testid);
    expect(cols).toEqual(['board-off-track', 'board-at-risk', 'board-on-track']);
    const asOf = new Date(`${sc.asOfDate}T00:00:00Z`);
    const qStart = Date.UTC(2026, 9, 1);
    const day = Math.round((asOf.getTime() - qStart) / 86400000) + 1;
    for (const h of sc.health!.filter((x) => x.quarter === sc.quarter && x.target !== null && x.scope !== 'org')) {
      if (!sc.products.some((p) => p.domain === h.scope)) continue;
      const { status } = firstPrinciples(h.certified, h.target!, day, 92);
      expect(within(screen.getByTestId(`board-${status}`)).getByTestId(`domain-health-${h.scope}`)).toBeInTheDocument();
    }
    expect(screen.getByTestId('quarter-not-on-track')).toHaveTextContent('Market access and G&A are off track. TechOps is at risk.');
    expect(document.body.textContent).not.toMatch(/Ahead|Behind/); // textContent runs words together: no \b
  });

  it('a legacy org "ahead" reads On track in the verdict', () => {
    const snap = {
      ...sc,
      health: sc.health!.map((h) => (h.quarter === sc.quarter && h.scope === 'org' ? { ...h, status: 'ahead', ahead: undefined } : h)),
    } as unknown as Snapshot;
    expect(healthOf(snap, 'org')).toMatchObject({ status: 'on-track', ahead: true });
    wrap(<QuarterSummary />, snap);
    expect(screen.getByTestId('quarter-verdict')).toHaveTextContent(/^On track\. /);
  });

  it('no page says "Behind" or "Ahead" except the flag list; never next to a health word for the same domain', () => {
    const notOnTrack = sc.health!.filter((h) => h.quarter === sc.quarter && (h.status === 'at-risk' || h.status === 'off-track') && h.scope !== 'org').map((h) => h.scope);
    expect(notOnTrack.length).toBeGreaterThan(0);
    const urn = sc.products[0].urn;
    const hashes = ['#/', '#/products', `#/products/${urn}`, '#/delivery', '#/dependencies', ...notOnTrack.map((d) => `#/domain/${d}`), ...notOnTrack.map((d) => `#/?d=${d}`)];
    for (const snap of [sc, legacy(sc)]) {
      for (const hash of hashes) {
        shell(hash, snap);
        expect(document.body.textContent, hash).not.toMatch(/Behind|Ahead/);
        cleanup();
      }
      shell('#/definitions', snap);
      const flags = screen.getByRole('region', { name: 'Flags' });
      const outside = (document.body.textContent ?? '').replace(flags.textContent ?? '', '');
      expect(flags.textContent).toMatch(/Behind/);
      expect(outside).not.toMatch(/Behind|Ahead/);
      cleanup();
    }
  }, 60000);
});
