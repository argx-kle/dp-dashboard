/* Hover/focus preview on the hive: the picture's caption, not a report. Name, where it
   lives, its lifecycle stage, the one reason, and at most three figures. Empty figures hide. While the register
   has no gate dates: its platform stage, what is failing now, the deployments of the last 30 days per environment
   (counts, never a share), and the DPO.
   User decisions 2026-12-01: the DPO shows by name or email, the onboarding default too (labelled); a production
   deployment that never happened is not shown ("Never" was noise); GitHub data only, no NextData. */

import { useLayoutEffect, useRef, useState } from 'react';
import { motion, useReducedMotion } from 'motion/react';
import { useSnapshot } from '@/lib/context';
import { fmtShort, humanize, successLine } from '@/lib/format';
import { domainName, flagDef } from '@/lib/select';
import { ownerStatus, ownerText } from '@/components/Owner';
import { gateLabel } from '@/lib/theme';
import { PlatformLabel, StageLabel } from '@/components/StageMark';
import { envWindow, failingReasons, hasGates, platformStage } from '@/lib/platform';
import type { ProductRow } from '@/types/snapshot';

interface Props {
  product: ProductRow;
  left: string;
  top: string;
  width: number;
}

function Fact({ label, value, note }: { label: string; value: React.ReactNode; note?: React.ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-1">
      <dt className="min-w-0 text-small text-pretty text-ink-3">{label}</dt>
      <dd className="m-0 max-w-[60%] shrink-0 text-right text-body font-semibold text-ink">
        {value}
        {note && <span className="block text-small font-semibold text-sig-red">{note}</span>}
      </dd>
    </div>
  );
}

export default function ProductPreview({ product: p, left, top, width }: Props) {
  const s = useSnapshot();
  const reduced = useReducedMotion();
  const year = Number(s.asOfDate.slice(0, 4));
  const next = p.nextGate;
  const first = p.flags[0];
  const ref = useRef<HTMLDivElement>(null);
  const [shift, setShift] = useState(0);

  // Centre on the bubble, then nudge so the whole card stays inside the visible viewport
  // (below the sticky header, above the bottom edge).
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    const head = document.querySelector('header')?.getBoundingClientRect().bottom ?? 0;
    const minTop = head + 12;
    const maxBottom = window.innerHeight - 12;
    let d = 0;
    if (r.bottom > maxBottom) d = maxBottom - r.bottom;
    if (r.top + d < minTop) d = minTop - r.top;
    setShift(d);
  }, [p.urn, top, left]);

  return (
    <motion.div
      ref={ref}
      role="tooltip"
      data-testid="product-preview"
      initial={reduced ? false : { opacity: 0, y: -4 }}
      animate={{ opacity: 1, y: 0 }}
      exit={reduced ? undefined : { opacity: 0, transition: { duration: 0.1 } }}
      transition={{ duration: 0.18, ease: [0.16, 1, 0.3, 1] }}
      className="pointer-events-none absolute z-30 rounded-panel border border-line-strong bg-panel-2 p-5 shadow-[0_24px_48px_-16px_rgba(0,8,12,0.75)]"
      style={{ left, top, width, translate: `0 calc(-50% + ${shift}px)` }}
    >
      <div className="text-lead font-semibold leading-snug text-ink">{p.name}</div>
      <div className="mt-0.5 text-small text-ink-3">
        {domainName(s, p.domain)}
      </div>
      {!hasGates(s) ? (
        <PlatformFacts product={p} year={year} />
      ) : (
        <>
      {first && (
        <p className="mt-2.5 text-small text-pretty text-ink-2">
          <span className="font-semibold text-ink">{flagDef(s, first.code)?.label}</span>
          {': '}
          {humanize(first.reason, year)}
          {p.flags.length > 1 && <span className="text-ink-3"> (+{p.flags.length - 1} more)</span>}
        </p>
      )}
      <dl className="mt-3 border-t border-line pt-2">
        <Fact label="Stage" value={<StageLabel stage={p.lifecycle} className="text-body font-semibold text-ink" />} />
        {next && <Fact label="Next gate" value={`${gateLabel(next.gate)} · ${fmtShort(next.plannedDate, year)}`} note={next.overdueDays > 0 ? `${next.overdueDays} days late` : undefined} />}
        <Fact label="Days in stage" value={p.daysInStage} />
        <Fact label="DPO" value={<PreviewOwner product={p} />} />
      </dl>
        </>
      )}
    </motion.div>
  );
}

function PlatformFacts({ product: p, year }: { product: ProductRow; year: number }) {
  const s = useSnapshot();
  const failing = failingReasons(s, p);
  const g = p.github;
  return (
    <>
      {failing.length > 0 && (
        <p className="mt-2.5 text-small text-pretty text-ink-2">
          <span className="font-semibold text-ink">Failing now:</span> {failing.join(', ')}
        </p>
      )}
      <dl className="mt-3 border-t border-line pt-2">
        <Fact label="Platform stage" value={<PlatformLabel stage={platformStage(s, p)} className="text-body font-semibold text-ink" />} />
        {g?.lastProdDeploy && <Fact label="Last in production" value={fmtShort(g.lastProdDeploy, year)} />}
        <Fact label="DPO" value={<PreviewOwner product={p} />} />
      </dl>
      {g && <DeploymentsWindow product={p} />}
    </>
  );
}

/** The DPO by name, else work email, as the repository declares it. Never a GitHub login. */
function PreviewOwner({ product: p }: { product: ProductRow }) {
  const st = ownerStatus(p);
  if (st === 'declared' && p.dpo)
    return (
      <span data-testid="preview-owner" data-owner-status={st} className="break-words">
        {p.dpo}
      </span>
    );
  return (
    <span data-testid="preview-owner" data-owner-status={st} className="font-normal text-ink-3">
      {ownerText(p)}
    </span>
  );
}

/** Deployments of the last 30 days on the promotion path: one line per environment that had any, as the share that
    succeeded ("86% of 55 succeeded"), or counts below SHARE_MIN_N ("1 of 2", not "50%"). Neutral ink, no red
    (user decision 2026-12-01). */
function DeploymentsWindow({ product: p }: { product: ProductRow }) {
  const s = useSnapshot();
  const rows = envWindow(s, p);
  const days = s.delivery?.windowDays ?? 30;
  return (
    <div className="mt-2 border-t border-line pt-2" data-testid="preview-deploys">
      <div className="text-small text-ink-3">Deployments, last {days} days</div>
      {rows.length === 0 ? (
        <div className="mt-1 text-body text-ink-2">None</div>
      ) : (
        <table className="mt-1 w-full text-body tabular-nums">
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <th scope="row" className="py-0.5 pr-3 text-left font-normal text-ink-2">{r.label}</th>
                <td className="py-0.5 text-right text-ink">{successLine(r.ok, r.ok + r.failed)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
