/* The product page's "Reads from / Read by" (roadmap 1.7): the products it reads and the products that read it,
   from the week's links, each a link to its product page; a product of another domain says which. A link to the
   interaction map lights this product there. */

import { useMemo } from 'react';
import { useSnapshot } from '@/lib/context';
import { hasGates } from '@/lib/platform';
import { href } from '@/lib/router';
import { depGraph, productDeps, type DepNode } from '@/lib/deps';
import { domainById } from '@/lib/select';
import { LineMark, NodeName } from '@/components/DependencyMap';
import type { ProductRow } from '@/types/snapshot';

function List({ title, nodes, home, testId }: { title: string; nodes: DepNode[]; home: string; testId: string }) {
  const s = useSnapshot();
  return (
    <div className="min-w-0 bg-panel px-6 py-4" data-testid={testId} data-count={nodes.length}>
      <h3 className="text-small font-medium text-ink-3">
        {title} <span className="text-ink-2 tnum">{nodes.length}</span>
      </h3>
      {nodes.length === 0 ? (
        <p className="mt-1 text-body text-ink-3">None</p>
      ) : (
        <ul className="m-0 mt-1 list-none space-y-1 p-0 text-body">
          {nodes.map((n) => {
            const other = n.domain !== home && !!domainById(s, n.domain) && !!domainById(s, home);
            return (
              <li key={n.id} className="flex flex-wrap items-center gap-x-2" data-cross={other ? 'yes' : 'no'}>
                <NodeName n={n} />
                {other && (
                  <span className="inline-flex items-center gap-1.5 text-small text-ink-3">
                    <LineMark cross="yes" />
                    other domain: {domainById(s, n.domain)!.name}
                  </span>
                )}
              </li>
            );
          })}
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
  const { ids, reads, readBy } = productDeps(graph, p.urn);
  const home = ids.length ? graph.nodes.get(ids[0])!.domain : p.domain;
  return (
    <section className="mt-6 overflow-hidden rounded-panel border border-line bg-panel" aria-labelledby="links-h" data-testid="product-links">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 px-6 pt-6 pb-4">
        <h2 id="links-h" className="text-heading font-semibold text-ink">
          Dependencies
        </h2>
        {ids.length > 0 && (
          <a href={href.dependencies({ p: ids[0] })} className="text-body" data-testid="product-links-map">
            See it on the interaction map
          </a>
        )}
      </div>
      <div className="grid gap-px border-t border-line bg-line sm:grid-cols-2">
        <List title="Reads from" nodes={reads} home={home} testId="product-reads" />
        <List title="Read by" nodes={readBy} home={home} testId="product-read-by" />
      </div>
    </section>
  );
}
