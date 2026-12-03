import { describe, expect, it } from 'vitest';
import { successShare } from '@/lib/format';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { SnapshotContext } from '@/lib/context';
import { FocusProvider } from '@/lib/focus';
import QuarterSummary from '@/components/QuarterSummary';
import FlagBadge from '@/components/FlagBadge';
import DomainSummaryTable from '@/components/DomainSummaryTable';
import ProductTable from '@/components/ProductTable';
import HiveMap from '@/components/HiveMap';
import StageMark from '@/components/StageMark';
import TrendChart from '@/components/TrendChart';
import AttentionList from '@/components/AttentionList';
import { QuarterContext, quarterSnapshot } from '@/lib/quarter';
import { fitName, namePad, textWidth } from '@/lib/hive';
import golden from '../../../tests/fixtures/golden/2026-W41.json';
import platformGolden from '../../../tests/fixtures/golden/platform-2026-W41.json';
import githubGolden from '../../../tests/fixtures/golden/github-2026-W41.json';
import showcase from '../../../tests/fixtures/showcase/2026-W47.json';
import ReportingStrip, { CoverageNote } from '@/components/Coverage';
import StatStrip, { TechnicalReadiness } from '@/components/StatStrip';
import ProductView from '@/views/ProductView';
import ExecView from '@/views/ExecView';
import DefinitionsView from '@/views/DefinitionsView';
import DependenciesView from '@/views/DependenciesView';
import DeliveryView, { DeliveryHealth, DeliverySummary } from '@/views/DeliveryView';
import { filterProducts } from '@/lib/select';
import Header from '@/components/Header';
import { Shell } from '@/App';
import { DEV_BANNER_TEXT, FEEDBACK_TEXT, FEEDBACK_URL } from '@/components/DevBanner';
import { PlatformMark } from '@/components/StageMark';
import { failingProducts, hasGates, platformStage, platformStages } from '@/lib/platform';
import type { Snapshot } from '@/types/snapshot';

const s = golden as unknown as Snapshot;
const wrap = (ui: React.ReactElement, snap: Snapshot = s) =>
  render(
    <SnapshotContext.Provider value={snap}>
      <FocusProvider>{ui}</FocusProvider>
    </SnapshotContext.Provider>,
  );

const sc = showcase as unknown as Snapshot;

describe('QuarterSummary', () => {
  it('leads with one sentence: health, live against expected, the target', () => {
    wrap(<QuarterSummary />, sc);
    const link = screen.getByTestId('tile-link-certified_qtd-org');
    expect(link).toHaveAttribute('href', '#/products?metric=certified_qtd&scope=org');
    expect(screen.getByText('of 23 data products')).toBeInTheDocument();
    const lead = screen.getByTestId('quarter-verdict');
    expect(lead).toHaveAttribute('data-health', 'at-risk');
    expect(lead).toHaveTextContent('At risk. 11 data products live.');
    expect(screen.getByTestId('quarter-expected')).toHaveTextContent('13 expected by today.');
    expect(screen.getByTestId('quarter-target')).toHaveTextContent('Quarter target: 23 by 31 December.');
    expect(screen.queryByTestId('quarter-key')).toBeNull(); // the ring names its parts on hover instead
    const hit = screen.getAllByTestId('ring-hit')[0];
    const at = (turn: number) => {
      const r = (168 - 15) / 2 - 1;
      const a = turn * 2 * Math.PI - Math.PI / 2;
      return { clientX: 84 + r * Math.cos(a), clientY: 84 + r * Math.sin(a) };
    };
    fireEvent.mouseMove(hit, at(0.2)); // 0.2 of the circle: inside the 11 of 23 live
    expect(screen.getByTestId('ring-tip')).toHaveTextContent('11 live');
    fireEvent.mouseMove(hit, at(13 / 23)); // the tick
    expect(screen.getByTestId('ring-tip')).toHaveTextContent('13 expected by today');
    fireEvent.mouseMove(hit, at(0.95)); // the red part
    expect(screen.getByTestId('ring-tip')).toHaveTextContent(/\d+ not planned, 3 of them late/);
    fireEvent.mouseLeave(hit);
    expect(screen.queryByTestId('ring-tip')).toBeNull();
    expect(screen.queryByText(/Is the quarter on track/)).toBeNull();
  });
  it('puts every domain as a certified/target pill in the column of its health', () => {
    wrap(<QuarterSummary />, sc);
    const expected: Record<string, [string, string, number]> = {
      'market-access': ['off-track', '0/3', 0],
      'g-and-a': ['off-track', '1/4', 0.25],
      techops: ['at-risk', '3/7', 0.43],
      patient: ['on-track', '1/2', 0.5],
      'revenue-vials': ['on-track', '1/1', 1],
      'medical-affairs': ['on-track', '1/2', 0.5],
      hcp: ['on-track', '2/2', 1],
      'r-and-d': ['on-track', '2/2', 1],
    };
    for (const [id, [status, frac, done]] of Object.entries(expected)) {
      const pill = within(screen.getByTestId(`board-${status}`)).getByTestId(`domain-health-${id}`);
      expect(pill).toHaveTextContent(frac);
      expect(Number(pill.getAttribute('data-done'))).toBeCloseTo(done, 2);
      expect(parseFloat(within(pill).getByTestId('pill-fill').style.width)).toBeCloseTo(done * 100, 0);
    }
    expect(screen.getAllByText('live / target')).toHaveLength(3); // one visible, two keep the columns aligned
    expect(within(screen.getByTestId('board-off-track')).getByRole('heading').querySelector('[data-icon=stop]')).not.toBeNull();
    expect(within(screen.getByTestId('board-on-track')).getByRole('heading').querySelector('[data-icon=check]')).not.toBeNull();
    expect(screen.queryByTestId('board-ahead')).toBeNull(); // three columns: ahead of pace is a detail of On track
    expect(screen.getByTestId('no-target')).toHaveTextContent('No target: Channel partner');
    expect(screen.queryByTestId('domain-health-logistics')).toBeNull(); // no products, no target
    expect(screen.queryByText(/TechOps · R&D/)).toBeNull();
    expect(within(screen.getByTestId('board-at-risk')).getByRole('heading')).toHaveTextContent('At risk');
  });
  it('reports a closed quarter as above, met or below target', () => {
    render(
      <QuarterContext.Provider value={{ quarter: '2026-Q3', current: '2026-Q4', closed: true, options: ['2026-Q1', '2026-Q2', '2026-Q3', '2026-Q4'] }}>
        <SnapshotContext.Provider value={quarterSnapshot(s, '2026-Q3')}>
          <QuarterSummary />
        </SnapshotContext.Provider>
      </QuarterContext.Provider>,
    );
    expect(screen.getByTestId('quarter-verdict')).toHaveTextContent('Below target. 4 of 6 data products went live in Q3 2026.');
    expect(within(screen.getByTestId('board-below-target')).getByRole('heading').querySelector('[data-icon=trend-down]')).not.toBeNull();
    expect(screen.getByTestId('board-below-target')).toBeInTheDocument();
    expect(screen.queryByTestId('board-at-risk')).toBeNull();
  });
});

