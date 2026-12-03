/* #/delivery  Every data product repository in the GitHub extract and how it deploys, whether or not it is in
   the register (snapshot.delivery). Its own address, reached from the Domains tab and the footer (roadmap 1.2).
   Progress first: teams, deployments and repositories not in the register (on the platform, validation and
   production are the Executive tab's headline numbers), the promotion path dev → validation → production, technical
   readiness, momentum (onboarding and milestones), twelve weeks of deployments, teams and every repository.
   Deployment reliability (failure rate, failing now, production commits that skipped validation, recovery time)
   is folded away at the end. #/delivery?env=iac-apply-p lists the repositories
   that reached that environment; ?all=1 adds the tooling, template and test repositories that are not counted. */

import { useMemo, useState } from 'react';
import { ArrowUpRightIcon } from '@/components/Icons';
import SourceLabel from '@/components/SourceLabel';
import { TechnicalReadiness } from '@/components/StatStrip';
import ScrollTable from '@/components/ScrollTable';
import { ScopeTag } from '@/components/DomainFilter';
import StepWeekChart, { StepLegend, deliveryStepWeeks, stepWords } from '@/components/StepWeekChart';
import { useSnapshot } from '@/lib/context';
import { useDomainFilter } from '@/lib/domainFilter';
import { isUnknownDomain } from '@/lib/select';
import { fmtDateTimeZone, fmtShort, fmtValue, plural, successShare } from '@/lib/format';
import { href } from '@/lib/router';
import { C, SIGNALS } from '@/lib/theme';
import { useWidth } from '@/lib/useWidth';
import type { Delivery, DeliveryRepo, DeliveryWeek, Snapshot } from '@/types/snapshot';
import { CONFIDENTIALITY, TYPE, classCounts, classDefinition, classKind, classLabel, matchesClass } from '@/lib/classification';

/* Successful deployments fill the bars; the rest (failed or still running) is a quiet neutral, not an alarm.
   Production successes are a labelled marker above the bar, never a third fill. Red is kept for the
   reliability detail at the end of the page. */
const OK = C.data2;
const OTHER = C.lineStrong;
const FAILED = SIGNALS.red.color;
const PROD = SIGNALS.green.color;
const DAY = 86_400_000;

const daysBetween = (from: string, to: string) => Math.round((Date.parse(to) - Date.parse(from)) / DAY);
const prodEnv = (d: Delivery) => d.envs.find((e) => e.prod)?.id;
const envName = (d: Delivery, id: string) => d.envs.find((e) => e.id === id)?.label ?? id;

/** Hours as the reader thinks of them: minutes under an hour, days from two days. */
export function fmtHours(h: number | undefined): string {
  if (h === undefined) return '–';
  if (h < 1) return `${Math.max(1, Math.round(h * 60))} min`;
  if (h < 48) return `${Math.round(h * 10) / 10} h`;
  return `${Math.round(h / 24)} days`;
}

function Tile({ title, value, caption, link, testId }: { title: string; value: string; caption: string; link?: string; testId: string }) {
  return (
    <div className="flex min-w-0 flex-col gap-2 bg-panel p-6" data-testid={testId}>
      <h3 className="text-small font-medium text-ink-2">{title}</h3>
      {link ? (
        <a href={link} className="text-figure font-semibold text-ink no-underline hover:text-clear tnum">{value}</a>
      ) : (
        <span className="text-figure font-semibold text-ink tnum">{value}</span>
      )}
      <span className="text-small text-ink-3 tnum">{caption}</span>
    </div>
  );
}

const pathEnvs = (d: Delivery) => d.envs.filter((e) => e.path);

/** Who the window's deployments came from, in words that keep one total (user feedback 2026-12-01: "94 of 96" beside
    "96" read as two different totals). */
export function deployedCaption(succeeded: number, total: number, days: number): string {
  if (succeeded >= total) return `by all ${total} data products`;
  const idle = total - succeeded;
  return `by ${succeeded} data products; ${idle} had no successful deployment in ${days} days`;
}

/* The Delivery page's own figures (roadmap 1.2): on the platform, reached validation and in production are the
   Executive tab's headline numbers (KeyMetrics) and the promotion path below, so they are not repeated here. */
function Headline({ d, listed }: { d: Delivery; listed: boolean }) {
  const t = d.totals;
  const shipping = d.teams.filter((tm) => tm.reachedProd > 0).length;
  return (
    <div className="grid gap-px border-t border-line bg-line sm:grid-cols-3">
      <Tile testId="del-teams" title="Teams building" value={String(d.teams.length)} caption={`${shipping} with a product in production`} />
      <Tile testId="del-deploys" title={`Successful deployments, ${d.windowDays} days`} value={fmtValue(t.succeeded30d, 'count')} caption={deployedCaption(d.repos.filter((r) => !r.excluded && r.deploys30d > r.failed30d).length, t.repos, d.windowDays)} />
      {listed ? (
        <Tile testId="del-not-in-register-count" title="Not in the register" value={String(t.notInRegister)} caption={`of ${t.repos} repositories have no register product`} />
      ) : (
        <Tile testId="del-prod-count" title="In production" value={String(t.reachedProd)} caption={`of ${t.repos} data products have reached production`} />
      )}
    </div>
  );
}

