/* The global domain filter in the header (a labelled native select, keyboard and screen-reader ready), the
   "Showing: <domain>" chip with its clear control, and the scope tag every filtered heading carries, so a projected
   screen never shows a subset without saying so.

   The sticky header never grows when a domain is chosen. From 1280 px the picker sits in the brand row and, once a
   domain is chosen, becomes the chip: "Showing: HCP" with the native select laid over it (a click on the chip opens
   the list of domains) and a clear button. Below 1280 px the chip folds into the select itself (Clear Blue outline)
   with the clear button beside it, in a box as wide as the select alone. */

import { useDomainFilter } from '@/lib/domainFilter';
import { withDomain } from '@/lib/router';
import { domainOptions, type DomainOption } from '@/lib/select';
import { plural } from '@/lib/format';
import { ChevronDownIcon, CloseIcon } from '@/components/Icons';

const go = (id: string) => {
  window.location.hash = withDomain(window.location.hash, id);
};

/** "HCP · 10 products"; a domain with repositories but no product yet says so. Same format every week. */
export function optionText(o: DomainOption): string {
  return `${o.label} · ${o.products === 0 && (o.repos ?? 0) > 0 ? 'no products yet' : plural(o.products, 'product')}`;
}

export default function DomainPicker() {
  const { id, label, name, full } = useDomainFilter();
  const options = domainOptions(full);
  if (id && !options.some((o) => o.id === id)) options.push({ id, label: label ?? id, products: 0 });
  const clear = withDomain(window.location.hash, '');
  return (
    <div className="no-print flex max-w-full min-w-0 items-center gap-2 max-sm:w-full" data-testid="domain-filter">
      <label htmlFor="domain-picker" className="shrink-0 text-small text-ink-3 xl:sr-only">
        Domain
      </label>
      <div className="flex min-w-0 items-center gap-1.5 max-sm:flex-1 sm:w-60 xl:w-auto">
        <div className={`relative flex min-w-0 flex-1 rounded-full xl:flex-none ${id ? 'xl:[&:has(select:focus-visible)]:outline-2 xl:[&:has(select:focus-visible)]:outline-offset-2 xl:[&:has(select:focus-visible)]:outline-clear' : ''}`}>
          {id && (
            <span className="pointer-events-none hidden h-8 items-center gap-1.5 rounded-full border border-clear bg-panel-3 pr-2.5 pl-3 text-small whitespace-nowrap text-ink xl:inline-flex" data-testid="domain-chip" aria-hidden="true">
              <span>
                Showing: <strong className="font-semibold">{name}</strong>
              </span>
              <ChevronDownIcon width={14} height={14} className="text-ink-2" />
            </span>
          )}
          <select
            id="domain-picker"
            value={id ?? ''}
            onChange={(e) => go(e.target.value)}
            className={`h-8 w-full min-w-0 cursor-pointer truncate rounded-full border bg-panel pr-2 pl-3 text-small text-ink hover:border-clear focus:border-clear ${
              id ? 'border-clear xl:absolute xl:inset-0 xl:opacity-0' : 'border-line-strong xl:w-44'
            }`}
            data-testid="domain-picker"
          >
            <option value="">All domains</option>
            {options.map((o) => (
              <option key={o.id} value={o.id}>
                {optionText(o)}
              </option>
            ))}
          </select>
        </div>
        {id && (
          <a
            href={clear}
            aria-label="Clear the domain filter, show all domains"
            title="Show all domains"
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-line-strong text-ink-2 no-underline hover:border-clear hover:text-ink"
            data-testid="domain-clear"
          >
            <CloseIcon width={14} height={14} />
          </a>
        )}
      </div>
    </div>
  );
}

/** "Domain: HCP" beside a heading whose figures the filter changes (`note` adds what else it shows). `delivery`: GitHub figures, which weeks built
    before 2026-11-20 cannot split by domain; there the tag says the figures are for every domain. */
export function ScopeTag({ delivery = false, className = '', note }: { delivery?: boolean; className?: string; note?: string }) {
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
        {note && `, ${note}`}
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
