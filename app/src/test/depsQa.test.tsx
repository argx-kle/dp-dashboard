/* QA for roadmap 1.7, the Dependencies view: tests written to fail if a decision is wrong. Every expectation is
   worked out here from snapshot.links / snapshot.grants directly, not through lib/deps.ts, so a mistake in the graph
   code cannot also hide in the expectation. Made-up data only (golden fixtures, showcase, invented products). */

import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { SnapshotContext } from '@/lib/context';
import { DomainFilterContext } from '@/lib/domainFilter';
import { FocusProvider } from '@/lib/focus';
import DependenciesView from '@/views/DependenciesView';
import ProductView from '@/views/ProductView';
import DomainView from '@/views/DomainView';
import { NODE_H, depGraph, depths, grantRows, layoutDeps, scopeGraph, shortName, type DepLayout } from '@/lib/deps';
import { textWidth } from '@/lib/hive';
import linksPy from '../../../pipeline/links.py?raw';
import githubGolden from '../../../tests/fixtures/golden/github-2026-W41.json';
import golden from '../../../tests/fixtures/golden/2026-W41.json';
import showcase from '../../../tests/fixtures/showcase/2026-W47.json';
import type { DeliveryRepo, Grant, Link, Snapshot } from '@/types/snapshot';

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

function rng(seed: number) {
  let x = seed >>> 0 || 1;
  return () => {
    x ^= x << 13;
    x ^= x >>> 17;
    x ^= x << 5;
    return (x >>> 0) / 4294967296;
  };
}

function shuffle<T>(a: T[], seed: number): T[] {
  const r = rng(seed);
  const out = [...a];
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(r() * (i + 1));
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
}

/* ---------- independent expectations from snapshot.links ---------- */

type Cross = 'yes' | 'no' | 'unknown';
interface Pair {
  from: string;
  to: string;
  cross: Cross;
  ports: string[];
}

function expected(s: Snapshot, d?: string) {
  const excluded = new Set((s.delivery?.repos ?? []).filter((r) => r.excluded).map((r) => r.name));
  const known = new Set(s.domains.map((x) => x.id));
  const visible = (s.links ?? []).filter((l) => !excluded.has(l.from) && !excluded.has(l.to));
  const dom = new Map<string, string>();
  for (const l of visible) {
    if (l.fromDomain && known.has(l.fromDomain) && !dom.has(l.from)) dom.set(l.from, l.fromDomain);
    if (l.toDomain && known.has(l.toDomain) && !dom.has(l.to)) dom.set(l.to, l.toDomain);
  }
  const domOf = (id: string) => dom.get(id) ?? 'unknown';
  const pairs = new Map<string, Pair>();
  for (const l of visible) {
    const k = `${l.from}>${l.to}`;
    const c: Cross = l.crossDomain === true ? 'yes' : l.crossDomain === false ? 'no' : 'unknown';
    const p = pairs.get(k) ?? { from: l.from, to: l.to, cross: c, ports: [] };
    if (c === 'yes' || (c === 'unknown' && p.cross === 'no')) p.cross = c;
    if (l.port && !p.ports.includes(l.port)) p.ports.push(l.port);
    pairs.set(k, p);
  }
  const all = [...pairs.values()];
  const scoped = d ? all.filter((p) => domOf(p.from) === d || domOf(p.to) === d) : all;
  const consumers = new Map<string, Set<string>>();
  for (const p of all) consumers.set(p.from, (consumers.get(p.from) ?? new Set()).add(p.to));
  const ends = new Set(scoped.flatMap((p) => [p.from, p.to]));
  const mine = [...ends].filter((id) => !d || domOf(id) === d);
  const cross = scoped.filter((p) => p.cross === 'yes').length;
  return { excluded, visible, hidden: (s.links ?? []).length - visible.length, pairs: scoped, ends, mine, domOf, consumers, cross, share: scoped.length ? Math.round((100 * cross) / scoped.length) : 0 };
}

/** The name a product shows: its register name, else the id shortened. */
function nameOf(s: Snapshot, id: string): string {
  const repo = (s.delivery?.repos ?? []).find((r) => r.name === id);
  const p = s.products.find((x) => x.github?.repo === id) ?? s.products.find((x) => x.urn === id) ?? (repo?.urn ? s.products.find((x) => x.urn === repo.urn) : undefined);
  return p?.name ?? shortName(id);
}

function urnOf(s: Snapshot, id: string): string | undefined {
  const repo = (s.delivery?.repos ?? []).find((r) => r.name === id);
  const p = s.products.find((x) => x.github?.repo === id) ?? s.products.find((x) => x.urn === id) ?? (repo?.urn ? s.products.find((x) => x.urn === repo.urn) : undefined);
  return p?.urn;
}

/* ---------- a made-up world: n products over `domains` domains, dense links, cycles, unknown ends ---------- */

interface WorldOpts {
  domains?: number;
  fanIn?: number;
  cross?: number;
  back?: number;
  ghosts?: number;
  seed?: number;
  name?: (i: number) => string;
  domainName?: (i: number) => string;
}

