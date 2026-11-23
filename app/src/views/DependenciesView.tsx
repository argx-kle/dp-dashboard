/* #/dependencies  Which data product reads which (roadmap 1.7): the reuse the data mesh promises, across domain
   boundaries above all. A summary strip, the interaction map (Map / Table; print shows the table), and the team
   access grants. Works the same with and without gate dates; only the stage mark changes (lifecycle or platform).

   Under the domain filter: the links with an end in that domain, and the products at their other ends greyed in
   their own lanes, so the domain's reuse by and of other domains stays visible. The scope tag says so. */

import { useMemo, useState } from 'react';
import DependencyMap, { DependencyLegend, LineMark, NodeName } from '@/components/DependencyMap';
import { Segmented } from '@/components/DomainHive';
import { ScopeTag } from '@/components/DomainFilter';
import SourceLabel from '@/components/SourceLabel';
import { useSnapshot } from '@/lib/context';
import { useDomainFilter } from '@/lib/domainFilter';
import { fmtDateTimeZone, plural } from '@/lib/format';
import { hasGates } from '@/lib/platform';
import { href } from '@/lib/router';
import { depGraph, depSummary, domainText, grantRows, scopeGraph, type Cross, type DepEdge, type Scoped } from '@/lib/deps';
import type { Link } from '@/types/snapshot';

const NOTE = 'with the products it links to in other domains';

function Tile({ label, testId, children, caption }: { label: string; testId: string; children: React.ReactNode; caption: React.ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-1.5 bg-panel px-6 py-5" data-testid={testId}>
      <span className="text-small text-ink-3">{label}</span>
      {children}
      <span className="text-small text-ink-3 tnum">{caption}</span>
    </div>
  );
}

function Summary({ graph, domainName }: { graph: Scoped; domainName?: string }) {
  const sum = depSummary(graph);
  return (
    <section aria-label="Dependencies in numbers" className="grid gap-px overflow-hidden rounded-panel border border-line bg-line sm:grid-cols-2 xl:grid-cols-4" data-testid="dep-summary">
      <Tile label="Connected products" testId="dep-connected" caption={domainName ? `${domainName} products that read or are read by another product` : 'read or are read by another product'}>
        <span className="text-figure font-semibold text-ink tnum">{sum.connected}</span>
      </Tile>
      <Tile label="Links" testId="dep-links" caption={domainName ? `with a ${domainName} product at one end` : 'one product reading another'}>
        <span className="text-figure font-semibold text-ink tnum">{sum.links}</span>
      </Tile>
      <Tile
        label="Cross-domain links"
        testId="dep-cross"
        caption={
          <>
            {sum.share}% of links cross a domain boundary
            {sum.unknown > 0 && ` · ${sum.unknown} with a domain not known`}
          </>
        }
      >
        <span className="inline-flex items-center gap-3">
          <span className="text-figure font-semibold text-ink tnum">{sum.cross}</span>
          <LineMark cross="yes" />
        </span>
      </Tile>
      <Tile label="Most-read products" testId="dep-most-read" caption="by the number of products that read them">
        {sum.mostRead.length ? (
          <ol className="m-0 list-none space-y-0.5 p-0 text-body">
            {sum.mostRead.map((n) => (
              <li key={n.id} className="flex min-w-0 items-baseline gap-2">
                <span className="min-w-0 truncate">
                  <NodeName n={n} />
                </span>
                <span className="shrink-0 font-semibold text-ink tnum">{n.readBy.length}</span>
              </li>
            ))}
          </ol>
        ) : (
          <span className="text-body text-ink-3">No product is read by another yet</span>
        )}
      </Tile>
    </section>
  );
}

const CROSS_TEXT: Record<Cross, string> = { yes: 'Yes', no: 'No', unknown: 'Not known' };
const SOURCE_TEXT: Record<Link['source'], string> = { spec: 'Spec', register: 'Register', grant: 'Grant' };
const CROSS_ORDER: Record<Cross, number> = { yes: 0, unknown: 1, no: 2 };

const th = 'border-b border-line px-4 py-3 text-left text-small font-medium whitespace-nowrap text-ink-3';
const td = 'border-b border-line/60 px-4 py-2.5 align-top';