describe('StatStrip', () => {
  it('links each figure to the products behind it, labels self-reported values and lists values when n is small', () => {
    wrap(<StatStrip scope="r-and-d" />);
    expect(screen.getByTestId('tile-link-cycle_time_g1_g4-r-and-d')).toHaveAttribute('data-count', '2');
    expect(screen.getAllByText('Self-reported').length).toBeGreaterThan(0);
    expect(screen.getByText(/n = 2 · 142, 176/)).toBeInTheDocument();
  });
  it('shows a dash with a reason instead of a null', () => {
    wrap(<StatStrip scope="techops" />);
    expect(screen.getByText(/No first consumer recorded/)).toBeInTheDocument();
  });
});

describe('FlagBadge', () => {
  it('always carries a text label and an icon, in sentence case', () => {
    wrap(<FlagBadge code="NOT_UPDATED" reason="38 days" />);
    const badge = screen.getByText('Not updated');
    expect(badge.querySelector('svg')).not.toBeNull();
    expect(badge).toHaveAttribute('title', '38 days');
  });
});

describe('DomainSummaryTable', () => {
  it('shows no health (it belongs to the quarter), links every number and starts collapsed', () => {
    wrap(<DomainSummaryTable />);
    expect(document.querySelector('[data-health]')).toBeNull();
    expect(screen.getByTestId('dh-certified_qtd-hcp')).toHaveAttribute('data-count', '1');
    expect(screen.getByTestId('dh-live_count-r-and-d')).toHaveTextContent('2');
    expect(screen.getByTestId('dh-products-hcp')).toHaveAttribute('data-count', '5');
    expect(screen.queryByTestId('domain-rows-hcp')).toBeNull();
  });
  it('counts every product of a domain under exactly one stage, each count a link', () => {
    wrap(<DomainSummaryTable />);
    for (const d of s.domains.filter((x) => s.products.some((p) => p.domain === x.id))) {
      const links = document.querySelectorAll(`[data-testid^="dh-stage-"][data-testid$="-${d.id}"]`);
      const total = [...links].reduce((n, a) => n + Number(a.getAttribute('data-count')), 0);
      expect(total).toBe(s.products.filter((p) => p.domain === d.id).length);
    }
    expect(screen.getByTestId('dh-stage-in-testing-market-access')).toHaveAttribute('href', '#/products?d=market-access&stage=In+testing');
  });
  it('opens a domain with its triangle and shows exactly its products', () => {
    wrap(<DomainSummaryTable />);
    const toggle = screen.getByTestId('domain-toggle-techops');
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    expect(screen.getByTestId('dh-products-techops')).toBeInTheDocument();
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute('aria-expanded', 'true');
    expect(screen.queryByTestId('dh-products-techops')).toBeNull(); // the rows speak; the figures hide while open
    expect(within(screen.getByTestId('domain-rows-techops')).getAllByTestId('product-row-link')).toHaveLength(4);
    expect(within(screen.getByTestId('domain-rows-techops')).getByRole('columnheader', { name: 'Owner' })).toBeInTheDocument();
  });
});

describe('ProductTable grouped by domain', () => {
  it('shows a summary row per domain and collapses a group with its triangle', () => {
    wrap(<ProductTable products={s.products} groupByDomain />);
    expect(screen.queryByTestId('domain-total-hcp')).toBeNull(); // groups start open: no count while open
    expect(screen.getAllByTestId('product-row-link')).toHaveLength(25);
    fireEvent.click(screen.getByTestId('domain-toggle-hcp'));
    expect(screen.getAllByTestId('product-row-link')).toHaveLength(20);
    expect(screen.getByTestId('domain-total-hcp')).toHaveTextContent('5 products');
    expect(screen.getByRole('columnheader', { name: 'Owner' })).toBeInTheDocument();
  });
  it('says how many of a domain are shown when the list is filtered', () => {
    wrap(<ProductTable products={s.products.filter((p) => p.lifecycle === 'In testing')} groupByDomain />);
    fireEvent.click(screen.getByText('Collapse all'));
    const shown = screen.getAllByTestId(/^domain-shown-/);
    expect(shown.length).toBeGreaterThan(0);
    expect(shown[0]).toHaveTextContent(/^\d+ of \d+ products$/);
  });
});

