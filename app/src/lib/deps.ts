/* The interaction map (roadmap 1.7): which data product reads which, from snapshot.links. Pure functions, no DOM and
   no randomness, so the same snapshot always draws the same picture.

   - A node is one end of a link: a repository (with its register product when one is matched), a register URN, or
     a name a spec writes that matches no repository. A product is one node.
   - An edge is one producer -> consumer pair. A read that the spec and the register both declare, or that reads two
     ports, is one edge (and one table row) that names every port and source.
   - Links that touch a repository that is not counted (DeliveryRepo.excluded: tooling, template, test) are hidden.
   - Columns are depth: a product that reads no other product is in column 0, a product is one column right of the
     deepest product it reads. Rows are grouped in lanes, one per domain, so a link that crosses a lane boundary
     crosses a domain boundary.
   - Under the domain filter the map keeps the links with an end in that domain and their other ends (greyed). */

import type { DeliveryRepo, Link, ProductRow, Snapshot } from '@/types/snapshot';
import { platformStages } from '@/lib/platform';
import { cellStage, platformCell, textWidth, type CellStage } from '@/lib/hive';
import { C } from '@/lib/theme';
import { domainName, isUnknownDomain } from '@/lib/select';

export const UNKNOWN = 'unknown';

export interface DepNode {
  /** one of its link ends (the product's repository when it is one), used in data-id and ?p= */
  id: string;
  /** every link end merged into it: a product's repositories (and URN), or the one end */
  ends: string[];
  name: string;
  /** a snapshot.domains id; UNKNOWN when no rule decides */
  domain: string;
  product?: ProductRow;
  repo?: DeliveryRepo;
  /** distinct producers it reads, and consumers that read it (the whole week, also under a filter) */
  reads: string[];
  readBy: string[];
  stage: CellStage;
}

export type Cross = 'yes' | 'no' | 'unknown';

export interface DepEdge {
  from: string;
  to: string;
  ports: string[];
  sources: Link['source'][];
  cross: Cross;
}

export interface DepGraph {
  nodes: Map<string, DepNode>;
  edges: DepEdge[];
  /** links left out because an end is a repository that is not counted */
  hidden: Link[];
}

/** "edp-hcp-dp-hcp_master" -> "Hcp master"; "dp-ops-ghost-feed" -> "Ghost feed". The full id stays in the title. */
export function shortName(id: string): string {
  const t = id.replace(/^edp-[^-]+-dp-/, '').replace(/^dp-[^-]+-/, '').replace(/^urn:[^:]+:[^:]+:/, '').replace(/[_-]+/g, ' ').trim() || id;
  return t.charAt(0).toUpperCase() + t.slice(1);
}

const crossOf = (l: Link): Cross => (l.crossDomain === true ? 'yes' : l.crossDomain === false ? 'no' : 'unknown');
const CROSS_RANK: Record<Cross, number> = { yes: 2, unknown: 1, no: 0 };

/** The stage a node shows: the product's (lifecycle in gates mode, platform step in platform mode); a repository
    without a register product its platform step (platform mode) or "Not in the register" (gates mode). */
function nodeStage(s: Snapshot, platform: boolean, product?: ProductRow, repo?: DeliveryRepo): CellStage {
  if (product) return cellStage(s, product, platform);
  const stages = platformStages(s);
  const n = stages[0].steps;
  if (repo && platform) return platformCell(stages.find((st) => st.key === repo.reached) ?? stages[1]);
  return { key: repo ? 'not-in-register' : 'no-repository', label: repo ? 'Not in the register' : 'No repository found', color: C.ink3, step: 0, steps: n, ring: 'thin', rank: 99 };
}