function world(n: number, o: WorldOpts = {}): Snapshot {
  const { domains = 6, fanIn = 5, cross = 0.4, back = 0, ghosts = 3, seed = 7, name = (i) => `QA product ${i}`, domainName = (i) => `QA domain ${i}` } = o;
  const r = rng(seed);
  const doms = Array.from({ length: domains }, (_, i) => ({ id: `qa-dom-${i}`, name: domainName(i), area: 'Commercial' }));
  const tpl = sc.products[0];
  const products = Array.from({ length: n }, (_, i) => ({ ...tpl, urn: `urn:dp:qa:${i}`, name: name(i), domain: doms[i % domains].id, github: undefined, flags: [] }));
  const links: Link[] = [];
  const add = (a: number, b: number, source: Link['source'], port?: string) => {
    const from = products[a];
    const to = products[b];
    links.push({ from: from.urn, to: to.urn, source, port, crossDomain: from.domain !== to.domain, fromDomain: from.domain, toDomain: to.domain });
  };
  for (let i = 1; i < n; i++) {
    const k = 1 + Math.floor(r() * fanIn);
    const picks = new Set<number>();
    for (let t = 0; t < k * 3 && picks.size < Math.min(k, i); t++) {
      // mostly near the same domain, sometimes across
      let j = Math.floor(r() * i);
      if (r() > cross) {
        const same = Array.from({ length: i }, (_, x) => x).filter((x) => products[x].domain === products[i].domain);
        if (same.length) j = same[Math.floor(r() * same.length)];
      }
      picks.add(j);
    }
    for (const j of picks) {
      add(j, i, 'register');
      if (r() < 0.3) add(j, i, 'spec', r() < 0.5 ? 'snowflake' : 'api'); // the same read declared twice: one edge
    }
    if (back && r() < back) add(i, Math.floor(r() * i), 'spec', 'snowflake'); // closes a cycle
  }
  for (let g = 0; g < ghosts && n > 0; g++) links.push({ from: `dp-qa-ghost-${g}`, to: products[(g * 7) % n].urn, source: 'spec', port: 'files', crossDomain: null, toDomain: products[(g * 7) % n].domain });
  return { ...sc, domains: doms, products, links, delivery: undefined, grants: [], dataQuality: [] } as unknown as Snapshot;
}

const overlaps = (a: { x: number; y: number }, b: { x: number; y: number }, w: number) => a.x < b.x + w && b.x < a.x + w && a.y < b.y + NODE_H && b.y < a.y + NODE_H;

/** Strongly connected components (Tarjan), to tell cycle edges from the rest. */
function scc(nodes: string[], edges: { from: string; to: string }[]): Map<string, number> {
  const adj = new Map(nodes.map((n) => [n, [] as string[]]));
  for (const e of edges) adj.get(e.from)!.push(e.to);
  let index = 0;
  let comp = 0;
  const idx = new Map<string, number>();
  const low = new Map<string, number>();
  const on = new Set<string>();
  const stack: string[] = [];
  const out = new Map<string, number>();
  const strong = (v: string) => {
    idx.set(v, index);
    low.set(v, index++);
    stack.push(v);
    on.add(v);
    for (const w of adj.get(v)!) {
      if (!idx.has(w)) {
        strong(w);
        low.set(v, Math.min(low.get(v)!, low.get(w)!));
      } else if (on.has(w)) low.set(v, Math.min(low.get(v)!, idx.get(w)!));
    }
    if (low.get(v) === idx.get(v)) {
      let w: string;
      do {
        w = stack.pop()!;
        on.delete(w);
        out.set(w, comp);
      } while (w !== v);
      comp++;
    }
  };
  for (const n of nodes) if (!idx.has(n)) strong(n);
  return out;
}

/** Every geometric promise of the layout at once. */
function assertLayout(_s: Snapshot, L: DepLayout, g: ReturnType<typeof scopeGraph>) {
  const ns = [...L.nodes.values()];
  expect(ns.length).toBe(g.nodes.size);
  const bad: string[] = [];
  for (let i = 0; i < ns.length; i++) for (let j = i + 1; j < ns.length; j++) if (overlaps(ns[i], ns[j], L.nodeW)) bad.push(`${ns[i].id} / ${ns[j].id}`);
  expect(bad, 'boxes over each other').toEqual([]);
  // One lane per domain, each lane holds exactly that domain's nodes, lanes never overlap.
  expect(new Set(L.lanes.map((l) => l.domain)).size).toBe(L.lanes.length);
  for (let i = 1; i < L.lanes.length; i++) expect(L.lanes[i].y).toBeGreaterThanOrEqual(L.lanes[i - 1].y + L.lanes[i - 1].h);
  for (const n of ns) {
    expect(n.lane).toBe(g.nodes.get(n.id)!.domain);
    const lane = L.lanes.find((l) => l.domain === n.lane)!;
    expect(n.y).toBeGreaterThanOrEqual(lane.y);
    expect(n.y + NODE_H).toBeLessThanOrEqual(lane.y + lane.h);
    expect(n.x + L.nodeW).toBeLessThanOrEqual(L.width + 0.5);
  }
  for (const lane of L.lanes) expect(lane.count).toBe(ns.filter((n) => n.lane === lane.domain).length);
  // Links: one path per edge, from the producer's right side into the consumer's left side (arrowhead room 7 px).
  expect(L.edges.length).toBe(g.edges.length);
  const comp = scc([...g.nodes.keys()], g.edges);
  for (const e of L.edges) {
    const a = L.nodes.get(e.from)!;
    const b = L.nodes.get(e.to)!;
    const nums = [...e.d.matchAll(/-?\d+(?:\.\d+)?/g)].map((m) => Number(m[0]));
    const [x1, y1] = nums.slice(0, 2);
    const [x2, y2] = nums.slice(-2);
    expect(Math.abs(x1 - (a.x + L.nodeW)), `${e.from}>${e.to} starts at the producer`).toBeLessThan(0.11);
    expect(y1).toBeGreaterThanOrEqual(a.y);
    expect(y1).toBeLessThanOrEqual(a.y + NODE_H);
    expect(Math.abs(x2 - (b.x - 7)), `${e.from}>${e.to} ends at the consumer`).toBeLessThan(0.11);
    expect(y2).toBeGreaterThanOrEqual(b.y);
    expect(y2).toBeLessThanOrEqual(b.y + NODE_H);
    for (let i = 1; i < nums.length; i += 2) {
      expect(nums[i]).toBeGreaterThanOrEqual(0);
      expect(nums[i]).toBeLessThanOrEqual(L.height + 0.5);
    }
    // A link between two products that are not on one cycle flows left to right.
    if (comp.get(e.from) !== comp.get(e.to)) expect(b.col, `${e.from}>${e.to} flows right`).toBeGreaterThan(a.col);
    // A link that skips columns passes each skipped column in a gap, never through a box.
    if (b.col - a.col > 1) {
      const straight = [...e.d.matchAll(/L(-?[\d.]+) (-?[\d.]+)/g)].map((m) => [Number(m[1]), Number(m[2])]);
      expect(straight.length).toBe(b.col - a.col - 1);
      for (const [x, y] of straight) {
        const col = L.colX.findIndex((cx) => x > cx && x <= cx + L.nodeW + 10);
        expect(col).toBeGreaterThan(a.col);
        expect(col).toBeLessThan(b.col);
        for (const n of ns) if (n.col === col) expect(y <= n.y || y >= n.y + NODE_H, `${e.from}>${e.to} through ${n.id}`).toBe(true);
      }
    }
  }
}

