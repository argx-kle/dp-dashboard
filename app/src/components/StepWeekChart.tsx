/* Successful deployments per week, split by the step of the promotion path where they ran (roadmap 1.4b). One
   stacked bar per week, one segment per step in path order from the bottom (Dev, Validation, Production), then
   "Other environments" on top while any week has one. Segments use the brand data tonal blues, Production the
   strongest, with a 2px gap between them, so each keeps 3:1 against the panel it sits on (tokens.css, --chart-step-*;
   print switches to a light-ground ramp, Production darkest). The legend reads in stack order; the total is above
   the bar and in the tooltip; "Show as a table" is the chart's table equivalent (week by step). */

import { useState } from 'react';
import { fmtShort } from '@/lib/format';
import { useWidth } from '@/lib/useWidth';
import type { Delivery, DeliveryWeek, GithubSummary } from '@/types/snapshot';

export interface StepSeries {
  id: string;
  label: string;
  color: string;
  values: number[];
}

/** Twelve weeks of successful deployments, one series per segment, bottom first. */
export interface StepWeeks {
  starts: string[];
  series: StepSeries[];
  totals: number[];
}

const STEP_COLORS = ['var(--chart-step-1)', 'var(--chart-step-2)', 'var(--chart-step-3)'];
export const OTHER_ENVS = 'Other environments';
const GAP = 2;
const MIN_SEG = 4;

function build(d: Delivery | undefined, ids: string[], starts: string[], of: (id: string) => number[], other: number[]): StepWeeks {
  const path = (d?.envs ?? []).filter((e) => e.path);
  const order = [...path.map((e) => e.id).filter((id) => ids.includes(id)), ...ids.filter((id) => !path.some((e) => e.id === id))];
  // The last step (Production) takes the strongest tone; a longer path shares the lightest one.
  const series: StepSeries[] = order.map((id, i) => ({
    id,
    label: path.find((e) => e.id === id)?.label ?? id,
    color: STEP_COLORS[Math.max(0, STEP_COLORS.length - order.length + i)],
    values: of(id),
  }));
  if (other.some((v) => v > 0)) series.push({ id: 'other', label: OTHER_ENVS, color: 'var(--chart-step-other)', values: other });
  return { starts, series, totals: starts.map((_, w) => series.reduce((a, s) => a + (s.values[w] ?? 0), 0)) };
}

/** The Delivery view's weeks (the organisation's or a domain's); undefined for a week built before 2026-11-23. */
export function deliveryStepWeeks(d: Delivery, weeks: DeliveryWeek[] = d.weekly): StepWeeks | undefined {
  if (!weeks.length || weeks.some((w) => !w.byStep)) return undefined;
  return build(
    d,
    Object.keys(weeks[0].byStep!),
    weeks.map((w) => w.start),
    (id) => weeks.map((w) => w.byStep![id] ?? 0),
    weeks.map((w) => w.succeededOther ?? 0),
  );
}

/** One repository's weeks (product page), on the Delivery view's twelve weeks; undefined before 2026-11-23. */
export function productStepWeeks(d: Delivery | undefined, g: GithubSummary): StepWeeks | undefined {
  const by = g.weeklyByStep;
  if (!by) return undefined;
  return build(
    d,
    Object.keys(by),
    g.weekly.map((_, i) => d?.weekly[i]?.start ?? ''),
    (id) => by[id] ?? [],
    g.weeklySucceededOther ?? [],
  );
}

/** "Dev, Validation and Production" (plus "other environments" when that segment is drawn). */
export function stepWords(data: StepWeeks): string {
  const words = data.series.map((s) => (s.id === 'other' ? OTHER_ENVS.toLowerCase() : s.label));
  return words.length > 1 ? `${words.slice(0, -1).join(', ')} and ${words.at(-1)}` : (words[0] ?? '');
}

const weekText = (data: StepWeeks, i: number) =>
  `Week of ${fmtShort(data.starts[i])}: ${data.totals[i]} successful ${data.totals[i] === 1 ? 'deployment' : 'deployments'}; ${data.series.map((s) => `${s.label} ${s.values[i] ?? 0}`).join(', ')}`;

export function StepLegend({ data, testId }: { data: StepWeeks; testId: string }) {
  return (
    <ul className="m-0 flex list-none flex-wrap gap-x-4 gap-y-1 p-0 text-small text-ink-2" aria-label="Bar segments, bottom to top" data-testid={`${testId}-legend`}>
      {data.series.map((s) => (
        <li key={s.id} className="inline-flex items-center gap-2" data-step={s.id}>
          <span className="h-2.5 w-2.5 rounded-[3px]" style={{ background: s.color }} aria-hidden="true" />
          {s.label}
        </li>
      ))}
    </ul>
  );
}

