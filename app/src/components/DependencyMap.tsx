/* The interaction map (roadmap 1.7): a layered graph, data flowing left to right from the product that provides it
   to the product that reads it. One lane per domain, one column per layer (lib/deps.ts). Each node: the domain tone
   on its left edge, the stage as the hive's fill level, the name, "reads n · read by m". Links inside a domain are
   thin and muted; cross-domain links Data Blue and thicker (reuse across domains is good news, so never a signal
   colour: orange means "Behind"); links with an end whose domain is not known dotted grey, so line style says it
   without colour. Every line keeps at least 3:1 against the panel and the lane (test/deps.test.tsx). Hover or focus on a node lights it, its neighbours and its links;
   the Table view (DependencyTable) is the accessible equivalent. */

import { useMemo, useState } from 'react';
import { useSnapshot } from '@/lib/context';
import { useWidth } from '@/lib/useWidth';
import { href } from '@/lib/router';
import { plural } from '@/lib/format';
import { HexBody, HexMark } from '@/components/HiveMap';
import { COL_HEAD, NODE_H, colTitle, domainText, domainTone, layoutDeps, neighbours, type Cross, type DepNode, type Scoped } from '@/lib/deps';
import { domainById } from '@/lib/select';
import type { CellStage } from '@/lib/hive';

/** A node's name: a link to its product page, or the name in muted text with the repository or spec name. */
export function NodeName({ n }: { n: DepNode }) {
  if (n.product) {
    return (
      <a href={href.product(n.product.urn)} title={n.id}>
        {n.name}
      </a>
    );
  }
  return (
    <span className="text-ink-2" title={n.repo ? `Repository ${n.id}, not in the register` : `${n.id}: a name in a spec that matches no repository`}>
      {n.name}
    </span>
  );
}

const PAD = 14;

/* `hex` mirrors the token (the contrast test reads it); drawing goes through the CSS variable. */
export const LINE: Record<Cross, { stroke: string; hex: string; width: number; dash?: string; opacity: number; label: string }> = {
  no: { stroke: 'var(--color-ink-3)', hex: '#93B2BC', width: 1.5, opacity: 0.6, label: 'Same domain' },
  yes: { stroke: 'var(--color-data-1)', hex: '#74CBE5', width: 3.2, opacity: 1, label: 'Crosses domains' },
  unknown: { stroke: 'var(--color-sig-grey)', hex: '#9FA5AD', width: 2, dash: '0.5 5', opacity: 0.9, label: 'Domain not known' },
};

/** A short line in the link's style with its arrowhead, for the legend. */
export function LineMark({ cross }: { cross: Cross }) {
  const l = LINE[cross];
  return (
    <svg width="40" height="12" viewBox="0 0 40 12" aria-hidden="true" className="shrink-0">
      <line x1="1" y1="6" x2="31" y2="6" style={{ stroke: l.stroke }} strokeWidth={l.width} strokeDasharray={l.dash} strokeLinecap={l.dash ? 'round' : 'butt'} />
      <path d="M31 2L39 6L31 10Z" style={{ fill: l.stroke }} />
    </svg>
  );
}

/** Link styles and the stages present, each with its mark. */
export function DependencyLegend({ graph }: { graph: Scoped }) {
  const stages = useMemo(() => {
    const seen = new Map<string, CellStage>();
    for (const n of graph.nodes.values()) if (!seen.has(n.stage.key)) seen.set(n.stage.key, n.stage);
    return [...seen.values()].sort((a, b) => a.rank - b.rank);
  }, [graph]);
  const crosses = new Set(graph.edges.map((e) => e.cross));
  return (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-small text-ink-2" data-testid="dep-legend">
      <ul className="m-0 flex list-none flex-wrap items-center gap-x-5 gap-y-2 p-0" aria-label="Link styles">
        {(['no', 'yes', 'unknown'] as const)
          .filter((c) => c !== 'unknown' || crosses.has(c))
          .map((c) => (
            <li key={c} className="inline-flex items-center gap-1.5" data-testid={`dep-legend-${c}`}>
              <LineMark cross={c} />
              {LINE[c].label}
            </li>
          ))}
      </ul>
      <ul className="m-0 flex list-none flex-wrap items-center gap-x-5 gap-y-2 p-0" aria-label="Stages">
        {stages.map((st) => (
          <li key={st.key} className="inline-flex items-center gap-1.5">
            <HexMark st={st} size={16} />
            {st.label}
          </li>
        ))}
      </ul>
    </div>
  );
}