/* =================================================================================================================
   AC1: links match the snapshot
   ================================================================================================================= */

describe('QA 1.7 / AC1: every link of the snapshot is on the map and in the table exactly once, producer to consumer', () => {
  const cases: [string, Snapshot, string?][] = [
    ['github golden', gs],
    ['github golden, platform mode', nogates(gs)],
    ['showcase', sc],
    ['register-only golden', rs],
    ['made-up 40, cycles and unknown ends', world(40, { back: 0.2 })],
    ['github golden, filter hcp', gs, 'hcp'],
    ['showcase, filter patient', sc, 'patient'],
    ['made-up 40, filter qa-dom-2', world(40, { back: 0.2 }), 'qa-dom-2'],
  ];

  it.each(cases)('%s', (_, snap, d) => {
    const x = expected(snap, d);
    wrap(<DependenciesView params={new URLSearchParams()} />, snap, d);
    const drawn = screen.getAllByTestId('dep-edge').map((e) => `${e.getAttribute('data-from')}>${e.getAttribute('data-to')}`);
    const want = x.pairs.map((p) => `${p.from}>${p.to}`);
    expect([...drawn].sort()).toEqual([...want].sort());
    expect(new Set(drawn).size).toBe(drawn.length); // exactly once
    // Direction: the link's producer is `from` (never the consumer), and the arrowhead sits at the consumer.
    for (const e of screen.getAllByTestId('dep-edge')) {
      const p = x.pairs.find((q) => q.from === e.getAttribute('data-from') && q.to === e.getAttribute('data-to'))!;
      expect(e.getAttribute('data-cross')).toBe(p.cross);
      expect(e.getAttribute('marker-end')).toBe(`url(#dep-arrow-${p.cross})`);
      expect(e.querySelector('title')!.textContent).toMatch(new RegExp(`^${esc(nameOf(snap, p.to))} reads ${esc(nameOf(snap, p.from))}`));
    }
    // Table: the "Product" column is the consumer, "Reads from" the producer; one row per pair.
    const rows = within(screen.getByTestId('dep-table')).getAllByTestId('dep-row');
    expect(rows).toHaveLength(x.pairs.length);
    const seen = rows.map((r) => {
      const td = [...r.querySelectorAll('td')];
      const [consumer, producer] = td.slice(0, 2).map((c) => c.querySelector('a, span')!.textContent!);
      const port = td[2].textContent!;
      return { consumer, producer, port, cross: r.getAttribute('data-cross') };
    });
    const wantRows = x.pairs.map((p) => ({ consumer: nameOf(snap, p.to), producer: nameOf(snap, p.from), port: p.ports.length ? p.ports.join(', ') : 'not named', cross: p.cross }));
    const key = (o: { consumer: string; producer: string; port: string; cross: string | null }) => `${o.consumer}|${o.producer}|${[...o.port.split(', ')].sort().join(',')}|${o.cross}`;
    expect(seen.map(key).sort()).toEqual(wantRows.map(key).sort());
    // Nodes: one box per end.
    expect(screen.getAllByTestId('dep-node').map((n) => n.getAttribute('data-id')).sort()).toEqual([...x.ends].sort());
  });
});

const esc = (t: string) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

