/* Roadmap 1.9: domain health in three states, On track / At risk / Off track (ADR-003 revision 2026-11-23).
   "Ahead of pace" is a detail of On track (HealthItem.ahead), shown in tooltips and on the domain page, never a
   column or badge of its own. A legacy "ahead" in a snapshot approved before then reads as On track. The BEHIND
   flag keeps its label "Behind" in the flag list; where the health word is shown, the flag word is not.
   Fixture: the made-up showcase week (gates mode). */

import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen, within } from '@testing-library/react';
import { SnapshotContext } from '@/lib/context';
import { FocusProvider } from '@/lib/focus';
import QuarterSummary, { verdict } from '@/components/QuarterSummary';
import DefinitionsView from '@/views/DefinitionsView';
import DomainView from '@/views/DomainView';
import { healthOf, healthState } from '@/lib/quarter';
import { HEALTH, HEALTH_COLUMNS, healthLabel } from '@/lib/theme';
import showcase from '../../../tests/fixtures/showcase/2026-W47.json';
import type { HealthItem, Snapshot } from '@/types/snapshot';

const sc = showcase as unknown as Snapshot;

/** The same week as approved before 2026-11-23: HCP and R&D carry the old fourth state "ahead", no ahead detail. */
const legacy = {
  ...sc,
  health: sc.health!.map((h) => {
    if (h.quarter !== sc.quarter || !h.ahead) return h;
    const { ahead: _a, ...rest } = h;
    return { ...rest, status: 'ahead' };
  }),
} as Snapshot;

const wrap = (ui: React.ReactElement, snap: Snapshot) =>
  render(
    <SnapshotContext.Provider value={snap}>
      <FocusProvider>{ui}</FocusProvider>
    </SnapshotContext.Provider>,
  );

afterEach(cleanup);

describe('1.9 health states', () => {
  it('has three current-quarter states and calls at-risk "At risk"', () => {
    expect(HEALTH_COLUMNS.open).toEqual(['off-track', 'at-risk', 'on-track']);
    expect(HEALTH_COLUMNS.open.map((st) => HEALTH[st].label)).toEqual(['Off track', 'At risk', 'On track']);
    expect(Object.values(HEALTH).map((h) => h.label)).not.toContain('Behind');
    expect(Object.values(HEALTH).map((h) => h.label)).not.toContain('Ahead');
  });

  it('reads a legacy "ahead" as On track, ahead of pace', () => {
    const old = legacy.health!.find((h) => h.quarter === sc.quarter && h.scope === 'hcp')!;
    expect(old.status).toBe('ahead');
    expect(healthState(old)).toMatchObject({ status: 'on-track', ahead: true });
    expect(healthOf(legacy, 'hcp')).toMatchObject({ status: 'on-track', ahead: true });
    expect(HEALTH.ahead.label).toBe('On track');
    expect(healthLabel(old)).toBe('On track');
  });

  it('says "On track (ahead of pace)" in the detail, never as a state', () => {
    const hcp = healthOf(sc, 'hcp')!;
    expect(hcp).toMatchObject({ status: 'on-track', ahead: true });
    expect(healthLabel(hcp)).toBe('On track (ahead of pace)');
    expect(verdict(hcp)).toMatch(/^On track \(ahead of pace\): 2 live, \d+ expected by today, target 2\.$/);
    expect(verdict(healthOf(sc, 'patient')!)).toMatch(/^On track: /);
    expect(verdict(healthOf(sc, 'techops')!)).toMatch(/^At risk: 3 live/);
    // ahead is only a detail of On track
    expect(healthLabel({ status: 'at-risk', ahead: true } as HealthItem)).toBe('At risk');
  });
});

describe('1.9 status board and summary', () => {
  it.each([['current', sc], ['legacy', legacy]] as const)('puts ahead-of-pace domains in the On track column, with the detail on hover (%s snapshot)', (_kind, snap) => {
    wrap(<QuarterSummary />, snap);
    expect(screen.queryByTestId('board-ahead')).toBeNull();
    expect(screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent?.replace(/\d+$/, ''))).toEqual(['Off track', 'At risk', 'On track']);
    const board = screen.getByTestId('board-on-track');
    for (const id of ['hcp', 'r-and-d']) {
      const pill = within(board).getByTestId(`domain-health-${id}`);
      expect(pill).toHaveAttribute('data-ahead', 'true');
      expect(pill.getAttribute('title')).toMatch(/On track \(ahead of pace\)$/);
      expect(pill.getAttribute('aria-label')).toMatch(/live\. On track \(ahead of pace\)$/);
    }
    const patient = within(board).getByTestId('domain-health-patient');
    expect(patient).not.toHaveAttribute('data-ahead');
    expect(patient.getAttribute('title')).toMatch(/live\. On track$/);
  });

  it('names the domains not on track by their health word, not "behind"', () => {
    wrap(<QuarterSummary />, sc);
    const line = screen.getByTestId('quarter-not-on-track');
    expect(line).toHaveTextContent('Market access and G&A are off track. TechOps is at risk.');
    expect(line.textContent).not.toMatch(/behind/i);
    expect(screen.getByTestId('quarter-verdict')).toHaveTextContent(/^At risk\. /);
  });
});

describe('1.9 domain page', () => {
  it('shows the health word, with "(ahead of pace)" as its detail', () => {
    wrap(<DomainView id="hcp" />, sc);
    const badge = screen.getByTestId('domain-view').querySelector('[data-health]')!;
    expect(badge).toHaveTextContent(/^On track$/);
    expect(badge).toHaveAttribute('title', 'On track (ahead of pace)');
    expect(screen.getByTestId('domain-ahead')).toHaveTextContent('(ahead of pace)');
    cleanup();
    wrap(<DomainView id="techops" />, sc);
    expect(screen.getByTestId('domain-view').querySelector('[data-health]')).toHaveTextContent(/^At risk$/);
    expect(screen.queryByTestId('domain-ahead')).toBeNull();
    expect(screen.getByTestId('domain-view').textContent).not.toMatch(/\bBehind\b/);
  });
});

describe('1.9 Definitions page', () => {
  it('defines three bands plus No target, and keeps the BEHIND flag labelled "Behind"', () => {
    wrap(<DefinitionsView />, sc);
    const section = screen.getByRole('region', { name: 'Domain health' });
    const badges = [...section.querySelectorAll('[data-health]')].map((b) => b.textContent);
    expect(badges).toEqual(['On track', 'At risk', 'Off track', 'No target set']);
    expect(section).toHaveTextContent('90% or more of the expected number.');
    expect(section).toHaveTextContent('"On track (ahead of pace)"');
    expect(section.textContent).not.toMatch(/109%|Behind|Ahead\b/);
    const flag = sc.registry.flags.find((f) => f.code === 'BEHIND')!;
    expect(flag.label).toBe('Behind');
    expect(screen.getByText(flag.definition)).toBeInTheDocument();
  });
});
