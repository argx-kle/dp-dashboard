/* The Data Product Owner of a product (roadmap 1.3; rules: docs/metric-definitions.md, "Owners"). One owner per
   product, with a status: declared (a name, or the owner's work email when no name exists), missing, or not
   confirmed. The owner a repository declares is its DPO, also when it is the team head (user decision 2026-12-01: the
   "onboarding default" label is gone; an older week's "default" reads as declared). An email is plain text, never a
   mailto link.
   No list is filtered or sorted by owner and search never matches an email: no individual tracking (privacy P4). */

import type { ProductRow } from '@/types/snapshot';

export type OwnerStatus = 'declared' | 'missing' | 'not_confirmed';

/** The status, also for a week built before 2026-11-23 (no ownerStatus: an owner is declared, none is missing) and
    before 2026-12-01 ("default", the team head the repository names, is declared). */
export const ownerStatus = (p: ProductRow): OwnerStatus => {
  const st = p.ownerStatus ?? (p.dpo ? 'declared' : 'missing');
  return st === 'default' ? (p.dpo ? 'declared' : 'missing') : st;
};

export const OWNER: Record<OwnerStatus, { word: string; rule: string }> = {
  declared: {
    word: 'Owner named',
    rule: `The data product's GitHub repository names an owner. Shown by name, or by work email when no name exists. Counts for "Owner named".`,
  },
  missing: {
    word: 'No owner recorded',
    rule: 'The GitHub repository names no owner, or gives a GitHub login or something that is not one work email. A login is never an owner.',
  },
  not_confirmed: {
    word: 'Owner not confirmed',
    rule: 'The validation tool marks the owner as suspect, drifted, unconfirmed or unresolved, so it is not shown.',
  },
};

/* Where a declared owner comes from: the repository only (NextData is not connected, no register; user decisions
   2026-11-24 and 2026-12-01). An older week's other sources show no source. */
const SOURCE: Record<string, string> = { spec: 'from the repository' };

/** One line for lists, previews and the table: the declared owner, else the status word. */
export function ownerText(p: ProductRow): string {
  const st = ownerStatus(p);
  return st === 'declared' && p.dpo ? p.dpo : OWNER[st].word;
}

/** For search: a declared owner's display name only; an email is never searchable. */
export function ownerSearchText(p: ProductRow): string {
  const st = ownerStatus(p);
  if (st !== 'declared') return OWNER[st].word;
  return p.dpo && !p.dpo.includes('@') ? p.dpo : '';
}

/** The owner as the product page shows it: the owner and where it comes from, or the status, muted when provisional. */
export function OwnerValue({ product: p }: { product: ProductRow }) {
  const st = ownerStatus(p);
  if (st === 'declared' && p.dpo)
    return (
      <span data-testid="owner" data-owner-status={st}>
        <span className="text-ink-2">{p.dpo}</span>
        {p.dpoSource && SOURCE[p.dpoSource] && <span className="text-ink-3"> · {SOURCE[p.dpoSource]}</span>}
      </span>
    );
  return (
    <span className="text-ink-3" title={OWNER[st].rule} data-testid="owner" data-owner-status={st}>
      {OWNER[st].word}
    </span>
  );
}

/** The products list cell: the declared owner, else the status word (muted, its rule on hover). */
export function OwnerCell({ product: p }: { product: ProductRow }) {
  const st = ownerStatus(p);
  return st === 'declared' && p.dpo ? (
    <span className="whitespace-nowrap text-ink-2" data-owner-status={st}>{p.dpo}</span>
  ) : (
    <span className="whitespace-nowrap text-ink-3" title={OWNER[st].rule} data-owner-status={st}>{OWNER[st].word}</span>
  );
}