describe('QA 1.7 / AC1: crossDomain true / false / null is drawn Data Blue thick / muted / dotted grey, with legend words', () => {
  it('each style on the drawn path, in the legend, and in the table', () => {
    const snap = world(30, { back: 0.1, ghosts: 4 });
    wrap(<DependenciesView params={new URLSearchParams()} />, snap);
    const style: Record<Cross, { stroke: string; width: number; dash: string | null }> = {
      yes: { stroke: 'var(--color-data-1)', width: 3.2, dash: null },
      no: { stroke: 'var(--color-ink-3)', width: 1.5, dash: null },
      unknown: { stroke: 'var(--color-sig-grey)', width: 2, dash: '0.5 5' },
    };
    const edges = screen.getAllByTestId('dep-edge');
    for (const c of ['yes', 'no', 'unknown'] as const) {
      const mine = edges.filter((e) => e.getAttribute('data-cross') === c);
      expect(mine.length, c).toBeGreaterThan(0);
      for (const e of mine) {
        expect((e as unknown as SVGElement).style.stroke).toBe(style[c].stroke);
        expect(Number(e.getAttribute('stroke-width'))).toBe(style[c].width);
        expect(e.getAttribute('stroke-dasharray')).toBe(style[c].dash);
      }
    }
    expect(screen.getByTestId('dep-legend-yes')).toHaveTextContent('Crosses domains');
    expect(screen.getByTestId('dep-legend-no')).toHaveTextContent('Same domain');
    expect(screen.getByTestId('dep-legend-unknown')).toHaveTextContent('Domain not known');
    const rows = screen.getAllByTestId('dep-row');
    for (const r of rows) expect(r.querySelectorAll('td')[3].textContent).toBe({ yes: 'Yes', no: 'No', unknown: 'Not known' }[r.getAttribute('data-cross') as Cross]);
  });

  it('cross-domain links are drawn on top of the others (painted last)', () => {
    wrap(<DependenciesView params={new URLSearchParams()} />, world(30, { ghosts: 4 }));
    const order = screen.getAllByTestId('dep-edge').map((e) => ({ yes: 2, unknown: 1, no: 0 })[e.getAttribute('data-cross') as Cross]);
    expect(order).toEqual([...order].sort((a, b) => a - b));
  });
});

describe('QA 1.7 / AC1: the summary numbers equal a recount from the links', () => {
  const cases: [string, Snapshot, string?][] = [
    ['github golden', gs],
    ['showcase', sc],
    ['register-only', rs],
    ['made-up with ties', world(60, { fanIn: 3, seed: 11 })],
    ['github golden, filter hcp', gs, 'hcp'],
    ['showcase, filter hcp', sc, 'hcp'],
    ['showcase, filter market-access', sc, 'market-access'],
    ['made-up, filter qa-dom-1', world(60, { fanIn: 3, seed: 11 }), 'qa-dom-1'],
  ];
  it.each(cases)('%s', (_, snap, d) => {
    const x = expected(snap, d);
    wrap(<DependenciesView params={new URLSearchParams()} />, snap, d);
    const fig = (id: string) => screen.getByTestId(id).querySelector('.text-figure')!.textContent;
    expect(fig('dep-connected')).toBe(String(x.mine.length));
    expect(fig('dep-links')).toBe(String(x.pairs.length));
    expect(fig('dep-cross')).toBe(String(x.cross));
    expect(screen.getByTestId('dep-cross')).toHaveTextContent(`${x.share}% of links cross a domain boundary`);
    const top = x.mine
      .filter((id) => (x.consumers.get(id)?.size ?? 0) > 0)
      .map((id) => ({ id, name: nameOf(snap, id), n: x.consumers.get(id)!.size }))
      .sort((a, b) => b.n - a.n || a.name.localeCompare(b.name))
      .slice(0, 3);
    const items = within(screen.getByTestId('dep-most-read')).queryAllByRole('listitem');
    expect(items.map((li) => [li.firstElementChild!.textContent, Number(li.lastElementChild!.textContent)])).toEqual(top.map((t) => [t.name, t.n]));
  });
});

/* =================================================================================================================
   AC2: layout
   ================================================================================================================= */

describe('QA 1.7 / AC2: layout at 5, 50 and 200 products with dense links', () => {
  const sizes: [number, number][] = [
    [5, 3],
    [50, 6],
    [200, 8],
  ];
  it.each(sizes)('%i products (fan-in up to %i), with cycles: no overlap, lanes per domain, links readable', (n, fanIn) => {
    for (const width of [1300, 360]) {
      const snap = world(n, { fanIn, back: 0.15, cross: 0.5, seed: n });
      const g = scopeGraph(depGraph(snap, false));
      expect(g.edges.length).toBeGreaterThanOrEqual(n - 1);
      const t = performance.now();
      const L = layoutDeps(snap, g, width);
      expect(performance.now() - t, 'lays out in under 3 s').toBeLessThan(3000);
      assertLayout(snap, L, g);
      expect(L.nodeW).toBeGreaterThanOrEqual(176);
    }
  }, 120_000);

  it('is deterministic: links and products in any order, and the domain filter, give the same picture', () => {
    const base = world(120, { fanIn: 5, back: 0.1, seed: 3 });
    const pic = (s: Snapshot, d?: string) => {
      const L = layoutDeps(s, scopeGraph(depGraph(s, false), d), 1300, d);
      return {
        nodes: [...L.nodes.values()].map((n) => `${n.id}@${n.x},${n.y},${n.label}`).sort(),
        edges: L.edges.map((e) => `${e.from}>${e.to}:${e.d}`).sort(),
        lanes: L.lanes.map((l) => `${l.domain}@${l.y}+${l.h}`),
      };
    };
    for (const d of [undefined, 'qa-dom-4']) {
      const a = pic(base, d);
      expect(pic(base, d)).toEqual(a);
      for (const seed of [1, 2, 3]) {
        const shuffled = { ...base, links: shuffle(base.links!, seed), products: shuffle(base.products, seed + 10) } as Snapshot;
        expect(pic(shuffled, d)).toEqual(a);
      }
    }
  });

  it('draws the same SVG twice for the same week', () => {
    const snap = world(50, { back: 0.1 });
    const first = wrap(<DependenciesView params={new URLSearchParams()} />, snap).container.querySelector('[data-testid=dep-map] svg')!.outerHTML;
    cleanup();
    const second = wrap(<DependenciesView params={new URLSearchParams()} />, snap).container.querySelector('[data-testid=dep-map] svg')!.outerHTML;
    expect(second).toBe(first);
  });

  it('does not hang or crash on cycles: a ring of 200, two-node loops, and a self-link', () => {
    const snap = world(200, { fanIn: 1, back: 0, cross: 0.5, ghosts: 0 });
    const ps = snap.products;
    const extra: Link[] = [
      { from: ps[199].urn, to: ps[0].urn, source: 'spec', crossDomain: ps[199].domain !== ps[0].domain, fromDomain: ps[199].domain, toDomain: ps[0].domain },
      { from: ps[10].urn, to: ps[9].urn, source: 'spec', crossDomain: false, fromDomain: ps[10].domain, toDomain: ps[9].domain },
      { from: ps[9].urn, to: ps[10].urn, source: 'spec', crossDomain: false, fromDomain: ps[9].domain, toDomain: ps[10].domain },
      { from: ps[5].urn, to: ps[5].urn, source: 'register', crossDomain: false, fromDomain: ps[5].domain, toDomain: ps[5].domain },
    ];
    const loop = { ...snap, links: [...snap.links!, ...extra] } as Snapshot;
    const t = performance.now();
    const g = scopeGraph(depGraph(loop, false));
    const d = depths(g);
    expect([...d.values()].every((v) => Number.isInteger(v) && v >= 0)).toBe(true);
    const L = layoutDeps(loop, g, 1300);
    expect(performance.now() - t).toBeLessThan(3000);
    expect(L.nodes.size).toBe(g.nodes.size);
    expect(() => wrap(<DependenciesView params={new URLSearchParams()} />, loop)).not.toThrow();
    expect(screen.getAllByTestId('dep-edge').length).toBe(g.edges.length);
  });
});

