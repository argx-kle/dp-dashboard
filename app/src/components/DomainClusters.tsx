/* Executive "Domains" panel: cluster map by default, the domain table on request (and in print).
   The map groups domains under their area (Commercial, TechOps, R&D, G&A) and shows only domains with
   products in them. Health is the domain's verdict on its label; each bubble is a product in its stage (its
   platform stage while the register has no gate dates). */

import { useLayoutEffect, useMemo, useRef, useState } from 'react';
import ClusterMap, { clusterHeight, type ClusterGroup } from '@/components/ClusterMap';
import { useWidth } from '@/lib/useWidth';
import DomainSummaryTable from '@/components/DomainSummaryTable';
import StageMark, { PlatformMark } from '@/components/StageMark';
import { hasGates, platformStage, platformStages } from '@/lib/platform';
import { useSnapshot } from '@/lib/context';
import { useDomainFilter } from '@/lib/domainFilter';
import { ScopeTag } from '@/components/DomainFilter';
import { fmtDate, plural } from '@/lib/format';
import { href } from '@/lib/router';
import { displayAreas, hasProducts } from '@/lib/select';
import { ATTENTION, stagesShown } from '@/lib/theme';
import type { ProductRow } from '@/types/snapshot';

const DOT = (
  <svg width="12" height="12" viewBox="-6 -6 12 12" aria-hidden="true">
    <circle r={4.2} fill={ATTENTION} stroke="#001A22" strokeWidth={1.5} />
  </svg>
);

/** The platform stages present; each links to its products. */
function PlatformLegend({ products, domain }: { products: ProductRow[]; domain?: string }) {
  const s = useSnapshot();
  return (
    <ul className="m-0 flex list-none flex-wrap items-center gap-x-5 gap-y-2 p-0 text-small text-ink-2" aria-label="Platform stages">
      {platformStages(s).map((st) => {
        const n = products.filter((p) => platformStage(s, p).key === st.key).length;
        if (!n) return null;
        return (
          <li key={st.key}>
            <a href={href.products({ pstage: st.key, domain })} className="inline-flex items-center gap-1.5 text-ink-2 no-underline hover:text-ink" data-testid={`legend-count-${st.key}`} data-count={n} aria-label={`${n} ${st.label.toLowerCase()}`}>
              <PlatformMark stage={st} />
              {st.label}
              <span className="font-semibold text-ink tnum">{n}</span>
            </a>
          </li>
        );
      })}
    </ul>
  );
}

export function StageLegend({ products, domain }: { products: ProductRow[]; domain?: string }) {
  const s = useSnapshot();
  if (!hasGates(s)) return <PlatformLegend products={products} domain={domain} />;
  return (
    <ul className="m-0 flex list-none flex-wrap items-center gap-x-5 gap-y-2 p-0 text-small text-ink-2" aria-label="Lifecycle stages">
      {stagesShown(products).map((st) => {
        const n = products.filter((p) => p.lifecycle === st).length;
        return (
          <li key={st}>
            <a href={href.products({ stage: st, domain })} className="inline-flex items-center gap-1.5 text-ink-2 no-underline hover:text-ink" data-testid={`legend-count-${st}`} data-count={n} aria-label={`${n} ${st.toLowerCase()}`}>
              <StageMark stage={st} />
              {st}
              <span className="font-semibold text-ink tnum">{n}</span>
            </a>
          </li>
        );
      })}
      {products.some((p) => p.flags.length > 0) && (
        <li>
          <a href={href.products({ flagged: '1', domain })} className="inline-flex items-center gap-1.5 text-ink-2 no-underline hover:text-ink" data-testid="legend-count-attention" data-count={products.filter((p) => p.flags.length > 0).length}>
            {DOT}
            Needs attention
            <span className="font-semibold text-ink tnum">{products.filter((p) => p.flags.length > 0).length}</span>
          </a>
        </li>
      )}
    </ul>
  );
}

function Segmented({ value, onChange }: { value: 'map' | 'table'; onChange: (v: 'map' | 'table') => void }) {
  return (
    <div role="radiogroup" aria-label="Show domains as" className="no-print inline-flex rounded-full border border-line bg-bg p-0.5 text-small font-medium">
      {(['map', 'table'] as const).map((v) => (
        <button
          key={v}
          type="button"
          role="radio"
          aria-checked={value === v}
          onClick={() => onChange(v)}
          data-testid={`domains-view-${v}`}
          className={`cursor-pointer rounded-full px-3.5 py-1 transition-colors duration-150 ${value === v ? 'bg-panel-3 text-ink' : 'text-ink-3 hover:text-ink'}`}
        >
          {v === 'map' ? 'Map' : 'Table'}
        </button>
      ))}
    </div>
  );
}

const MAX_R = 36;
const MIN_R = 26;
const AREA_HEAD = 33; // an area's divider row (pt-3 plus one line of small text) and the space-y-2 gap above it
const FIT_FROM = 1024; // narrower screens stack and scroll; the map keeps its full bubble size there

/** Fit mode: the largest bubble radius (MIN_R to MAX_R) at which the whole map fits between the section's top
    and the bottom of the window, so the map reads in one screen. The section's own chrome (heading, legend) is
    measured; only the clusters scale. */
