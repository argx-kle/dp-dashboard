/* Needs attention: flagged products, most severe first, each with its flag, reason, stage and owner.
   On a wide screen the list fills the height of the panel beside it (map or table) and shows as many whole items
   as fit; a footer names the rest. No inner scroll. Hovering an item lights the product on the hive. */

import { useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import StageMark, { PlatformMark } from '@/components/StageMark';
import { pathMilestones, platformStage, platformStages } from '@/lib/platform';
import { AlertIcon, ArrowRightIcon, FLAG_ICONS } from '@/components/Icons';
import { useSnapshot } from '@/lib/context';
import { ScopeTag } from '@/components/DomainFilter';
import { useFocusTarget } from '@/lib/focus';
import { href } from '@/lib/router';
import { fmtShort, humanize, plural, quarterLabel } from '@/lib/format';
import { domainName, flaggedProducts, flagDef } from '@/lib/select';
import { ownerText } from '@/components/Owner';
import { flagColor, stageText } from '@/lib/theme';
import type { ProductRow } from '@/types/snapshot';

/** Items shown when the list does not sit beside a panel (narrow screens). */
export const STACKED_ITEMS = 6;
/** Where the list sits beside its panel: from 1280px (xl), or from 1536px (2xl) beside the executive hive, which
    needs the full width below that to fit one screen (roadmap 1.5). */
export type WideFrom = 'xl' | '2xl';
const WIDE: Record<WideFrom, string> = { xl: '(min-width: 1280px)', '2xl': '(min-width: 1536px)' };
const BESIDE: Record<WideFrom, string> = { xl: 'xl:absolute xl:inset-0', '2xl': '2xl:absolute 2xl:inset-0' };

function useWide(from: WideFrom = 'xl'): boolean {
  const [wide, setWide] = useState(() => typeof window !== 'undefined' && !!window.matchMedia?.(WIDE[from]).matches);
  useLayoutEffect(() => {
    const mq = window.matchMedia?.(WIDE[from]);
    if (!mq) return;
    const on = () => setWide(mq.matches);
    on();
    mq.addEventListener('change', on);
    return () => mq.removeEventListener('change', on);
  }, [from]);
  return wide;
}

/** How many whole items fit in the section, leaving room for the footer when some do not. */
function useFit(count: number, wide: boolean) {
  const section = useRef<HTMLElement>(null);
  const head = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const [fit, setFit] = useState(Math.min(count, STACKED_ITEMS));
  useLayoutEffect(() => {
    if (!wide) {
      setFit(Math.min(count, STACKED_ITEMS));
      return;
    }
    const measure = () => {
      const sec = section.current;
      const ul = list.current;
      if (!sec || !ul) return;
      const heights = Array.from(ul.children).map((li) => (li as HTMLElement).offsetHeight);
      const avail = sec.clientHeight - (head.current?.offsetHeight ?? 0);
      if (heights.reduce((a, h) => a + h, 0) <= avail) return setFit(count);
      const room = avail - 76; // the footer naming the rest
      let used = 0;
      let n = 0;
      for (const h of heights) {
        if (used + h > room) break;
        used += h;
        n++;
      }
      setFit(Math.max(1, n));
    };
    measure();
    const ro = new ResizeObserver(measure);
    if (section.current) ro.observe(section.current);
    return () => ro.disconnect();
  }, [count, wide]);
  return { section, head, list, fit };
}

/** The column frame: on a wide screen it takes the height of its grid row, never sets it. */
/** `own`: the list is scoped by the page's own domain (a deep dive), not by the global filter, so it carries no
    scope tag: under another filter the tag would name the wrong domain (1.2). */
function Frame({ sectionRef, headRef, title, count, testId, children, from = 'xl', own = false }: { sectionRef: React.RefObject<HTMLElement | null>; headRef: React.RefObject<HTMLDivElement | null>; title: string; count: ReactNode; testId?: string; children: ReactNode; from?: WideFrom; own?: boolean }) {
  return (
    <div className="relative min-w-0">
      <section ref={sectionRef} aria-labelledby={`${testId}-h`} className={`flex flex-col overflow-hidden rounded-panel border border-line bg-panel print-break-avoid ${BESIDE[from]}`} data-testid={testId}>
        <div ref={headRef} className="flex items-baseline justify-between gap-3 px-6 pt-6 pb-3">
          <h2 id={`${testId}-h`} className="text-heading font-semibold text-ink">
            {title}
            {!own && <ScopeTag delivery={testId === 'milestones'} className="ml-1 align-middle" />}
          </h2>
          <span className="shrink-0 whitespace-nowrap">{count}</span>
        </div>
        {children}
      </section>
    </div>
  );
}

function Item({ urn, icon, children, hidden }: { urn: string; icon: ReactNode; children: ReactNode; hidden: boolean }) {
  const { focus, setFocus } = useFocusTarget();
  return (
    <li
      className={`border-t border-line/60 ${hidden ? 'invisible' : ''}`}
      aria-hidden={hidden || undefined}
      onPointerEnter={() => setFocus(urn)}
      onPointerLeave={() => setFocus(null)}
      onFocus={() => setFocus(urn)}
      onBlur={() => setFocus(null)}
      data-urn={urn}
    >
      <div className={`grid grid-cols-[18px_minmax(0,1fr)] gap-x-3 px-6 py-3 transition-colors duration-150 ${focus === urn ? 'bg-panel-3' : 'hover:bg-panel-2'}`}>
        <span className="pt-[3px]">{icon}</span>
        <div className="min-w-0">{children}</div>
      </div>
    </li>
  );
}

export default function AttentionList({ domain, from = 'xl' }: { domain?: string; from?: WideFrom }) {
  const s = useSnapshot();
  const wide = useWide(from);
  const all = flaggedProducts(s, domain);
  const { section, head, list, fit } = useFit(all.length, wide);
  const items = wide ? all : all.slice(0, fit);
  const rest = all.slice(fit);
  const year = Number(s.asOfDate.slice(0, 4));

  return (
    <Frame
      sectionRef={section}
      headRef={head}
      title="Needs attention"
      testId="attention"
      from={from}
      own={!!domain}
      count={
        <span className="text-small text-ink-3 tnum" data-testid="needs-attention-count">
          {plural(all.length, 'product')}
        </span>
      }
    >
      {all.length === 0 ? (
        <p className="px-6 pb-6 text-body text-ink-3">Nothing flagged this week.</p>
      ) : (
        <>
          <ul ref={list} className="m-0 min-h-0 flex-1 list-none overflow-hidden p-0" aria-label="Products needing attention">
            {items.map((p: ProductRow, i) => {
              const first = p.flags[0];
              const def = flagDef(s, first.code);
              const Icon = FLAG_ICONS[first.code] ?? AlertIcon;
              return (
                <Item key={p.urn} urn={p.urn} hidden={i >= fit} icon={<Icon width={16} height={16} style={{ color: flagColor(def?.signal) }} aria-hidden="true" />}>
                  <a href={href.product(p.urn)} className="block truncate text-body font-semibold text-ink no-underline hover:underline" data-testid={i < fit ? 'needs-attention-item' : undefined} tabIndex={i < fit ? undefined : -1}>
                    {p.name}
                  </a>
                  <p className="mt-0.5 text-small text-pretty text-ink-2">
                    <span className="font-semibold text-ink">{def?.label}</span> {humanize(first.reason, year)}
                    {p.flags.length > 1 && <span className="text-ink-3"> +{p.flags.length - 1} more</span>}
                  </p>
                  <p className="mt-0.5 text-small text-ink-3">
                    <strong className="font-semibold" style={{ color: stageText(p.lifecycle) }}>
                      {p.lifecycle}
                    </strong>{' '}
                    · {domainName(s, p.domain)} · {ownerText(p)}
                  </p>
                </Item>
              );
            })}
          </ul>
          {rest.length > 0 && (
            <a
              href={href.products({ flagged: '1', domain })}
              className="flex shrink-0 items-center justify-between gap-3 border-t border-line px-6 py-3.5 text-small text-ink-2 no-underline transition-colors hover:bg-panel-2 hover:text-ink"
              data-testid="needs-attention-more"
              data-count={rest.length}
            >
              <span className="line-clamp-2 text-pretty">
                <span className="font-semibold text-ink">{rest.length} more:</span> {rest.map((p) => p.name).join(', ')}
              </span>
              <ArrowRightIcon width={14} height={14} className="shrink-0" />
            </a>
          )}
        </>
      )}
    </Frame>
  );
}

/** For a closed quarter, in place of the attention list: what went live in it, newest first. Flags are only
    known for the current week, so a past quarter shows its deliveries instead. */
export function DeliveredList({ from = 'xl' }: { from?: WideFrom }) {
  const s = useSnapshot();
  const wide = useWide(from);
  const urns = new Set(s.metrics.find((m) => m.id === 'certified_qtd' && m.scope === 'org')?.urns ?? []);
  const all = s.products.filter((p) => urns.has(p.urn)).sort((a, b) => (b.firstG4Date ?? '').localeCompare(a.firstG4Date ?? ''));
  const { section, head, list, fit } = useFit(all.length, wide);
  const items = wide ? all : all.slice(0, fit);
  const rest = all.slice(fit);
  const year = Number(s.asOfDate.slice(0, 4));
  return (
    <Frame sectionRef={section} headRef={head} title={`Went live in ${quarterLabel(s.quarter)}`} testId="delivered-list" from={from} count={<span className="text-small text-ink-3 tnum">{plural(all.length, 'product')}</span>}>
      {all.length === 0 ? (
        <p className="px-6 pb-6 text-body text-ink-3">Nothing went live this quarter.</p>
      ) : (
        <>
          <ul ref={list} className="m-0 min-h-0 flex-1 list-none overflow-hidden p-0">
            {items.map((p, i) => (
              <Item key={p.urn} urn={p.urn} hidden={i >= fit} icon={<StageMark stage="Live" size={16} />}>
                <a href={href.product(p.urn)} className="block truncate text-body font-semibold text-ink no-underline hover:underline" data-testid={i < fit ? 'delivered-item' : undefined} tabIndex={i < fit ? undefined : -1}>
                  {p.name}
                </a>
                <p className="mt-0.5 text-small text-ink-3">
                  Live {fmtShort(p.firstG4Date, year)} · {domainName(s, p.domain)}
                </p>
              </Item>
            ))}
          </ul>
          {rest.length > 0 && (
            <a href={href.products({ metric: 'certified_qtd', scope: 'org' })} className="flex shrink-0 items-center justify-between gap-3 border-t border-line px-6 py-3.5 text-small text-ink-2 no-underline hover:bg-panel-2 hover:text-ink">
              <span className="line-clamp-2">
                <span className="font-semibold text-ink">{rest.length} more:</span> {rest.map((p) => p.name).join(', ')}
              </span>
              <ArrowRightIcon width={14} height={14} className="shrink-0" />
            </a>
          )}
        </>
      )}
    </Frame>
  );
}

/** Beside the platform map: repositories that got further along the promotion path, newest first (their first
    success in validation or production). With none yet, the products closest to production instead. */
export function MilestonesList({ domain, from = 'xl' }: { domain?: string; from?: WideFrom }) {
  const s = useSnapshot();
  const wide = useWide(from);
  const all = pathMilestones(s, domain);
  const path = platformStages(s).filter((st) => st.step > 0);
  const nextToLast = path.at(-2);
  const closest = all.length ? [] : s.products.filter((p) => (!domain || p.domain === domain) && nextToLast && platformStage(s, p).key === nextToLast.key);
  const count = all.length || closest.length;
  const { section, head, list, fit } = useFit(count, wide);
  const year = Number(s.asOfDate.slice(0, 4));
  const title = all.length || !closest.length ? 'Recent milestones' : 'Closest to production';
  return (
    <Frame
      sectionRef={section}
      headRef={head}
      title={title}
      from={from}
      own={!!domain}
      testId="milestones"
      count={<span className="text-small text-ink-3 tnum" data-testid="milestones-count">{all.length ? plural(all.length, 'milestone') : plural(closest.length, 'product')}</span>}
    >
      {count === 0 ? (
        <p className="px-6 pb-6 text-body text-ink-3">No repository has reached validation yet.</p>
      ) : (
        <ul ref={list} className="m-0 min-h-0 flex-1 list-none overflow-hidden p-0" aria-label={title}>
          {all.length
            ? (wide ? all : all.slice(0, fit)).map((m, i) => (
                <Item key={`${m.repo}-${m.env}`} urn={m.product?.urn ?? m.repo} hidden={i >= fit} icon={<PlatformMark stage={m.stage} size={16} />}>
                  {m.product ? (
                    <a href={href.product(m.product.urn)} className="block truncate text-body font-semibold text-ink no-underline hover:underline" data-testid={i < fit ? 'milestone-item' : undefined} tabIndex={i < fit ? undefined : -1}>
                      {m.product.name}
                    </a>
                  ) : (
                    <span className="block truncate text-body font-semibold text-ink" data-testid={i < fit ? 'milestone-item' : undefined}>{m.repo}</span>
                  )}
                  <p className="mt-0.5 text-small text-ink-2">
                    First in <span className="font-semibold" style={{ color: m.stage.color }}>{m.stage.label}</span> on {fmtShort(m.at, year)}
                  </p>
                  <p className="mt-0.5 text-small text-ink-3">{m.product ? domainName(s, m.product.domain) : 'Not in the register'}</p>
                </Item>
              ))
            : (wide ? closest : closest.slice(0, fit)).map((p, i) => {
                const st = platformStage(s, p);
                return (
                  <Item key={p.urn} urn={p.urn} hidden={i >= fit} icon={<PlatformMark stage={st} size={16} />}>
                    <a href={href.product(p.urn)} className="block truncate text-body font-semibold text-ink no-underline hover:underline" data-testid={i < fit ? 'milestone-item' : undefined} tabIndex={i < fit ? undefined : -1}>
                      {p.name}
                    </a>
                    <p className="mt-0.5 text-small text-ink-3">{st.label} · {domainName(s, p.domain)}</p>
                  </Item>
                );
              })}
        </ul>
      )}
      {count > fit && (
        <a href={href.delivery()} className="flex shrink-0 items-center justify-between gap-3 border-t border-line px-6 py-3.5 text-small text-ink-2 no-underline transition-colors hover:bg-panel-2 hover:text-ink" data-testid="milestones-more" data-count={count - fit}>
          <span>
            <span className="font-semibold text-ink">{count - fit} more</span> on the Delivery page
          </span>
          <ArrowRightIcon width={14} height={14} className="shrink-0" />
        </a>
      )}
    </Frame>
  );
}
