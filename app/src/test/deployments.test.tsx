/* QA for roadmap item 1.4: every deployment count on screen is labelled with a term the Definitions page defines,
   in both modes, and nothing calls a deployment a commit, a pull request or a merge. Fixtures: the made-up GitHub
   golden snapshot (gates mode) and the same with the gate dates removed (platform mode). */

import { describe, expect, it } from 'vitest';
import { cleanup, render, screen, within } from '@testing-library/react';
import { SnapshotContext } from '@/lib/context';
import { FocusProvider } from '@/lib/focus';
import githubGolden from '../../../tests/fixtures/golden/github-2026-W41.json';
import DefinitionsView from '@/views/DefinitionsView';
import DeliveryView from '@/views/DeliveryView';
import ProductView from '@/views/ProductView';
import ProductTable from '@/components/ProductTable';
import { TechnicalReadiness } from '@/components/StatStrip';
import type { Snapshot } from '@/types/snapshot';

const gs = githubGolden as unknown as Snapshot;
const ng = { ...gs, products: gs.products.map((p) => ({ ...p, gates: [] })) } as Snapshot;
const MODES = [['gates', gs], ['platform', ng]] as const;

const wrap = (ui: React.ReactElement, snap: Snapshot) =>
  render(
    <SnapshotContext.Provider value={snap}>
      <FocusProvider>{ui}</FocusProvider>
    </SnapshotContext.Provider>,
  );

/** Every term (dt) and metric label on the Definitions page. */
function definedTerms(snap: Snapshot): string[] {
  const { container } = wrap(<DefinitionsView />, snap);
  const terms = [...container.querySelectorAll('dt, th[scope=row], td')].map((e) => e.textContent?.trim() ?? '');
  cleanup();
  return terms;
}

const NOT_A_DEPLOYMENT = /\b(commits?|pull requests?|PRs?|merges?|merged|merging)\b/i;

describe('1.4 QA: deployment counts carry a defined label', () => {
  it.each(MODES)('defines every deployment count of the Delivery view on the Definitions page (%s mode)', (_mode, snap) => {
    const terms = definedTerms(snap);
    wrap(<DeliveryView params={new URLSearchParams()} />, snap);
    const shown = [
      within(screen.getByTestId('del-weekly')).getByRole('heading', { level: 2 }).textContent!,
      within(screen.getByTestId('del-deploys')).getByText(/^Successful deployments, \d+ days$/).textContent!,
    ];
    for (const label of shown) expect(terms, `"${label}" is shown but not defined in ${_mode} mode`).toContain(label);
  });

  it.each(MODES)('defines the product page counts (%s mode)', (_mode, snap) => {
    const terms = definedTerms(snap);
    wrap(<ProductView urn="nxd:dp-ops-crmsys" />, snap);
    const block = screen.getByTestId('platform-github');
    expect(within(block).getByRole('heading', { level: 3, name: 'Successful deployments per week' })).toBeInTheDocument();
    expect(terms).toContain('Successful deployments per week');
    expect(terms).not.toContain('Deployments per week');
    expect(terms).toContain('Successful production deployment');
    expect(within(block).getByTestId('delivery-weeks-scope')).toHaveTextContent('This data product; Dev, Validation and Production; failed and running deployments not counted.');
  });
});

describe('1.4 QA: no deployment count is called a commit, pull request or merge', () => {
  it.each(MODES)('keeps commits, pull requests and merges out of the deployment counts and definitions (%s mode)', (_mode, snap) => {
    wrap(<DefinitionsView />, snap);
    expect(screen.getByTestId('deployment-defs').textContent).not.toMatch(NOT_A_DEPLOYMENT);
    cleanup();
    wrap(<DeliveryView params={new URLSearchParams()} />, snap);
    for (const id of ['del-weekly', 'del-deploys', 'del-funnel']) expect(screen.getByTestId(id).textContent, id).not.toMatch(NOT_A_DEPLOYMENT);
    cleanup();
    wrap(<ProductView urn="nxd:dp-ops-crmsys" />, snap);
    for (const id of ['github-last-prod', 'github-delivery', 'delivery-weeks-scope']) expect(screen.getByTestId(id).textContent, id).not.toMatch(NOT_A_DEPLOYMENT);
  });

  it('never uses "deploy" as a noun in gates mode either', () => {
    for (const ui of [<DeliveryView params={new URLSearchParams()} />, <ProductView urn="nxd:dp-ops-crmsys" />, <ProductView urn="nxd:dp-hcp-hcp-master" />, <DefinitionsView />, <ProductTable products={gs.products} />, <TechnicalReadiness />]) {
      const { container } = wrap(ui, gs);
      expect(container.textContent).not.toMatch(/\bdeploys?\b/i);
      cleanup();
    }
  });
});

describe('1.4 QA: success-only counts say "successful" on the readiness strip', () => {
  it('titles the "no production deployment" tile "Not yet in production" (user decision 2026-12-01: not a failure)', () => {
    wrap(<TechnicalReadiness />, gs);
    const tile = screen.getByTestId('tile-link-no_prod_deploy-org').closest('div.flex-col')!;
    expect(within(tile as HTMLElement).getByRole('heading', { level: 3 }).textContent).toBe('Not yet in production');
    expect(tile.getAttribute('class')).not.toMatch(/sig-red/);
  });
  it('keeps "median" in the production deployment frequency title, as the registry label does', () => {
    wrap(<TechnicalReadiness />, gs);
    const tile = screen.getByTestId('tile-link-prod_deploy_frequency-org').closest('div.flex-col')!;
    expect(within(tile as HTMLElement).getByRole('heading', { level: 3 }).textContent).toMatch(/median/i);
  });
});