/* =================================================================================================================
   AC3: domain filter
   ================================================================================================================= */

describe('QA 1.7 / AC3: under the domain filter the domain links stay, the other ends are greyed and labelled', () => {
  it.each([
    ['github golden', gs],
    ['showcase', sc],
    ['made-up', world(80, { back: 0.1, cross: 0.6 })],
  ] as const)('%s, every domain', (_, snap) => {
    for (const dom of snap.domains.map((d) => d.id)) {
      const x = expected(snap, dom);
      const g = scopeGraph(depGraph(snap, false), dom);
      expect(g.edges.map((e) => `${e.from}>${e.to}`).sort(), dom).toEqual(x.pairs.map((p) => `${p.from}>${p.to}`).sort());
      expect([...g.outside].sort(), dom).toEqual([...x.ends].filter((id) => x.domOf(id) !== dom).sort());
      if (!x.pairs.length) continue;
      const L = layoutDeps(snap, g, 1300, dom);
      expect(L.lanes[0].domain, dom).toBe(dom);
      for (const lane of L.lanes) expect(lane.outside, `${dom}: lane ${lane.domain}`).toBe(lane.domain !== dom);
    }
  });

  it('greys and labels the other ends on the map, in the lanes and in the table', () => {
    const snap = sc;
    const dom = 'hcp';
    const x = expected(snap, dom);
    wrap(<DependenciesView params={new URLSearchParams()} />, snap, dom);
    const nodes = screen.getAllByTestId('dep-node');
    const outside = nodes.filter((n) => n.getAttribute('data-outside') === 'true');
    expect(outside.map((n) => n.getAttribute('data-id')).sort()).toEqual([...x.ends].filter((id) => x.domOf(id) !== dom).sort());
    expect(outside.length).toBeGreaterThan(0);
    for (const n of outside) {
      expect(n.getAttribute('aria-label')).toContain('(other domain)');
      expect(n.querySelector('rect')!.getAttribute('stroke-dasharray')).toBe('4 3'); // dashed box, not colour alone
    }
    for (const n of nodes.filter((m) => m.getAttribute('data-outside') === 'false')) expect(n.getAttribute('aria-label')).not.toContain('(other domain)');
    for (const lane of screen.getAllByTestId('dep-lane')) {
      const other = lane.getAttribute('data-domain') !== dom;
      expect(lane.getAttribute('data-outside')).toBe(String(other));
      expect(lane.textContent!.includes('· other domain')).toBe(other);
    }
    for (const r of screen.getAllByTestId('dep-row')) {
      const tds = r.querySelectorAll('td');
      for (const td of [tds[0], tds[1]]) {
        const id = td.querySelector('a, span')!.getAttribute('title')!;
        const end = [...x.ends].find((e) => id === e || id.includes(e))!;
        expect(td.textContent!.includes('· other domain'), id).toBe(x.domOf(end) !== dom);
      }
    }
    expect(screen.getByTestId('scope-tag')).toHaveTextContent('Domain: hcp, with the products it links to in other domains');
  });

  it('under a filter the hidden-link note counts only that domain', () => {
    wrap(<DependenciesView params={new URLSearchParams()} />, gs, 'patient');
    expect(screen.queryByTestId('dep-hidden')).toBeNull(); // the one hidden link (survey test) is HCP's
    cleanup();
    wrap(<DependenciesView params={new URLSearchParams()} />, gs, 'hcp');
    expect(screen.getByTestId('dep-hidden')).toHaveTextContent('1 link of repositories that are not data products');
  });
});

/* =================================================================================================================
   AC4: product page and domain page
   ================================================================================================================= */

