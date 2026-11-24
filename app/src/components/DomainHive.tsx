/* Executive "Domains" panel: the hive by default, the domain table on request (and in print). One block per domain
   with products, in a fixed order (areas together); each domain shows at most EXEC_CAP cells, a larger one a sample
   in the same stage mix plus "+N more" to its domain page. The map is sized to fit one screen: in platform mode the
   first screen under the headline numbers, in gates mode one screen when scrolled to. */

import { useLayoutEffect, useRef, useState } from 'react';
import HiveMap, { HexMark } from '@/components/HiveMap';
import DomainSummaryTable from '@/components/DomainSummaryTable';
import { hasGates, platformStage, platformStages } from '@/lib/platform';
import { EXEC_CAP, gateCell, platformCell } from '@/lib/hive';
import { useSnapshot } from '@/lib/context';
import { useDomainFilter } from '@/lib/domainFilter';
import { ScopeTag } from '@/components/DomainFilter';
import { fmtDate } from '@/lib/format';
import { href } from '@/lib/router';
import { displayAreas, hasProducts } from '@/lib/select';
import { ATTENTION, stagesShown } from '@/lib/theme';
import type { ProductRow } from '@/types/snapshot';

const DOT = (
  <svg width="12" height="12" viewBox="-6 -6 12 12" aria-hidden="true">
    <circle r={4.2} fill={ATTENTION} stroke="#001A22" strokeWidth={1.5} />
  </svg>
);

const legendItem = 'inline-flex items-center gap-1.5 text-ink-2 no-underline hover:text-ink';

/** The platform stages present, each with the map's cell drawing; each links to its products. */
function PlatformLegend({ products, domain }: { products: ProductRow[]; domain?: string }) {
  const s = useSnapshot();
  return (
    <ul className="m-0 flex list-none flex-wrap items-center gap-x-5 gap-y-2 p-0 text-small text-ink-2" aria-label="Platform stages">
      {platformStages(s)
        .slice()
        .reverse()
        .map((st) => {
          const n = products.filter((p) => platformStage(s, p).key === st.key).length;
          if (!n) return null;
          return (
            <li key={st.key}>
              <a href={href.products({ pstage: st.key, domain })} className={legendItem} data-testid={`legend-count-${st.key}`} data-count={n} aria-label={`${n} ${st.label.toLowerCase()}`}>
                <HexMark st={platformCell(st)} />
                {st.label}
                <span className="font-semibold text-ink tnum">{n}</span>
              </a>
            </li>
          );
        })}
    </ul>
  );
}

/** Stage legend for the hive: one entry per stage present (most advanced first), with its cell drawing and count. */
export function StageLegend({ products, domain }: { products: ProductRow[]; domain?: string }) {
  const s = useSnapshot();
  if (!hasGates(s)) return <PlatformLegend products={products} domain={domain} />;
  const flagged = products.filter((p) => p.flags.length > 0).length;
  // Most advanced first, as the cells fill; Failed / retired stays last.
  const shown = stagesShown(products);
  const order = [...shown.filter((st) => st !== 'Failed / retired').reverse(), ...shown.filter((st) => st === 'Failed / retired')];
  return (
    <ul className="m-0 flex list-none flex-wrap items-center gap-x-5 gap-y-2 p-0 text-small text-ink-2" aria-label="Lifecycle stages">
      {order.map((st) => {
        const n = products.filter((p) => p.lifecycle === st).length;
        return (
          <li key={st}>
            <a href={href.products({ stage: st, domain })} className={legendItem} data-testid={`legend-count-${st}`} data-count={n} aria-label={`${n} ${st.toLowerCase()}`}>
              <HexMark st={gateCell(st)} />
              {st}
              <span className="font-semibold text-ink tnum">{n}</span>
            </a>
          </li>
        );
      })}
      {flagged > 0 && (
        <li>
          <a href={href.products({ flagged: '1', domain })} className={legendItem} data-testid="legend-count-attention" data-count={flagged}>
            {DOT}
            Needs attention
            <span className="font-semibold text-ink tnum">{flagged}</span>
          </a>
        </li>
      )}
    </ul>
  );
}

/** The Map / Table toggle (also on the Dependencies view: testIds `${prefix}-map`, `${prefix}-table`). */
export function Segmented({ value, onChange, label = 'Show domains as', prefix = 'domains-view' }: { value: 'map' | 'table'; onChange: (v: 'map' | 'table') => void; label?: string; prefix?: string }) {
  return (
    <div role="radiogroup" aria-label={label} className="no-print inline-flex rounded-full border border-line bg-bg p-0.5 text-small font-medium">
      {(['map', 'table'] as const).map((v) => (
        <button
          key={v}
          type="button"
          role="radio"
          aria-checked={value === v}
          onClick={() => onChange(v)}
          data-testid={`${prefix}-${v}`}
          className={`cursor-pointer rounded-full px-3.5 py-1 transition-colors duration-150 ${value === v ? 'bg-panel-3 text-ink' : 'text-ink-3 hover:text-ink'}`}
        >
          {v === 'map' ? 'Map' : 'Table'}
        </button>
      ))}
    </div>
  );
}