function useFitRadius(fit: boolean, areas: ClusterGroup[][]) {
  const section = useRef<HTMLElement>(null);
  const chrome = useRef<HTMLDivElement>(null);
  const legend = useRef<HTMLDivElement>(null);
  const [map, width] = useWidth<HTMLDivElement>();
  const [room, setRoom] = useState<number | null>(null);
  useLayoutEffect(() => {
    if (!fit) return;
    const measure = () => {
      const sec = section.current;
      if (!sec || window.innerWidth < FIT_FROM) return setRoom(null);
      const top = sec.getBoundingClientRect().top + window.scrollY;
      const used = (chrome.current?.offsetHeight ?? 0) + (legend.current?.offsetHeight ?? 0) + 32 + 2; // map padding, borders
      setRoom(window.innerHeight - top - 24 - used);
    };
    measure();
    const ro = new ResizeObserver(measure);
    if (chrome.current) ro.observe(chrome.current);
    if (legend.current) ro.observe(legend.current);
    window.addEventListener('resize', measure);
    return () => {
      ro.disconnect();
      window.removeEventListener('resize', measure);
    };
  }, [fit]);
  const r = useMemo(() => {
    if (!fit || room === null) return MAX_R;
    const heads = areas.length > 1 ? areas.length * AREA_HEAD : 0;
    for (let r = MAX_R; r > MIN_R; r--) {
      if (heads + areas.reduce((a, g) => a + clusterHeight(g, r, width), 0) <= room) return r;
    }
    return MIN_R;
  }, [fit, room, areas, width]);
  return { section, chrome, legend, map, r };
}

/** fit: size the bubbles so the map fits the rest of the screen (the executive overview's first screen). */
export default function DomainClusters({ fit = false }: { fit?: boolean }) {
  const s = useSnapshot();
  const [view, setView] = useState<'map' | 'table'>('map');
  const platform = !hasGates(s);
  const filtered = !!useDomainFilter().id;
  const shown = displayAreas(s, hasProducts(s));
  const group = (id: string, name: string): ClusterGroup => {
    const items = s.products.filter((p) => p.domain === id);
    return {
      id,
      label: name,
      href: href.domain(id),
      meta: plural(items.length, 'data product'),
      items,
    };
  };
  // Fit mode packs every domain into one map (no area rows), so clusters share rows and the bubbles stay larger.
  const areas = fit && shown.length > 1 ? [{ name: '', domains: shown.flatMap((a) => a.domains) }] : shown;
  const groups = useMemo(() => areas.map((a) => a.domains.map((d) => group(d.id, d.name))), [s, fit]); // eslint-disable-line react-hooks/exhaustive-deps
  const { section, chrome, legend, map, r } = useFitRadius(fit, groups);

  return (
    <section ref={section} aria-labelledby="domains-h" className="flex min-w-0 flex-col rounded-panel border border-line bg-panel print-break-avoid" data-bubble-r={r}>
      <div ref={chrome} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 px-6 pt-6">
        <h2 id="domains-h" className="text-heading font-semibold text-ink">
          {platform ? 'Products on the platform' : 'Products by domain'} <span className="ml-1 text-small font-normal text-ink-3">as of {fmtDate(s.asOfDate)}</span><ScopeTag className="ml-1 align-middle" />
        </h2>
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
          {fit && view === 'map' && <StageLegend products={s.products} />}
          <Segmented value={view} onChange={setView} />
        </div>
      </div>
      <div className={view === 'map' ? 'flex flex-1 flex-col px-6 pt-2 pb-6 print:hidden' : 'hidden'}>
        <div ref={map} className="flex-1 space-y-2" data-testid="cluster-map">
          {shown.length === 0 && <p className="py-10 text-center text-body text-ink-3">{filtered ? 'No products in this domain.' : 'No products in this quarter yet.'}</p>}
          {areas.map((a, i) => (
            <div key={a.name || 'other'} data-testid={`map-area-${a.name || 'other'}`}>
              {areas.length > 1 && (
                <div className="flex items-center gap-3 pt-3">
                  {a.name && <h3 className="text-small font-medium whitespace-nowrap text-ink-3">{a.name}</h3>}
                  <span className="h-px flex-1 bg-line" aria-hidden="true" />
                </div>
              )}
              <ClusterMap
                groups={groups[i]}
                bubbleR={r}
                ariaLabel={`${a.name || a.domains.map((d) => d.name).join(', ')} data products by domain. Each circle is a product; ${platform ? 'its ring shows how far it has got on the promotion path, a yellow dot that it is failing now' : 'its ring shows its lifecycle stage, a yellow dot that it needs attention'}.`}
                testId={`cluster-map-${a.name || 'other'}`}
              />
            </div>
          ))}
        </div>
        {!fit && (
          <div ref={legend} className="mt-auto border-t border-line pt-4">
            <StageLegend products={s.products} />
          </div>
        )}
      </div>
      <div className={view === 'table' ? 'px-3 pt-3 pb-3' : 'hidden print:block print:p-4'}>
        <DomainSummaryTable />
      </div>
    </section>
  );
}