/* Promotion path: repositories with at least one successful deployment in each environment. */
function Funnel({ d }: { d: Delivery }) {
  const path = d.envs.filter((e) => e.path);
  return (
    <div className="border-t border-line px-6 py-5" data-testid="del-funnel">
      <h3 className="text-small font-medium text-ink-2">Promotion path: data products that have reached each step (a successful deployment there, at any time)</h3>
      <ol className="m-0 mt-3 list-none space-y-2 p-0">
        {path.map((e) => (
          <li key={e.id}>
            <a href={href.delivery({ env: e.id })} className="group grid grid-cols-[96px_minmax(0,1fr)_88px] items-center gap-3 text-body no-underline" data-testid={`del-funnel-${e.id}`} data-count={e.repos}>
              <span className="text-ink-2 group-hover:text-ink">{e.label}</span>
              <span className="h-3 rounded-[4px] bg-track">
                <span className="block h-3 rounded-[4px]" style={{ width: `${d.totals.repos ? (e.repos / d.totals.repos) * 100 : 0}%`, minWidth: e.repos ? 4 : 0, background: e.prod ? PROD : OK }} />
              </span>
              <span className="text-right text-ink tnum">
                <span className="font-semibold">{e.repos}</span> <span className="text-small text-ink-3">of {d.totals.repos}</span>
              </span>
            </a>
          </li>
        ))}
      </ol>
    </div>
  );
}

/* One of the overview's three headline numbers: the figure, its share of every repository as a bar, a caption. */
function KeyTile({ title, value, of, caption, color, link, testId }: { title: string; value: number; of: number; caption: string; color: string; link?: string; testId: string }) {
  const body = (
    <>
      <span className="flex items-center justify-between gap-3">
        <span className="text-small font-medium text-ink-2">{title}</span>
        <SourceLabel source="github" />
      </span>
      <span className="flex items-baseline gap-2">
        <span className="text-figure leading-none font-semibold text-ink tnum">{value}</span>
        <span className="truncate text-small text-ink-3 tnum">{caption}</span>
      </span>
      <span className="h-1.5 rounded-full bg-track" aria-hidden="true">
        <span className="block h-1.5 rounded-full" style={{ width: `${of ? (value / of) * 100 : 0}%`, minWidth: value ? 4 : 0, background: color }} />
      </span>
    </>
  );
  const cls = 'flex min-w-0 flex-col gap-2.5 bg-panel px-6 py-4 print:py-2.5';
  return link ? (
    <a href={link} className={`${cls} no-underline hover:bg-panel-2`} data-testid={testId} data-count={value}>{body}</a>
  ) : (
    <div className={cls} data-testid={testId} data-count={value}>{body}</div>
  );
}

/** The executive overview's top line: on the platform, reached validation, in production, each against every
    repository. Teams, deployments and the full promotion path are on the Delivery view. */
export function KeyMetrics() {
  const s = useSnapshot();
  const filtered = !!useDomainFilter().id;
  const d = s.delivery;
  if (!d) return null;
  const t = d.totals;
  const prod = prodEnv(d);
  const path = pathEnvs(d);
  const validation = path.length > 2 ? path[path.length - 2] : undefined;
  const month = d.weekly.slice(-4).reduce((a, w) => a + w.firstDeploys, 0);
  return (
    <section aria-label="Headline numbers" className="overflow-hidden rounded-panel border border-line bg-panel print-break-avoid" data-testid="key-metrics">
      <ScopeTag delivery className="mx-6 mt-3" />
      <div className={`grid gap-px bg-line md:grid-cols-3 ${filtered ? 'mt-3 border-t border-line' : ''}`}>
        {/* Every data product (a counted GitHub repository), not "deployed at least once": a failed first deployment counted
            there while the map called the product "Not deployed yet" (review 2026-12-01). */}
        <KeyTile testId="key-onboarded" title="Data products" value={t.repos} of={t.repos} caption={`+${month} new in the last 4 weeks`} color={C.data1} link={href.delivery()} />
        {validation && (
          <KeyTile testId="key-validation" title={`Reached ${validation.label.toLowerCase()}`} value={validation.repos} of={t.repos} caption={`of ${t.repos}`} color={OK} link={href.delivery({ env: validation.id })} />
        )}
        <KeyTile
          testId="key-prod"
          title="In production"
          value={t.reachedProd}
          of={t.repos}
          caption={`of ${t.repos}`}
          color={PROD}
          link={prod ? href.delivery({ env: prod }) : undefined}
        />
      </div>
    </section>
  );
}

/** The Delivery page's head: teams, deployments, repositories not in the register, and the promotion path. */
export function DeliverySummary({ link = false }: { link?: boolean }) {
  const s = useSnapshot();
  const d = s.delivery;
  if (!d) return null;
  // A register lists the products; with GitHub as the list (item 1.11) every repository has one, so nothing is "not in the register".
  const listed = !s.sources.some((x) => x.name === 'Products' && x.file.startsWith('github/'));
  return (
    <section aria-labelledby="delivery-h" className="overflow-hidden rounded-panel border border-line bg-panel print-break-avoid" data-testid="delivery-summary">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 px-6 pt-6 pb-4">
        <h2 id="delivery-h" className="flex items-center gap-2 text-heading font-semibold text-ink">
          Delivery <SourceLabel source="github" /><ScopeTag delivery />
        </h2>
        <p className="text-small text-ink-3">
          {d.totals.repos} data products (repositories in {d.org ?? 'GitHub'}){listed ? `, ${d.totals.notInRegister} not in the register` : ''} · fetched {fmtDateTimeZone(d.fetchedAt)}
          {link && (
            <>
              {' · '}
              <a href={href.delivery()} data-testid="delivery-open">Every data product</a>
            </>
          )}
        </p>
      </div>
      <Headline d={d} listed={listed} />
      <Funnel d={d} />
    </section>
  );
}

/* Weeks built before 2026-11-23 only: deployments per week, stacked succeeded / failed, production successes marked
   above the bar. */
