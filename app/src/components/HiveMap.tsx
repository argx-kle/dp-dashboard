/* The hive (roadmap 1.5 and 1.10): one honeycomb block per domain, one pointy-top hexagon per product. A cell fills
   from the bottom, one level per stage (lifecycle stage in gates mode, platform stage in platform mode), with a
   level line and an outline in the stage colour; stages with no progress are outlines only (dotted, thin grey, red
   double). Cells fill column by column, the most advanced first. Above each block, three lines: the domain, its
   counts (all products, also when the block shows a sample) and its product types from the spec.
   Hovering or focusing a cell lifts it and opens the preview card; the Table view is the accessible equivalent.
   Layout and naming rules: lib/hive.ts. */

import { memo, useMemo, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'motion/react';
import { useSnapshot } from '@/lib/context';
import { useFocusTarget } from '@/lib/focus';
import { useWidth } from '@/lib/useWidth';
import { href, withDomain } from '@/lib/router';
import { plural } from '@/lib/format';
import { ATTENTION } from '@/lib/theme';
import { TYPE, classKind } from '@/lib/classification';
import { failingReasons, hasGates, promotionPath } from '@/lib/platform';
import { blockNames, cellStage, dotRadius, fitName, halfWidth, hexPath, hexPoints, layoutHive, sortByStage, stratifiedSample, type CellStage, type HiveDomain, type NamePlan } from '@/lib/hive';
import ProductPreview from '@/components/ProductPreview';
import type { ProductRow, Snapshot } from '@/types/snapshot';

export interface HiveGroup {
  id: string;
  name: string;
  items: ProductRow[];
}

interface Props {
  groups: HiveGroup[];
  /** cells per domain, the "+N more" cell included; none for the full hive */
  cap?: number;
  /** the height the map may take; none to grow with its content */
  height?: number;
  Rmin?: number;
  Rmax?: number;
  ariaLabel: string;
  testId?: string;
}

const PREVIEW_W = 300;

/** The domain label's second line: "12 products · 4 production" (platform) or "12 products · 4 live" (gates). */
export function domainCounts(s: Snapshot, items: ProductRow[], platform: boolean): string {
  const top = items.filter((p) => {
    const st = cellStage(s, p, platform);
    return st.step === st.steps;
  }).length;
  const word = platform ? (promotionPath(s).at(-1)?.label ?? 'Production').toLowerCase() : 'live';
  return `${plural(items.length, 'product')} · ${top} ${word}`;
}

/** The domain label's third line (1.10): product types from the spec, "5 source · 2 aggregated · 1 consumer", plus
    "type not in spec: n" for products whose repository has none. Counted over products with a repository, like the
    Products page's "Not in spec" (a product without a repository has no spec to read). Empty when no product has a type. */
export function typeParts(s: Snapshot, items: ProductRow[]): string[] {
  const types = items.filter((p) => p.github).map((p) => p.github?.classification?.[TYPE]);
  if (!types.some(Boolean)) return [];
  const codes = classKind(s, TYPE)?.codes ?? [];
  const known = new Set(codes.map((c) => c.code));
  const extra = [...new Set(types.filter((t): t is string => !!t && !known.has(t)))];
  const short = (label: string) => label.toLowerCase().replace(/-aligned$/, '');
  const parts = [...codes.map((c) => ({ code: c.code, label: short(c.label) })), ...extra.map((c) => ({ code: c, label: c }))].map((c) => `${types.filter((t) => t === c.code).length} ${c.label}`);
  const none = types.filter((t) => !t).length;
  if (none) parts.push(`type not in spec: ${none}`);
  return parts;
}

interface Prepared {
  id: string;
  name: string;
  all: ProductRow[];
  shown: { p: ProductRow; st: CellStage; dot: boolean }[];
  more: number;
  sub: string;
  types: string[];
}

export default function HiveMap({ groups, cap, height, Rmin = 13.86, Rmax = 52, ariaLabel, testId = 'hive-map' }: Props) {
  const s = useSnapshot();
  const platform = !hasGates(s);
  const reduced = useReducedMotion() ?? false;
  const [wrapRef, W] = useWidth<HTMLDivElement>();
  const { focus, setFocus } = useFocusTarget();
  const [local, setLocal] = useState<string | null>(null);

  const prepared = useMemo<Prepared[]>(
    () =>
      groups
        .filter((g) => g.items.length)
        .map((g) => {
          const stage = new Map(g.items.map((p) => [p.urn, cellStage(s, p, platform)]));
          const sorted = sortByStage(g.items, (p) => stage.get(p.urn)!);
          // Attention first within a stage when sampling: a flagged product is the one the room asks about.
          const attention = (p: ProductRow) => (platform ? failingReasons(s, p).length > 0 : p.flags.length > 0);
          const { shown, more } = cap ? stratifiedSample(sorted, (p) => stage.get(p.urn)!.key, cap, attention) : { shown: sorted, more: 0 };
          return {
            id: g.id,
            name: g.name,
            all: g.items,
            shown: shown.map((p) => ({ p, st: stage.get(p.urn)!, dot: !platform && p.flags.length > 0 })),
            more,
            sub: domainCounts(s, g.items, platform),
            types: typeParts(s, g.items),
          };
        }),
    [groups, s, platform, cap],
  );

  const layout = useMemo(() => {
    const ds: HiveDomain[] = prepared.map((d) => ({ id: d.id, n: d.shown.length + (d.more ? 1 : 0), name: d.name, sub: d.sub, typeParts: d.types }));
    return layoutHive(ds, { W, H: height ?? Infinity, Rmin, Rmax });
  }, [prepared, W, height, Rmin, Rmax]);
  const R = layout.R;

  const names = useMemo(() => new Map(prepared.map((d) => [d.id, blockNames(d.shown.map((c) => ({ name: c.p.name, dot: c.dot })), R)])), [prepared, R]);

  const cells = useMemo(() => {
    const out = new Map<string, { p: ProductRow; st: CellStage; dot: boolean; x: number; y: number; domain: string; name: NamePlan | null }>();
    layout.blocks.forEach((b, bi) => {
      const d = prepared[bi];
      const plans = names.get(d.id);
      d.shown.forEach((c, i) => out.set(c.p.urn, { ...c, x: b.cells[i].x, y: b.cells[i].y, domain: d.id, name: plans?.[i] ?? null }));
    });
    return out;
  }, [layout, prepared, names]);

  const activate = (urn: string | null) => {
    setLocal(urn);
    setFocus(urn);
  };
  const lit = focus ? cells.get(focus) : undefined;
  const preview = local && local === focus ? lit : undefined;
  // A product hidden by the cap (lit from the attention list) lights its domain's "+N more" cell.
  const litDomain = focus && !lit ? prepared.find((d) => d.more && d.all.some((p) => p.urn === focus))?.id : undefined;
  const H = Math.ceil(layout.height);

  return (
    <div ref={wrapRef} className="w-full min-w-0" data-testid={testId} data-hex-r={R.toFixed(2)} data-names={[...names.values()].some(Boolean) ? 'some' : 'none'}>
      <div className="relative select-none" style={{ width: W, height: H }}>
        <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} className="block overflow-visible" role="group" aria-label={ariaLabel}>
          {layout.blocks.map((b, bi) => {
            const d = prepared[bi];
            const last = b.cells[b.cells.length - 1];
            return (
              <g key={b.id} data-testid={`hive-block-${b.id}`}>
                {d.shown.map(({ p }) => {
                  const c = cells.get(p.urn)!;
                  return <Cell key={p.urn} p={p} st={c.st} dot={c.dot} x={c.x} y={c.y} R={R} name={c.name} failing={platform ? failingReasons(s, p) : undefined} dimmed={focus !== null && focus !== p.urn} onActivate={activate} />;
                })}
                {d.more > 0 && <MoreCell id={d.id} name={d.name} n={d.more} x={last.x} y={last.y} R={R} lit={litDomain === d.id} dimmed={focus !== null && litDomain !== d.id} />}
              </g>
            );
          })}
          {/* The lifted cell, drawn last so it sits above its neighbours. */}
          {lit && (
            <g transform={`translate(${lit.x} ${lit.y})`} aria-hidden="true" pointerEvents="none" data-testid="hive-lift">
              <motion.g initial={reduced ? false : { scale: 1 }} animate={{ scale: reduced ? 1.06 : 1.12 }} transition={reduced ? { duration: 0 } : { type: 'spring', stiffness: 340, damping: 26, mass: 0.6 }}>
                <path d={hexPath(R + 1)} fill="none" stroke="var(--color-bg)" strokeWidth={6} />
                <HexBody st={lit.st} R={R} name={lit.name} dot={lit.dot} />
                <path d={hexPath(R + 2.5)} fill="none" style={{ stroke: 'var(--color-clear)' }} strokeWidth={2} />
              </motion.g>
            </g>
          )}
        </svg>

        {/* Domain labels: HTML, so they stay crisp, link to the domain and are reachable by keyboard. */}
        {layout.blocks.map((b, bi) => {
          const d = prepared[bi];
          return (
            <div key={b.id} className="absolute text-center" style={{ left: b.x, top: b.y, width: b.slot }} data-testid={`hive-label-${b.id}`}>
              <a href={href.domain(b.id)} className="block truncate text-body leading-[22px] font-semibold text-ink no-underline hover:text-clear" data-testid={`cluster-label-${b.id}`} title={d.name}>
                {d.name}
              </a>
              <div className="truncate text-small leading-[19px] text-ink-2 tnum" data-testid={`hive-counts-${b.id}`}>
                {d.sub}
              </div>
              {b.typeLines.map((t, i) => (
                <div key={i} className="text-small leading-[19px] whitespace-nowrap text-ink-3 tnum" data-testid={`hive-types-${b.id}`}>
                  {t}
                </div>
              ))}
            </div>
          );
        })}

        <AnimatePresence>
          {preview &&
            (() => {
              // Beside the cell, on the side with more room; ProductPreview keeps the card inside the viewport.
              const right = W - preview.x >= PREVIEW_W + R + 24 || W - preview.x > preview.x;
              const left = right ? preview.x + R + 16 : preview.x - R - 16 - PREVIEW_W;
              return <ProductPreview key={preview.p.urn} product={preview.p} left={`${left}px`} top={`${preview.y}px`} width={PREVIEW_W} />;
            })()}
        </AnimatePresence>
      </div>
    </div>
  );
}