interface Props {
  graph: Scoped;
  /** the domain filter: its lane comes first */
  domain?: string;
  /** a node lit on arrival (?p=) */
  pinned?: string | null;
  ariaLabel: string;
}

export default function DependencyMap({ graph, domain, pinned = null, ariaLabel }: Props) {
  const s = useSnapshot();
  const [wrapRef, W] = useWidth<HTMLDivElement>();
  const [active, setActive] = useState<string | null>(null);
  const L = useMemo(() => layoutDeps(s, graph, Math.max(200, W - 2 * PAD), domain), [s, graph, W, domain]);
  const lit = active ?? (pinned && graph.nodes.has(pinned) ? pinned : null);
  const near = useMemo(() => (lit ? neighbours(graph, lit) : null), [graph, lit]);
  const width = L.width + 2 * PAD;
  const height = L.height + 8;
  const ordered = useMemo(
    () => [...L.nodes.values()].sort((a, b) => L.lanes.findIndex((l) => l.domain === a.lane) - L.lanes.findIndex((l) => l.domain === b.lane) || a.col - b.col || a.y - b.y),
    [L],
  );

  return (
    <div ref={wrapRef} className="w-full min-w-0" data-testid="dep-map" data-cols={L.cols} data-node-w={L.nodeW}>
      <div className="overflow-x-auto overscroll-x-contain pb-2" data-testid="dep-map-scroll">
        <svg width={width} height={height} viewBox={`${-PAD} 0 ${width} ${height}`} className="block" role="group" aria-label={ariaLabel}>
          <defs>
            {(['no', 'yes', 'unknown'] as const).map((c) => (
              <marker key={c} id={`dep-arrow-${c}`} viewBox="0 0 8 8" refX="1" refY="4" markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto">
                <path d="M0 0L8 4L0 8Z" style={{ fill: LINE[c].stroke }} />
              </marker>
            ))}
          </defs>

          {L.colX.map((x, c) => (
            <text key={c} x={x} y={COL_HEAD - 12} fontSize={13} style={{ fill: 'var(--color-ink-3)', fontFamily: 'var(--font-sans)' }} data-testid="dep-col-head">
              {colTitle(c)}
            </text>
          ))}

          {L.lanes.map((lane) => {
            const known = !!domainById(s, lane.domain);
            const label = (
              <text x={12} y={lane.y + 21} fontSize={13} fontWeight={600} style={{ fill: lane.outside ? 'var(--color-ink-3)' : 'var(--color-ink)', fontFamily: 'var(--font-sans)' }}>
                {lane.name}
                <tspan fontWeight={400} style={{ fill: 'var(--color-ink-3)' }}>
                  {` · ${plural(lane.count, 'product')}${lane.outside ? ' · other domain' : ''}`}
                </tspan>
              </text>
            );
            return (
              <g key={lane.domain} data-testid="dep-lane" data-domain={lane.domain} data-outside={lane.outside ? 'true' : 'false'}>
                <rect
                  x={-PAD + 2}
                  y={lane.y}
                  width={width - 4}
                  height={lane.h}
                  rx={12}
                  style={lane.outside ? { fill: 'none', stroke: 'var(--color-line-strong)' } : { fill: 'var(--color-panel-2)', fillOpacity: 0.55, stroke: 'var(--color-line)' }}
                  strokeDasharray={lane.outside ? '4 4' : undefined}
                />
                <rect x={0} y={lane.y + 11} width={4} height={13} rx={2} fill={lane.outside ? 'var(--color-ink-3)' : domainTone(s, lane.domain)} />
                {known ? <a href={href.domain(lane.domain)} className="no-underline">{label}</a> : label}
              </g>
            );
          })}

          <g aria-hidden="true">
            {L.edges.map((e) => {
              const st = LINE[e.cross];
              const on = near ? e.from === lit || e.to === lit : null;
              return (
                <path
                  key={`${e.from}>${e.to}`}
                  d={e.d}
                  fill="none"
                  style={{ stroke: st.stroke, opacity: on === null ? st.opacity : on ? 1 : 0.1, transition: 'opacity 200ms' }}
                  strokeWidth={on ? st.width + 1 : st.width}
                  strokeDasharray={st.dash}
                  strokeLinecap={st.dash ? 'round' : 'butt'}
                  markerEnd={`url(#dep-arrow-${e.cross})`}
                  data-testid="dep-edge"
                  data-from={e.from}
                  data-to={e.to}
                  data-cross={e.cross}
                  data-lit={on === null ? undefined : on ? 'true' : 'false'}
                >
                  <title>{`${graph.nodes.get(e.to)!.name} reads ${graph.nodes.get(e.from)!.name}${e.ports.length ? ` (port ${e.ports.join(', ')})` : ''}`}</title>
                </path>
              );
            })}
          </g>

          {ordered.map((p) => {
            const n = graph.nodes.get(p.id)!;
            return (
              <Node
                key={p.id}
                n={n}
                x={p.x}
                y={p.y}
                w={L.nodeW}
                label={p.label}
                outside={graph.outside.has(p.id)}
                tone={domainTone(s, n.domain)}
                dimmed={near !== null && !near.has(p.id)}
                lit={lit === p.id}
                domainLabel={domainText(s, n.domain)}
                onActivate={setActive}
              />
            );
          })}
        </svg>
      </div>
    </div>
  );
}