function WeeklyChart({ weeks, scope }: { weeks: DeliveryWeek[]; scope: string }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const H = 220;
  const PAD = { top: 28, right: 8, bottom: 32, left: 40 };
  const max = Math.max(1, ...weeks.map((w) => w.deploys));
  const step = Math.pow(10, Math.floor(Math.log10(max)));
  const top = Math.ceil(max / step) * step;
  const ticks = [0, top / 2, top];
  const plotW = width - PAD.left - PAD.right;
  const slot = plotW / weeks.length;
  const bar = Math.min(40, slot * 0.6);
  const y = (v: number) => PAD.top + (H - PAD.top - PAD.bottom) * (1 - v / top);
  const w = hover === null ? null : weeks[hover];
  return (
    <div ref={ref} className="relative">
      <svg width={width} height={H} viewBox={`0 0 ${width} ${H}`} className="block" role="group" aria-label={`Deployments per week in ${scope}, successful and other`}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={PAD.left} x2={width - PAD.right} y1={y(t)} y2={y(t)} stroke={C.line} />
            <text x={PAD.left - 8} y={y(t) + 4} textAnchor="end" fontSize="12" fill={C.ink3}>{t}</text>
          </g>
        ))}
        {weeks.map((wk, i) => {
          const x = PAD.left + slot * i + (slot - bar) / 2;
          const ok = wk.succeeded;
          const other = wk.deploys - wk.succeeded;
          const gap = ok && other ? 2 : 0;
          return (
            <g
              key={wk.week}
              tabIndex={0}
              role="img"
              aria-label={`Week of ${fmtShort(wk.start)}: ${wk.succeeded} successful deployments of ${wk.deploys}, ${wk.prodSuccess} successful in production`}
              onMouseEnter={() => setHover(i)}
              onMouseLeave={() => setHover(null)}
              onFocus={() => setHover(i)}
              onBlur={() => setHover(null)}
              className="outline-none"
              data-testid="del-week"
            >
              <rect x={PAD.left + slot * i} y={PAD.top} width={slot} height={H - PAD.top - PAD.bottom} fill={hover === i ? C.panel2 : 'transparent'} />
              {ok > 0 && <rect x={x} y={y(ok)} width={bar} height={y(0) - y(ok)} rx={4} fill={OK} />}
              {other > 0 && <rect x={x} y={y(wk.deploys)} width={bar} height={y(ok) - y(wk.deploys) - gap} rx={4} fill={OTHER} />}
              {wk.prodSuccess > 0 && (
                <>
                  <circle cx={x + bar / 2} cy={y(wk.deploys) - 12} r={4} fill={PROD} stroke={C.panel} strokeWidth={2} />
                  <text x={x + bar / 2 + 8} y={y(wk.deploys) - 8} fontSize="12" fill={C.ink2}>{wk.prodSuccess}</text>
                </>
              )}
              <text x={PAD.left + slot * i + slot / 2} y={H - 10} textAnchor="middle" fontSize="12" fill={C.ink3}>{(i % 2 === weeks.length % 2 || slot > 64) && fmtShort(wk.start)}</text>
            </g>
          );
        })}
      </svg>
      {w && hover !== null && (
        <div role="tooltip" className="pointer-events-none absolute z-20 w-56 rounded-control border border-line-strong bg-panel-2 p-4 shadow-[0_16px_32px_-12px_rgba(0,8,12,0.7)]" style={{ left: Math.min(Math.max(0, PAD.left + slot * hover + slot / 2 - 112), width - 224), top: 0 }}>
          <p className="text-small font-semibold text-ink">Week of {fmtShort(w.start)}</p>
          <p className="mt-1 text-small text-ink-2 tnum">{w.succeeded} successful of {w.deploys} deployments</p>
          <p className="text-small text-ink-2 tnum">{w.prodSuccess} successful in production</p>
        </div>
      )}
    </div>
  );
}

/** Which repositories a delivery figure counts: all of them, or, under the domain filter (with a domain split), the
    domain's. */
function useRepoScope(): string {
  const { id, name, split, full } = useDomainFilter();
  if (!id || !split) return 'all data products';
  const d = full.domains.find((x) => x.id === id);
  return d && isUnknownDomain(d) ? 'data products with no domain assigned' : `${name} data products`;
}

/* Successful deployments per week, by step of the promotion path (1.4b). A week built before 2026-11-23 has no
   split: the earlier chart of every deployment with any result stays, with a note. */
function Weekly({ d }: { d: Delivery }) {
  const scope = useRepoScope();
  const Scope = scope.charAt(0).toUpperCase() + scope.slice(1);
  const steps = deliveryStepWeeks(d);
  if (!steps) return <WeeklyAnyResult d={d} scope={scope} />;
  return (
    <section aria-labelledby="del-weekly-h" className="rounded-panel border border-line bg-panel p-6 print-break-avoid" data-testid="del-weekly" data-split="step">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
        <div>
          <h2 id="del-weekly-h" className="text-heading font-semibold text-ink">Successful deployments per week<ScopeTag delivery className="ml-1 align-middle" /></h2>
          <p className="mt-1 text-small text-ink-3" data-testid="del-weekly-scope">{Scope}; {stepWords(steps)}; failed and running deployments not counted.</p>
        </div>
        <StepLegend data={steps} testId="del-weekly" />
      </div>
      <div className="mt-4">
        <StepWeekChart data={steps} scope={scope} testId="del-weekly-chart" />
      </div>
    </section>
  );
}

