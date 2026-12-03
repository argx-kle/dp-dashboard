/* Roadmap 1.7, the interaction map: graph, depth, layout (deterministic, no overlap, long links in the gaps), the
   domain filter (neighbours kept, greyed), hidden repositories, the table, grants, the product and domain pages, and
   both modes. Made-up data only (golden fixtures, showcase, and generated names). */

import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { SnapshotContext } from '@/lib/context';
import { DomainFilterContext } from '@/lib/domainFilter';
import { FocusProvider } from '@/lib/focus';
import DependenciesView from '@/views/DependenciesView';
import ProductView from '@/views/ProductView';
import DomainView from '@/views/DomainView';
import { NODE_H, crossCounts, depGraph, depSummary, depths, domainTone, grantPrefix, grantRows, layoutDeps, productDeps, scopeGraph, shortName } from '@/lib/deps';
import { LINE } from '@/components/DependencyMap';
import { C, SIGNALS } from '@/lib/theme';
import linksPy from '../../../pipeline/links.py?raw';
import { parseHash } from '@/lib/router';
import githubGolden from '../../../tests/fixtures/golden/github-2026-W41.json';
import golden from '../../../tests/fixtures/golden/2026-W41.json';
import showcase from '../../../tests/fixtures/showcase/2026-W47.json';
import type { Link, Snapshot } from '@/types/snapshot';

const gs = githubGolden as unknown as Snapshot;
const rs = golden as unknown as Snapshot;
const sc = showcase as unknown as Snapshot;
const nogates = (s: Snapshot) => ({ ...s, products: s.products.map((p) => ({ ...p, gates: [] })) }) as Snapshot;

const wrap = (ui: React.ReactElement, snap: Snapshot, d?: string) =>
  render(
    <SnapshotContext.Provider value={snap}>
      <DomainFilterContext.Provider value={{ id: d, label: d, name: d, full: snap, split: !!snap.delivery?.byDomain }}>
        <FocusProvider>{ui}</FocusProvider>
      </DomainFilterContext.Provider>
    </SnapshotContext.Provider>,
  );

afterEach(() => {
  cleanup();
  window.location.hash = '';
});

const overlaps = (a: { x: number; y: number }, b: { x: number; y: number }, w: number) => a.x < b.x + w && b.x < a.x + w && a.y < b.y + NODE_H && b.y < a.y + NODE_H;

/** n made-up products over `domains` domains, each reading one to three earlier ones; some across domains. */
function madeUp(n: number, domains = 6): Snapshot {
  const doms = Array.from({ length: domains }, (_, i) => ({ id: `dom-${i}`, name: `Domain ${i}`, area: 'Commercial' }));
  const tpl = sc.products[0];
  const products = Array.from({ length: n }, (_, i) => ({ ...tpl, urn: `urn:dp:made-up:${i}`, name: `Made up product ${i}`, domain: doms[i % domains].id, github: undefined }));
  const links: Link[] = [];
  for (let i = 1; i < n; i++) {
    for (const j of [Math.floor(i / 2), Math.floor(i / 3), i - 1].filter((j, k, a) => j < i && a.indexOf(j) === k).slice(0, 1 + (i % 3))) {
      const from = products[j];
      const to = products[i];
      links.push({ from: from.urn, to: to.urn, source: 'register', crossDomain: from.domain !== to.domain, fromDomain: from.domain, toDomain: to.domain });
    }
  }
  return { ...sc, domains: doms, products, links, delivery: undefined, grants: undefined } as unknown as Snapshot;
}