/** The table equivalent of the map: one row per link (a read declared in the spec and the register is one row). */
export function DependencyTable({ graph }: { graph: Scoped }) {
  const s = useSnapshot();
  const rows = useMemo(() => {
    const name = (id: string) => graph.nodes.get(id)!.name;
    return [...graph.edges].sort((a, b) => CROSS_ORDER[a.cross] - CROSS_ORDER[b.cross] || name(a.to).localeCompare(name(b.to)) || name(a.from).localeCompare(name(b.from)));
  }, [graph]);
  const end = (id: string) => {
    const n = graph.nodes.get(id)!;
    return (
      <>
        <NodeName n={n} />
        <span className="block text-small text-ink-3">
          {domainText(s, n.domain)}
          {graph.outside.has(id) && ' · other domain'}
        </span>
      </>
    );
  };
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-separate border-spacing-0 text-body" aria-label="Links between data products" data-testid="dep-table" data-count={rows.length}>
        <thead>
          <tr>
            <th scope="col" className={th}>Product</th>
            <th scope="col" className={th}>Reads from</th>
            <th scope="col" className={th}>Port</th>
            <th scope="col" className={th}>Crosses domains</th>
            <th scope="col" className={th}>Declared in</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((e: DepEdge) => (
            <tr key={`${e.from}>${e.to}`} data-testid="dep-row" data-cross={e.cross} className="hover:bg-panel-2">
              <td className={td}>{end(e.to)}</td>
              <td className={td}>{end(e.from)}</td>
              <td className={`${td} whitespace-nowrap text-ink-2`}>{e.ports.length ? e.ports.join(', ') : <span className="text-ink-3">not named</span>}</td>
              <td className={`${td} whitespace-nowrap`}>
                <span className={`inline-flex items-center gap-2 ${e.cross === 'yes' ? 'font-semibold text-ink' : 'text-ink-2'}`}>
                  {e.cross !== 'no' && <LineMark cross={e.cross} />}
                  {CROSS_TEXT[e.cross]}
                </span>
              </td>
              <td className={`${td} whitespace-nowrap text-ink-2`}>{e.sources.map((x, i) => (i ? SOURCE_TEXT[x].toLowerCase() : SOURCE_TEXT[x])).join(' and ')}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** "Approved access (team level)": approval, not proof of use. */
function Grants({ domain, domainName }: { domain?: string; domainName?: string }) {
  const s = useSnapshot();
  if (!s.grants) return null;
  const rows = grantRows(s, domain);
  return (
    <section aria-labelledby="dep-grants-h" className="rounded-panel border border-line bg-panel print-break-avoid" data-testid="dep-grants">
      <div className="px-6 pt-6">
        <h2 id="dep-grants-h" className="flex flex-wrap items-center gap-2 text-heading font-semibold text-ink">
          Approved access (team level) <SourceLabel source="github" />
        </h2>
        <p className="mt-1 max-w-[80ch] text-small text-ink-3">
          A grant lets a whole team read a product's port. It is approval, not proof of use: "no declared read yet" means no spec of that team reads it so far.
        </p>
      </div>
      {rows.length === 0 ? (
        <p className="px-6 pt-3 pb-6 text-body text-ink-3">{domainName ? `No access grants on ${domainName} products this week.` : "No access grants in this week's extract."}</p>
      ) : (
        <div className="overflow-x-auto px-2 pt-3 pb-3">
          <table className="w-full border-separate border-spacing-0 text-body" aria-label="Approved access, team level" data-testid="dep-grant-table" data-count={rows.length}>
            <thead>
              <tr>
                <th scope="col" className={th}>Team</th>
                <th scope="col" className={th}>May read</th>
                <th scope="col" className={th}>Port</th>
                <th scope="col" className={th}>Environments</th>
                <th scope="col" className={th}>Declared read</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((g) => (
                <tr key={`${g.team}|${g.product}|${g.port}`} data-testid="dep-grant-row" data-declared={g.declared ? 'true' : 'false'}>
                  <td className={`${td} whitespace-nowrap text-ink`}>{g.team}</td>
                  <td className={td}>
                    {g.urn ? (
                      <a href={href.product(g.urn)} title={g.product}>
                        {g.name}
                      </a>
                    ) : (
                      <span className="text-ink-2" title={g.product}>
                        {g.name}
                      </span>
                    )}
                  </td>
                  <td className={`${td} whitespace-nowrap text-ink-2`}>{g.port}</td>
                  <td className={`${td} whitespace-nowrap text-ink-2`}>{g.environments.join(', ') || 'none'}</td>
                  <td className={`${td} whitespace-nowrap ${g.declared ? 'text-ink-2' : 'text-ink-3'}`}>{g.declared ? 'Yes' : 'No declared read yet'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export default function DependenciesView({ params }: { params: URLSearchParams }) {
  const s = useSnapshot();
  const { id: domain, name: domainName } = useDomainFilter();
  const platform = !hasGates(s);
  // On a phone the map only fits sideways; the table reads there first, the map is one tap away.
  const [view, setView] = useState<'map' | 'table'>(() => (typeof window !== 'undefined' && window.innerWidth < 640 ? 'table' : 'map'));
  const full = useMemo(() => depGraph(s, platform), [s, platform]);
  const graph = useMemo(() => scopeGraph(full, domain), [full, domain]);
  const empty = graph.edges.length === 0;

  return (
    <div className="space-y-6" data-testid="dependencies-view" data-mode={platform ? 'platform' : 'gates'}>
      <header>
        <h1 className="text-title font-semibold text-ink">
          Dependencies
          <ScopeTag note={NOTE} className="ml-2 align-middle" />
        </h1>
        <p className="mt-2 max-w-[80ch] text-lead text-pretty text-ink-2">Which data product reads which. Data flows left to right, from the product that provides it to the product that reads it.</p>
        <p className="mt-1 text-small text-ink-3">
          From the inputs each repository's nextdata/spec.py declares and the register's input products
          {s.delivery?.fetchedAt ? ` · GitHub extract of ${fmtDateTimeZone(s.delivery.fetchedAt)}` : ''}
        </p>
      </header>

      {empty ? (
        <section className="rounded-panel border border-line bg-panel px-6 py-10 text-center" data-testid="dep-empty">
          <p className="text-lead text-ink">{domain ? `No declared dependencies for ${domainName} products in this week's extract.` : "No declared dependencies in this week's extract."}</p>
          <p className="mt-2 text-small text-ink-3">A dependency shows here once a spec declares an input from another data product, or the register names one.</p>
          {graph.hidden.length > 0 && (
            <p className="mt-1 text-small text-ink-3" data-testid="dep-hidden">
              {graph.hidden.length === 1 ? '1 link of repositories that are not counted (tooling, template, test) is hidden.' : `${graph.hidden.length} links of repositories that are not counted (tooling, template, test) are hidden.`}
            </p>
          )}
        </section>
      ) : (
        <>
          <Summary graph={graph} domainName={domain ? domainName : undefined} />
          <section aria-labelledby="dep-map-h" className="min-w-0 rounded-panel border border-line bg-panel" data-testid="dep-panel">
            <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 px-6 pt-6">
              <h2 id="dep-map-h" className="text-heading font-semibold text-ink">
                Interaction map
              </h2>
              <Segmented value={view} onChange={setView} label="Show dependencies as" prefix="dep-view" />
            </div>
            <div className={view === 'map' ? 'px-6 pt-3 pb-6 print:hidden' : 'hidden'}>
              <DependencyLegend graph={graph} />
              <p className="mt-2 text-small text-ink-3">Hover or tab to a product to light what it reads and what reads it. Open a product with a click or Enter.</p>
              <div className="mt-4">
                <DependencyMap
                  graph={graph}
                  domain={domain}
                  pinned={params.get('p')}
                  ariaLabel={`Data product dependencies${domain ? ` of ${domainName}, ${NOTE}` : ''}. Each box is a product, each arrow one product reading another; ${platform ? 'how full the mark is shows how far it has got on the promotion path' : 'how full the mark is shows its lifecycle stage'}. The Table view lists every link.`}
                />
              </div>
            </div>
            <div className={view === 'table' ? 'px-2 pt-3 pb-3' : 'hidden print:block print:px-2 print:py-3'}>
              <DependencyTable graph={graph} />
            </div>
            {graph.hidden.length > 0 && (
              <p className="border-t border-line px-6 py-3 text-small text-ink-3" data-testid="dep-hidden">
                {plural(graph.hidden.length, 'link')} of repositories that are not counted (tooling, template, test) left out.
              </p>
            )}
          </section>
        </>
      )}

      <Grants domain={domain} domainName={domainName} />
    </div>
  );
}