/** Every visible link of the week as a graph. */
export function depGraph(s: Snapshot, platform: boolean): DepGraph {
  const repos = new Map((s.delivery?.repos ?? []).map((r) => [r.name, r]));
  const byUrn = new Map(s.products.map((p) => [p.urn, p]));
  const byRepo = new Map(s.products.filter((p) => p.github?.repo).map((p) => [p.github!.repo, p]));
  const domains = new Set(s.domains.map((d) => d.id));
  const hidden: Link[] = [];
  const visible: Link[] = [];

  // 1. One node per product: link ends that belong to the same register product (a product with two repositories,
  //    GH_DUPLICATE) merge, keyed by its URN; an end with no product (a repository not in the register, a name in a
  //    spec) is its own node.
  const byKey = new Map<string, DepNode>();
  const keyOf = new Map<string, string>();
  const meet = (end: string, linkDomain?: string) => {
    let k = keyOf.get(end);
    if (!k) {
      const repo = repos.get(end);
      const product = byRepo.get(end) ?? byUrn.get(end) ?? (repo?.urn ? byUrn.get(repo.urn) : undefined);
      k = product ? `urn|${product.urn}` : `end|${end}`;
      keyOf.set(end, k);
      const n = byKey.get(k);
      if (!n) {
        const own = product?.github?.repo ? repos.get(product.github.repo) : undefined;
        byKey.set(k, { id: end, ends: [end], name: product?.name ?? shortName(end), domain: UNKNOWN, product, repo: own ?? repo, reads: [], readBy: [], stage: nodeStage(s, platform, product, own ?? repo) });
      } else if (!n.ends.includes(end)) n.ends.push(end);
    }
    const n = byKey.get(k)!;
    if (n.domain === UNKNOWN && linkDomain && domains.has(linkDomain)) n.domain = linkDomain;
  };
  for (const l of s.links ?? []) {
    if (repos.get(l.from)?.excluded || repos.get(l.to)?.excluded) {
      hidden.push(l);
      continue;
    }
    visible.push(l);
    meet(l.from, l.fromDomain);
    meet(l.to, l.toDomain);
  }

  // 2. A merged node is named by one of its own ends, so ids stay link ends: the product's repository, else the
  //    first end in alphabetical order.
  const nodes = new Map<string, DepNode>();
  for (const n of byKey.values()) {
    n.ends.sort();
    const main = n.product?.github?.repo;
    n.id = main && n.ends.includes(main) ? main : n.ends[0];
    nodes.set(n.id, n);
  }
  const idOf = (end: string) => byKey.get(keyOf.get(end)!)!.id;

  // 3. One edge per producer -> consumer pair of nodes; a product reading its own other repository is no edge.
  const edges = new Map<string, DepEdge>();
  for (const l of visible) {
    const from = idOf(l.from);
    const to = idOf(l.to);
    if (from === to) continue;
    const key = `${from}>${to}`;
    let e = edges.get(key);
    if (!e) {
      e = { from, to, ports: [], sources: [], cross: crossOf(l) };
      edges.set(key, e);
      nodes.get(from)!.readBy.push(to);
      nodes.get(to)!.reads.push(from);
    }
    if (l.port && !e.ports.includes(l.port)) e.ports.push(l.port);
    if (!e.sources.includes(l.source)) e.sources.push(l.source);
    if (CROSS_RANK[crossOf(l)] > CROSS_RANK[e.cross]) e.cross = crossOf(l);
  }
  // An end of a hidden link only: no node. A node left with no edge (all its links were to itself): drop it.
  for (const [id, n] of nodes) if (!n.reads.length && !n.readBy.length) nodes.delete(id);
  const order = { spec: 0, register: 1, grant: 2 } as const;
  for (const e of edges.values()) e.sources.sort((x, y) => order[x] - order[y]);
  return { nodes, edges: [...edges.values()], hidden };
}

/** The node a link end belongs to (a product's other repository, or the URN, finds the product's node). */
export function nodeOf(g: DepGraph, end: string | null | undefined): string | null {
  if (!end) return null;
  if (g.nodes.has(end)) return end;
  for (const n of g.nodes.values()) if (n.ends.includes(end) || n.product?.urn === end) return n.id;
  return null;
}

export interface Scoped extends DepGraph {
  /** nodes in another domain than the filter (drawn greyed) */
  outside: Set<string>;
}

/** The graph under the domain filter: the links with an end in the domain, and the nodes at their ends. */
export function scopeGraph(g: DepGraph, domain?: string): Scoped {
  if (!domain) return { ...g, outside: new Set() };
  const inside = (id: string) => g.nodes.get(id)?.domain === domain;
  const edges = g.edges.filter((e) => inside(e.from) || inside(e.to));
  const ids = new Set(edges.flatMap((e) => [e.from, e.to]));
  const nodes = new Map([...g.nodes].filter(([id]) => ids.has(id)));
  const hidden = g.hidden.filter((l) => l.fromDomain === domain || l.toDomain === domain);
  return { nodes, edges, hidden, outside: new Set([...ids].filter((id) => !inside(id))) };
}