describe('HiveMap', () => {
  it('draws one hexagon per product, each a link carrying its stage and its name', () => {
    const groups = s.domains.map((d) => ({ id: d.id, name: d.name, items: s.products.filter((p) => p.domain === d.id) }));
    wrap(<HiveMap groups={groups} ariaLabel="map" />);
    const cells = screen.getAllByTestId('cluster-bubble');
    expect(cells).toHaveLength(25);
    expect(cells.filter((b) => b.getAttribute('data-stage') === 'Live')).toHaveLength(11);
    expect(cells.every((b) => !/G[1-6]/.test(b.textContent ?? ''))).toBe(true);
    expect(within(screen.getByRole('group', { name: 'map' })).getAllByRole('link')).toHaveLength(25);
    expect(screen.getAllByTestId('attention-dot')).toHaveLength(s.products.filter((p) => p.flags.length > 0).length);
    // Every cell names its product for screen readers, named on the map or not.
    expect(cells.find((b) => b.getAttribute('data-urn') === 'urn:dp:com:hcp-engagement-mart')).toHaveAccessibleName(/^HCP Engagement Mart\. /);
  });
  it('fits names inside the hexagon, whole, at 12 px or larger', () => {
    const R = 52;
    for (const name of ['Batch Genealogy Weekly', 'Patient Journey 360', 'IQVIA LAAD MG Weekly', 'Market Access Insights']) {
      const plan = fitName(name, R, { pad: namePad(R) })!;
      expect(plan.lines.length).toBeLessThanOrEqual(4);
      expect(plan.size).toBeGreaterThanOrEqual(12);
      expect(plan.lines.map((l) => l.t).join(' ')).toBe(name);
      for (const l of plan.lines) expect(textWidth(l.t, plan.size)).toBeLessThanOrEqual(Math.sqrt(3) * R);
    }
    // A word wider than the cell never fits whole; with an ellipsis it is cut (the preview names it in full).
    expect(fitName('Pharmacovigilance Signals', R, { pad: namePad(R) })).toBeNull();
    expect(fitName('Pharmacovigilance Signals', R, { pad: namePad(R), ellipsis: true })!.lines[0].t).toMatch(/…$/);
  });
});

describe('StageMark', () => {
  it('fills one quarter of the circle per stage, on one green ramp', () => {
    const fills = { 'In design': ['#52A077', '1'], 'In development': ['#5DB884', '2'], 'In testing': ['#79D49B', '3'], Live: ['#A8F0BC', '4'] } as const;
    for (const [stage, [color, quarters]] of Object.entries(fills)) {
      wrap(<StageMark stage={stage as 'Live'} title={stage} />);
      const fill = screen.getByRole('img', { name: stage }).querySelector('[data-quarters]')!;
      expect(fill.getAttribute('data-quarters')).toBe(quarters);
      expect(fill.getAttribute('fill')).toBe(color);
      cleanup();
    }
  });
  it('keeps a dotted ring for Ideation and a red double ring for Failed / retired', () => {
    wrap(<StageMark stage="Ideation" title="Ideation" />);
    expect(screen.getByRole('img', { name: 'Ideation' }).querySelector('[data-quarters]')).toBeNull();
    expect(screen.getByRole('img', { name: 'Ideation' }).querySelector('circle')?.getAttribute('stroke-dasharray')).toMatch(/^0.1 /);
    cleanup();
    wrap(<StageMark stage="Failed / retired" title="Failed / retired" />);
    expect(screen.getByRole('img', { name: 'Failed / retired' }).querySelectorAll('circle')).toHaveLength(2);
  });
});

describe('TrendChart', () => {
  it('switches from quarters to the selected quarter week by week', () => {
    wrap(<TrendChart />);
    expect(screen.getByTestId('trend-chart')).toHaveAttribute('data-unit', 'quarters');
    expect(screen.getByTestId('trend-quarter-2026-Q3')).toBeInTheDocument();
    fireEvent.click(screen.getByTestId('trend-unit-weeks'));
    expect(screen.getByTestId('trend-chart')).toHaveAttribute('data-unit', 'weeks');
    expect(screen.getByRole('heading', { name: 'Q4 2026, week by week' })).toBeInTheDocument();
    expect(screen.getByTestId('trend-week-2026-W41')).toHaveAttribute('data-value', '3');
    expect(screen.getByTestId('trend-week-2026-W52')).toHaveAttribute('data-value', ''); // still ahead
    expect(screen.getAllByText('Target pace').length).toBeGreaterThan(0);
  });
});


const ps = platformGolden as unknown as Snapshot;
const wrapP = (ui: React.ReactElement) =>
  render(
    <SnapshotContext.Provider value={ps}>
      <FocusProvider>{ui}</FocusProvider>
    </SnapshotContext.Provider>,
  );