describe('the graph', () => {
  const g = depGraph(gs, false);

  it('makes one node per end and one edge per producer and consumer, with every port and source', () => {
    const pairs = new Set((gs.links ?? []).filter((l) => !l.to.includes('survey_test')).map((l) => `${l.from}>${l.to}`));
    expect(g.edges).toHaveLength(pairs.size);
    const both = g.edges.find((e) => e.from === 'edp-ops-dp-crmsys' && e.to === 'edp-hcp-dp-hcp_master')!;
    expect(both.sources).toEqual(['spec', 'register']);
    expect(both.ports).toEqual(['snowflake']);
    expect(g.nodes.get('edp-ops-dp-crmsys')!.name).toBe('CRM system');
    expect(g.nodes.get('edp-ops-dp-crmsys')!.readBy.length).toBe(3);
  });

  it('hides links of repositories that are not counted, and says how many', () => {
    expect(g.nodes.has('edp-hcp-dp-survey_test')).toBe(false);
    expect(g.hidden).toHaveLength(1);
    expect(g.hidden[0].to).toBe('edp-hcp-dp-survey_test');
  });

  it('keeps a name a spec writes that matches no repository, and a repository with no domain, in Unknown', () => {
    const ghost = g.nodes.get('dp-ops-ghost-feed')!;
    expect(ghost).toMatchObject({ name: 'Ghost feed', domain: 'unknown', product: undefined, repo: undefined });
    expect(ghost.stage.label).toBe('No repository found');
    expect(depGraph(gs, true).nodes.get('dp-ops-ghost-feed')!.stage.label).toBe('No repository found');
    expect(g.nodes.get('edp-ops-dp-orphan_feed')!.stage.label).toBe('Not in the register'); // gates mode
    expect(depGraph(gs, true).nodes.get('edp-ops-dp-orphan_feed')!.stage.label).toBe('Production'); // its platform step
    expect(g.edges.find((e) => e.from === 'dp-ops-ghost-feed')!.cross).toBe('unknown');
    expect(shortName('edp-hcp-dp-hcp_master')).toBe('Hcp master');
  });

  it('works out depth as the longest path from a product that reads none, and survives a cycle', () => {
    const d = depths(g);
    expect(d.get('edp-ops-dp-crmsys')).toBe(0);
    expect(d.get('edp-hcp-dp-hcp_master')).toBe(1);
    expect(d.get('edp-patient-dp-journey_insights')).toBe(2);
    expect(d.get('edp-patient-dp-pj_app')).toBe(3);
    const loop = { ...gs, links: [...(gs.links ?? []), { from: 'edp-patient-dp-pj_app', to: 'edp-ops-dp-crmsys', source: 'spec', crossDomain: null }] } as Snapshot;
    const dl = depths(depGraph(loop, false));
    expect([...dl.values()].every((v) => Number.isFinite(v) && v >= 0)).toBe(true);
    expect(() => layoutDeps(loop, scopeGraph(depGraph(loop, false)), 1200)).not.toThrow();
  });

  it('counts the summary: connected, links, cross-domain share and the three most read', () => {
    const sum = depSummary(scopeGraph(g));
    expect(sum.links).toBe(g.edges.length);
    expect(sum.cross).toBe(g.edges.filter((e) => e.cross === 'yes').length);
    expect(sum.share).toBe(Math.round((100 * sum.cross) / sum.links));
    expect(sum.mostRead[0].name).toBe('CRM system');
    expect(sum.mostRead.length).toBeLessThanOrEqual(3);
  });
});

describe('the domain filter', () => {
  const g = depGraph(gs, false);

  it("keeps the domain's links and their other ends, greyed, and drops links with no end in the domain", () => {
    const hcp = scopeGraph(g, 'hcp');
    expect(hcp.edges.every((e) => g.nodes.get(e.from)!.domain === 'hcp' || g.nodes.get(e.to)!.domain === 'hcp')).toBe(true);
    expect(hcp.nodes.has('edp-patient-dp-journey_insights')).toBe(true);
    expect(hcp.outside.has('edp-patient-dp-journey_insights')).toBe(true);
    expect(hcp.outside.has('edp-ops-dp-legacy_cube')).toBe(true);
    expect(hcp.outside.has('edp-ops-dp-crmsys')).toBe(false);
    expect(hcp.nodes.has('edp-claims-dp-rx_claims')).toBe(false); // legacy cube -> rx claims touches no HCP product
    const sum = depSummary(hcp);
    expect(sum.connected).toBe(2);
    expect(sum.mostRead.every((n) => n.domain === 'hcp')).toBe(true);
  });

  it('puts the filtered domain in the first lane', () => {
    const L = layoutDeps(gs, scopeGraph(g, 'hcp'), 1200, 'hcp');
    expect(L.lanes[0].domain).toBe('hcp');
    expect(L.lanes[0].outside).toBe(false);
    expect(L.lanes.slice(1).every((l) => l.outside)).toBe(true);
  });
});