function WeeklyAnyResult({ d, scope }: { d: Delivery; scope: string }) {
  const Scope = scope.charAt(0).toUpperCase() + scope.slice(1);
  return (
    <section aria-labelledby="del-weekly-h" className="rounded-panel border border-line bg-panel p-6" data-testid="del-weekly">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
        <div>
          <h2 id="del-weekly-h" className="text-heading font-semibold text-ink">Deployments per week<ScopeTag delivery className="ml-1 align-middle" /></h2>
          <p className="mt-1 text-small text-ink-3" data-testid="del-weekly-scope">{Scope}, all environments, any result.</p>
          <p className="mt-1 text-small text-ink-3" data-testid="del-weekly-note">Split by step is not available for this week.</p>
        </div>
        <ul className="m-0 flex list-none flex-wrap gap-4 p-0 text-small text-ink-2">
          <li className="inline-flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-[3px]" style={{ background: OK }} />Successful</li>
          <li className="inline-flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-[3px]" style={{ background: OTHER }} />Failed or still running</li>
          <li className="inline-flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full" style={{ background: PROD }} />Successful in production (number)</li>
        </ul>
      </div>
      <div className="mt-4">
        <WeeklyChart weeks={d.weekly} scope={scope} />
      </div>
      <div className="sr-only">
        <table>
          <caption>Deployments per week, {scope}</caption>
          <thead><tr><th>Week</th><th>Deployments</th><th>Successful</th><th>Successful in production</th></tr></thead>
          <tbody>{d.weekly.map((w) => <tr key={w.week}><td>Week of {fmtShort(w.start)}</td><td>{w.deploys}</td><td>{w.succeeded}</td><td>{w.prodSuccess}</td></tr>)}</tbody>
        </table>
      </div>
    </section>
  );
}

const TH = 'border-b border-line bg-panel-2 px-3 py-3 text-left text-small font-medium whitespace-nowrap text-ink-2 first:pl-5 last:pr-5';
const TD = 'border-b border-line px-3 py-3 align-middle first:pl-5 last:pr-5';