describe('Data coverage', () => {
  it('says under a number how complete its input is, and links to the products missing it', () => {
    wrap(<CoverageNote id="certified_qtd" scope="org" />);
    const note = screen.getByTestId('coverage-note-certified_qtd-org');
    expect(note).toHaveTextContent('Gate dates for 22 of 23 active products');
    expect(note).toHaveAttribute('href', '#/products?missing=gates');
    expect(note).toHaveAttribute('data-count', '1');
  });
  it('stays silent when the input is complete', () => {
    const { container } = wrap(<CoverageNote id="g4_forecast" scope="org" />);
    expect(container).toBeEmptyDOMElement();
  });
  it('shows the strip while inputs are incomplete, and steps aside once they are not', () => {
    wrapP(<ReportingStrip />);
    expect(screen.getByTestId('coverage-reviewed')).toHaveTextContent('4');
    expect(screen.getByTestId('coverage-reviewed')).toHaveAttribute('data-count', '2');
    // NextData is not connected (user decision 2026-12-01): an old week's NextData coverage is not shown.
    expect(screen.queryByTestId('coverage-nextdata')).toBeNull();
    expect(screen.getByTestId('reporting-strip')).not.toHaveTextContent(/NextData/);
    cleanup();
    const { container } = wrap(<ReportingStrip />);
    expect(container).toBeEmptyDOMElement(); // golden inbox: every input at 80% or more
  });
});