interface NodeProps {
  n: DepNode;
  x: number;
  y: number;
  w: number;
  label: string;
  outside: boolean;
  tone: string;
  dimmed: boolean;
  lit: boolean;
  domainLabel: string;
  onActivate: (id: string | null) => void;
}

function Node({ n, x, y, w, label, outside, tone, dimmed, lit, domainLabel, onActivate }: NodeProps) {
  const meta = `reads ${n.reads.length} · read by ${n.readBy.length}`;
  const name = `${n.name}, ${domainLabel}${outside ? ' (other domain)' : ''}. ${n.stage.label}. Reads ${plural(n.reads.length, 'product')}, read by ${plural(n.readBy.length, 'product')}.`;
  const events = {
    onPointerEnter: () => onActivate(n.id),
    onPointerLeave: () => onActivate(null),
    onFocus: () => onActivate(n.id),
    onBlur: () => onActivate(null),
  };
  const body = (
    <>
      <title>{n.product ? `${n.name} (${n.id})` : n.id}</title>
      <rect width={w} height={NODE_H} rx={8} style={{ fill: outside ? 'var(--color-panel)' : 'var(--color-panel-3)', stroke: lit ? 'var(--color-clear)' : 'var(--color-line-strong)' }} strokeWidth={lit ? 2 : 1} strokeDasharray={outside && !lit ? '4 3' : undefined} />
      <rect width={5} height={NODE_H} rx={2.5} fill={outside ? 'var(--color-ink-3)' : tone} />
      <g transform={`translate(21 ${NODE_H / 2})`}>
        <HexBody st={n.stage} R={8.5} />
      </g>
      <text x={36} y={20} fontSize={13} fontWeight={600} style={{ fill: outside ? 'var(--color-ink-2)' : 'var(--color-ink)', fontFamily: 'var(--font-sans)' }}>
        {label}
      </text>
      <text x={36} y={38} fontSize={13} style={{ fill: 'var(--color-ink-3)', fontFamily: 'var(--font-sans)' }} className="tnum">
        {meta}
      </text>
      <rect className="focus-ring" x={-3} y={-3} width={w + 6} height={NODE_H + 6} rx={10} fill="none" style={{ stroke: 'var(--color-clear)' }} strokeWidth={2} opacity={0} />
    </>
  );
  const common = {
    'data-testid': 'dep-node',
    'data-id': n.id,
    'data-domain': n.domain,
    'data-outside': outside ? 'true' : 'false',
    'data-dim': dimmed ? 'true' : 'false',
    className: 'cursor-pointer no-underline outline-none [&:focus-visible_.focus-ring]:opacity-100',
    ...events,
  };
  return (
    <g transform={`translate(${x} ${y})`} style={{ opacity: dimmed ? 0.25 : 1, transition: 'opacity 200ms' }}>
      {n.product ? (
        <a href={href.product(n.product.urn)} aria-label={`${name} Open product.`} {...common}>
          {body}
        </a>
      ) : (
        <g tabIndex={0} role="img" aria-label={`${name} ${n.repo ? `Repository ${n.id}, not in the register.` : 'A name in a spec that matches no repository.'}`} {...common} className={`${common.className} cursor-default`}>
          {body}
        </g>
      )}
    </g>
  );
}
