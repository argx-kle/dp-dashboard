/* What a product is searchable by, and how much each field counts. */

import type { ProductRow, Snapshot } from '@/types/snapshot';
import type { SearchField } from '@/lib/search';
import { domainName, flagDef } from '@/lib/select';
import { ownerSearchText } from '@/components/Owner';

export function productFields(s: Snapshot, p: ProductRow): SearchField[] {
  return [
    { key: 'name', text: p.name, weight: 3 },
    { key: 'owner', text: ownerSearchText(p), weight: 2 }, // a declared owner's name or the status word, never an email
    { key: 'domain', text: domainName(s, p.domain), weight: 1.5 },
    { key: 'status', text: p.status, weight: 1 },
    { key: 'stage', text: p.lifecycle, weight: 1.2 },
    { key: 'flags', text: p.flags.map((f) => flagDef(s, f.code)?.label ?? f.code).join(' · '), weight: 1.2 },
    { key: 'urn', text: p.urn, weight: 0.8 },
    ...(p.github ? [{ key: 'repo', text: p.github.repo, weight: 1.2 }] : []),
  ];
}