/** The part of the hexagon below y (Sutherland-Hodgman against one half-plane). */
function below(R: number, y: number): string {
  const pts = hexPoints(R);
  const out: [number, number][] = [];
  for (let i = 0; i < pts.length; i++) {
    const a = pts[i];
    const b = pts[(i + 1) % pts.length];
    const ina = a[1] >= y;
    const inb = b[1] >= y;
    if (ina) out.push(a);
    if (ina !== inb) {
      const t = (y - a[1]) / (b[1] - a[1]);
      out.push([a[0] + t * (b[0] - a[0]), y]);
    }
  }
  return `M${out.map((p) => p.map((v) => v.toFixed(2)).join(' ')).join('L')}Z`;
}

/** One cell's drawing: base, fill level and level line, outline, the attention dot and the name. Also the legend
    mark (no name). Colours go through CSS variables so print can switch to the light palette. */
export function HexBody({ st, R, name, dot, ended }: { st: CellStage; R: number; name?: NamePlan | null; dot?: boolean; ended?: boolean }) {
  const edge = 'var(--hex-edge)';
  const frac = st.step > 0 ? st.step / st.steps : 0;
  const level = R - 2 * R * frac; // y of the fill's top edge
  const sw = Math.max(1, Math.min(1.5, R / 8));
  return (
    <g className="hive-cell" style={{ ['--hex-c' as string]: st.color }} data-level={st.step} data-steps={st.steps}>
      <path d={hexPath(R)} style={{ fill: 'var(--color-panel-2)' }} />
      {frac > 0 ? (
        <>
          <path d={frac >= 1 ? hexPath(R) : below(R, level)} style={{ fill: `color-mix(in srgb, ${st.color} 35%, var(--color-panel-2))` }} data-testid="hex-fill" />
          {frac < 1 && <line x1={-halfWidth(R, level)} x2={halfWidth(R, level)} y1={level} y2={level} style={{ stroke: edge }} strokeWidth={sw} />}
          <path d={hexPath(R - sw / 2)} fill="none" style={{ stroke: edge }} strokeWidth={sw} />
        </>
      ) : st.ring === 'dotted' ? (
        <path d={hexPath(R - sw)} fill="none" style={{ stroke: edge }} strokeWidth={sw * 1.3} strokeDasharray={`${sw * 1.3} ${sw * 2.2}`} strokeLinecap="round" />
      ) : st.ring === 'double' ? (
        <>
          <path d={hexPath(R - sw / 2)} fill="none" style={{ stroke: edge }} strokeWidth={sw} />
          <path d={hexPath(Math.max(1, R - sw / 2 - Math.max(2.5, R / 9)))} fill="none" style={{ stroke: edge }} strokeWidth={sw} />
        </>
      ) : (
        <path d={hexPath(R - 0.6)} fill="none" style={{ stroke: edge }} strokeWidth={1.1} />
      )}
      {dot && (
        <circle cx={0} cy={-R + dotRadius(R) * 1.25 + 3} r={dotRadius(R)} fill={ATTENTION} style={{ stroke: 'var(--color-bg)' }} strokeWidth={1.5} data-testid="attention-dot" />
      )}
      {name && (
        <text textAnchor="middle" fontSize={name.size} fontWeight={600} style={{ fill: ended ? 'var(--color-ink-3)' : 'var(--color-ink)', pointerEvents: 'none', fontFamily: 'var(--font-sans)' }} data-testid="hex-name">
          {name.lines.map((l, i) => (
            <tspan key={i} x={0} y={l.y.toFixed(2)}>
              {l.t}
            </tspan>
          ))}
        </text>
      )}
    </g>
  );
}

