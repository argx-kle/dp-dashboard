/* #/domains  The Domains tab with no domain chosen (roadmap 1.2): a short chooser, at most 1.5 screens at 1366 x 768.
   The domain table with its key numbers (each name opens that domain's deep dive, #/domains/<id>, without setting
   the global filter), and the two organisation-wide pages that keep their own addresses: Delivery (every
   data product) and Dependencies (the interaction map). Reads the whole week, like the domain table on the
   executive overview's Table view. */

import DomainSummaryTable from '@/components/DomainSummaryTable';
import { ArrowRightIcon } from '@/components/Icons';
import { useSnapshot } from '@/lib/context';
import { hasGates } from '@/lib/platform';
import { href } from '@/lib/router';
import { fmtDate } from '@/lib/format';

function PageLink({ to, title, text, testId }: { to: string; title: string; text: string; testId: string }) {
  return (
    <a href={to} title={text} className="group inline-flex items-center gap-2 rounded-full border border-line-strong px-4 py-1.5 text-body font-medium text-ink no-underline hover:border-clear hover:text-clear" data-testid={testId}>
      {title}
      <ArrowRightIcon width={14} height={14} className="shrink-0 text-ink-3 group-hover:text-clear" />
    </a>
  );
}

export default function DomainsView() {
  const s = useSnapshot();
  const links = [
    s.delivery && <PageLink key="delivery" to={href.delivery()} title="Delivery" text="Every data product, how far it has got and how it deploys, by team" testId="domains-delivery" />,
    s.links && <PageLink key="deps" to={href.dependencies()} title="Dependencies" text="Which data product reads which, across domains" testId="domains-dependencies" />,
  ].filter(Boolean);
  return (
    <div className="space-y-5" data-testid="domains-view">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <div>
          <h1 className="text-title font-semibold text-ink" data-testid="page-heading">
            Domain deep dive
          </h1>
          <p className="mt-1 text-lead text-ink-2">
            Choose a domain to see its products, {hasGates(s) ? 'its quarter, what needs attention' : 'its milestones'} and its delivery.{' '}
            <span className="text-ink-3">As of {fmtDate(s.asOfDate)}.</span>
          </p>
        </div>
        {links.length > 0 && (
          <nav aria-label="Across all domains" className="flex flex-wrap items-center gap-3">
            {links}
          </nav>
        )}
      </div>
      <section aria-label="Domains" className="rounded-panel border border-line bg-panel px-3 pt-1 pb-3" data-testid="domains-table">
        <DomainSummaryTable chooser />
      </section>
    </div>
  );
}
