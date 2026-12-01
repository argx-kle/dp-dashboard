/* #/domains/:id  The Domain deep dive (roadmap 1.2): one domain, named by the path, never by the global filter d.
   Hard news first: its quarter verdict with the reason and its Needs attention list (gates mode; Principle 1, the
   same components as the executive overview at the domain's scope), or its recent milestones (platform mode); then
   every product on the full hive, technical readiness, the product table and coverage. Its delivery and its
   dependencies are one link away (#/delivery and #/dependencies for this domain). Speed and adoption stays on the
   executive overview, which the filter cuts to a domain. */

import HiveMap from '@/components/HiveMap';
import AttentionList, { MilestonesList } from '@/components/AttentionList';
import ProductTable from '@/components/ProductTable';
import { TechnicalReadiness } from '@/components/StatStrip';
import ReportingStrip from '@/components/Coverage';
import HealthBadge from '@/components/HealthBadge';
import { StageLegend } from '@/components/DomainHive';
import { DomainRing, headline } from '@/components/QuarterSummary';
import { ArrowLeftIcon } from '@/components/Icons';
import { OutsideNote } from '@/components/DomainFilter';
import { useSnapshot } from '@/lib/context';
import { plural, quarterLabel } from '@/lib/format';
import { href, withDomain } from '@/lib/router';
import { healthOf } from '@/lib/quarter';
import { domainById, metricValue } from '@/lib/select';
import { hasGates } from '@/lib/platform';
import { healthLabel } from '@/lib/theme';
import { crossCounts, depGraph } from '@/lib/deps';

export default function DomainView({ id }: { id: string }) {
  const s = useSnapshot();
  const d = domainById(s, id);
  if (!d) {
    return (
      <div className="py-16">
        <h1 className="text-title font-semibold text-ink">Unknown domain</h1>
        <p className="mt-2 text-lead text-ink-2">
          There is no domain called <code className="text-ink-3">{id}</code>. <a href={href.domains()}>Choose a domain</a>.
        </p>
      </div>
    );
  }
  const gates = hasGates(s);
  const h = gates ? healthOf(s, id) : undefined;
  const fc = metricValue(s, 'g4_forecast', id);
  const products = s.products.filter((p) => p.domain === id);
  const groups = [{ id, name: d.name, items: products }];
  const cross = s.links ? crossCounts(depGraph(s, !gates), id) : undefined;

  return (
    <div className="space-y-6" data-testid="domain-view">
      <a href={href.domains()} className="inline-flex items-center gap-1.5 text-small text-ink-3 no-underline hover:text-ink" data-testid="domains-back">
        <ArrowLeftIcon width={14} height={14} /> Domain deep dive: all domains
      </a>
      <section className="grid gap-px overflow-hidden rounded-panel border border-line bg-line lg:grid-cols-[minmax(0,1fr)_auto]" aria-labelledby="domain-h">
        <div className="flex flex-col items-start gap-6 bg-panel p-6 sm:flex-row sm:items-center sm:gap-8">
          {gates && <DomainRing id={id} size={132} />}
          <div>
            <div className="flex flex-wrap items-center gap-3">
              <h1 id="domain-h" className="text-title font-semibold text-ink">
                <span className="sr-only">Domain deep dive: </span>
                {d.name}
              </h1>
              {h && <HealthBadge status={h.status} size="md" title={healthLabel(h)} />}
              {h?.ahead && h.status === 'on-track' && (
                <span className="text-body text-ink-3" data-testid="domain-ahead">
                  (ahead of pace)
                </span>
              )}
            </div>
            <p className="mt-1 text-body text-ink-3">
              {d.area !== d.name ? `${d.area} · ` : ''}
              {plural(products.length, 'data product')}
            </p>
            <OutsideNote domain={id} />
            {cross && (
              <p className="mt-1 text-small text-ink-3 tnum" data-testid="domain-cross" data-in={cross.in} data-out={cross.out}>
                Cross-domain links: <strong className="font-semibold text-ink">{cross.in}</strong> in (it reads other domains) ·{' '}
                <strong className="font-semibold text-ink">{cross.out}</strong> out (other domains read it) ·{' '}
                <a href={withDomain(href.dependencies(), id)} data-testid="domain-dependencies-link">{d.name} dependencies</a>
              </p>
            )}
            {s.delivery && (
              <p className="mt-1 text-small text-ink-3">
                <a href={withDomain(href.delivery(), id)} data-testid="domain-delivery-link">{d.name} delivery</a>: its data products, teams and deployments
              </p>
            )}
            {h && (
              <p className="mt-2 text-lead text-pretty text-ink" data-testid="domain-verdict">
                {quarterLabel(s.quarter)}. {(({ lead, expected, target }) => [lead, expected, target].filter(Boolean).join(' '))(headline(h, s.quarter))}
              </p>
            )}
            {h && h.target !== null && (
              <p className="mt-1 text-body text-ink-2">
                <strong className="font-semibold text-ink">{h.certified}</strong> live so far,{' '}
                <a href={href.products({ metric: 'g4_forecast', scope: id })} className="text-ink-2">
                  <strong className="font-semibold text-ink">{fc?.value ?? 0}</strong> on plan
                </a>
                {h.late > 0 && (
                  <>
                    ,{' '}
                    <a href={href.products({ late: id })} className="text-ink-2">
                      <strong className="font-semibold text-ink">{h.late}</strong> late
                    </a>
                  </>
                )}
                .
              </p>
            )}
          </div>
        </div>
      </section>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_380px]">
        <section aria-labelledby="products-h" className="min-w-0 rounded-panel border border-line bg-panel">
          <h2 id="products-h" className="px-6 pt-6 text-heading font-semibold text-ink">
            Products
          </h2>
          <div className="px-6 pt-2 pb-6">
            {/* The full hive: every product of the domain, named where the 80% rule allows (lib/hive.ts). */}
            <HiveMap groups={groups} ariaLabel={`${d.name} products. Each hexagon is a product; how full it is shows ${gates ? 'its lifecycle stage' : 'how far it has got on the promotion path'}.`} testId="domain-cluster-map" />
            <div className="mt-3 border-t border-line pt-4">
              <StageLegend products={products} domain={id} />
            </div>
          </div>
        </section>
        {gates ? <AttentionList domain={id} /> : <MilestonesList domain={id} />}
      </div>

      <TechnicalReadiness scope={id} />

      <ProductTable
        products={products}
        showDomain={false}
        caption={`${d.name} products`}
        title={`All ${d.name} products`}
        action={
          <a href={href.products({ domain: id })} className="text-small">
            Open in the product list
          </a>
        }
      />

      <ReportingStrip scope={id} />
    </div>
  );
}