describe('the layout', () => {
  it('is deterministic: the same links in any order give the same picture', () => {
    const a = layoutDeps(sc, scopeGraph(depGraph(sc, false)), 1300);
    const shuffled = { ...sc, links: [...(sc.links ?? [])].reverse() } as Snapshot;
    const b = layoutDeps(shuffled, scopeGraph(depGraph(shuffled, false)), 1300);
    const pos = (L: typeof a) => [...L.nodes.values()].map((n) => `${n.id}@${n.x},${n.y}`).sort();
    expect(pos(b)).toEqual(pos(a));
    expect(b.edges.map((e) => e.d).sort()).toEqual(a.edges.map((e) => e.d).sort());
  });

  it.each([
    ['showcase', sc, 1300],
    ['500 made-up products', madeUp(500, 12), 1300],
    ['made-up at phone width', madeUp(60), 320],
  ])('draws no two boxes over each other and no lane over another (%s)', (_, snap, width) => {
    const L = layoutDeps(snap as Snapshot, scopeGraph(depGraph(snap as Snapshot, false)), width as number);
    const ns = [...L.nodes.values()];
    const bad: string[] = [];
    for (let i = 0; i < ns.length; i++) for (let j = i + 1; j < ns.length; j++) if (overlaps(ns[i], ns[j], L.nodeW)) bad.push(`${ns[i].id} / ${ns[j].id}`);
    expect(bad).toEqual([]);
    for (let i = 1; i < L.lanes.length; i++) expect(L.lanes[i].y).toBeGreaterThanOrEqual(L.lanes[i - 1].y + L.lanes[i - 1].h);
    for (const n of ns) {
      const lane = L.lanes.find((l) => l.domain === n.lane)!;
      expect(n.y).toBeGreaterThanOrEqual(lane.y);
      expect(n.y + NODE_H).toBeLessThanOrEqual(lane.y + lane.h);
    }
    expect(L.nodeW).toBeGreaterThanOrEqual(176); // names stay readable; a narrow screen scrolls the map instead
  });

  it('puts a product one column right of the deepest product it reads', () => {
    const g = scopeGraph(depGraph(sc, false));
    const L = layoutDeps(sc, g, 1300);
    for (const e of g.edges) expect(L.nodes.get(e.to)!.col).toBeGreaterThan(L.nodes.get(e.from)!.col);
  });

  it('runs a link that skips a column through a gap between boxes, never through a box', () => {
    const L = layoutDeps(sc, scopeGraph(depGraph(sc, false)), 1300);
    const long = L.edges.filter((e) => L.nodes.get(e.to)!.col - L.nodes.get(e.from)!.col > 1);
    expect(long.length).toBeGreaterThan(0);
    for (const e of long) {
      const straight = [...e.d.matchAll(/L([\d.-]+) ([\d.-]+)/g)].map((m) => [Number(m[1]), Number(m[2])]);
      expect(straight.length).toBe(L.nodes.get(e.to)!.col - L.nodes.get(e.from)!.col - 1);
      for (const [x, y] of straight) {
        const col = L.colX.findIndex((cx) => x > cx && x <= cx + L.nodeW + 10);
        for (const n of L.nodes.values()) if (n.col === col) expect(y <= n.y || y >= n.y + NODE_H, `${e.from}>${e.to} through ${n.id}`).toBe(true);
      }
    }
  });
});

