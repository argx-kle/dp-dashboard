import { describe, expect, it } from 'vitest';
import { apportion, blockNames, EXEC_CAP, fitName, layoutHive, namePad, sortByStage, stratifiedSample, textWidth, type HiveDomain, type HiveLayout } from '@/lib/hive';

const NAMES = ['Patient', 'HCP', 'Market access', 'Channel partner', 'Revenue / vials', 'Medical affairs', 'Logistics', 'TechOps', 'R&D', 'G&A', 'Unknown (no domain assigned)', 'Extra domain'];

/** n products over `m` domains, skewed (domain i gets weight i + 1), each block capped when `cap` is set. */
function domains(n: number, m = 12, cap?: number): HiveDomain[] {
  const w = Array.from({ length: m }, (_, i) => i + 1);
  const tot = w.reduce((a, b) => a + b, 0);
  return NAMES.slice(0, m).map((name, i) => {
    const count = Math.max(1, Math.round((n * w[i]) / tot));
    return { id: `d${i}`, n: cap ? Math.min(cap, count) : count, name, sub: `${count} products · ${Math.floor(count / 3)} production`, typeParts: [`${count} source`, '0 aggregated', '0 consumer', 'type not in spec: 3'] };
  });
}

const overlap = (a: number[], b: number[]) => a[0] < b[2] - 0.01 && b[0] < a[2] - 0.01 && a[1] < b[3] - 0.01 && b[1] < a[3] - 0.01;

function assertNoOverlap(l: HiveLayout, W: number) {
  const all = l.blocks.flatMap((b) => b.cells);
  // Hexagon neighbours in a honeycomb are one cell width plus the gap apart, centre to centre.
  let closest = Infinity;
  for (let i = 0; i < all.length; i++) for (let j = i + 1; j < all.length; j++) closest = Math.min(closest, Math.hypot(all[i].x - all[j].x, all[i].y - all[j].y));
  if (all.length > 1) expect(closest).toBeGreaterThanOrEqual(l.g.w + l.g.gap - 0.01);
  const blocks = l.blocks.map((b) => [b.bx, b.by, b.bx + b.bw, b.by + b.bh]);
  const labels = l.blocks.map((b) => [b.x, b.y, b.x + b.slot, b.y + b.labelH - 8]);
  for (let i = 0; i < blocks.length; i++) {
    expect(blocks[i][0]).toBeGreaterThanOrEqual(-0.01);
    expect(Math.max(blocks[i][2], labels[i][2])).toBeLessThanOrEqual(W + 0.01);
    for (let j = 0; j < blocks.length; j++) {
      if (i !== j) expect(overlap(blocks[i], blocks[j])).toBe(false);
      if (i !== j) expect(overlap(labels[i], labels[j])).toBe(false);
      expect(overlap(labels[i], blocks[j])).toBe(false);
    }
    // Every cell sits inside its own block.
    for (const c of l.blocks[i].cells) {
      expect(c.x - l.g.w / 2).toBeGreaterThanOrEqual(blocks[i][0] - 0.01);
      expect(c.x + l.g.w / 2).toBeLessThanOrEqual(blocks[i][2] + 0.01);
      expect(c.y + l.g.h / 2).toBeLessThanOrEqual(blocks[i][3] + 0.01);
    }
  }
}

describe('layoutHive', () => {
  it('is deterministic', () => {
    const o = { W: 1236, H: 344, Rmin: 13.86, Rmax: 52 };
    expect(layoutHive(domains(150), o)).toEqual(layoutHive(domains(150), o));
  });

  it('fills each block column by column, top to bottom, so it reads left to right', () => {
    const l = layoutHive([{ id: 'a', n: 10, name: 'A', sub: '10 products · 2 live', typeParts: [] }], { W: 300, H: Infinity, Rmin: 13.86, Rmax: 30 });
    const cells = l.blocks[0].cells;
    const rows = new Set(cells.map((c) => c.y.toFixed(2))).size;
    expect(rows).toBeGreaterThan(1);
    for (let i = 1; i < cells.length; i++) {
      if (i % rows === 0) expect(cells[i].x).toBeGreaterThan(cells[i - rows].x); // a new column, to the right
      else expect(cells[i].y).toBeGreaterThan(cells[i - 1].y); // the same column, one row down
    }
  });

  it('keeps the domain order', () => {
    const l = layoutHive(domains(60), { W: 1236, H: 344, Rmin: 13.86, Rmax: 52 });
    expect(l.blocks.map((b) => b.id)).toEqual(domains(60).map((d) => d.id));
  });

  for (const n of [5, 60, 150, 500]) {
    it(`never overlaps with ${n} products, capped on one screen and in full`, { timeout: 20000 }, () => {
      for (const [W, H] of [
        [1236, 344], // 1366 x 768, platform mode
        [1310, 656], // 1920 x 1080
      ]) {
        const capped = layoutHive(domains(n, 12, EXEC_CAP), { W, H, Rmin: 13.86, Rmax: 52 });
        assertNoOverlap(capped, W);
        expect(capped.fits).toBe(true);
        expect(capped.g.w).toBeGreaterThanOrEqual(24);
      }
      // The full hive (a domain page, or no cap) grows downwards instead.
      const full = layoutHive(domains(n, n < 12 ? n : 12), { W: 900, H: Infinity, Rmin: 13.86, Rmax: 52 });
      assertNoOverlap(full, 900);
      const phone = layoutHive(domains(n, 12, EXEC_CAP), { W: 294, H: Infinity, Rmin: 13.86, Rmax: 20 });
      assertNoOverlap(phone, 294);
    });
  }

  it('the cap fits 12 full domains at 1366 x 768 with 24 px cells, and one more cell would not', () => {
    const at = (cap: number) => layoutHive(domains(500, 12, cap), { W: 1236, H: 344, Rmin: 13.86, Rmax: 52 });
    expect(at(EXEC_CAP).fits).toBe(true);
    expect(at(EXEC_CAP + 1).fits).toBe(false);
  });
});