function productExpect(s: Snapshot, urn: string) {
  const x = expected(s);
  const all = [...new Set((s.links ?? []).flatMap((l) => [l.from, l.to]))].filter((id) => !x.excluded.has(id));
  const ids = all.filter((id) => urnOf(s, id) === urn);
  const reads = [...new Set(x.pairs.filter((p) => ids.includes(p.to) && !ids.includes(p.from)).map((p) => p.from))];
  const readBy = [...new Set(x.pairs.filter((p) => ids.includes(p.from) && !ids.includes(p.to)).map((p) => p.to))];
  const names = (l: string[]) => l.map((id) => nameOf(s, id)).sort((a, b) => a.localeCompare(b));
  return { reads: names(reads), readBy: names(readBy) };
}

describe('QA 1.7 / AC4: the product page "Reads from / Read by" equals the links', () => {
  it.each([
    ['github golden', gs],
    ['github golden, platform mode', nogates(gs)],
    ['showcase', sc],
    ['register-only', rs],
  ] as const)('every product of %s', (_, snap) => {
    let checked = 0;
    for (const p of snap.products) {
      const want = productExpect(snap, p.urn);
      wrap(<ProductView urn={p.urn} />, snap);
      const list = (id: string) => [...within(screen.getByTestId(id)).queryAllByRole('listitem')].map((li) => li.firstElementChild!.textContent);
      expect(screen.getByTestId('product-reads')).toHaveAttribute('data-count', String(want.reads.length));
      expect(list('product-reads'), `${p.urn} reads`).toEqual(want.reads);
      expect(list('product-read-by'), `${p.urn} read by`).toEqual(want.readBy);
      expect(screen.queryByText('Consumed by')).toBeNull(); // the links replace the register-only facts
      checked += want.reads.length + want.readBy.length > 0 ? 1 : 0;
      cleanup();
    }
    expect(checked).toBeGreaterThan(0);
  }, 60_000);
});

describe('QA 1.7 / AC4: the domain page in / out cross-domain counts equal the links', () => {
  it.each([
    ['github golden', gs],
    ['showcase', sc],
    ['register-only', rs],
  ] as const)('every domain of %s', (_, snap) => {
    const x = expected(snap);
    let nonzero = 0;
    for (const d of snap.domains) {
      const cross = x.pairs.filter((p) => p.cross === 'yes');
      const want = { in: cross.filter((p) => x.domOf(p.to) === d.id).length, out: cross.filter((p) => x.domOf(p.from) === d.id).length };
      wrap(<DomainView id={d.id} />, snap);
      const line = screen.queryByTestId('domain-cross');
      if (line) {
        expect([Number(line.getAttribute('data-in')), Number(line.getAttribute('data-out'))], d.id).toEqual([want.in, want.out]);
        expect(line).toHaveTextContent(`${want.in} in (it reads other domains) · ${want.out} out (other domains read it)`);
        nonzero += want.in + want.out;
      }
      cleanup();
    }
    expect(nonzero).toBe(2 * x.cross);
  });
});

/* =================================================================================================================
   AC5: approved access
   ================================================================================================================= */

/** The GRANT_WITHOUT_INPUT messages exactly as pipeline/links.py writes them (its f-strings, filled in). */
function pipelineMessages(g: Grant, kind: 0 | 1): string {
  const fstrings = [...linksPy.matchAll(/msg = f"(Team [^"]*)"/g)].map((m) => m[1]);
  const envs = g.environments.join(', ') || 'no environment';
  return fstrings[kind].replaceAll('{g.team}', g.team).replaceAll('{g.product}', g.product).replaceAll('{g.port}', g.port).replaceAll('{envs}', envs);
}