/** Narrower screens stack and scroll: the map keeps small cells there and grows with its content. */
const FIT_FROM = 1024;
const MAP_PAD = 8 + 24 + 2; // map area pt-2 and pb-6, panel borders
const MARGIN = 24;
/** Gates mode: the Needs attention column sits beside the hive from here (ExecView, 2xl). */
const BESIDE_FROM = 1536;

/** The height the hive may take so the whole panel fits the screen. first: the panel's own top on the first screen
    (platform mode, under the headline numbers); otherwise one screen under the sticky header (gates mode, where
    the quarter summary comes first). null below FIT_FROM. */
function useFitRoom(first: boolean) {
  const section = useRef<HTMLElement>(null);
  const chrome = useRef<HTMLDivElement>(null);
  const foot = useRef<HTMLDivElement>(null);
  const [room, setRoom] = useState<{ map: number; panel: number; beside: boolean } | null>(null);
  useLayoutEffect(() => {
    const measure = () => {
      const sec = section.current;
      if (!sec || window.innerWidth < FIT_FROM) return setRoom(null);
      const header = document.querySelector('header')?.getBoundingClientRect().height ?? 0;
      const top = first ? sec.getBoundingClientRect().top + window.scrollY : header + MARGIN;
      const panel = window.innerHeight - top - MARGIN;
      const used = (chrome.current?.offsetHeight ?? 0) + (foot.current?.offsetHeight ?? 0) + MAP_PAD;
      setRoom({ map: Math.max(120, panel - used), panel, beside: window.innerWidth >= BESIDE_FROM });
    };
    measure();
    const ro = new ResizeObserver(measure);
    if (chrome.current) ro.observe(chrome.current);
    if (foot.current) ro.observe(foot.current);
    window.addEventListener('resize', measure);
    return () => {
      ro.disconnect();
      window.removeEventListener('resize', measure);
    };
  }, [first]);
  return { section, chrome, foot, room };
}

export default function DomainHive() {
  const s = useSnapshot();
  const [view, setView] = useState<'map' | 'table'>('map');
  const platform = !hasGates(s);
  const filtered = !!useDomainFilter().id;
  const groups = displayAreas(s, hasProducts(s))
    .flatMap((a) => a.domains)
    .map((d) => ({ id: d.id, name: d.name, items: s.products.filter((p) => p.domain === d.id) }));
  const { section, chrome, foot, room } = useFitRoom(platform);
  const sampled = groups.some((g) => g.items.length > EXEC_CAP);

  return (
    <section
      ref={section}
      aria-labelledby="domains-h"
      className="flex min-w-0 flex-col rounded-panel border border-line bg-panel print-break-avoid"
      // Needs attention (gates) or the milestones (platform) beside it: the panel is one screen tall, so the column has room.
      style={room?.beside && view === 'map' ? { minHeight: room.panel } : undefined}
    >
      <div ref={chrome} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 px-6 pt-6 print:pt-3">
        <h2 id="domains-h" className="text-heading font-semibold text-ink">
          {platform ? 'Products on the platform' : 'Products by domain'} <span className="ml-1 text-small font-normal text-ink-3">as of {fmtDate(s.asOfDate)}</span>
          <ScopeTag className="ml-1 align-middle" />
        </h2>
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
          {view === 'map' && <StageLegend products={s.products} />}
          <Segmented value={view} onChange={setView} />
        </div>
      </div>
      <div className={view === 'map' ? 'flex flex-1 flex-col px-6 pt-2 pb-6 print:hidden' : 'hidden'}>
        <div data-testid="cluster-map" className="flex-1" data-room={room ? Math.round(room.map) : undefined}>
          {groups.length === 0 ? (
            <p className="py-10 text-center text-body text-ink-3">{filtered ? 'No products in this domain.' : 'No products in this quarter yet.'}</p>
          ) : (
            <HiveMap
              groups={groups}
              cap={EXEC_CAP}
              height={room?.map}
              Rmax={52}
              testId="hive-map"
              ariaLabel={`Data products by domain. Each hexagon is a product; how full it is shows ${platform ? 'how far it has got on the promotion path' : 'its lifecycle stage, a yellow dot that it needs attention'}.`}
            />
          )}
        </div>
        <div ref={foot}>
          {sampled && (
            <p className="mt-3 text-small text-ink-3" data-testid="hive-sample-note">
              A domain with more than {EXEC_CAP} products shows {EXEC_CAP - 1} of them in the same stage mix; "+N more" opens the domain. The counts above each domain include all products.
            </p>
          )}
        </div>
      </div>
      <div className={view === 'table' ? 'px-3 pt-3 pb-3' : 'hidden print:block print:px-3 print:pt-1 print:pb-2'}>
        <DomainSummaryTable />
      </div>
    </section>
  );
}
