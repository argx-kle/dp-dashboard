/* The hive (roadmap 1.5): domains as honeycomb blocks, products as pointy-top hexagons. Pure functions, no DOM and
   no randomness, so the same snapshot always draws the same picture.

   - Each domain is one block. Cells fill column by column, the most advanced stage first, so a block reads left to
     right like a stacked bar. Domain order is fixed.
   - Blocks sit in shelves that share a row count, so blocks in a shelf have equal height and their widths compare.
     The layout takes the largest cell that fits the room (W x H).
   - The executive overview caps the cells per domain (EXEC_CAP): a larger domain shows a stratified sample in the
     same stage mix, plus a final "+N more" cell.
   - A name goes inside a cell only when at least 80% of the block's names fit whole at 12 px or larger; otherwise
     the block shows no names (a mix of named and blank cells reads as missing data).
   Design study and measurements: BOARD.md, roadmap decision 1.5. */

import type { ProductRow, Snapshot } from '@/types/snapshot';
import { STAGES, type RingKind, type Stage } from '@/lib/theme';
import { platformStage, type PlatformStage } from '@/lib/platform';

/* ---------- text widths ---------- */

/* Estimated per character class for Instrument Sans semibold, so the layout stays deterministic and needs no DOM
   measurement. Regular (400) text is a little narrower, so the estimate is on the safe side for it. */