export interface DepSummary {
  connected: number;
  links: number;
  cross: number;
  unknown: number;
  /** share of links that cross a domain boundary, 0..100, rounded */
  share: number;
  /** the most-read products (most distinct consumers), at most three, with at least one consumer */
  mostRead: DepNode[];
}

/** The strip above the map. Under a filter: that domain's connected products and the links touching it. */
export function depSummary(g: Scoped): DepSummary {
  const mine = [...g.nodes.values()].filter((n) => !g.outside.has(n.id));
  const cross = g.edges.filter((e) => e.cross === 'yes').length;
  const mostRead = mine
    .filter((n) => n.readBy.length > 0)
    .sort((a, b) => b.readBy.length - a.readBy.length || a.name.localeCompare(b.name))
    .slice(0, 3);
  return {
    connected: mine.length,
    links: g.edges.length,
    cross,
    unknown: g.edges.filter((e) => e.cross === 'unknown').length,
    share: g.edges.length ? Math.round((100 * cross) / g.edges.length) : 0,
    mostRead,
  };
}

/** Longest path from a node that reads nothing. A cycle is cut where it closes (the edge back is ignored). */
export function depths(g: DepGraph): Map<string, number> {
  const inputs = new Map<string, string[]>();
  for (const id of g.nodes.keys()) inputs.set(id, []);
  for (const e of g.edges) if (e.from !== e.to) inputs.get(e.to)?.push(e.from);
  const out = new Map<string, number>();
  const onStack = new Set<string>();
  const visit = (id: string): number => {
    const known = out.get(id);
    if (known !== undefined) return known;
    if (onStack.has(id)) return -1; // closes a cycle: ignore this edge
    onStack.add(id);
    let d = 0;
    for (const p of [...(inputs.get(id) ?? [])].sort()) {
      const pd = visit(p);
      if (pd >= 0) d = Math.max(d, pd + 1);
    }
    onStack.delete(id);
    out.set(id, d);
    return d;
  };
  for (const id of [...g.nodes.keys()].sort()) visit(id);
  return out;
}

/* ---------- layout ---------- */

export const NODE_H = 48;
export const ROW = 64;
export const LANE_HEAD = 30;
export const LANE_PAD = 12;
export const LANE_GAP = 10;
export const COL_HEAD = 30;
const NODE_MIN = 176;
const NODE_MAX = 236;
const GAP_MIN = 56;

export interface PlacedNode {
  id: string;
  x: number;
  y: number;
  col: number;
  lane: string;
  /** the name as drawn, cut with an ellipsis to the node's width */
  label: string;
}

export interface Lane {
  domain: string;
  name: string;
  y: number;
  h: number;
  count: number;
  outside: boolean;
}

export interface PlacedEdge extends DepEdge {
  d: string;
}

export interface DepLayout {
  width: number;
  height: number;
  nodeW: number;
  cols: number;
  colX: number[];
  nodes: Map<string, PlacedNode>;
  lanes: Lane[];
  edges: PlacedEdge[];
}

/** A name cut to fit `max` px at 13px semibold. */
export function fitLabel(name: string, max: number, size = 13): string {
  if (textWidth(name, size) <= max) return name;
  let t = name;
  while (t.length > 1 && textWidth(`${t}…`, size) > max) t = t.slice(0, -1);
  return `${t.trimEnd()}…`;
}

/** Lane order: the domain filter's domain first, then the week's domains in registry order, Unknown last. */
export function laneOrder(s: Snapshot, present: Set<string>, first?: string): string[] {
  const known = s.domains.filter((d) => !isUnknownDomain(d)).map((d) => d.id);
  const unknown = s.domains.filter(isUnknownDomain).map((d) => d.id);
  const ids = [...known, ...unknown, UNKNOWN].filter((id, i, a) => a.indexOf(id) === i && present.has(id));
  return first && ids.includes(first) ? [first, ...ids.filter((id) => id !== first)] : ids;
}

