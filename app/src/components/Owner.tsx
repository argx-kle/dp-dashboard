/* The Data Product Owner of a product (roadmap 1.3; rules: docs/metric-definitions.md, "Owners"). One owner per
   product, with a status: declared (a name, or the owner's work email when no name exists), the onboarding default
   (the domain head's email, provisional), missing, or not confirmed. An email is plain text, never a mailto link.
   No list is filtered or sorted by owner and search never matches an email: no individual tracking (privacy P4). */

import type { ProductRow } from '@/types/snapshot';

export type OwnerStatus = 'declared' | 'default' | 'missing' | 'not_confirmed';

/** The status, also for a week built before 2026-11-23 (no ownerStatus): an owner is declared, none is missing. */
export const ownerStatus = (p: ProductRow): OwnerStatus => (p.ownerStatus as OwnerStatus | undefined) ?? (p.dpo ? 'declared' : 'missing');

export const OWNER: Record<OwnerStatus, { word: string; rule: string }> = {
  declared: {
    word: 'Owner named',
    rule: 'An owner is named: in the NextData catalog or the repository (or in a register, when one is used). Shown by name, or by work email when no name exists. Counts for "Owner named".',
  },
  default: {
    word: 'Default owner (domain head)',
    rule: 'The repository still names the onboarding default, the head of the team, until the team names an owner. Provisional; not counted as named.',
  },
  missing: {
    word: 'No owner recorded',
    rule: 'No source names an owner, or the repository gives a GitHub login or something that is not one work email. A login is never an owner.',
  },
  not_confirmed: {
    word: 'Owner not confirmed',
    rule: 'The validation tool marks the repository owner as suspect, drifted, unconfirmed or unresolved, so it is not shown.',
  },
};

const SOURCE: Record<string, string> = { register: 'from the register', nextdata: 'from NextData', spec: 'from the repository' };

/** One line for lists, previews and the table: the declared owner, else the status word. Never the default's email. */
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
  if (st === 'default')
    return (
      <span className="text-ink-3" title={OWNER.default.rule} data-testid="owner" data-owner-status={st}>
        {OWNER.default.word}
        {p.dpo && <span> · {p.dpo}</span>}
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
