import { useEffect, useMemo, useState } from 'react';
import { SnapshotContext, useSnapshot } from '@/lib/context';
import { DomainFilterContext, type DomainFilter } from '@/lib/domainFilter';
import { FocusProvider } from '@/lib/focus';
import { loadSnapshot } from '@/lib/snapshot';
import { domainParam, href, knownDomains, useRoute } from '@/lib/router';
import { domainById, domainLabel, domainName, domainSnapshot } from '@/lib/select';
import type { Snapshot } from '@/types/snapshot';
import DevBanner from '@/components/DevBanner';
import Header from '@/components/Header';
import Footer from '@/components/Footer';
import ExecView from '@/views/ExecView';
import DomainView from '@/views/DomainView';
import DomainsView from '@/views/DomainsView';
import ProductsView from '@/views/ProductsView';
import ProductView from '@/views/ProductView';
import DefinitionsView from '@/views/DefinitionsView';
import DeliveryView from '@/views/DeliveryView';
import DependenciesView from '@/views/DependenciesView';

export default function App() {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    loadSnapshot().then(setSnapshot).catch((e: Error) => setError(e.message));
  }, []);
  if (error) {
    return (
      <>
        <DevBanner />
        <main className="mx-auto max-w-xl px-6 py-20">
          <h1 className="text-title font-semibold text-ink">This dashboard has no data</h1>
          <p className="mt-3 text-lead text-ink-2">{error}</p>
        </main>
      </>
    );
  }
  if (!snapshot) return <div className="min-h-screen bg-bg" aria-busy="true" />;
  return (
    <SnapshotContext.Provider value={snapshot}>
      <FocusProvider>
        <Shell />
      </FocusProvider>
    </SnapshotContext.Provider>
  );
}

/* The domain filter (d in the URL) cuts the executive overview, the products list and Delivery to one domain.
   A product page, a domain page and the definitions show the whole week; a product or domain outside the filter
   says so. The header and footer always read the whole week. Dependencies reads the whole week too: under a filter
   it keeps the domain's links and their ends in other domains, so cross-domain reuse stays visible. */
const FILTERED = new Set(['exec', 'products', 'delivery']);

export function Shell() {
  const route = useRoute();
  const full = useSnapshot();
  knownDomains(full.domains.map((d) => d.id)); // before any link on the page is built
  const asked = domainParam(route.params);
  const id = asked && domainById(full, asked) ? asked : undefined;
  const filter = useMemo<DomainFilter>(() => ({ id, label: id ? domainLabel(full, id) : undefined, name: id ? domainName(full, id) : undefined, full, split: !!full.delivery?.byDomain }), [full, id]);
  const view = useMemo(() => (id ? domainSnapshot(full, id) : full), [full, id]);
  return (
    <DomainFilterContext.Provider value={filter}>
      <div className="min-h-screen">
        <DevBanner />
        <Header route={route} />
        <main className="mx-auto max-w-[1440px] px-6 pt-8 lg:px-10 print:pt-4" id="main">
          <SnapshotContext.Provider value={FILTERED.has(route.view) ? view : full}>
            {route.view === 'exec' && <ExecView params={route.params} />}
            {route.view === 'domains' && <DomainsView />}
            {route.view === 'domain' && <DomainView id={route.id} />}
            {route.view === 'products' && <ProductsView params={route.params} />}
            {route.view === 'product' && <ProductView urn={route.urn} />}
            {route.view === 'definitions' && <DefinitionsView />}
            {route.view === 'delivery' && <DeliveryView params={route.params} />}
            {route.view === 'dependencies' && <DependenciesView params={route.params} />}
            {route.view === 'notfound' && (
              <div className="py-16">
                <h1 className="text-title font-semibold text-ink">Nothing at this address</h1>
                <p className="mt-2 text-lead text-ink-2">
                  <code className="text-ink-3">{route.path}</code> is not a view. <a href={href.exec()}>Back to the executive overview</a>.
                </p>
              </div>
            )}
          </SnapshotContext.Provider>
          <Footer />
        </main>
      </div>
    </DomainFilterContext.Provider>
  );
}