describe('the Dependencies view', () => {
  it('shows the summary, the map with cross-domain and unknown links styled apart, and a table row per link', () => {
    wrap(<DependenciesView params={new URLSearchParams()} />, gs);
    const g = depGraph(gs, false);
    expect(screen.getByTestId('dep-links')).toHaveTextContent(String(g.edges.length));
    expect(screen.getAllByTestId('dep-node')).toHaveLength(g.nodes.size);
    const edges = screen.getAllByTestId('dep-edge');
    expect(edges).toHaveLength(g.edges.length);
    const cross = edges.filter((e) => e.getAttribute('data-cross') === 'yes');
    const same = edges.filter((e) => e.getAttribute('data-cross') === 'no');
    const unknown = edges.filter((e) => e.getAttribute('data-cross') === 'unknown');
    expect(cross.length).toBeGreaterThan(0);
    expect(Number(cross[0].getAttribute('stroke-width'))).toBeGreaterThan(Number(same[0].getAttribute('stroke-width')));
    expect(unknown[0].getAttribute('stroke-dasharray')).toBeTruthy();
    expect(same[0].getAttribute('stroke-dasharray')).toBeNull();
    // The legend says it in words as well as in line style.
    expect(screen.getByTestId('dep-legend-yes')).toHaveTextContent('Crosses domains');
    expect(screen.getByTestId('dep-legend-unknown')).toHaveTextContent('Domain not known');
    const table = screen.getByTestId('dep-table');
    expect(table).toHaveAttribute('data-count', String(g.edges.length));
    expect(within(table).getAllByTestId('dep-row')).toHaveLength(g.edges.length);
    expect(within(table).getAllByTestId('dep-row')[0]).toHaveAttribute('data-cross', 'yes'); // cross-domain first
    expect(screen.getByTestId('dep-hidden')).toHaveTextContent('1 link of repositories that are not data products');
  });

  it('lights a node, its neighbours and its links on hover and on keyboard focus', () => {
    wrap(<DependenciesView params={new URLSearchParams()} />, gs);
    const node = (id: string) => screen.getAllByTestId('dep-node').find((n) => n.getAttribute('data-id') === id)!;
    fireEvent.pointerEnter(node('edp-hcp-dp-hcp_master'));
    expect(node('edp-ops-dp-crmsys')).toHaveAttribute('data-dim', 'false');
    expect(node('edp-patient-dp-journey_insights')).toHaveAttribute('data-dim', 'false');
    expect(node('edp-claims-dp-rx_claims')).toHaveAttribute('data-dim', 'true');
    const lit = screen.getAllByTestId('dep-edge').filter((e) => e.getAttribute('data-lit') === 'true');
    expect(lit.every((e) => e.getAttribute('data-from') === 'edp-hcp-dp-hcp_master' || e.getAttribute('data-to') === 'edp-hcp-dp-hcp_master')).toBe(true);
    fireEvent.pointerLeave(node('edp-hcp-dp-hcp_master'));
    expect(node('edp-claims-dp-rx_claims')).toHaveAttribute('data-dim', 'false');
    // Keyboard: a product is a link, a repository without one a focusable image; both have an accessible name.
    fireEvent.focus(node('edp-ops-dp-legacy_cube'));
    expect(node('edp-hcp-dp-hcp_master')).toHaveAttribute('data-dim', 'true');
    expect(node('edp-ops-dp-legacy_cube').tagName.toLowerCase()).toBe('a');
    expect(node('edp-ops-dp-orphan_feed')).toHaveAttribute('tabindex', '0');
    expect(node('edp-ops-dp-orphan_feed')).toHaveAccessibleName(/Orphan feed, Domain not known\. Not in the register\. Reads 1 product, read by 0 products\./);
    expect(parseHash(node('edp-ops-dp-crmsys').getAttribute('href')!).view).toBe('product');
  });

  it('lights the product named in p on arrival', () => {
    wrap(<DependenciesView params={new URLSearchParams('p=edp-ops-dp-legacy_cube')} />, gs);
    const dim = screen.getAllByTestId('dep-node').filter((n) => n.getAttribute('data-dim') === 'true').map((n) => n.getAttribute('data-id'));
    expect(dim).not.toContain('edp-claims-dp-rx_claims');
    expect(dim).toContain('edp-patient-dp-pj_app');
  });

  it('under a domain filter says so and greys the other domains', () => {
    wrap(<DependenciesView params={new URLSearchParams()} />, gs, 'hcp');
    expect(screen.getByTestId('scope-tag')).toHaveTextContent('with the products it links to in other domains');
    const outside = screen.getAllByTestId('dep-node').filter((n) => n.getAttribute('data-outside') === 'true');
    expect(outside.map((n) => n.getAttribute('data-domain'))).not.toContain('hcp');
    expect(outside.length).toBeGreaterThan(0);
    expect(screen.getAllByTestId('dep-grant-row').length).toBe(grantRows(gs, 'hcp').length);
  });

  it('shows the team grants, a grant no spec uses as "No declared read yet"', () => {
    wrap(<DependenciesView params={new URLSearchParams()} />, gs);
    const rows = screen.getAllByTestId('dep-grant-row');
    expect(rows).toHaveLength(gs.grants!.length);
    const orphan = rows.find((r) => r.textContent!.includes('Orphan feed'))!;
    expect(orphan).toHaveAttribute('data-declared', 'false');
    expect(orphan).toHaveTextContent('No declared read yet');
    expect(rows.filter((r) => r.getAttribute('data-declared') === 'true')).toHaveLength(2);
  });

  it('works in platform mode with the platform stage on each node', () => {
    wrap(<DependenciesView params={new URLSearchParams()} />, nogates(gs));
    expect(screen.getByTestId('dependencies-view')).toHaveAttribute('data-mode', 'platform');
    expect(screen.getAllByTestId('dep-node').length).toBe(depGraph(gs, true).nodes.size);
    expect(screen.getByTestId('dep-legend')).toHaveTextContent('Production');
  });

  it('has an empty state when the week has no links, or none in the domain', () => {
    wrap(<DependenciesView params={new URLSearchParams()} />, { ...gs, links: [] } as Snapshot);
    expect(screen.getByTestId('dep-empty')).toHaveTextContent("No declared dependencies in this week's extract.");
    expect(screen.queryByTestId('dep-map')).toBeNull();
    cleanup();
    wrap(<DependenciesView params={new URLSearchParams()} />, gs, 'g-and-a');
    expect(screen.getByTestId('dep-empty')).toHaveTextContent('No declared dependencies for g-and-a products');
  });

  it('works on a register-only week (register links, no GitHub)', () => {
    wrap(<DependenciesView params={new URLSearchParams()} />, rs);
    expect(screen.getAllByTestId('dep-edge')).toHaveLength(rs.links!.length);
    expect(screen.queryByTestId('dep-grants')).toBeNull();
  });
});