export default function StepWeekChart({ data, scope, testId, height = 220 }: { data: StepWeeks; scope: string; testId: string; height?: number }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const { starts, series, totals } = data;
  const H = height;
  const PAD = { top: 24, right: 8, bottom: 32, left: 40 };
  const max = Math.max(1, ...totals);
  const unit = Math.pow(10, Math.floor(Math.log10(max)));
  const top = Math.ceil(max / unit) * unit;
  const ticks = top % 2 ? [0, top] : [0, top / 2, top];
  const slot = (width - PAD.left - PAD.right) / Math.max(1, starts.length);
  const bar = Math.min(40, slot * 0.6);
  // A week label needs about 56px ("28 Sep" at 13px): label every week, every second or every third, ending on the latest.
  const every = Math.max(1, Math.ceil(56 / slot));
  const base = H - PAD.bottom;
  const px = (base - PAD.top) / top;
  return (
    <div data-testid={testId}>
      <div ref={ref} className="relative">
        <svg width={width} height={H} viewBox={`0 0 ${width} ${H}`} className="block" role="group" aria-label={`Successful deployments per week in ${scope}, by step`}>
          {ticks.map((t) => (
            <g key={t}>
              <line x1={PAD.left} x2={width - PAD.right} y1={base - t * px} y2={base - t * px} style={{ stroke: 'var(--color-line)' }} />
              <text x={PAD.left - 8} y={base - t * px + 4} textAnchor="end" fontSize="13" style={{ fill: 'var(--color-ink-3)' }}>{t}</text>
            </g>
          ))}
          {starts.map((start, i) => {
            const x = PAD.left + slot * i + (slot - bar) / 2;
            let y = base;
            // Small steps keep MIN_SEG so they stay visible; the larger segments give that height back, so the bar
            // never rises above its true total (QA 1.4b: Dev 1, Validation 1, Production 98 drew 4.7 px over the axis).
            const vals = series.map((s) => s.values[i] ?? 0);
            const raw = vals.map((v) => (v ? Math.max(MIN_SEG, v * px) : 0));
            const room = Math.max(vals.reduce((a, b) => a + b, 0) * px, raw.filter(Boolean).length * MIN_SEG);
            const over = raw.reduce((a, b) => a + b, 0) - room;
            const spare = raw.reduce((a, h) => a + Math.max(0, h - MIN_SEG), 0);
            const heights = raw.map((h) => (h && over > 0 && spare > 0 ? h - (over * Math.max(0, h - MIN_SEG)) / spare : h));
            const segs = series.flatMap((s, k) => {
              const h = heights[k];
              if (!h) return [];
              y -= h;
              return [{ s, y, h }];
            });
            return (
              <g
                key={`${start}-${i}`}
                tabIndex={0}
                role="img"
                aria-label={weekText(data, i)}
                onMouseEnter={() => setHover(i)}
                onMouseLeave={() => setHover(null)}
                onFocus={() => setHover(i)}
                onBlur={() => setHover(null)}
                className="outline-none"
                data-testid={`${testId}-week`}
                data-total={totals[i]}
              >
                <rect x={PAD.left + slot * i} y={PAD.top} width={slot} height={base - PAD.top} style={{ fill: hover === i ? 'var(--color-panel-2)' : 'transparent' }} />
                {segs.map((g, k) => {
                  const gap = k < segs.length - 1 ? GAP : 0;
                  return <rect key={g.s.id} x={x} y={g.y + gap} width={bar} height={g.h - gap} rx={2} style={{ fill: g.s.color }} data-step={g.s.id} data-value={g.s.values[i]} />;
                })}
                {totals[i] > 0 && slot >= 28 && (
                  <text x={x + bar / 2} y={y - 6} textAnchor="middle" fontSize="13" style={{ fill: 'var(--color-ink-2)' }}>{totals[i]}</text>
                )}
                <text x={PAD.left + slot * i + slot / 2} y={H - 10} textAnchor="middle" fontSize="13" style={{ fill: 'var(--color-ink-3)' }}>
                  {start && (starts.length - 1 - i) % every === 0 ? fmtShort(start) : ''}
                </text>
              </g>
            );
          })}
        </svg>
        {hover !== null && (
          <div
            role="tooltip"
            className="pointer-events-none absolute z-20 w-56 rounded-control border border-line-strong bg-panel-2 p-4 shadow-[0_16px_32px_-12px_rgba(0,8,12,0.7)]"
            style={{ left: Math.min(Math.max(0, PAD.left + slot * hover + slot / 2 - 112), width - 224), top: 0 }}
          >
            <p className="text-small font-semibold text-ink">Week of {fmtShort(starts[hover])}</p>
            <p className="mt-1 text-small text-ink-2 tnum">{totals[hover]} successful {totals[hover] === 1 ? 'deployment' : 'deployments'}</p>
            <ul className="m-0 mt-1 list-none p-0">
              {series.map((s) => (
                <li key={s.id} className="flex items-center gap-2 text-small text-ink-2 tnum">
                  <span className="h-2 w-2 rounded-[2px]" style={{ background: s.color }} aria-hidden="true" />
                  {s.label}: {s.values[hover] ?? 0}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
      <details className="mt-3 text-small" data-testid={`${testId}-table`}>
        <summary className="cursor-pointer text-ink-2">Show as a table</summary>
        <div className="mt-2 overflow-x-auto">
          <table className="w-full border-separate border-spacing-0 text-small tnum">
            <caption className="sr-only">Successful deployments per week, {scope}, by step</caption>
            <thead>
              <tr>
                <th scope="col" className="border-b border-line py-1.5 pr-3 text-left font-medium text-ink-3">Week</th>
                {series.map((s) => (
                  <th key={s.id} scope="col" className="border-b border-line px-3 py-1.5 text-right font-medium whitespace-nowrap text-ink-3">{s.label}</th>
                ))}
                <th scope="col" className="border-b border-line py-1.5 pl-3 text-right font-medium text-ink-3">Total</th>
              </tr>
            </thead>
            <tbody>
              {starts.map((start, i) => (
                <tr key={`${start}-${i}`}>
                  <th scope="row" className="border-b border-line/60 py-1.5 pr-3 text-left font-normal whitespace-nowrap text-ink-2">Week of {fmtShort(start)}</th>
                  {series.map((s) => (
                    <td key={s.id} className="border-b border-line/60 px-3 py-1.5 text-right text-ink-2">{s.values[i] ?? 0}</td>
                  ))}
                  <td className="border-b border-line/60 py-1.5 pl-3 text-right font-semibold text-ink">{totals[i]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}