export function layoutDeps(s: Snapshot, g: Scoped, width: number, first?: string): DepLayout {
  const depth = depths(g);
  const cols = Math.max(0, ...depth.values()) + 1;
  const lanesIds = laneOrder(s, new Set([...g.nodes.values()].map((n) => n.domain)), first);

  // Node width and column pitch: as wide as the room allows, never narrower than NODE_MIN (the map then scrolls).
  const nodeW = Math.round(Math.max(NODE_MIN, Math.min(NODE_MAX, (width - (cols - 1) * 96) / cols)));
  const pitch = cols > 1 ? Math.max(nodeW + GAP_MIN, Math.min((width - nodeW) / (cols - 1), nodeW + 240)) : 0;
  const colX = Array.from({ length: cols }, (_, c) => Math.round(c * pitch));
  const contentW = nodeW + (cols - 1) * pitch;

  // Cells: lane x column, first by name, then two barycentre sweeps so links run as straight as they can.
  const cell = new Map<string, DepNode[]>();
  const key = (lane: string, col: number) => `${lane}|${col}`;
  for (const n of [...g.nodes.values()].sort((a, b) => a.name.localeCompare(b.name) || a.id.localeCompare(b.id))) {
    const k = key(n.domain, depth.get(n.id) ?? 0);
    const list = cell.get(k);
    if (list) list.push(n);
    else cell.set(k, [n]);
  }
  const rank = new Map<string, number>();
  const rerank = () => {
    let base = 0;
    for (const lane of lanesIds) {
      let rows = 0;
      for (let c = 0; c < cols; c++) {
        const list = cell.get(key(lane, c)) ?? [];
        list.forEach((n, i) => rank.set(n.id, base + i));
        rows = Math.max(rows, list.length);
      }
      base += rows + 1;
    }
  };
  rerank();
  const scoped = new Map([...g.nodes.values()].map((n) => [n.id, { reads: n.reads.filter((id) => g.nodes.has(id)), readBy: n.readBy.filter((id) => g.nodes.has(id)) }]));
  const inScope = (n: DepNode, by: 'reads' | 'readBy') => scoped.get(n.id)![by];
  const sweep = (c: number, by: 'reads' | 'readBy') => {
    for (const lane of lanesIds) {
      const list = cell.get(key(lane, c));
      if (!list || list.length < 2) continue;
      const bary = new Map(list.map((n, i) => {
        const ns = inScope(n, by);
        return [n.id, ns.length ? ns.reduce((a, id) => a + (rank.get(id) ?? 0), 0) / ns.length : rank.get(n.id) ?? i];
      }));
      list.sort((a, b) => bary.get(a.id)! - bary.get(b.id)! || a.name.localeCompare(b.name) || a.id.localeCompare(b.id));
    }
    rerank();
  };
  for (let pass = 0; pass < 2; pass++) {
    for (let c = 1; c < cols; c++) sweep(c, 'reads');
    for (let c = cols - 2; c >= 0; c--) sweep(c, 'readBy');
  }

  const nodes = new Map<string, PlacedNode>();
  const lanes: Lane[] = [];
  let y = COL_HEAD;
  for (const lane of lanesIds) {
    let rows = 0;
    let count = 0;
    for (let c = 0; c < cols; c++) {
      const list = cell.get(key(lane, c)) ?? [];
      rows = Math.max(rows, list.length);
      count += list.length;
      list.forEach((n, i) => nodes.set(n.id, { id: n.id, x: colX[c], y: y + LANE_HEAD + i * ROW, col: c, lane, label: fitLabel(n.name, nodeW - 44) }));
    }
    const h = LANE_HEAD + (rows - 1) * ROW + NODE_H + LANE_PAD;
    const members = Array.from({ length: cols }, (_, c) => cell.get(key(lane, c)) ?? []).flat();
    lanes.push({ domain: lane, name: domainText(s, lane), y, h, count, outside: members.every((n) => g.outside.has(n.id)) });
    y += h + LANE_GAP;
  }

  // Ends spread over the middle of the node's side, in the order of the other end, so parallel links stay apart.
  const offset = new Map<DepEdge, { out: number; in: number }>(g.edges.map((e) => [e, { out: 0, in: 0 }]));
  const group = (end: (x: DepEdge) => string, other: (x: DepEdge) => string, side: 'out' | 'in') => {
    const by = new Map<string, DepEdge[]>();
    for (const e of g.edges) {
      const list = by.get(end(e));
      if (list) list.push(e);
      else by.set(end(e), [e]);
    }
    for (const list of by.values()) {
      list.sort((a, b) => nodes.get(other(a))!.y - nodes.get(other(b))!.y || other(a).localeCompare(other(b)));
      const k = list.length;
      const step = k > 1 ? Math.min(7, (NODE_H * 0.6) / (k - 1)) : 0;
      list.forEach((e, i) => (offset.get(e)![side] = (i - (k - 1) / 2) * step));
    }
  };
  group((e) => e.from, (e) => e.to, 'out');
  group((e) => e.to, (e) => e.from, 'in');
  // The y nearest to `want` in column c that no box covers: the middle of the gap above or below the box in the way.
  const boxes = new Map<number, number[]>();
  for (const p of nodes.values()) boxes.set(p.col, [...(boxes.get(p.col) ?? []), p.y]);
  const freeY = (c: number, want: number): number => {
    const ys = boxes.get(c) ?? [];
    const half = (ROW - NODE_H) / 2;
    const hit = ys.find((y) => want > y - half + 2 && want < y + NODE_H + half - 2);
    if (hit === undefined) return want;
    const up = hit - half;
    const down = hit + NODE_H + half;
    return want - up <= down - want ? up : down;
  };
  const edges: PlacedEdge[] = g.edges.map((e) => {
    const a = nodes.get(e.from)!;
    const b = nodes.get(e.to)!;
    const x1 = a.x + nodeW;
    const y1 = a.y + NODE_H / 2 + offset.get(e)!.out;
    const x2 = b.x - 7; // room for the arrowhead
    const y2 = b.y + NODE_H / 2 + offset.get(e)!.in;
    // A link that skips columns runs straight through each column it crosses, in a gap between boxes, so it never
    // seems to leave a box it only passes behind.
    const pts: [number, number][] = [[x1, y1]];
    for (let c = a.col + 1; c < b.col; c++) {
      const yc = freeY(c, y1 + ((y2 - y1) * (c - a.col)) / (b.col - a.col));
      pts.push([colX[c] - 6, yc], [colX[c] + nodeW + 6, yc]);
    }
    pts.push([x2, y2]);
    let d = `M${x1.toFixed(1)} ${y1.toFixed(1)}`;
    for (let i = 1; i < pts.length; i++) {
      const [px, py] = pts[i - 1];
      const [qx, qy] = pts[i];
      if (i % 2 === 0 && i < pts.length - 1) {
        d += `L${qx.toFixed(1)} ${qy.toFixed(1)}`;
        continue;
      }
      const bend = qx > px ? (qx - px) / 2 : 70;
      d += `C${(px + bend).toFixed(1)} ${py.toFixed(1)} ${(qx - bend).toFixed(1)} ${qy.toFixed(1)} ${qx.toFixed(1)} ${qy.toFixed(1)}`;
    }
    return { ...e, d };
  });
  // Same-domain links first, cross-domain last, so those are drawn on top.
  edges.sort((p, q) => CROSS_RANK[p.cross] - CROSS_RANK[q.cross]);

  return { width: Math.ceil(contentW), height: Math.ceil(y - LANE_GAP), nodeW, cols, colX, nodes, lanes, edges };
}

