/* The global domain filter (roadmap 1.1): which domain the page shows, and the whole week behind it. The domain
   lives in the URL (d=<domain id>, see router.ts); the Shell turns it into this context and a one-domain snapshot. */

import { createContext, useContext } from 'react';
import { SnapshotContext } from '@/lib/context';
import type { Snapshot } from '@/types/snapshot';

export interface DomainFilter {
  /** The selected domain id; undefined for all domains. */
  id?: string;
  /** Its label ("HCP", "Unknown (no domain assigned)"). */
  label?: string;
  /** Its short name for the chip ("HCP", "Unknown"). */
  name?: string;
  /** The whole snapshot, for the picker and for views that are not filtered. */
  full: Snapshot;
  /** The week's delivery has a per-domain split (Delivery.byDomain, from 2026-11-20). */
  split: boolean;
}

export const DomainFilterContext = createContext<DomainFilter | null>(null);

export function useDomainFilter(): DomainFilter {
  const f = useContext(DomainFilterContext);
  const s = useContext(SnapshotContext);
  if (f) return f;
  if (!s) throw new Error('SnapshotContext missing');
  return { full: s, split: !!s.delivery?.byDomain };
}