describe('stratifiedSample', () => {
  const stages = ['Production', 'Validation', 'Dev', 'Repository', 'Not on GitHub'];
  const items = (mix: number[]) => mix.flatMap((n, s) => Array.from({ length: n }, (_, i) => ({ name: `${stages[s]} ${String(i).padStart(3, '0')}`, stage: s, flagged: i % 5 === 4 })));

  it('shows everything up to the cap', () => {
    const all = items([2, 3, 4, 1, 2]);
    expect(stratifiedSample(all, (t) => String(t.stage), 12)).toEqual({ shown: all, more: 0 });
  });

  for (const mix of [
    [14, 1, 0, 30, 2],
    [100, 100, 100, 100, 100],
    [3, 0, 0, 0, 200],
    [1, 1, 1, 1, 9],
    [50, 25, 12, 6, 3],
  ]) {
    it(`keeps the stage mix within one cell per stage (${mix.join('/')})`, () => {
      const all = sortByStage(items(mix), (t) => ({ key: '', label: '', color: '', step: 0, steps: 3, rank: t.stage }));
      const total = all.length;
      const { shown, more } = stratifiedSample(all, (t) => String(t.stage), EXEC_CAP, (t) => t.flagged);
      expect(shown.length + 1).toBe(EXEC_CAP); // the cap counts the "+N more" cell
      expect(more).toBe(total - shown.length);
      for (let s = 0; s < mix.length; s++) {
        const got = shown.filter((t) => t.stage === s).length;
        expect(Math.abs(got - (mix[s] * (EXEC_CAP - 1)) / total)).toBeLessThanOrEqual(1);
        if (mix[s] > 0 && mix[s] * (EXEC_CAP - 1) >= total / 2) expect(got).toBeGreaterThan(0);
      }
      // The sample keeps the band order (most advanced first) and prefers flagged products within a stage.
      expect(shown.map((t) => t.stage)).toEqual([...shown.map((t) => t.stage)].sort((a, b) => a - b));
      for (let s = 0; s < mix.length; s++) {
        const inStage = shown.filter((t) => t.stage === s);
        const flaggedThere = all.filter((t) => t.stage === s && t.flagged).length;
        expect(inStage.filter((t) => t.flagged).length).toBe(Math.min(inStage.length, flaggedThere));
      }
    });
  }

  it('gives a rare stage one cell when another stage can spare it', () => {
    expect(apportion([1, 40], 11)).toEqual([1, 10]);
    expect(apportion([0, 40], 11)).toEqual([0, 11]);
    expect(apportion([5, 5, 5], 11).reduce((a, b) => a + b, 0)).toBe(11);
  });
});

describe('names inside the cells', () => {
  const R = 50;
  const short = ['Patient Journey', 'Claims Site', 'Supply Orders', 'Vial Force', 'Revenue Cube', 'Mart Trial', 'Trial Mix', 'Mix Stock', 'Stock Mart', 'Site Claims'];
  const long = 'Pharmacovigilance Signals';

  it('names every cell when at least 80% fit whole at 12 px or larger', () => {
    const plans = blockNames(short.map((name) => ({ name })), R)!;
    expect(plans.every((p) => p && !p.truncated && p.size >= 12)).toBe(true);
  });

  it('at exactly 80%, names all, cutting the rest with an ellipsis', () => {
    const cells = [...short.slice(0, 8), long, long].map((name) => ({ name }));
    const plans = blockNames(cells, R)!;
    expect(plans).not.toBeNull();
    expect(plans.filter((p) => p?.truncated)).toHaveLength(2);
    expect(plans[8]!.lines.at(-1)!.t.endsWith('…')).toBe(true);
  });

  it('names every cell, cutting what does not fit (2026-11-24); share > 0 restores the all-or-nothing rule', () => {
    const cells = [...short.slice(0, 7), long, long, long].map((name) => ({ name }));
    const plans = blockNames(cells, R)!;
    expect(plans).toHaveLength(cells.length);
    expect(plans.every(Boolean)).toBe(true);
    expect(blockNames(cells, R, 0.8)).toBeNull();
  });

  it('keeps every line inside the hexagon and below the attention dot', () => {
    for (const name of short) {
      const plain = fitName(name, R, { pad: namePad(R) })!;
      for (const l of plain.lines) expect(textWidth(l.t, plain.size)).toBeLessThanOrEqual(Math.sqrt(3) * R - 2 * namePad(R));
      const [withDot] = blockNames([{ name, dot: true }], R)!;
      const top = -R + Math.max(3.5, R / 7) * 2.25 + 4.5;
      for (const l of withDot!.lines) expect(l.y - 0.74 * withDot!.size).toBeGreaterThanOrEqual(top - 0.01);
    }
  });
});