/** Column heading: "Read no other product", "Built on 1 layer", "Built on 2 layers". */
export const colTitle = (c: number) => (c === 0 ? 'Read no other product' : `Built on ${c} ${c === 1 ? 'layer' : 'layers'}`);

/** A node and its direct neighbours (in the scoped graph). */
export function neighbours(g: DepGraph, id: string): Set<string> {
  const out = new Set([id]);
  for (const e of g.edges) {
    if (e.from === id) out.add(e.to);
    if (e.to === id) out.add(e.from);
  }
  return out;
}

/* ---------- product page, domain page, grants ---------- */

export interface Neighbour {
  node: DepNode;
  /** the link's own crossDomain: yes, no, or unknown (an end whose domain is not known) */
  cross: Cross;
}

/** A product's node (its repositories merged), what it reads and what reads it, each with the link's cross value. */
export function productDeps(g: DepGraph, urn: string): { id?: string; reads: Neighbour[]; readBy: Neighbour[] } {
  const id = [...g.nodes.values()].find((n) => n.product?.urn === urn)?.id;
  const pick = (which: 'reads' | 'readBy'): Neighbour[] =>
    g.edges
      .filter((e) => (which === 'reads' ? e.to === id : e.from === id))
      .map((e) => ({ node: g.nodes.get(which === 'reads' ? e.from : e.to)!, cross: e.cross }))
      .sort((a, b) => a.node.name.localeCompare(b.node.name));
  return { id, reads: id ? pick('reads') : [], readBy: id ? pick('readBy') : [] };
}