describe('colour and contrast (PO 2026-11-23: cross-domain is Data Blue, never a signal colour)', () => {
  const rgb = (h: string) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  const lum = (c: number[]) => {
    const [r, g, b] = c.map((v) => (v / 255 <= 0.03928 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const ratio = (a: number[], b: number[]) => (Math.max(lum(a), lum(b)) + 0.05) / (Math.min(lum(a), lum(b)) + 0.05);
  const over = (fg: number[], bg: number[], o: number) => fg.map((v, i) => v * o + bg[i] * (1 - o));
  const panel = rgb(C.panel);
  const lane = over(rgb(C.panel2), panel, 0.55); // the lane fill (panel-2 at 55%)

  it.each(['no', 'yes', 'unknown'] as const)('the %s line keeps at least 3:1 on the panel and on a lane', (k) => {
    const l = LINE[k];
    for (const bg of [panel, lane]) expect(ratio(over(rgb(l.hex), bg, l.opacity), bg)).toBeGreaterThanOrEqual(3);
  });

  it('draws cross-domain links in Data Blue, thicker, and no line or domain tone in a signal colour or Data Blue', () => {
    expect(LINE.yes.hex).toBe(C.data1);
    expect(LINE.yes.stroke).toBe('var(--color-data-1)');
    expect(LINE.yes.width).toBeGreaterThan(LINE.no.width * 2 - 0.1);
    const signals = [SIGNALS.red.color, SIGNALS.orange.color, SIGNALS.yellow.color, SIGNALS.green.color].map((c) => c.toUpperCase());
    for (const l of Object.values(LINE)) expect(signals).not.toContain(l.hex.toUpperCase());
    for (const d of sc.domains) expect([...signals, C.data1.toUpperCase()]).not.toContain(domainTone(sc, d.id).toUpperCase());
  });
});

describe('the grant verdict is the pipeline wording', () => {
  it('pipeline/links.py still writes every GRANT_WITHOUT_INPUT message starting with grantPrefix', () => {
    // If this fails, pipeline/links.py dependency_checks changed its wording: update grantPrefix in lib/deps.ts.
    const sample = { team: '{g.team}', product: '{g.product}', port: '{g.port}' };
    const fstrings = [...linksPy.matchAll(/msg = f"(Team [^"]*)"/g)].map((m) => m[1]);
    expect(fstrings.length).toBeGreaterThanOrEqual(2);
    for (const f of fstrings) expect(f.startsWith(grantPrefix(sample))).toBe(true);
    expect(linksPy).toContain('"GRANT_WITHOUT_INPUT", msg');
  });

  it('every GRANT_WITHOUT_INPUT item of the fixture matches exactly one grant', () => {
    const items = gs.dataQuality.filter((d) => d.rule === 'GRANT_WITHOUT_INPUT');
    expect(items.length).toBeGreaterThan(0);
    for (const i of items) expect(gs.grants!.filter((g) => i.message.startsWith(grantPrefix(g)))).toHaveLength(1);
  });
});

describe('QA fixes (2026-11-23)', () => {
  // GH_DUPLICATE: edp-patient-dp-crmsys is a second repository of CRM system (nxd:dp-ops-crmsys).
  const twin = { ...gs, links: [...(gs.links ?? []), { from: 'edp-patient-dp-crmsys', to: 'edp-patient-dp-pj_app', port: 'api', source: 'spec', crossDomain: true, fromDomain: 'hcp', toDomain: 'patient' } as Link] } as Snapshot;

  it('draws and counts a product with two repositories once, its links merged', () => {
    const g = depGraph(twin, false);
    const crm = [...g.nodes.values()].filter((n) => n.product?.urn === 'nxd:dp-ops-crmsys');
    expect(crm).toHaveLength(1);
    expect(crm[0].id).toBe('edp-ops-dp-crmsys'); // the product's own repository names the node
    expect(crm[0].ends).toEqual(['edp-ops-dp-crmsys', 'edp-patient-dp-crmsys']);
    expect(crm[0].readBy).toContain('edp-patient-dp-pj_app');
    expect(new Set(g.edges.map((e) => `${e.from}>${e.to}`)).size).toBe(g.edges.length);
    wrap(<DependenciesView params={new URLSearchParams('p=edp-patient-dp-crmsys')} />, twin);
    expect(screen.getAllByTestId('dep-node').filter((n) => n.getAttribute('aria-label')!.startsWith('CRM system,'))).toHaveLength(1);
    const names = within(screen.getByTestId('dep-most-read')).getAllByRole('listitem').map((li) => li.firstElementChild!.textContent);
    expect(names.filter((n) => n === 'CRM system')).toHaveLength(1);
    // ?p= with the second repository lights the product's node.
    expect(screen.getAllByTestId('dep-node').find((n) => n.getAttribute('data-id') === 'edp-ops-dp-crmsys')).toHaveAttribute('data-dim', 'false');
  });

  it('marks a neighbour by its link: crossDomain null is "domain not known", never "other domain"', () => {
    const ghost = { from: 'dp-ops-ghost-feed', to: 'edp-hcp-dp-hcp_master', port: 'files', source: 'spec', crossDomain: null, toDomain: 'hcp' } as Link;
    wrap(<ProductView urn="nxd:dp-hcp-hcp-master" />, { ...gs, links: [...(gs.links ?? []), ghost] } as Snapshot);
    const items = within(screen.getByTestId('product-reads')).getAllByRole('listitem');
    const g = items.find((li) => li.textContent!.startsWith('Ghost feed'))!;
    expect(g).toHaveAttribute('data-cross', 'no');
    expect(g).toHaveAttribute('data-link', 'unknown');
    expect(g).toHaveTextContent('domain not known');
    expect(g).not.toHaveTextContent('other domain');
  });

  it('says how many links are hidden when every link is hidden', () => {
    const onlyTest = { ...gs, links: (gs.links ?? []).filter((l) => l.to === 'edp-hcp-dp-survey_test') } as Snapshot;
    expect(onlyTest.links!.length).toBeGreaterThan(0);
    wrap(<DependenciesView params={new URLSearchParams()} />, onlyTest);
    expect(screen.getByTestId('dep-empty')).toHaveTextContent(`${onlyTest.links!.length === 1 ? '1 link' : `${onlyTest.links!.length} links`} of repositories that are not data products`);
  });
});

describe('product and domain pages', () => {
  it('lists what a product reads and what reads it, other domains marked, with a link to the map', () => {
    wrap(<ProductView urn="nxd:dp-hcp-hcp-master" />, gs);
    const reads = screen.getByTestId('product-reads');
    const readBy = screen.getByTestId('product-read-by');
    expect(reads).toHaveAttribute('data-count', '1');
    expect(within(reads).getByRole('link', { name: 'CRM system' })).toBeInTheDocument();
    expect(readBy).toHaveTextContent('Journey insights');
    expect(readBy).toHaveTextContent('other domain: Patient');
    expect(readBy).not.toHaveTextContent('survey'); // a test repository is not counted
    const map = parseHash(screen.getByTestId('product-links-map').getAttribute('href')!);
    expect(map.view).toBe('dependencies');
    expect(map.params.get('p')).toBe('edp-hcp-dp-hcp_master');
    // The links replace the register-only "Consumed by" / "Built on" facts (no duplicate).
    expect(screen.queryByText('Built on')).toBeNull();
    const deps = productDeps(depGraph(gs, false), 'nxd:dp-hcp-hcp-master');
    expect(deps.readBy.map((x) => [x.node.name, x.cross])).toEqual([['Journey insights', 'yes']]);
  });

  it('shows the cross-domain links of a domain, in and out', () => {
    wrap(<DomainView id="hcp" />, gs);
    const c = crossCounts(depGraph(gs, false), 'hcp');
    expect(c).toEqual({ in: 0, out: 3 }); // CRM system -> Legacy cube and Journey insights, HCP master -> Journey insights
    const line = screen.getByTestId('domain-cross');
    expect(line).toHaveAttribute('data-out', '3');
    const to = parseHash(within(line).getByRole('link').getAttribute('href')!);
    expect(to.view).toBe('dependencies');
    expect(to.params.get('d')).toBe('hcp');
  });
});
