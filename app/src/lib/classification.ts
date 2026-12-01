/* Data control framework classification from the spec in each data product's GitHub repository
   (snapshot.delivery.classification names the kinds and codes). The product table and the product filters use the
   first two kinds: product type (source-aligned, aggregated, consumer-aligned) and data classification
   (confidentiality). */

import type { ClassificationKind, Snapshot } from '@/types/snapshot';

export const TYPE = 'data_product_type';
export const CONFIDENTIALITY = 'confidentiality';

export const classKinds = (s: Snapshot): ClassificationKind[] => s.delivery?.classification ?? [];
export const classKind = (s: Snapshot, kind: string) => classKinds(s).find((k) => k.kind === kind);

/** The name of a code ("Confidential"); the code itself when the registry does not know it. */
export function classLabel(s: Snapshot, kind: string, code: string | undefined): string | undefined {
  if (!code) return undefined;
  return classKind(s, kind)?.codes.find((c) => c.code === code)?.label ?? code;
}

export function classDefinition(s: Snapshot, kind: string, code: string | undefined): string | undefined {
  return code ? classKind(s, kind)?.codes.find((c) => c.code === code)?.definition : undefined;
}

/** Counts per code of one kind over the given classifications, in registry order, plus how many have none. */
export function classCounts(s: Snapshot, kind: string, all: (Record<string, string> | undefined)[]) {
  const codes = classKind(s, kind)?.codes ?? [];
  const known = new Set(codes.map((c) => c.code));
  const extra = [...new Set(all.map((c) => c?.[kind]).filter((c): c is string => !!c && !known.has(c)))];
  return {
    codes: [...codes.map((c) => ({ code: c.code, label: c.label, definition: c.definition })), ...extra.map((c) => ({ code: c, label: c, definition: '' }))]
      .map((c) => ({ ...c, n: all.filter((x) => x?.[kind] === c.code).length }))
      .filter((c) => c.n > 0),
    none: all.filter((x) => !x?.[kind]).length,
  };
}

/** A filter value: a code, or "none" for no term of that kind in the spec. */
export const matchesClass = (cls: Record<string, string> | undefined, kind: string, want: string | null) =>
  !want || (want === 'none' ? !cls?.[kind] : cls?.[kind] === want);