/** Cross-domain links of a domain: in (it reads another domain), out (another domain reads it). */
export function crossCounts(g: DepGraph, domain: string): { in: number; out: number } {
  const dom = (id: string) => g.nodes.get(id)?.domain;
  const cross = g.edges.filter((e) => e.cross === 'yes');
  return { in: cross.filter((e) => dom(e.to) === domain).length, out: cross.filter((e) => dom(e.from) === domain).length };
}

export interface GrantRow {
  team: string;
  product: string;
  name: string;
  urn?: string;
  domain: string;
  port: string;
  environments: string[];
  /** false when the pipeline found no spec input of the team for it (GRANT_WITHOUT_INPUT) */
  declared: boolean;
}

/** The start of the pipeline's GRANT_WITHOUT_INPUT message for a grant. Mirrors the two f-strings in
    pipeline/links.py dependency_checks ("Team {g.team} may read {g.product} (port {g.port}; ..."); a wording change
    there must change this too. test/deps.test.tsx reads pipeline/links.py and fails when they differ. */
export const grantPrefix = (g: { team: string; product: string; port: string }) => `Team ${g.team} may read ${g.product} (port ${g.port};`;

/** Team access grants; under a filter, the grants on that domain's products. Whether a spec declares the read is
    the pipeline's verdict (the GRANT_WITHOUT_INPUT items, matched by grantPrefix), not worked out here. */
export function grantRows(s: Snapshot, domain?: string): GrantRow[] {
  const repos = new Map((s.delivery?.repos ?? []).map((r) => [r.name, r]));
  const byRepo = new Map(s.products.filter((p) => p.github?.repo).map((p) => [p.github!.repo, p]));
  const byUrn = new Map(s.products.map((p) => [p.urn, p]));
  const without = s.dataQuality.filter((d) => d.rule === 'GRANT_WITHOUT_INPUT').map((d) => d.message);
  return (s.grants ?? [])
    .map((g) => {
      const repo = repos.get(g.product);
      const p = byRepo.get(g.product) ?? (repo?.urn ? byUrn.get(repo.urn) : undefined);
      const prefix = grantPrefix(g);
      return { team: g.team, product: g.product, name: p?.name ?? shortName(g.product), urn: p?.urn, domain: repo?.domain ?? p?.domain ?? UNKNOWN, port: g.port, environments: g.environments, declared: !without.some((m) => m.startsWith(prefix)) };
    })
    .filter((r) => !domain || r.domain === domain)
    .sort((a, b) => a.name.localeCompare(b.name) || a.team.localeCompare(b.team));
}

/** A node's domain for labels: its name, or "Domain not known". */
export const domainText = (s: Snapshot, id: string) => (id === UNKNOWN ? 'Domain not known' : domainName(s, id));

/* ---------- colours ---------- */

/* A tone per domain for the node's edge bar and the lane label's swatch. Never the only cue: the lane names the
   domain. No signal hue (red, orange, yellow, signal green), no stage green, and not Data Blue, which marks a
   cross-domain link. */
const TONES = ['#B79CF2', '#F29CC4', '#E3C27D', '#6FD3C1', '#9DB4FF', '#D9A3E8', '#C2B59B', '#D7B9A3'];

export function domainTone(s: Snapshot, id: string): string {
  const known = s.domains.filter((d) => !isUnknownDomain(d));
  const i = known.findIndex((d) => d.id === id);
  return i < 0 ? '#9FA5AD' : TONES[i % TONES.length];
}