const charWidth = (ch: string) => (ch === ' ' ? 0.27 : /[A-Z]/.test(ch) ? 0.66 : /[0-9]/.test(ch) ? 0.56 : /[il.,'|!]/.test(ch) ? 0.26 : /[mw]/.test(ch) ? 0.8 : /[·]/.test(ch) ? 0.3 : 0.53);
export const textWidth = (s: string, size: number) => [...s].reduce((a, ch) => a + charWidth(ch), 0) * size;

/* ---------- geometry ---------- */

export const SQ3 = Math.sqrt(3);

export interface Geom {
  R: number;
  gap: number;
  /** cell width (flat side to flat side) and height (corner to corner) */
  w: number;
  h: number;
  /** column and row pitch */
  dx: number;
  dy: number;
}

export function geom(R: number, gap: number): Geom {
  const w = SQ3 * R;
  return { R, gap, w, h: 2 * R, dx: w + gap, dy: 1.5 * R + (gap * SQ3) / 2 };
}

/** Corners of a pointy-top hexagon centred on (cx, cy), from 12 o'clock clockwise. */
export function hexPoints(R: number, cx = 0, cy = 0): [number, number][] {
  return Array.from({ length: 6 }, (_, i) => {
    const a = ((-90 + 60 * i) * Math.PI) / 180;
    return [cx + R * Math.cos(a), cy + R * Math.sin(a)];
  });
}

export const hexPath = (R: number, cx = 0, cy = 0) => `M${hexPoints(R, cx, cy).map((p) => p.map((v) => v.toFixed(2)).join(' ')).join('L')}Z`;

/** Half the hexagon's width at height y from its centre. */
export function halfWidth(R: number, y: number): number {
  const a = Math.abs(y);
  return a > R ? 0 : a <= R / 2 ? (SQ3 / 2) * R : SQ3 * (R - a);
}

/* ---------- blocks and shelves ---------- */

/** Column-by-column fill with `k` rows: cell i sits in column floor(i / rows), row i % rows; odd rows shift half a
    column, so the block is a honeycomb. */
function bandBlock(n: number, k: number, g: Geom) {
  const rows = Math.max(1, Math.min(k, n));
  const cols = Math.ceil(n / rows);
  const w = (cols - 1) * g.dx + g.w + (rows > 1 ? g.dx / 2 : 0);
  const h = (rows - 1) * g.dy + g.h;
  const cells = () =>
    Array.from({ length: n }, (_, i) => {
      const col = Math.floor(i / rows);
      const row = i % rows;
      return { x: col * g.dx + (row % 2 ? g.dx / 2 : 0) + g.w / 2, y: row * g.dy + g.h / 2 };
    });
  return { w, h, rows, cells };
}

/** Label lines above a block, in px (15 px semibold name, 13 px lines). */
export const NAME_H = 22;
export const LINE_H = 19;
export const LABEL_GAP = 8;

export interface HiveDomain {
  id: string;
  /** cells in the block (products shown, plus the "+N more" cell) */
  n: number;
  name: string;
  /** "12 products · 4 production" */
  sub: string;
  /** "5 source", "3 aggregated", ...: wrapped into as many lines as the slot needs; empty for no line */
  typeParts: string[];
}

export interface HiveOptions {
  W: number;
  H: number;
  Rmin: number;
  Rmax: number;
  gap?: number;
  groupGap?: number;
  shelfGap?: number;
}

export interface PlacedBlock {
  id: string;
  /** label slot: left edge, top, width */
  x: number;
  y: number;
  slot: number;
  /** block: left, top, width, height */
  bx: number;
  by: number;
  bw: number;
  bh: number;
  labelH: number;
  typeLines: string[];
  cells: { x: number; y: number }[];
}

export interface HiveLayout {
  g: Geom;
  R: number;
  blocks: PlacedBlock[];
  height: number;
  width: number;
  fits: boolean;
}

/** Join parts with " · " into lines no wider than `width` at 13 px. */
export function typeLines(parts: string[], width: number): string[] {
  const lines: string[] = [];
  let line = '';
  for (const p of parts) {
    const next = line ? `${line} · ${p}` : p;
    if (line && textWidth(next, 13) > width) {
      lines.push(line);
      line = p;
    } else line = next;
  }
  if (line) lines.push(line);
  return lines;
}

interface Shelf {
  a: number;
  b: number;
  blocks: ReturnType<typeof bandBlock>[];
  slots: number[];
  lines: string[][];
  labelH: number;
  sum: number;
  h: number;
}

function shelfAt(ds: HiveDomain[], labelW: number[], a: number, b: number, g: Geom, o: Required<HiveOptions>): Shelf | null {
  const part = ds.slice(a, b);
  const maxN = Math.max(...part.map((d) => d.n));
  // The fewest rows (lowest shelf) at which the blocks and their labels fit side by side.
  for (let k = 1; k <= maxN; k++) {
    const blocks = part.map((d) => bandBlock(d.n, k, g));
    const slots = blocks.map((bl, i) => Math.max(bl.w, labelW[a + i]));
    const sum = slots.reduce((x, y) => x + y, 0) + (part.length - 1) * o.groupGap;
    if (sum <= o.W) {
      const lines = part.map((d, i) => typeLines(d.typeParts, slots[i]));
      const labelH = NAME_H + LINE_H + Math.max(...lines.map((l) => l.length)) * LINE_H + LABEL_GAP;
      return { a, b, blocks, slots, lines, labelH, sum, h: labelH + Math.max(...blocks.map((bl) => bl.h)) };
    }
  }
  return null;
}

/** The lowest stack of shelves at cell radius R: domains stay in order; dynamic programming over where each shelf
    ends (fewer shelves win a tie). */
function arrange(ds: HiveDomain[], R: number, o: Required<HiveOptions>) {
  const g = geom(R, o.gap);
  const m = ds.length;
  const labelW = ds.map((d) => Math.min(o.W, Math.max(textWidth(d.name, 15), textWidth(d.sub, 13), ...d.typeParts.map((t) => textWidth(t, 13)))));
  const best: ({ h: number; shelves: Shelf[] } | null)[] = [{ h: 0, shelves: [] }];
  for (let i = 1; i <= m; i++) {
    best[i] = null;
    for (let j = 0; j < i; j++) {
      const prev = best[j];
      if (!prev) continue;
      const sh = shelfAt(ds, labelW, j, i, g, o);
      if (!sh) continue;
      const h = prev.h + sh.h + (j > 0 ? o.shelfGap : 0);
      if (!best[i] || h < best[i]!.h - 0.5) best[i] = { h, shelves: [...prev.shelves, sh] };
    }
  }
  const out = best[m];
  return out && { g, height: out.h, shelves: out.shelves };
}

/** The largest cell (radius Rmin..Rmax, 0.25 px steps) whose layout fits W x H; Rmin when none fits. */
export function layoutHive(ds: HiveDomain[], opts: HiveOptions): HiveLayout {
  const o: Required<HiveOptions> = { gap: 3, groupGap: 28, shelfGap: 16, ...opts };
  if (!ds.length) return { g: geom(o.Rmax, o.gap), R: o.Rmax, blocks: [], height: 0, width: o.W, fits: true };
  let fit: ReturnType<typeof arrange> = null;
  const top = arrange(ds, o.Rmax, o);
  if (top && top.height <= o.H) fit = top;
  else {
    let lo = o.Rmin;
    let hi = o.Rmax;
    while (hi - lo > 0.25) {
      const mid = (lo + hi) / 2;
      const a = arrange(ds, mid, o);
      if (a && a.height <= o.H) {
        lo = mid;
        fit = a;
      } else hi = mid;
    }
    if (!fit) fit = arrange(ds, o.Rmin, o);
  }
  // A label is never wider than W, so one domain per shelf always fits; this is a guard, not a path.
  if (!fit) throw new Error('hive layout: no arrangement fits');
  const blocks: PlacedBlock[] = [];
  let y = 0;
  for (const sh of fit.shelves) {
    let x = (o.W - sh.sum) / 2;
    for (let i = sh.a; i < sh.b; i++) {
      const j = i - sh.a;
      const bl = sh.blocks[j];
      const slot = sh.slots[j];
      const bx = x + (slot - bl.w) / 2;
      const by = y + sh.labelH;
      blocks.push({ id: ds[i].id, x, y, slot, bx, by, bw: bl.w, bh: bl.h, labelH: sh.labelH, typeLines: sh.lines[j], cells: bl.cells().map((c) => ({ x: bx + c.x, y: by + c.y })) });
      x += slot + o.groupGap;
    }
    y += sh.h + o.shelfGap;
  }
  return { g: fit.g, R: fit.g.R, blocks, height: fit.height, width: o.W, fits: fit.height <= o.H };
}

/* ---------- names inside a cell ---------- */

const ASC = 0.74; // glyph box above the baseline, in em (Instrument Sans)
const DESC = 0.22;
export const NAME_SIZES = [15, 13, 12, 11];
export const NAME_LINES = 4;

export interface NamePlan {
  size: number;
  lines: { t: string; y: number }[];
  truncated: boolean;
}

/** Baselines and usable widths for n lines at this size, centred on cy, never above `top`. */
export function lineSlots(R: number, n: number, size: number, pad: number, cy = 0, top = -Infinity) {
  const lh = size * 1.15;
  return Array.from({ length: n }, (_, i) => {
    const mid = cy + (i - (n - 1) / 2) * lh;
    const base = mid + ((ASC - DESC) / 2) * size;
    const y0 = base - ASC * size;
    const y1 = base + DESC * size;
    const w = y0 < top ? 0 : 2 * Math.min(halfWidth(R, y0), halfWidth(R, y1)) - 2 * pad;
    return { base, w };
  });
}

function cut(text: string, w: number, size: number): string {
  let n = text.length;
  while (n > 0 && textWidth(`${text.slice(0, n).trimEnd()}…`, size) > w) n--;
  return `${text.slice(0, n).trimEnd()}…`;
}

function wrap(words: string[], widths: number[], size: number, ellipsis: boolean): { lines: string[]; truncated: boolean } | null {
  const lines: string[] = [];
  let i = 0;
  for (let li = 0; li < widths.length && i < words.length; li++) {
    const w = widths[li];
    let line = words[i];
    if (textWidth(line, size) > w) {
      if (!ellipsis) return null;
      lines.push(cut(line, w, size));
      return { lines, truncated: true };
    }
    i++;
    while (i < words.length && textWidth(`${line} ${words[i]}`, size) <= w) line += ` ${words[i++]}`;
    lines.push(line);
  }
  if (i >= words.length) return { lines, truncated: false };
  if (!ellipsis) return null;
  const last = lines.length - 1;
  lines[last] = cut(`${lines[last]} ${words.slice(i).join(' ')}`, widths[last], size);
  return { lines, truncated: true };
}

export interface FitOptions {
  pad: number;
  /** no line above this y (below the attention dot) */
  top?: number;
  ellipsis?: boolean;
  sizes?: number[];
  maxLines?: number;
}

/** The largest size and fewest lines at which the whole name fits; with ellipsis, the smallest size with the last
    line cut. null when the name does not fit and ellipsis is off. */
export function fitName(name: string, R: number, o: FitOptions): NamePlan | null {
  const words = name.trim().split(/\s+/);
  const sizes = o.sizes ?? NAME_SIZES;
  const maxLines = o.maxLines ?? NAME_LINES;
  for (const size of sizes) {
    for (let n = 1; n <= maxLines; n++) {
      const slots = lineSlots(R, n, size, o.pad, 0, o.top);
      if (slots.some((s) => s.w <= 0)) break;
      const r = wrap(words, slots.map((s) => s.w), size, false);
      if (r) return { size, lines: r.lines.map((t, i) => ({ t, y: slots[i].base })), truncated: false };
    }
  }
  if (!o.ellipsis) return null;
  const size = sizes[sizes.length - 1];
  for (let n = maxLines; n >= 1; n--) {
    const slots = lineSlots(R, n, size, o.pad, 0, o.top);
    if (slots.some((s) => s.w <= 0)) continue;
    const r = wrap(words, slots.map((s) => s.w), size, true);
    if (r) return { size, lines: r.lines.map((t, i) => ({ t, y: slots[i].base })), truncated: r.truncated };
  }
  return null;
}

/** Inner padding of a cell's text: the outline plus 3 px. */
export const namePad = (R: number) => Math.max(1.5, Math.min(3, R / 12)) + 3;
/** Radius of the attention dot in the top corner. */
export const dotRadius = (R: number) => Math.max(3.5, R / 7);
/** No name line above this y when a cell carries the attention dot. */
export const belowDot = (R: number) => -R + dotRadius(R) * 2.25 + 4.5;

/** Names for one block: every cell is named, at 15 px down to 11 px; a name that still does not fit whole is cut with
    an ellipsis (the full name is in the preview card). Since 2026-11-24 (user: "prioritize the ability to see the name
    of the data product almost all the time") there is no share below which a block drops its names; `share` stays for
    callers that want the old all-or-nothing rule. */
export function blockNames(cells: { name: string; dot?: boolean }[], R: number, share = 0): (NamePlan | null)[] | null {
  if (!cells.length) return null;
  const pad = namePad(R);
  const opts = (dot?: boolean): FitOptions => ({ pad, top: dot ? belowDot(R) : undefined });
  const whole = cells.filter((c) => fitName(c.name, R, opts(c.dot))).length;
  if (whole < share * cells.length) return null;
  return cells.map((c) => fitName(c.name, R, opts(c.dot)) ?? fitName(c.name, R, { ...opts(c.dot), ellipsis: true }));
}

/* ---------- stages ---------- */

export interface CellStage {
  key: string;
  label: string;
  color: string;
  /** 0 for no progress (outline only), 1..steps for the fill level */
  step: number;
  steps: number;
  ring?: RingKind;
  /** 0 = most advanced; the order cells fill in */
  rank: number;
}

const GATE_RANK: Stage[] = ['Live', 'In testing', 'In development', 'In design', 'Ideation', 'Failed / retired'];

/** A lifecycle stage as a cell (gates mode): one level per quarter of the ring. */
export function gateCell(stage: Stage): CellStage {
  const st = STAGES[stage];
  return { key: stage, label: stage, color: st.color, step: st.ring ? 0 : st.quarters, steps: 4, ring: st.ring, rank: GATE_RANK.indexOf(stage) };
}

/** A platform stage as a cell: one level per step of the promotion path. */
export function platformCell(st: PlatformStage): CellStage {
  return { key: st.key, label: st.label, color: st.color, step: Math.max(0, st.step), steps: st.steps, ring: st.ring, rank: st.steps - st.step };
}

/** A product's stage on the hive: its lifecycle stage in gates mode, its platform stage in platform mode. */
export function cellStage(s: Snapshot, p: ProductRow, platform: boolean): CellStage {
  return platform ? platformCell(platformStage(s, p)) : gateCell(p.lifecycle);
}

/** Most advanced stage first, then by name: the order cells fill in. */
export function sortByStage<T extends { name: string }>(items: T[], stage: (t: T) => CellStage): T[] {
  return [...items].sort((a, b) => stage(a).rank - stage(b).rank || a.name.localeCompare(b.name));
}

/* ---------- the executive cap and the stratified sample ---------- */

/** Cells per domain on the executive overview, the "+N more" cell included (11 products + "+N more"). The largest
    cap at which 12 full domains, with three-line labels, still fit one screen at 1366 x 768 (map 1236 x 344 px in
    platform mode) with cells of at least 24 px; 13 overflows by 33 px. At 1920 x 1080 the same map draws 52 px
    cells. See DESIGN.md, Hive. */
export const EXEC_CAP = 12;

/** How many cells each stage gets when `total` products in these stage groups share `slots` cells: largest
    remainder, so every stage is within one cell of its exact share; a stage with products keeps at least one cell
    when another stage can give one up and stay within one cell of its share. */
export function apportion(counts: number[], slots: number): number[] {
  const total = counts.reduce((a, b) => a + b, 0);
  if (total <= slots) return [...counts];
  const quota = counts.map((c) => (c * slots) / total);
  const out = quota.map(Math.floor);
  let left = slots - out.reduce((a, b) => a + b, 0);
  const order = quota.map((_, i) => i).sort((a, b) => quota[b] - out[b] - (quota[a] - out[a]) || a - b);
  for (const i of order) {
    if (!left) break;
    out[i]++;
    left--;
  }
  for (let i = 0; i < counts.length; i++) {
    if (counts[i] === 0 || out[i] > 0) continue;
    // The donor: rounded up (or exact) and with more than one cell, the one furthest above its share.
    let donor = -1;
    for (let j = 0; j < counts.length; j++) if (out[j] > 1 && out[j] >= quota[j] && (donor < 0 || out[j] - quota[j] > out[donor] - quota[donor])) donor = j;
    if (donor < 0) break;
    out[donor]--;
    out[i]++;
  }
  return out;
}

/** At most `cap` cells: every item when they fit, otherwise cap - 1 items in the same stage mix (attention first
    within a stage, then the given order) and the count of the rest for the "+N more" cell. The shown items keep
    the given order. */
export function stratifiedSample<T>(items: T[], stageKey: (t: T) => string, cap: number, prefer: (t: T) => boolean = () => false): { shown: T[]; more: number } {
  if (items.length <= cap) return { shown: items, more: 0 };
  const keys: string[] = [];
  const groups = new Map<string, number[]>();
  items.forEach((t, i) => {
    const k = stageKey(t);
    if (!groups.has(k)) {
      groups.set(k, []);
      keys.push(k);
    }
    groups.get(k)!.push(i);
  });
  const alloc = apportion(keys.map((k) => groups.get(k)!.length), cap - 1);
  const keep = new Set<number>();
  keys.forEach((k, gi) => {
    const idx = groups.get(k)!;
    const ranked = [...idx.filter((i) => prefer(items[i])), ...idx.filter((i) => !prefer(items[i]))];
    ranked.slice(0, alloc[gi]).forEach((i) => keep.add(i));
  });
  const shown = items.filter((_, i) => keep.has(i));
  return { shown, more: items.length - shown.length };
}