describe('QA 1.7 / AC5: the approved access table equals snapshot.grants', () => {
  it.each([
    ['github golden', gs],
    ['showcase', sc],
  ] as const)('%s: one row per grant, same team, product, port and environments', (_, snap) => {
    wrap(<DependenciesView params={new URLSearchParams()} />, snap);
    const rows = screen.getAllByTestId('dep-grant-row');
    expect(rows).toHaveLength(snap.grants!.length);
    const seen = rows.map((r) => {
      const td = [...r.querySelectorAll('td')];
      return [td[0].textContent, td[1].querySelector('a, span')!.getAttribute('title'), td[2].textContent, td[3].textContent].join('|');
    });
    expect(seen.sort()).toEqual(snap.grants!.map((g) => [g.team, g.product, g.port, g.environments.join(', ') || 'none'].join('|')).sort());
  });

  it('"No declared read yet" is exactly the grants the pipeline flags GRANT_WITHOUT_INPUT, with names that share a prefix', () => {
    const grants: Grant[] = [
      { team: 'HCP', product: 'edp-qa-dp-feed', port: 'snowflake', environments: ['dev'] }, // flagged
      { team: 'HCP EU', product: 'edp-qa-dp-feed', port: 'snowflake', environments: ['dev'] }, // declared
      { team: 'HCP', product: 'edp-qa-dp-feed', port: 'snowflake_v2', environments: ['dev', 'prod'] }, // declared
      { team: 'HCP', product: 'edp-qa-dp-feed_extra', port: 'snowflake', environments: [] }, // flagged (not in extract)
      { team: 'H', product: 'edp-qa-dp-feed', port: 'snowflake', environments: ['dev'] }, // declared
      { team: 'Patient (EU)', product: 'edp-qa-dp-feed', port: 'api', environments: ['val'] }, // flagged, brackets in the team
      { team: 'Patient', product: 'edp-qa-dp-feed', port: 'api', environments: ['val'] }, // declared
    ];
    const flagged = [0, 3, 5];
    const dq = flagged.map((i) => ({ severity: 'info', rule: 'GRANT_WITHOUT_INPUT', message: pipelineMessages(grants[i], i === 3 ? 0 : 1), file: 'github/access.csv' }));
    const snap = { ...gs, grants, dataQuality: [...gs.dataQuality.filter((d) => d.rule !== 'GRANT_WITHOUT_INPUT'), ...dq] } as unknown as Snapshot;
    const rows = grantRows(snap);
    expect(rows).toHaveLength(grants.length);
    for (const [i, g] of grants.entries()) {
      const r = rows.find((x) => x.team === g.team && x.product === g.product && x.port === g.port)!;
      expect(r.declared, `${g.team} / ${g.product} / ${g.port}`).toBe(!flagged.includes(i));
    }
    wrap(<DependenciesView params={new URLSearchParams()} />, snap);
    const shown = screen.getAllByTestId('dep-grant-row').filter((r) => r.textContent!.includes('No declared read yet'));
    expect(shown).toHaveLength(flagged.length);
    expect(screen.getAllByTestId('dep-grant-row').filter((r) => r.getAttribute('data-declared') === 'false')).toHaveLength(flagged.length);
  });

  it('the fixtures: every GRANT_WITHOUT_INPUT item is one "No declared read yet" row and the other way round', () => {
    for (const snap of [gs, sc]) {
      const items = snap.dataQuality.filter((d) => d.rule === 'GRANT_WITHOUT_INPUT');
      const rows = grantRows(snap).filter((r) => !r.declared);
      expect(rows.length).toBe(items.length);
      for (const r of rows) expect(items.filter((i) => i.message.startsWith(`Team ${r.team} may read ${r.product} (port ${r.port};`))).toHaveLength(1);
    }
  });

  it('under a domain filter: the grants on that domain products only', () => {
    const repoDom = new Map((sc.delivery?.repos ?? []).map((r: DeliveryRepo) => [r.name, r.domain]));
    for (const d of sc.domains) {
      const want = sc.grants!.filter((g) => repoDom.get(g.product) === d.id).length;
      expect(grantRows(sc, d.id).length, d.id).toBe(want);
    }
  });
});

/* =================================================================================================================
   AC6: edge cases
   ================================================================================================================= */

describe('QA 1.7 / AC6: edge cases', () => {
  it('a week with no links: the empty state, no summary, no map, no table, grants still listed', () => {
    wrap(<DependenciesView params={new URLSearchParams()} />, { ...gs, links: [] } as Snapshot);
    expect(screen.getByTestId('dep-empty')).toBeInTheDocument();
    for (const id of ['dep-summary', 'dep-map', 'dep-table']) expect(screen.queryByTestId(id)).toBeNull();
    expect(screen.getAllByTestId('dep-grant-row')).toHaveLength(gs.grants!.length);
  });

  it('a week whose only links touch repositories that are not counted: the empty state, no crash', () => {
    const only = (gs.links ?? []).filter((l) => l.to === 'edp-hcp-dp-survey_test');
    expect(only.length).toBe(1);
    wrap(<DependenciesView params={new URLSearchParams()} />, { ...gs, links: only } as Snapshot);
    expect(screen.getByTestId('dep-empty')).toBeInTheDocument();
  });

  it('register-only links in both modes: URNs as ends, every node opens its product', () => {
    for (const snap of [rs, nogates(rs)]) {
      wrap(<DependenciesView params={new URLSearchParams()} />, snap);
      const x = expected(snap);
      expect(screen.getAllByTestId('dep-edge')).toHaveLength(x.pairs.length);
      for (const n of screen.getAllByTestId('dep-node')) expect(n.tagName.toLowerCase()).toBe('a');
      expect(screen.queryByTestId('dep-grants')).toBeNull();
      cleanup();
    }
  });

  it('an older snapshot without links or grants: the empty state, and product and domain pages fall back', () => {
    const older = Object.fromEntries(Object.entries(gs).filter(([k]) => k !== 'links' && k !== 'grants')) as unknown as Snapshot;
    wrap(<DependenciesView params={new URLSearchParams()} />, older);
    expect(screen.getByTestId('dep-empty')).toBeInTheDocument();
    expect(screen.queryByTestId('dep-grants')).toBeNull();
    cleanup();
    wrap(<ProductView urn="nxd:dp-hcp-hcp-master" />, older);
    expect(screen.queryByTestId('product-links')).toBeNull();
    expect(screen.getByText('Built on')).toBeInTheDocument(); // the register facts come back
    cleanup();
    wrap(<DomainView id="hcp" />, older);
    expect(screen.queryByTestId('domain-cross')).toBeNull();
  });

  it('very long product and domain names: cut with an ellipsis inside the box, the full name in the title, label and table', () => {
    const long = (i: number) => `Quarterly harmonised ${i} ${'cross-border specialty pharmacy dispensing '.repeat(4)}end`;
    const snap = world(12, { name: long, domainName: (i) => `Domain with a very long name number ${i} for the lane label`, fanIn: 2, ghosts: 0 });
    wrap(<DependenciesView params={new URLSearchParams()} />, snap);
    const L = layoutDeps(snap, scopeGraph(depGraph(snap, false)), 200);
    for (const p of L.nodes.values()) {
      const full = nameOf(snap, p.id);
      expect(p.label.endsWith('…')).toBe(true);
      expect(textWidth(p.label, 13)).toBeLessThanOrEqual(L.nodeW - 44);
      expect(full.startsWith(p.label.slice(0, -1).trimEnd())).toBe(true);
    }
    for (const n of screen.getAllByTestId('dep-node')) {
      const full = nameOf(snap, n.getAttribute('data-id')!);
      expect(n.getAttribute('aria-label')).toContain(full);
      expect(n.querySelector('title')!.textContent).toContain(full);
    }
    const rows = screen.getAllByTestId('dep-row');
    expect(rows.some((r) => r.textContent!.includes(long(0)))).toBe(true);
    // A lane label fits the drawing (the svg does not clip it).
    const svg = screen.getByTestId('dep-map').querySelector('svg')!;
    const w = Number(svg.getAttribute('width'));
    for (const lane of screen.getAllByTestId('dep-lane')) expect(12 + textWidth(lane.querySelector('text')!.textContent!, 13), lane.textContent!).toBeLessThanOrEqual(w - 14);
  });

  it('200+ links: every link drawn once and listed once, in reasonable time', () => {
    const snap = world(120, { fanIn: 5, back: 0.05, seed: 5 });
    const x = expected(snap);
    expect(x.pairs.length).toBeGreaterThan(200);
    const t = performance.now();
    wrap(<DependenciesView params={new URLSearchParams()} />, snap);
    expect(performance.now() - t).toBeLessThan(5000);
    expect(screen.getAllByTestId('dep-edge')).toHaveLength(x.pairs.length);
    expect(screen.getAllByTestId('dep-row')).toHaveLength(x.pairs.length);
    expect(screen.getByTestId('dep-links').querySelector('.text-figure')!.textContent).toBe(String(x.pairs.length));
  });
});

