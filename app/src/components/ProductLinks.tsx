/* The product page's "Reads from / Read by" (roadmap 1.7): the products it reads and the products that read it,
   from the week's links, each a link to its product page. A product with two repositories is one product here, as on
   the map. Each neighbour says what its link says: another domain (crossDomain true, Data Blue mark), or a domain
   not known (crossDomain null, dotted grey mark); a link inside the domain says nothing. A link to the interaction
   map lights this product there. */

import { useMemo } from 'react';
import { useSnapshot } from '@/lib/context';
import { hasGates } from '@/lib/platform';
import { href } from '@/lib/router';
import { depGraph, domainText, productDeps, type Neighbour } from '@/lib/deps';
import { LineMark, NodeName } from '@/components/DependencyMap';
import type { ProductRow } from '@/types/snapshot';

function List({ title, items, testId }: { title: string; items: Neighbour[]; testId: string }) {
  const s = useSnapshot();
  return (
    <div className="min-w-0 bg-panel px-6 py-4" data-testid={testId} data-count={items.length}>
      <h3 className="text-small font-medium text-ink-3">
        {title} <span className="text-ink-2 tnum">{items.length}</span>
      </h3>
      {items.length === 0 ? (
        <p className="mt-1 text-body text-ink-3">None</p>
      ) : (
        <ul className="m-0 mt-1 list-none space-y-1 p-0 text-body">
          {items.map(({ node: n, cross }) => (
            // data-cross: marked as crossing a domain boundary (yes only when the link says so); data-link: the link's value.
            <li key={n.id} className="flex flex-wrap items-center gap-x-2" data-cross={cross === 'yes' ? 'yes' : 'no'} data-link={cross}>
              <NodeName n={n} />
              {cross === 'yes' && (
                <span className="inline-flex items-center gap-1.5 text-small text-ink-3">
                  <LineMark cross="yes" />
                  other domain: {domainText(s, n.domain)}
                </span>
              )}
              {cross === 'unknown' && (
                <span className="inline-flex items-center gap-1.5 text-small text-ink-3">
                  <LineMark cross="unknown" />
                  domain not known
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function ProductLinks({ product: p }: { product: ProductRow }) {
  const s = useSnapshot();
  const platform = !hasGates(s);
  const graph = useMemo(() => depGraph(s, platform), [s, platform]);
  if (!s.links) return null;
  const { id, reads, readBy } = productDeps(graph, p.urn);
  return (
    <section className="mt-6 overflow-hidden rounded-panel border border-line bg-panel" aria-labelledby="links-h" data-testid="product-links">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 px-6 pt-6 pb-4">
        <h2 id="links-h" className="text-heading font-semibold text-ink">
          Dependencies
        </h2>
        {id && (
          <a href={href.dependencies({ p: id })} className="text-body" data-testid="product-links-map">
            See it on the interaction map
          </a>
        )}
      </div>
      <div className="grid gap-px border-t border-line bg-line sm:grid-cols-2">
        <List title="Reads from" items={reads} testId="product-reads" />
        <List title="Read by" items={readBy} testId="product-read-by" />
      </div>
    </section>
  );
}