interface CellProps {
  p: ProductRow;
  st: CellStage;
  dot: boolean;
  x: number;
  y: number;
  R: number;
  name: NamePlan | null;
  failing?: string[];
  dimmed: boolean;
  onActivate: (urn: string | null) => void;
}

const Cell = memo(function Cell({ p, st, dot, x, y, R, name, failing, dimmed, onActivate }: CellProps) {
  const flags = p.flags.map((f) => f.code.replace(/_/g, ' ').toLowerCase()).join(', ');
  const label = failing
    ? `${p.name}. ${st.label}${failing.length ? `. Failing now: ${failing.join(', ')}` : ''}. Open product.`
    : `${p.name}. ${st.label}${flags ? `. Flagged: ${flags}` : ''}. Open product.`;
  return (
    <g transform={`translate(${x.toFixed(2)} ${y.toFixed(2)})`} style={{ opacity: dimmed ? 0.35 : 1, transition: 'opacity 200ms' }}>
      <a
        href={href.product(p.urn)}
        aria-label={label}
        data-testid="cluster-bubble"
        data-urn={p.urn}
        data-stage={st.key}
        onPointerEnter={() => onActivate(p.urn)}
        onPointerLeave={() => onActivate(null)}
        onFocus={() => onActivate(p.urn)}
        onBlur={() => onActivate(null)}
        className="cursor-pointer no-underline outline-none [&:focus-visible_.focus-ring]:opacity-100"
      >
        <HexBody st={st} R={R} name={name} dot={dot} ended={st.ring === 'double'} />
        <path className="focus-ring" d={hexPath(R + 2.5)} fill="none" style={{ stroke: 'var(--color-clear)' }} strokeWidth={2} opacity={0} />
      </a>
    </g>
  );
});

