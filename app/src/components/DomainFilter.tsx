/* The global domain filter in the header (a labelled native select, keyboard and screen-reader ready), the
   "Showing: <domain>" chip with its clear control, and the scope tag every filtered heading carries, so a projected
   screen never shows a subset without saying so. */

import { useDomainFilter } from '@/lib/domainFilter';
import { withDomain } from '@/lib/router';
import { domainOptions, type DomainOption } from '@/lib/select';
import { plural } from '@/lib/format';
import { CloseIcon } from '@/components/Icons';

const go = (id: string) => {
  window.location.hash = withDomain(window.location.hash, id);
};

function optionText(o: DomainOption): string {
  const counts = [plural(o.products, 'product'), ...(o.repos !== undefined ? [plural(o.repos, 'repository', 'repositories')] : [])];
  return `${o.label} · ${counts.join(', ')}`;
}

export default function DomainPicker() {
  const { id, label, full } = useDomainFilter();
  const options = domainOptions(full);
  if (id && !options.some((o) => o.id === id)) options.push({ id, label: label ?? id, products: 0 });
  return (
    <div className="no-print flex max-w-full min-w-0 flex-wrap items-center gap-x-2 gap-y-2 max-sm:w-full" data-testid="domain-filter">
      <label htmlFor="domain-picker" className="text-small text-ink-3">
        Domain
      </label>
      <select
        id="domain-picker"
        value={id ?? ''}
        onChange={(e) => go(e.target.value)}
        className={`h-8 max-w-full min-w-0 cursor-pointer truncate rounded-full border bg-panel pr-2 pl-3 text-small text-ink hover:border-clear focus:border-clear max-sm:flex-1 sm:max-w-[16rem] ${id ? 'border-clear' : 'border-line-strong'}`}
        data-testid="domain-picker"
      >
        <option value="">All domains</option>
        {options.map((o) => (
          <option key={o.id} value={o.id}>
            {optionText(o)}
          </option>
        ))}
      </select>
      {/* On a phone the chip would add a third row to the sticky header: the outlined select and a clear button
          beside it say the same, and every filtered heading carries its scope tag. */}
      {id && (
        <a href={withDomain(window.location.hash, '')} aria-label="Clear the domain filter, show all domains" className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-line-strong text-ink-2 no-underline hover:text-ink sm:hidden" data-testid="domain-clear-compact">
          <CloseIcon width={14} height={14} />
        </a>
      )}
      {id && (
        <span className="inline-flex max-w-full min-w-0 items-center gap-1 rounded-full border border-clear bg-panel-3 py-0.5 pr-0.5 pl-3 text-small text-ink max-sm:hidden" data-testid="domain-chip" role="status">
          <span className="min-w-0">
            Showing: <strong className="font-semibold">{label}</strong>
          </span>
          <a
            href={withDomain(window.location.hash, '')}
            aria-label={`Clear the domain filter, show all domains`}
            title="Show all domains"
            className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-ink-2 no-underline hover:bg-panel-2 hover:text-ink"
            data-testid="domain-clear"
          >
            <CloseIcon width={14} height={14} />
          </a>
        </span>
      )}
    </div>
  );
}

/** "Domain: HCP" beside a heading whose figures the filter changes. `delivery`: GitHub figures, which weeks built
    before 2026-11-20 cannot split by domain; there the tag says the figures are for every domain. */
export function ScopeTag({ delivery = false, className = '' }: { delivery?: boolean; className?: string }) {
  const { id, label, split, full } = useDomainFilter();
  if (!id) return null;
  const cls = `inline-flex items-center rounded-full border px-2.5 text-small font-normal leading-6 tracking-normal ${className}`;
  if (delivery && full.delivery && !split) {
    return (
      <>
        {' '}
        <span className={`${cls} border-line-strong text-ink-3`} data-testid="scope-no-split">
          All domains: domain split not available for this week
        </span>
      </>
    );
  }
  // The space keeps a heading's accessible name readable ("Momentum Domain: HCP"); none when there is no tag.
  return (
    <>
      {' '}
      <span className={`${cls} border-line-strong text-ink-2`} data-testid="scope-tag">
        Domain: {label}
      </span>
    </>
  );
}

/** A quiet line on a page the filter does not cut (a product or domain page) when it lies outside the filter. */
export function OutsideNote({ domain }: { domain: string }) {
  const { id, label } = useDomainFilter();
  if (!id || id === domain) return null;
  return (
    <p className="mt-2 text-small text-ink-3" data-testid="outside-domain">
      Outside the selected domain ({label}).{' '}
      <a href={withDomain(window.location.hash, '')} className="text-ink-2">
        Show all domains
      </a>
    </p>
  );
}