/* =================================================================================================================
   AC7: keyboard and names (the browser checks are in tests/e2e/test_deps_qa.py)
   ================================================================================================================= */

describe('QA 1.7 / AC7: every box can be reached and named', () => {
  it.each([
    ['github golden', gs],
    ['made-up', world(30, { ghosts: 3 })],
  ] as const)('%s: a product is a link to its page; any other box is focusable and named', (_, snap) => {
    wrap(<DependenciesView params={new URLSearchParams()} />, snap);
    for (const n of screen.getAllByTestId('dep-node')) {
      const id = n.getAttribute('data-id')!;
      const urn = urnOf(snap, id);
      if (urn) {
        expect(n.tagName.toLowerCase()).toBe('a');
        expect(decodeURIComponent(n.getAttribute('href')!)).toContain(`/products/${urn}`);
      } else {
        expect(n.getAttribute('tabindex')).toBe('0');
        fireEvent.keyDown(n, { key: 'Enter' }); // nothing to open: no crash
      }
      expect(n.getAttribute('aria-label')!.length).toBeGreaterThan(10);
    }
  });
});

/* =================================================================================================================
   Probe: a product with two repositories (GH_DUPLICATE in the fixture: edp-ops-dp-crmsys and edp-patient-dp-crmsys)
   ================================================================================================================= */

describe('QA 1.7 / AC1 probe: one product with two repositories is one connected product', () => {
  const twin = {
    ...gs,
    links: [...(gs.links ?? []), { from: 'edp-patient-dp-crmsys', to: 'edp-patient-dp-pj_app', port: 'api', source: 'spec', crossDomain: true, fromDomain: 'hcp', toDomain: 'patient' } as Link],
  } as Snapshot;

  it('the summary counts it once and the most-read list names it once', () => {
    const x = expected(twin);
    const products = new Set([...x.mine].map((id) => urnOf(twin, id) ?? id));
    wrap(<DependenciesView params={new URLSearchParams()} />, twin);
    expect.soft(screen.getByTestId('dep-connected').querySelector('.text-figure')!.textContent, 'connected products').toBe(String(products.size));
    const names = within(screen.getByTestId('dep-most-read')).getAllByRole('listitem').map((li) => li.firstElementChild!.textContent);
    expect.soft(names, 'most-read names').toEqual([...new Set(names)]);
  });

  it('its product page lists the reads of both repositories (this part holds)', () => {
    wrap(<ProductView urn="nxd:dp-ops-crmsys" />, twin);
    const readBy = [...within(screen.getByTestId('product-read-by')).getAllByRole('listitem')].map((li) => li.firstElementChild!.textContent);
    expect(readBy).toEqual(productExpect(twin, 'nxd:dp-ops-crmsys').readBy);
    expect(readBy).toContain('Hub service');
  });
});

describe('QA 1.7 / AC4 probe: the product page marks a neighbour "other domain" only when the link crosses domains', () => {
  it('a neighbour whose domain is not known is not shown as a cross-domain read (the link is crossDomain null)', () => {
    expect(gs.domains.some((d) => d.id === 'unknown')).toBe(true); // the registry has an Unknown domain
    const ghost = { from: 'dp-ops-ghost-feed', to: 'edp-hcp-dp-hcp_master', port: 'files', source: 'spec', crossDomain: null, toDomain: 'hcp' } as Link;
    const snap = { ...gs, links: [...(gs.links ?? []), ghost] } as Snapshot;
    wrap(<ProductView urn="nxd:dp-hcp-hcp-master" />, snap);
    const items = [...within(screen.getByTestId('product-reads')).getAllByRole('listitem')];
    const g = items.find((li) => li.textContent!.startsWith('Ghost feed'))!;
    expect(g).toBeTruthy();
    expect(g.getAttribute('data-cross'), g.textContent!).toBe('no');
    expect(g.textContent).not.toContain('other domain');
  });
});