/** The last cell of a sampled block: how many products the block leaves out, a link to the domain page. */
function MoreCell({ id, name, n, x, y, R, lit, dimmed }: { id: string; name: string; n: number; x: number; y: number; R: number; lit: boolean; dimmed: boolean }) {
  // A count, not a name: it may go down to 10 px and closer to the dashed edge, so "+66" still reads in a 24 px cell.
  const plan = useMemo(() => {
    const fits = (t: string) => fitName(t, R, { pad: 2.5, maxLines: 2, sizes: [15, 13, 12, 11, 10] });
    return fits(`+${n} more`) ?? fits(`+${n}`) ?? fits('+');
  }, [n, R]);
  // The domain page with the global filter on that domain (1.1): the whole hive, one click away.
  const target = withDomain(href.domain(id), id);
  return (
    <g transform={`translate(${x.toFixed(2)} ${y.toFixed(2)})`} style={{ opacity: dimmed ? 0.35 : 1, transition: 'opacity 200ms' }}>
      <a href={target} aria-label={`${plural(n, 'more product')} in ${name}. Open ${name}.`} data-testid="hive-more" data-domain={id} data-count={n} className="cursor-pointer no-underline outline-none [&:focus-visible_.focus-ring]:opacity-100">
        <title>{`${plural(n, 'more product')} in ${name}`}</title>
        <path d={hexPath(R)} style={{ fill: 'var(--color-panel)' }} />
        <path d={hexPath(R - 0.75)} fill="none" style={{ stroke: lit ? 'var(--color-clear)' : 'var(--color-ink-3)' }} strokeWidth={1.5} strokeDasharray="4 3" />
        {plan && (
          <text textAnchor="middle" fontSize={plan.size} fontWeight={600} style={{ fill: 'var(--color-ink)', fontFamily: 'var(--font-sans)' }}>
            {plan.lines.map((l, i) => (
              <tspan key={i} x={0} y={l.y.toFixed(2)}>
                {l.t}
              </tspan>
            ))}
          </text>
        )}
        <path className="focus-ring" d={hexPath(R + 2.5)} fill="none" style={{ stroke: 'var(--color-clear)' }} strokeWidth={2} opacity={0} />
      </a>
    </g>
  );
}

/** A small hexagon for legends: the same drawing as the map's cells. */
export function HexMark({ st, size = 18 }: { st: CellStage; size?: number }) {
  const R = size / 2 - 0.5;
  return (
    <svg width={size * 0.9} height={size} viewBox={`${-size * 0.45} ${-size / 2} ${size * 0.9} ${size}`} aria-hidden="true" className="shrink-0" data-stage={st.key}>
      <HexBody st={st} R={R} />
    </svg>
  );
}