function Teams({ d }: { d: Delivery }) {
  return (
    <section aria-labelledby="del-teams-h" className="overflow-hidden rounded-panel border border-line bg-panel" data-testid="del-teams">
      <h2 id="del-teams-h" className="px-6 pt-6 pb-4 text-heading font-semibold text-ink">By team<ScopeTag delivery className="ml-1 align-middle" /></h2>
      <div className="overflow-x-auto">
        <table className="w-full border-separate border-spacing-0 text-body">
          <thead>
            <tr>
              <th scope="col" className={TH}>Team</th>
              <th scope="col" className={`${TH} text-right`}>Data products</th>
              {pathEnvs(d).slice(1).map((e) => (
                <th key={e.id} scope="col" className={`${TH} text-right`}>Reached {e.label.toLowerCase()}</th>
              ))}
              <th scope="col" className={`${TH} text-right`}>Successful deployments, {d.windowDays} days</th>
            </tr>
          </thead>
          <tbody>
            {d.teams.map((t) => (
              <tr key={t.team} className="hover:bg-panel-2">
                <td className={TD}>
                  <a href={href.delivery({ team: t.team })} className="font-semibold text-ink no-underline hover:text-clear hover:underline">{t.label}</a>
                  {t.label !== t.team && <span className="ml-2 text-small text-ink-3">{t.team}</span>}
                </td>
                <td className={`${TD} text-right tnum`}>{t.repos}</td>
                {pathEnvs(d).slice(1).map((e) => (
                  <td key={e.id} className={`${TD} text-right tnum ${t.reached[e.id] ? 'text-ink' : 'text-ink-3'}`}>{t.reached[e.id] ?? 0}</td>
                ))}
                <td className={`${TD} text-right tnum`}>{t.succeeded30d}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

/** One dot per step of the promotion path: filled when it succeeded there, ringed in red when it only failed. */
export function EnvLadder({ repo, d }: { repo: DeliveryRepo; d: Delivery }) {
  const by = new Map(repo.envs.map((e) => [e.env, e]));
  // relative: the sr-only labels are absolute and would otherwise escape the table's scroll viewport.
  return (
    <span className="relative inline-flex items-center gap-1.5">
      {d.envs
        .filter((e) => e.path)
        .map((e) => {
          const r = by.get(e.id);
          const state = r?.lastSuccess ? `last success ${fmtShort(r.lastSuccess)}` : r ? 'deployed, never succeeded' : 'never deployed';
          const fill = r?.lastSuccess ? (e.prod ? PROD : OK) : 'transparent';
          const stroke = r?.lastSuccess ? fill : r ? FAILED : C.lineStrong;
          return (
            <span key={e.id} title={`${e.label}: ${state}`} className="inline-flex items-center gap-1">
              <svg width="12" height="12" aria-hidden="true">
                <circle cx="6" cy="6" r="4.5" fill={fill} stroke={stroke} strokeWidth="1.5" />
              </svg>
              <span className="sr-only">{`${e.label}: ${state}.`}</span>
            </span>
          );
        })}
    </span>
  );
}

type SortKey = 'name' | 'team' | 'status' | 'type' | 'conf' | 'lastProd' | 'deploys';

function Pill({ to, on, children, testId }: { to: string; on: boolean; children: React.ReactNode; testId?: string }) {
  return (
    <a
      href={to}
      aria-current={on ? 'true' : undefined}
      data-testid={testId}
      className={`inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-small no-underline transition-colors duration-150 ${on ? 'border-line-strong bg-panel-3 text-ink' : 'border-line text-ink-3 hover:border-line-strong hover:text-ink'}`}
    >
      {children}
    </a>
  );
}

/** The repository's furthest step on the promotion path, as words (the dots show every step). */
function stepLabel(d: Delivery, r: DeliveryRepo): string {
  if (r.reached) return envName(d, r.reached);
  return r.envs.some((e) => d.envs.find((x) => x.id === e.env)?.path) ? 'Deploying' : 'Not deployed';
}

/* Every counted repository: team, how far it got (status), product type and data classification from its spec,
   last successful production deployment and the share of its deployments that failed in the window. Filters for type and
   classification sit above the table (#/delivery?ptype=DPT2&conf=C3; "none" = not linked in the spec). */
function Repos({ d, params }: { d: Delivery; params: URLSearchParams }) {
  const s = useSnapshot();
  const env = params.get('env');
  const team = params.get('team');
  const ptype = params.get('ptype');
  const conf = params.get('conf');
  const all = params.get('all') === '1';
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({ key: 'status', desc: true });
  const path = d.envs.filter((e) => e.path);
  const stepOf = (r: DeliveryRepo) => (r.reached ? path.findIndex((e) => e.id === r.reached) + 1 : 0);
  const SORTS: Record<SortKey, (r: DeliveryRepo) => string | number> = {
    name: (r) => r.name,
    team: (r) => r.team ?? '',
    status: (r) => stepOf(r) * 1e6 + (r.lastDeploy ? Date.parse(r.lastDeploy) / 1e6 : 0),
    type: (r) => r.classification?.[TYPE] ?? 'zz',
    conf: (r) => r.classification?.[CONFIDENTIALITY] ?? 'zz',
    lastProd: (r) => r.lastProdDeploy ?? '',
    deploys: (r) => r.deploys30d * 1e6 + (r.deploys30d - r.failed30d),
  };
  const scope = d.repos.filter((r) => (all || !r.excluded) && (!team || r.team === team) && (!env || r.envs.some((e) => e.env === env && e.lastSuccess)));
  const rows = useMemo(() => {
    const out = scope.filter((r) => matchesClass(r.classification ?? undefined, TYPE, ptype) && matchesClass(r.classification ?? undefined, CONFIDENTIALITY, conf));
    const f = SORTS[sort.key];
    return out.sort((a, b) => {
      const c = f(a) < f(b) ? -1 : f(a) > f(b) ? 1 : 0;
      return (sort.desc ? -c : c) || a.name.localeCompare(b.name);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [d.repos, all, team, env, ptype, conf, sort]);
  const excluded = d.repos.filter((r) => r.excluded).length;
  const filters = { env: env ?? undefined, team: team ?? undefined, ptype: ptype ?? undefined, conf: conf ?? undefined, all: all ? '1' : undefined };
  const envLabel = d.envs.find((e) => e.id === env)?.label;
  const teamLabel = d.teams.find((t) => t.team === team)?.label ?? team;
  const classified = d.repos.some((r) => r.classification);
  const head = (key: SortKey, label: string, right = false) => (
    <th scope="col" className={`${TH} ${right ? 'text-right' : ''}`} aria-sort={sort.key === key ? (sort.desc ? 'descending' : 'ascending') : 'none'}>
      <button type="button" className="cursor-pointer whitespace-nowrap text-ink-2 hover:text-ink" onClick={() => setSort((x) => ({ key, desc: x.key === key ? !x.desc : !['name', 'team', 'type', 'conf'].includes(key) }))}>
        {label}
        {sort.key === key ? (sort.desc ? ' ↓' : ' ↑') : ''}
      </button>
    </th>
  );
  const classCell = (kind: string, code: string | undefined) =>
    code ? (
      <span title={classDefinition(s, kind, code)} className="whitespace-nowrap text-ink-2">
        {classLabel(s, kind, code)}
        {kind === CONFIDENTIALITY && <span className="ml-1.5 text-small text-ink-3">{code}</span>}
      </span>
    ) : (
      <span className="text-small text-ink-3">Not in spec</span>
    );
  return (
    <section aria-labelledby="del-repos-h" className="overflow-hidden rounded-panel border border-line bg-panel" data-testid="del-repos">
      <div className="flex flex-wrap items-center justify-between gap-3 px-6 pt-6 pb-4">
        <h2 id="del-repos-h" className="text-heading font-semibold text-ink">
          {plural(rows.length, 'data product')}
          {envLabel && <span className="text-ink-3"> · succeeded in {envLabel}</span>}
          {team && <span className="text-ink-3"> · {teamLabel}</span>}<ScopeTag delivery className="ml-1 align-middle" />
        </h2>
        <div className="flex flex-wrap items-center gap-4 text-small">
          {(env || team || ptype || conf) && <a href={href.delivery({ all: all ? '1' : undefined })} data-testid="del-clear">Clear filters</a>}
          {excluded > 0 && (
            <a href={href.delivery({ ...filters, all: all ? undefined : '1' })} data-testid="del-toggle-all">
              {all ? 'Hide' : 'Show'} {excluded} not counted (tooling, template, test)
            </a>
          )}
        </div>
      </div>
      {classified && (
        <div className="space-y-3 px-6 pb-5" role="group" aria-label="Filter by classification">
          {([['ptype', TYPE, ptype], ['conf', CONFIDENTIALITY, conf]] as const).map(([param, kind, on]) => {
            const counts = classCounts(s, kind, scope.map((r) => r.classification ?? undefined));
            return (
              <div key={param} className="flex flex-wrap items-center gap-2" data-testid={`del-${param}-filter`}>
                <span className="w-32 text-small text-ink-3">{classKind(s, kind)?.label}</span>
                <Pill to={href.delivery({ ...filters, [param]: undefined })} on={!on}>
                  All
                </Pill>
                {counts.codes.map((c) => (
                  <Pill key={c.code} to={href.delivery({ ...filters, [param]: c.code })} on={on === c.code} testId={`del-${param}-${c.code}`}>
                    <span title={c.definition}>{c.label}</span>
                    <span className="text-ink-3 tnum">{c.n}</span>
                  </Pill>
                ))}
                {counts.none > 0 && (
                  <Pill to={href.delivery({ ...filters, [param]: 'none' })} on={on === 'none'} testId={`del-${param}-none`}>
                    Not in spec <span className="text-ink-3 tnum">{counts.none}</span>
                  </Pill>
                )}
              </div>
            );
          })}
        </div>
      )}
      <ScrollTable label="Data products" maxHeight="70dvh" testId="del-repo-scroll">
        <table className="w-full border-separate border-spacing-0 text-body" data-testid="del-repo-table" data-count={rows.length}>
          <thead className="sticky top-0 z-20">
            <tr>
              {head('name', 'Data product')}
              {head('team', 'Team')}
              {head('status', 'Status')}
              {classified && head('type', 'Type')}
              {classified && head('conf', 'Classification')}
              {head('lastProd', 'Last in production')}
              {head('deploys', `Deployments, ${d.windowDays} days`, true)}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.name} className="hover:bg-panel-2" data-repo={r.name}>
                {/* The data product by name (its page), its GitHub repository below (user decision 2026-12-01: one
                    term, "data product"; the repository is where it lives). */}
                <td className={TD}>
                  {productLink(s, r.name, r.urn)}
                  <span className="block text-small whitespace-nowrap">
                    {r.url ? (
                      <a href={r.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-ink-3 no-underline hover:text-clear hover:underline">
                        {r.name} <ArrowUpRightIcon width={10} height={10} />
                      </a>
                    ) : (
                      <span className="text-ink-3">{r.name}</span>
                    )}
                    {r.excluded ? (
                      <span className="text-ink-3"> · Not counted: {r.excluded}</span>
                    ) : (
                      !r.urn && <span className="text-ink-3" data-testid="del-not-in-register"> · Not a data product this week</span>
                    )}
                  </span>
                </td>
                <td className={`${TD} whitespace-nowrap text-ink-2`}>{d.teams.find((t) => t.team === r.team)?.label ?? r.team ?? '–'}</td>
                <td className={TD}>
                  <span className="inline-flex items-center gap-2.5 whitespace-nowrap">
                    <EnvLadder repo={r} d={d} />
                    <span className={r.reached ? 'text-ink' : 'text-ink-3'}>{stepLabel(d, r)}</span>
                  </span>
                </td>
                {classified && <td className={TD}>{classCell(TYPE, r.classification?.[TYPE])}</td>}
                {classified && <td className={TD}>{classCell(CONFIDENTIALITY, r.classification?.[CONFIDENTIALITY])}</td>}
                {/* Empty when it never reached production: "Never" on most rows was noise (user decision 2026-12-01). */}
                <td className={`${TD} whitespace-nowrap text-ink`}>{r.lastProdDeploy ? fmtShort(r.lastProdDeploy) : null}</td>
                <td className={`${TD} text-right whitespace-nowrap tnum text-ink-2`}>
                  {r.deploys30d ? (
                    <>
                      {r.deploys30d}
                      <span className="text-ink-3"> · {successShare(r.deploys30d - r.failed30d, r.deploys30d) ?? r.deploys30d - r.failed30d} succeeded</span>
                    </>
                  ) : (
                    <span className="text-ink-3">None</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollTable>
    </section>
  );
}

/** The data product by its name, linked to its page; the repository name when it is not a product this week. */
function productLink(s: Snapshot, repo: string, urn?: string) {
  const p = urn ? s.products.find((x) => x.urn === urn) : undefined;
  return p ? (
    <a href={href.product(p.urn)} title={repo} className="font-semibold whitespace-nowrap text-ink no-underline hover:text-clear hover:underline">{p.name}</a>
  ) : (
    <span className="font-semibold whitespace-nowrap text-ink">{repo}</span>
  );
}

/** One bar per week of the twelve, value above, week below. */
function WeekBars({ d, values, color, label, testId }: { d: Delivery; values: number[]; color: string; label: string; testId: string }) {
  const max = Math.max(1, ...values);
  return (
    <div data-testid={testId}>
      <h3 className="text-small font-medium text-ink-2">{label}</h3>
      <ol className="m-0 mt-3 grid list-none grid-cols-12 items-end gap-1.5 p-0" aria-label={label}>
        {d.weekly.map((w, i) => (
          <li key={w.week} className="flex flex-col items-center gap-1" aria-label={`Week of ${fmtShort(w.start)}: ${values[i]}`}>
            <span className="text-small text-ink-2 tnum">{values[i] || ''}</span>
            <span className="block w-full max-w-8 rounded-[3px]" style={{ height: values[i] ? Math.max(3, (values[i] / max) * 48) : 1, background: values[i] ? color : C.line }} />
            <span className="whitespace-nowrap text-small text-ink-3">{i % 2 === (d.weekly.length - 1) % 2 ? fmtShort(w.start) : ' '}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

/* Data products deployed, week by week: the running total of first deployments. */
function Growth({ d }: { d: Delivery }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const added = d.weekly.reduce((a, w) => a + w.firstDeploys, 0);
  let run = d.totals.onboarded - added;
  const start = run;
  const points = d.weekly.map((w) => (run += w.firstDeploys));
  const H = 168;
  const PAD = { top: 24, right: 40, bottom: 28, left: 8 };
  const top = Math.max(1, ...points);
  const plotW = Math.max(1, width - PAD.left - PAD.right);
  const x = (i: number) => PAD.left + (plotW * i) / Math.max(1, points.length - 1);
  const y = (v: number) => PAD.top + (H - PAD.top - PAD.bottom) * (1 - v / top);
  const line = points.map((v, i) => `${i ? 'L' : 'M'}${x(i)},${y(v)}`).join(' ');
  const area = `${line} L${x(points.length - 1)},${y(0)} L${x(0)},${y(0)} Z`;
  return (
    <div ref={ref} data-testid="del-growth" data-start={start} data-end={points.at(-1)}>
      <h3 className="text-small font-medium text-ink-2">Data products deployed, week by week</h3>
      <svg width={width} height={H} viewBox={`0 0 ${width} ${H}`} className="mt-2 block" role="img" aria-label={`Data products deployed: ${start} twelve weeks ago, ${points.at(-1)} now`}>
        <line x1={PAD.left} x2={width - PAD.right} y1={y(0)} y2={y(0)} stroke={C.line} />
        <path d={area} fill={C.data1} opacity={0.14} />
        <path d={line} fill="none" stroke={C.data1} strokeWidth={2} strokeLinejoin="round" />
        <circle cx={x(points.length - 1)} cy={y(points.at(-1) ?? 0)} r={4} fill={C.data1} stroke={C.panel} strokeWidth={2} />
        <text x={x(points.length - 1) + 8} y={y(points.at(-1) ?? 0) + 4} fontSize="13" fontWeight={600} fill={C.ink}>{points.at(-1)}</text>
        <text x={x(0)} y={y(start) - 8} fontSize="12" fill={C.ink3}>{start}</text>
        {d.weekly.map((w, i) => (i % 2 === (d.weekly.length - 1) % 2 ? <text key={w.week} x={x(i)} y={H - 8} textAnchor="middle" fontSize="12" fill={C.ink3}>{fmtShort(w.start)}</text> : null))}
      </svg>
    </div>
  );
}

/** Momentum: repositories coming onto the platform and moving along the promotion path, over twelve weeks. */
export function Momentum({ link = false }: { link?: boolean }) {
  const s = useSnapshot();
  const d = s.delivery;
  if (!d) return null;
  const first = pathEnvs(d)[0]?.id;
  const ahead = d.milestones.filter((m) => m.env !== first);
  const perWeek = d.weekly.map((w) => ahead.filter((m) => m.at >= w.start && daysBetween(w.start, m.at) < 7).length);
  const month = perWeek.slice(-4).reduce((a, n) => a + n, 0);
  return (
    <section aria-labelledby="del-momentum-h" className="overflow-hidden rounded-panel border border-line bg-panel print-break-avoid" data-testid="del-momentum">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 px-6 pt-6 pb-4">
        <h2 id="del-momentum-h" className="flex items-center gap-2 text-heading font-semibold text-ink">
          Momentum <SourceLabel source="github" /><ScopeTag delivery />
        </h2>
        <p className="text-small text-ink-3">
          Last 12 weeks · {plural(month, 'step')} forward on the path (a data product reaching Validation or Production) in the last 4 weeks
          {link && (
            <>
              {' · '}
              <a href={href.delivery()} data-testid="momentum-open">Every data product</a>
            </>
          )}
        </p>
      </div>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-x-10 gap-y-6 border-t border-line px-6 py-5 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
        <Growth d={d} />
        <div className="space-y-6">
          <WeekBars d={d} values={d.weekly.map((w) => w.firstDeploys)} color={C.data1} label="New data products, first deployment" testId="del-onboarding" />
          <WeekBars d={d} values={perWeek} color={PROD} label="Reached validation or production for the first time" testId="del-promotions" />
        </div>
      </div>
    </section>
  );
}

/** Repository and environment pairs whose latest deployment failed, longest-failing first. */
function Broken({ d }: { d: Delivery }) {
  const s = useSnapshot();
  const day = d.fetchedAt.slice(0, 10);
  return (
    <div className="border-t border-line" data-testid="del-broken">
      <h3 className="px-6 pt-5 pb-3 text-small font-medium text-ink-2">Failing now: the latest deployment failed</h3>
      {d.broken.length === 0 ? (
        <p className="px-6 pb-5 text-body text-ink-3">Nothing: every latest deployment succeeded.</p>
      ) : (
        <ScrollTable label="Failing now" maxHeight="50dvh" testId="del-broken-scroll">
          <table className="w-full border-separate border-spacing-0 text-body" data-testid="del-broken-table" data-count={d.broken.length}>
            <thead className="sticky top-0 z-20">
              <tr>
                <th scope="col" className={TH}>Data product</th>
                <th scope="col" className={TH}>Environment</th>
                <th scope="col" className={TH}>Failing since</th>
                <th scope="col" className={TH}>Last success there</th>
              </tr>
            </thead>
            <tbody>
              {d.broken.map((b) => (
                <tr key={`${b.repo}-${b.env}`} className="hover:bg-panel-2" data-repo={b.repo}>
                  <td className={TD}>{productLink(s, b.repo, b.urn)}</td>
                  <td className={`${TD} whitespace-nowrap text-ink-2`}>{envName(d, b.env)}</td>
                  <td className={`${TD} whitespace-nowrap`}>
                    <span className="text-ink">{fmtShort(b.since)}</span> <span className="text-small text-ink-3 tnum">{plural(Math.max(0, daysBetween(b.since, day)), 'day')}</span>
                  </td>
                  <td className={`${TD} whitespace-nowrap ${b.lastSuccess ? 'text-ink-2' : 'text-ink-3'}`}>{b.lastSuccess ? fmtShort(b.lastSuccess) : 'Never succeeded'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollTable>
      )}
    </div>
  );
}

function Bypass({ d }: { d: Delivery }) {
  const s = useSnapshot();
  if (!d.bypass.length) return null;
  return (
    <details className="border-t border-line px-6 py-4" data-testid="del-bypass">
      <summary className="cursor-pointer text-small font-medium text-ink-2 hover:text-ink">
        {plural(d.bypass.length, 'production deployment')} in {d.windowDays} days of a commit never deployed to validation first
      </summary>
      <ul className="m-0 mt-3 list-none space-y-1.5 p-0 text-body">
        {d.bypass.map((b) => (
          <li key={`${b.repo}-${b.sha}`} className="flex flex-wrap items-baseline gap-x-3">
            {productLink(s, b.repo, b.urn)}
            <code className="text-small text-ink-3">{b.sha}</code>
            <span className="text-small text-ink-2">{fmtShort(b.at)}</span>
          </li>
        ))}
      </ul>
    </details>
  );
}

/** Deployment success per environment, Production first: the share of the deployments with a result that succeeded,
    with the counts beside it, never one share over every environment (a failed Dev run is routine). Neutral ink, no
    red: a failed run is usually retried and fixed (user decisions 2026-12-01). Below SHARE_MIN_N, counts only. */
function SuccessByEnv({ d }: { d: Delivery }) {
  const rows = [...pathEnvs(d)].reverse();
  return (
    <div className="flex min-w-0 flex-col gap-2 bg-panel p-6" data-testid="del-success-rate">
      <h3 className="text-small font-medium text-ink-2">Deployment success, {d.windowDays} days</h3>
      <table className="w-full text-body tnum">
        <tbody>
          {rows.map((e) => {
            const ok = e.deploys30d - e.failed30d;
            const share = successShare(ok, e.deploys30d);
            return (
              <tr key={e.id}>
                <th scope="row" className="py-0.5 pr-3 text-left font-normal text-ink-2">{e.label}</th>
                <td className="py-0.5 text-right font-semibold text-ink">{e.deploys30d ? share ?? `${ok} of ${e.deploys30d}` : <span className="font-normal text-ink-3">None</span>}</td>
                <td className="py-0.5 pl-3 text-right text-small text-ink-3">{share ? `${fmtValue(ok, 'count')} of ${fmtValue(e.deploys30d, 'count')}` : ''}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <span className="text-small text-ink-3">Failed runs are usually retried and fixed: see time to recover.</span>
    </div>
  );
}

/** Deployment reliability: failed deployments per environment, production attempts, what is failing now, production commits that
    skipped validation and how fast teams recover. Folded away at the end of the Delivery view: useful to the
    platform team, not the headline. */
export function DeliveryHealth({ open = false }: { open?: boolean }) {
  const s = useSnapshot();
  const d = s.delivery;
  if (!d) return null;
  const t = d.totals;
  return (
    <details open={open} className="group overflow-hidden rounded-panel border border-line bg-panel" data-testid="delivery-health">
      <summary className="flex cursor-pointer list-none flex-wrap items-baseline justify-between gap-x-6 gap-y-1 px-6 py-5 hover:bg-panel-2">
        <h2 id="del-health-h" className="flex items-center gap-2 text-heading font-semibold text-ink">
          <span aria-hidden="true" className="inline-block text-ink-3 transition-transform group-open:rotate-90">▸</span>
          Deployment reliability <SourceLabel source="github" /><ScopeTag delivery />
        </h2>
        <span className="text-small text-ink-3">Failed deployments, failing now, recovery time · for the platform team</span>
      </summary>
      <div className="grid gap-px border-t border-line bg-line sm:grid-cols-2 xl:grid-cols-4">
        <SuccessByEnv d={d} />
        <Tile testId="del-broken-now" title="Failing now" value={String(t.brokenNow)} caption="product environments whose latest deployment failed" />
        <Tile testId="del-bypass-30d" title={`Production without validation, ${d.windowDays} days`} value={t.prodCommits30d ? `${t.bypass30d} of ${t.prodCommits30d}` : '–'} caption={t.prodCommits30d ? 'commits deployed to production that never went through validation' : 'No commit reached production in the window'} />
        <Tile testId="del-recovery" title={`Time to recover, ${d.windowDays} days`} value={fmtHours(t.recoveryHours30d)} caption={t.recoveryHours30d !== undefined ? 'median, from a failed deployment to the next success' : 'No failure was followed by a success'} />
      </div>
      <Broken d={d} />
      <Bypass d={d} />
    </details>
  );
}

export default function DeliveryView({ params }: { params: URLSearchParams }) {
  const s = useSnapshot();
  const d = s.delivery;
  if (!d) {
    return (
      <p className="rounded-panel border border-line bg-panel p-6 text-body text-ink-2" data-testid="delivery-view">
        No GitHub extract in this week's inbox. Run <code>dp fetch-github</code>, then <code>dp build</code>.
      </p>
    );
  }
  return (
    <div className="space-y-6" data-testid="delivery-view">
      <DeliverySummary />
      {/* Technical readiness (roadmap 1.2: from the executive overview), the GitHub tiles by product. */}
      <TechnicalReadiness />
      <Momentum />
      <Weekly d={d} />
      <Teams d={d} />
      <Repos d={d} params={params} />
      <DeliveryHealth />
    </div>
  );
}