describe('Technical readiness', () => {
  it('shows no spec score and no failure measure: without a GitHub extract there is no readiness strip', () => {
    const { container } = wrapP(<TechnicalReadiness />);
    expect(container).toBeEmptyDOMElement();
  });
  it('steps aside when no platform files are in the inbox', () => {
    const { container } = wrap(<TechnicalReadiness />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe('ProductView: GitHub data only (NextData not connected, user decision 2026-12-01)', () => {
  it('ignores an old week\'s NextData field: no runtime, no NextData link or deployments, no URN under the title', () => {
    const p = ps.products.find((x) => x.urn === 'nxd:dp-ops-crmsys')!;
    expect(p.nextdata).toBeTruthy(); // the fixture still carries it
    const { container } = wrapP(<ProductView urn="nxd:dp-ops-crmsys" />);
    expect(container.textContent).not.toMatch(/NextData|Runtime|On the platform/);
    for (const gone of ['platform-section', 'platform-runtime', 'nextdata-link', 'platform-spec-score', 'platform-jump']) expect(screen.queryByTestId(gone), gone).toBeNull();
    expect(screen.queryByRole('table', { name: 'NextData deployments' })).toBeNull();
    expect(container.textContent).not.toContain('nxd:dp-ops-crmsys');
  });
  it('names the GitHub repository under the title, linked to GitHub, instead of the URN', () => {
    wrap(<ProductView urn="nxd:dp-ops-crmsys" />, gs);
    const repo = screen.getByTestId('product-repo');
    expect(repo).toHaveTextContent('GitHub repository edp-ops-dp-crmsys');
    expect(within(repo).getByRole('link')).toHaveAttribute('href', 'https://github.example/example-org/edp-ops-dp-crmsys');
    expect(screen.getByTestId('product-view').textContent).not.toContain('nxd:dp-ops-crmsys');
  });
  it('shows the delivery fact (gates mode) without "never" and jumps to Delivery', () => {
    wrap(<ProductView urn="nxd:dp-hcp-hcp-master" />, gs);
    const jump = screen.getByTestId('delivery-jump');
    expect(jump.textContent).toMatch(/^furthest step Validation/);
    expect(jump.textContent).not.toMatch(/never|no successful/i);
  });
});

describe('AttentionList', () => {
  it('names each flag with its reason, the stage in its colour, and counts the rest in the footer', () => {
    wrap(<AttentionList />, sc);
    const items = screen.getAllByTestId('needs-attention-item');
    const flagged = sc.products.filter((p) => p.flags.length > 0).length;
    expect(items.length).toBe(Math.min(6, flagged)); // stacked layout (no panel beside it in jsdom)
    expect(Number(screen.getByTestId('needs-attention-more').getAttribute('data-count'))).toBe(flagged - items.length);
    expect(screen.getByText('G4 Certify is 31 days late. Due 20 Oct.')).toBeInTheDocument();
    const stage = screen.getAllByText('In testing').find((el) => el.tagName === 'STRONG')!;
    expect(stage.getAttribute('style')).toContain('rgb(121, 212, 155)'); // the In testing ring colour
  });
});

const gs = githubGolden as unknown as Snapshot;

describe('GitHub', () => {
  it('adds the deployment tiles to Technical readiness, each linked to its products; not the failure rate', () => {
    wrap(<TechnicalReadiness />, gs);
    expect(screen.getByText('From GitHub.')).toBeInTheDocument();
    expect(screen.queryByTestId('tile-link-spec_score_median-org')).toBeNull();
    expect(screen.getByTestId('tile-link-no_prod_deploy-org')).toHaveAttribute('data-count', '4');
    expect(screen.getByText('of 6 data products, most still in Dev or Validation')).toBeInTheDocument();
    expect(screen.queryByTestId('tile-link-deploy_failure_rate-org')).toBeNull();
    expect(screen.getAllByText('GitHub').length).toBe(3);
    // median days from repository creation to each step (user request 2026-12-01), one tile, each figure linked
    const days = screen.getByTestId('days-to-step');
    expect(days).toHaveTextContent('Median days from repository creation');
    expect(within(days).getAllByRole('rowheader').map((th) => th.textContent)).toEqual(['Dev', 'Validation', 'Production']);
    for (const id of ['days_to_dev', 'days_to_validation', 'days_to_prod']) {
      const mv = gs.metrics.find((m) => m.id === id && m.scope === 'org')!;
      const row = within(days).getByTestId(`days-to-${id}`);
      expect(row).toHaveTextContent(`${mv.value} days`);
      expect(row).toHaveTextContent(`n = ${mv.n}`);
      expect(row.querySelector('a')).toHaveAttribute('href', expect.stringContaining(`metric=${id}`));
    }
  });
  it('leaves the GitHub tiles out when there is no extract', () => {
    wrapP(<TechnicalReadiness />);
    expect(screen.queryByTestId('tile-link-no_prod_deploy-org')).toBeNull();
  });
  it('shows the classification from the repository spec on the product page, with each definition', () => {
    wrap(<ProductView urn="nxd:dp-ops-crmsys" />, gs);
    const cls = screen.getByTestId('platform-classification');
    expect(within(cls).getByText('Product type')).toBeInTheDocument();
    expect(cls.querySelector('[data-kind=data_product_type] dd')).toHaveTextContent('Source-aligned DPT1');
    expect(cls.querySelector('[data-kind=confidentiality] dd')).toHaveTextContent('Confidential C3');
    expect(cls.querySelector('[data-kind=confidentiality] dd')?.getAttribute('title')).toMatch(/restricted to a defined audience/);
    expect(cls.querySelector('[data-kind=consumer_type] dd')).toHaveTextContent('Both CT3');
  });
  it('shows the repository and its deployments on the product page', () => {
    wrap(<ProductView urn="nxd:dp-ops-crmsys" />, gs);
    const block = screen.getByTestId('platform-github');
    expect(within(block).getByTestId('github-last-prod')).toHaveTextContent(/^Last in production \d{1,2} \w+ \d{4}$/);
    expect(within(block).getByTestId('github-delivery')).toHaveTextContent('Last 30 days: 4 deployments (3 succeeded), 2 successful in production'); // under 10: a count, not a share (2026-12-01)
    expect(within(block).getByTestId('github-delivery')).toHaveTextContent('successful production deployments ever');
    expect(within(block).queryByText(/NextData/)).toBeNull();
    expect(within(block).getByTestId('delivery-weeks-scope')).toHaveTextContent('This data product; Dev, Validation and Production; failed and running deployments not counted.');
    expect(within(within(block).getByTestId('delivery-weeks')).getByRole('group', { name: 'Successful deployments per week in this data product, by step' })).toBeInTheDocument();
    expect(within(block).getByTestId('delivery-recent').querySelectorAll('tbody tr').length).toBe(6);
    expect(within(block).getByTestId('github-link')).toHaveAttribute('href', 'https://github.example/example-org/edp-ops-dp-crmsys');
    expect(within(block).getByTestId('github-deployments-link')).toHaveAttribute('href', 'https://github.example/example-org/edp-ops-dp-crmsys/deployments');
    expect(within(block).getByTestId('github-deployments-link')).toHaveTextContent('Deployments in GitHub');
    cleanup();
    wrap(<ProductView urn="nxd:dp-hcp-hcp-master" />, gs);
    // never in production: nothing is said (user decision 2026-12-01, "never" is noise)
    expect(screen.queryByTestId('github-last-prod')).toBeNull();
    expect(screen.getByTestId('platform-github').textContent).not.toMatch(/never|no successful production/i);
    cleanup();
    wrap(<ProductView urn="urn:dp:com:legacy-cube" />, gs); // not on NextData, but it has a repository
    expect(screen.getByTestId('platform-github')).toBeInTheDocument();
    expect(screen.getByTestId('platform-classification')).toHaveTextContent('links no classification terms yet');
  });
});

/* The real register has no gate dates yet: the same GitHub week with every gate removed. */
const ng = { ...gs, products: gs.products.map((p) => ({ ...p, gates: [] })) } as Snapshot;
const MILESTONES = ['edp-ops-dp-orphan_feed', 'HCP master', 'CRM system', 'Legacy cube'];

describe('Platform mode (no gate dates)', () => {
  it('switches on only when no product has a gate', () => {
    expect(hasGates(gs)).toBe(true);
    expect(hasGates(ng)).toBe(false);
  });
  it('gives each product its furthest step on the promotion path, and what is failing now', () => {
    const stage = (urn: string) => platformStage(ng, ng.products.find((p) => p.urn === urn)!);
    // every product has a repository (GitHub is the product list), so there is no empty "Not on GitHub" stage
    expect(platformStages(ng).map((st) => st.label)).toEqual(['Not deployed yet', 'Dev', 'Validation', 'Production']);
    const oneWithout = { ...ng, products: [...ng.products, { ...ng.products[0], urn: 'x:no-repo', github: undefined }] } as Snapshot;
    expect(platformStages(oneWithout)[0].label).toBe('Not on GitHub');
    expect(stage('nxd:dp-ops-crmsys').label).toBe('Production');
    expect(stage('nxd:dp-hcp-hcp-master')).toMatchObject({ label: 'Validation', step: 2, steps: 3 });
    expect(stage('nxd:dp-claims-rx-claims').label).toBe('Not deployed yet'); // a repository with no deployment
    // GitHub only (NextData not connected, 2026-12-01): hcp_master's latest dev deployment failed; Rx claims, Failed only in
    // an old week's NextData field, is not failing now
    expect(failingProducts(ng).map((p) => p.name)).toEqual(['HCP master']);
  });
  it('draws one ring segment per step of the path', () => {
    const { container } = render(<PlatformMark stage={platformStages(ng).find((st) => st.label === 'Validation')!} />);
    expect(container.querySelector('[data-quarters]')?.getAttribute('data-quarters')).toBe('2');
  });
  it('builds the overview from the platform, progress first: no quarter, trend, speed and adoption or failures', () => {
    wrap(<ExecView params={new URLSearchParams()} />, ng);
    expect(screen.getByTestId('exec-view')).toHaveAttribute('data-mode', 'platform');
    expect(screen.queryByTestId('quarter-verdict')).toBeNull();
    expect(screen.queryByTestId('attention')).toBeNull();
    // the first screen: three headline numbers, then the map; teams, deployments and the funnel are on the Delivery view
    expect(screen.queryByTestId('delivery-summary')).toBeNull();
    expect(screen.getByTestId('key-onboarded')).toHaveAttribute('data-count', String(ng.delivery!.totals.repos)); // every data product
    expect(screen.getByTestId('key-validation')).toHaveAttribute('data-count', '1');
    expect(screen.getByTestId('key-prod')).toHaveAttribute('data-count', '3');
    // 1.2: momentum, technical readiness and coverage have one home elsewhere (Delivery, Products)
    expect(screen.queryByTestId('del-momentum')).toBeNull();
    expect(screen.queryByTestId('readiness-strip')).toBeNull();
    expect(screen.queryByTestId('reporting-strip')).toBeNull();
    expect(screen.getByTestId('page-heading')).toHaveTextContent('Executive summary');
    expect(screen.queryByTestId('delivery-health')).toBeNull();
    expect(screen.queryByTestId('del-failure-rate')).toBeNull();
    // validation and production firsts, newest first; a repository outside the register keeps its name
    expect(screen.getAllByTestId('milestone-item').map((a) => a.textContent)).toEqual(MILESTONES);
    expect(screen.getByTestId('legend-count-iac-apply-p')).toHaveAttribute('data-count', '2');
    expect(screen.queryByTestId('legend-count-failing')).toBeNull();
    expect(screen.queryAllByTestId('attention-dot')).toHaveLength(0);
    expect(screen.getAllByTestId('cluster-bubble').every((b) => !['Ideation', 'Live'].includes(b.getAttribute('data-stage') ?? ''))).toBe(true);
  });
  it('leads delivery with teams, successful deployments and repositories not in the register; the KeyMetrics figures are not repeated (1.2)', () => {
    wrap(<DeliverySummary />, ng);
    expect(screen.getByTestId('del-teams')).toHaveTextContent('Teams building4');
    expect(screen.getByTestId('del-deploys')).toHaveTextContent('6');
    expect(screen.getByTestId('del-not-in-register-count')).toHaveTextContent(`Not in the register${ng.delivery!.totals.notInRegister}`);
    for (const gone of ['del-onboarded', 'del-reached-validation', 'del-reached-prod']) expect(screen.queryByTestId(gone), gone).toBeNull();
    // the promotion path keeps the steps: production repositories as on the executive KeyMetrics
    expect(screen.getByTestId('del-funnel-iac-apply-p')).toHaveAttribute('data-count', '3');
  });
  it('keeps deployment reliability folded away at the end of the Delivery view', () => {
    wrap(<DeliveryHealth />, ng);
    expect(screen.getByTestId('delivery-health')).not.toHaveAttribute('open');
    cleanup();
    wrap(<DeliveryHealth open />, ng);
    expect(screen.getByTestId('del-broken-now')).toHaveTextContent('2');
    expect(screen.getByTestId('del-broken-now')).toHaveTextContent('product environments whose latest deployment failed');
    expect(screen.getByTestId('del-bypass-30d')).toHaveTextContent('3 of 3');
    expect(screen.getByTestId('del-recovery')).toHaveTextContent('24 h');
    // success per environment, Production first, never one share over every environment, never red (2026-12-01)
    const success = screen.getByTestId('del-success-rate');
    expect(success).toHaveTextContent('Deployment success, 30 days');
    expect(success.querySelector('.text-sig-red')).toBeNull();
    expect(within(success).getAllByRole('rowheader').map((th) => th.textContent)).toEqual(['Production', 'Validation', 'Dev']);
    for (const e of ng.delivery!.envs.filter((x) => x.path)) {
      const ok = e.deploys30d - e.failed30d;
      expect(success).toHaveTextContent(`${e.label}${successShare(ok, e.deploys30d) ?? `${ok} of ${e.deploys30d}`}`);
    }
    expect(screen.getByTestId('del-broken-table')).toHaveAttribute('data-count', '2');
  });
  it('leads the product page with delivery, and drops the gates', () => {
    wrap(<ProductView urn="nxd:dp-hcp-hcp-master" />, ng);
    expect(screen.queryByText(/Stage history/)).toBeNull();
    expect(screen.queryByText('Facts')).toBeNull();
    expect(screen.getByTestId('delivery-failing')).toHaveTextContent(/^Latest Dev deployment failed\./);
    expect(screen.getByRole('heading', { name: /Delivery/ })).toBeInTheDocument();
    expect(screen.getByText('reached 20 Sep')).toBeInTheDocument(); // validation, its first success
    expect(screen.getByText('in progress')).toBeInTheDocument(); // dev: deployed, never successful
    expect(screen.queryByText(/failing since/)).toBeNull();
  });
  it('drops the gate columns from the product table and adds delivery', () => {
    wrap(<ProductTable products={ng.products} />, ng);
    const headers = screen.getAllByRole('columnheader').map((h) => h.textContent);
    expect(headers.some((h) => h?.startsWith('Delivery'))).toBe(true);
    for (const gone of ['Stage', 'Next gate', 'Data product owner', 'Flags']) expect(headers).not.toContain(gone);
    expect(headers).toContain('Owner'); // 1.3: the owner column is in both modes
  });
  it('defines the platform stages and delivery health instead of the gates', () => {
    wrap(<DefinitionsView />, ng);
    expect(screen.queryByText('Domain health')).toBeNull();
    expect(screen.queryByText('Stages and the gates between them')).toBeNull();
    expect(screen.getByTestId('pstage-def-iac-apply-v')).toHaveTextContent('Validation');
    expect(screen.getByText('Delivery progress and reliability')).toBeInTheDocument();
  });
});

describe('Deployments wording (1.4)', () => {
  const TERMS = ['Deployment', 'Successful deployments per week', 'Deployments, 30 days', 'Successful deployments, 30 days', 'Successful production deployment'];
  it.each([['gates', gs], ['platform', ng]] as const)('defines deployments on the Definitions page in %s mode', (_mode, snap) => {
    wrap(<DefinitionsView />, snap);
    const section = screen.getByRole('region', { name: 'Deployments' });
    const defs = within(section).getByTestId('deployment-defs');
    expect(within(defs).getAllByRole('term').map((t) => t.textContent)).toEqual(TERMS);
    expect(defs).toHaveTextContent('One GitHub Actions workflow run can make more than one deployment');
    expect(defs).toHaveTextContent('split by the step of the promotion path where they ran');
    expect(defs).not.toHaveTextContent('with any result');
    expect(defs).toHaveTextContent('Weeks run Monday to Sunday in UTC.');
    expect(defs).toHaveTextContent('Deployments still running are not counted.');
  });
  it('has no Deployments section without the GitHub extract', () => {
    wrap(<DefinitionsView />, s);
    expect(screen.queryByRole('region', { name: 'Deployments' })).toBeNull();
  });
  it('says what each per-week chart counts, under its heading', () => {
    wrap(<DeliveryView params={new URLSearchParams()} />, gs);
    const weekly = screen.getByTestId('del-weekly');
    expect(within(weekly).getByTestId('del-weekly-scope')).toHaveTextContent('All data products; Dev, Validation and Production; failed and running deployments not counted.');
    expect(within(weekly).getByRole('group', { name: 'Successful deployments per week in all data products, by step' })).toBeInTheDocument();
    expect(weekly.querySelector('caption')).toHaveTextContent('Successful deployments per week, all data products, by step');
    cleanup();
    wrap(<ProductView urn="nxd:dp-ops-crmsys" />, ng);
    expect(screen.getByTestId('delivery-weeks-scope')).toHaveTextContent('This data product; Dev, Validation and Production; failed and running deployments not counted.');
  });
  it('never uses "deploy" as a noun in the delivery views', () => {
    for (const ui of [<DeliveryView params={new URLSearchParams()} />, <ProductView urn="nxd:dp-ops-crmsys" />, <ProductView urn="nxd:dp-hcp-hcp-master" />, <DefinitionsView />, <ProductTable products={ng.products} />]) {
      const { container } = wrap(ui, ng);
      expect(container.textContent).not.toMatch(/\bdeploys?\b/i);
      cleanup();
    }
  });
});

describe('Header notice', () => {
  it('shows the build notice (a scenario) and nothing without one', () => {
    wrap(<Header route={{ view: 'exec' } as never} />, { ...s, notice: 'Scenario: register values are illustrative' } as Snapshot);
    expect(screen.getByTestId('notice')).toHaveTextContent('Scenario: register values are illustrative');
    cleanup();
    wrap(<Header route={{ view: 'exec' } as never} />);
    expect(screen.queryByTestId('notice')).toBeNull();
  });
});

describe('Development banner', () => {
  const shellAt = (hash: string, snap: Snapshot) => {
    window.location.hash = hash;
    return wrap(<Shell />, snap);
  };
  const expectBannerFirst = () => {
    const banner = screen.getByTestId('dev-banner');
    expect(banner).toHaveTextContent(/^In development\. Views and definitions can change\. Please submit your feedback here\.$/);
    expect(banner.textContent).toBe(`${DEV_BANNER_TEXT} ${FEEDBACK_TEXT} here.`);
    const link = screen.getByTestId('feedback-link');
    expect(link).toHaveAttribute('href', FEEDBACK_URL);
    expect(link).toHaveAttribute('target', '_blank');
    expect(link.getAttribute('rel')).toContain('noopener');
    expect(banner.tagName).toBe('ASIDE');
    expect(banner).toHaveAttribute('aria-label', 'Development status');
    expect(banner.className).not.toMatch(/sticky|no-print|red/);
    expect(banner.querySelector('button, svg')).toBeNull(); // no close control, no icon
    const header = screen.getByRole('banner');
    expect(banner.compareDocumentPosition(header) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    return banner;
  };
  it('sits above the header with gates, without gates and on an unknown address', () => {
    for (const [hash, snap] of [
      ['#/', gs],
      ['#/', ng],
      ['#/nowhere', s],
    ] as const) {
      shellAt(hash, snap);
      expectBannerFirst();
      expect(screen.getAllByTestId('dev-banner')).toHaveLength(1);
      cleanup();
    }
    shellAt('#/nowhere', s);
    expect(screen.getByText('Nothing at this address')).toBeInTheDocument();
    cleanup();
    window.location.hash = '';
  });
  it('shows together with the build notice', () => {
    shellAt('#/', { ...s, notice: 'Scenario: register values are illustrative' } as Snapshot);
    expectBannerFirst();
    expect(screen.getByTestId('notice')).toHaveTextContent('Scenario: register values are illustrative');
    cleanup();
    window.location.hash = '';
  });
});

describe('Repositories and classification', () => {
  it('keeps the repository table to the key columns, with type and classification filters', () => {
    wrap(<DeliveryView params={new URLSearchParams()} />, gs);
    const table = screen.getByTestId('del-repo-table');
    expect(within(table).getAllByRole('columnheader').map((th) => th.textContent?.replace(/ [↑↓]$/, ''))).toEqual(['Data product', 'Team', 'Status', 'Type', 'Classification', 'Last in production', 'Deployments, 30 days']);
    const crm = table.querySelector('[data-repo=edp-ops-dp-crmsys]')!;
    expect(crm).toHaveTextContent('Production');
    expect(crm).toHaveTextContent('Source-aligned');
    expect(crm).toHaveTextContent('ConfidentialC3');
    // 4 deployments with an outcome, 3 succeeded: under 10, a count, not a share; never red (2026-12-01)
    expect(crm).toHaveTextContent('4 · 3 succeeded');
    expect(crm.querySelector('.text-sig-red')).toBeNull();
    expect(crm.textContent).not.toContain('%');
    expect(screen.getByTestId('del-ptype-DPT2')).toHaveTextContent('Aggregated1');
    expect(screen.getByTestId('del-ptype-none')).toHaveTextContent('Not in spec 5');
    cleanup();
    wrap(<DeliveryView params={new URLSearchParams('conf=C4')} />, gs);
    expect(screen.getByTestId('del-repo-table')).toHaveAttribute('data-count', '1');
    expect(screen.getByTestId('del-repo-table').querySelector('[data-repo=edp-patient-dp-journey_insights]')).toHaveTextContent('Strictly confidential');
  });
  it('filters products by type and data classification', () => {
    expect(filterProducts(gs, new URLSearchParams('conf=C3')).products.map((p) => p.urn)).toEqual(['nxd:dp-ops-crmsys']);
    const { products, title } = filterProducts(gs, new URLSearchParams('ptype=DPT2'));
    expect(products.map((p) => p.urn)).toEqual(['nxd:dp-hcp-hcp-master']);
    expect(title).toBe('Aggregated products');
  });
});

/* User decision 2026-12-01: the app shows GitHub data only (NextData is not connected) and says "data product" for
   a counted GitHub repository. The fixtures still carry the old nextdata field: the app ignores it. */
describe('GitHub only: no NextData anywhere, one word for a data product', () => {
  const MODES = [['gates', gs], ['platform', ng]] as const;
  it.each(MODES)('the Products page offers no NextData filter (%s mode)', (_mode, snap) => {
    window.location.hash = '#/products';
    const { container } = wrap(<Shell />, snap);
    expect(screen.getByTestId('products-view')).toBeInTheDocument();
    expect(screen.getByRole('group', { name: 'Filters' }).textContent).not.toMatch(/NextData|Started|Unreachable|Not in NextData/);
    expect(container.textContent).not.toMatch(/NextData/);
  });
  it('ignores an old runtime parameter instead of filtering by it', () => {
    const all = filterProducts(gs, new URLSearchParams()).products.length;
    const r = filterProducts(gs, new URLSearchParams('runtime=Failed'));
    expect(r.products).toHaveLength(all);
    expect(r.chips).toEqual([]);
  });
  it.each(MODES)('the product table has no Runtime column and never says "no success in production" (%s mode)', (_mode, snap) => {
    const { container } = wrap(<ProductTable products={snap.products} />, snap);
    const headers = screen.getAllByRole('columnheader').map((h) => h.textContent ?? '');
    expect(headers.some((h) => /Runtime|NextData/.test(h))).toBe(false);
    expect(screen.queryAllByTestId('platform-cell')).toHaveLength(0);
    expect(container.textContent).not.toMatch(/NextData|no success in production|never/i);
    // a product with a production success says when, in plain words
    expect(headers.find((h) => h.startsWith('Delivery'))).toContain('last in production');
  });
  it.each(MODES)('the coverage strip and readiness strip name no NextData input (%s mode)', (_mode, snap) => {
    const { container } = wrap(
      <>
        <ReportingStrip />
        <TechnicalReadiness />
      </>,
      snap,
    );
    expect(container.textContent).not.toMatch(/NextData|with a repository|shipping product/);
    expect(screen.queryByTestId('tile-link-runtime_failing-org')).toBeNull();
  });
  it('says the production deployment frequency in plain words, with "data products" as the unit', () => {
    wrap(<TechnicalReadiness />, gs);
    const freq = screen.getByTestId('tile-link-prod_deploy_frequency-org').closest('div.flex-col') as HTMLElement;
    expect(within(freq).getByRole('heading', { level: 3 })).toHaveTextContent('Median successful production deployments, 30 days');
    expect(freq).toHaveTextContent('per data product, over the 2 in production');
    const none = screen.getByTestId('tile-link-no_prod_deploy-org').closest('div.flex-col') as HTMLElement;
    expect(none).toHaveTextContent('of 6 data products');
  });
  it.each(MODES)('the Definitions page names no NextData, register input or NextData metric (%s mode)', (_mode, snap) => {
    const { container } = wrap(<DefinitionsView />, snap);
    expect(container.textContent).not.toMatch(/NextData|Products failing on the platform|nextdata\/spec\.py|Not on GitHub|Repositories onboarded/);
    expect(screen.getByTestId('owner-privacy')).toHaveTextContent('read from its GitHub repository');
  });
  it('defines the platform stages from "Not deployed yet", with no "Not on GitHub" stage', () => {
    wrap(<DefinitionsView />, ng);
    expect(screen.queryByTestId('pstage-def-none')).toBeNull();
    expect(screen.getByTestId('pstage-def-repository')).toHaveTextContent('Not deployed yet');
    expect(screen.getByText('Data products onboarded')).toBeInTheDocument();
  });
  it('the Dependencies page says where links come from without a register', () => {
    const { container } = wrap(<DependenciesView params={new URLSearchParams()} />, gs);
    expect(container.textContent).toContain("From the inputs each data product's spec declares in its GitHub repository");
    expect(container.textContent).not.toMatch(/register's input|register names/);
  });
});
