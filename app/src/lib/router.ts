/* Hash router: works from file:// with no server. #/products?d=hcp&flag=OVERDUE

   d=<domain id> is the global domain filter (roadmap 1.1). Every href builder carries the current d, so the
   choice survives tab switches and reloads with nothing stored but the URL. A builder given `d` (or the Products
   view's older `domain`) sets it instead; an empty string clears it.

   Tabs (roadmap 1.2): Executive (#/), Domains (#/domains, the chooser; #/domains/<id>, the deep dive) and Products
   (#/products, #/products/<urn>). The deep dive's domain is the path, never d: opening a domain does not set the
   global filter (PO decision 1.2), so the Executive tab still shows what the picker says. #/domain/<id> (until
   2026-11-23) is rewritten to #/domains/<id> with its parameters. Delivery, Dependencies and Definitions keep their
   own addresses, reached from the Domains tab and the footer. */

import { useEffect, useState } from 'react';

export type Route =
  | { view: 'exec'; params: URLSearchParams }
  | { view: 'domains'; params: URLSearchParams }
  | { view: 'domain'; id: string; params: URLSearchParams }
  | { view: 'products'; params: URLSearchParams }
  | { view: 'product'; urn: string; params: URLSearchParams }
  | { view: 'definitions'; params: URLSearchParams }
  | { view: 'delivery'; params: URLSearchParams }
  | { view: 'dependencies'; params: URLSearchParams }
  | { view: 'notfound'; path: string; params: URLSearchParams };

export function parseHash(hash: string): Route {
  const raw = hash.startsWith('#') ? hash.slice(1) : hash;
  const [pathPart, queryPart = ''] = raw.split('?');
  const path = pathPart.replace(/\/+$/, '') || '/';
  const params = new URLSearchParams(queryPart);
  if (path === '/') return { view: 'exec', params };
  if (path === '/definitions') return { view: 'definitions', params };
  if (path === '/delivery') return { view: 'delivery', params };
  if (path === '/dependencies') return { view: 'dependencies', params };
  if (path === '/products') return { view: 'products', params };
  if (path === '/domains') return { view: 'domains', params };
  const domain = path.match(/^\/domains?\/([^/]+)$/);
  if (domain) return { view: 'domain', id: decodeURIComponent(domain[1]), params };
  const product = path.match(/^\/products\/(.+)$/);
  if (product) return { view: 'product', urn: decodeURIComponent(product[1]), params };
  return { view: 'notfound', path, params };
}

/** The address a URL should show: #/domain/<id>?… (until 2026-11-23) becomes #/domains/<id>?…; undefined when it
    is already right. */
export function canonical(hash: string): string | undefined {
  const m = hash.match(/^#?\/domain\/([^/?]+)\/?(\?.*)?$/);
  return m ? `#/domains/${m[1]}${m[2] ?? ''}` : undefined;
}

/** Rewrites an old address in place (no new history entry, no hashchange). */
function fixAddress(): void {
  const to = canonical(window.location.hash);
  if (to) window.history.replaceState(window.history.state, '', to);
}

/** The domain a URL filters to: d, or the Products view's older domain parameter. */
export function domainParam(params: URLSearchParams): string | undefined {
  return params.get('d') || params.get('domain') || undefined;
}

/* The week's domain ids, set by the Shell. A d that is not one of them (a typo, a domain no longer in the week)
   counts as no filter everywhere: links do not carry it on. */
let known: Set<string> | undefined;

export function knownDomains(ids: string[]): void {
  known = new Set(ids);
}

/** The domain filter of the page on screen, when it names a domain of the week. */
function carried(): string | undefined {
  if (typeof window === 'undefined') return undefined;
  const d = domainParam(parseHash(window.location.hash).params);
  return d && (!known || known.has(d)) ? d : undefined;
}

/** The same address with the domain filter set to id, or cleared when id is empty. */
export function withDomain(hash: string, id?: string): string {
  const raw = hash.startsWith('#') ? hash.slice(1) : hash;
  const [path, query = ''] = raw.split('?');
  const rest = new URLSearchParams(query);
  rest.delete('d');
  rest.delete('domain');
  const q = new URLSearchParams(id ? { d: id } : {});
  rest.forEach((v, k) => q.append(k, v));
  const s = q.toString();
  return `#${path || '/'}${s ? `?${s}` : ''}`;
}

export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(() => {
    fixAddress();
    return parseHash(window.location.hash);
  });
  useEffect(() => {
    let path = window.location.hash.split('?')[0];
    const onChange = () => {
      fixAddress();
      setRoute(parseHash(window.location.hash));
      // A new view starts at the top; a new filter on the same view (e.g. the quarter) keeps the reader's place.
      const next = window.location.hash.split('?')[0];
      if (next !== path) window.scrollTo({ top: 0 });
      path = next;
    };
    window.addEventListener('hashchange', onChange);
    return () => window.removeEventListener('hashchange', onChange);
  }, []);
  return route;
}

type Params = Record<string, string | undefined>;

function build(path: string, params: Params = {}): string {
  const { d, domain, ...rest } = params;
  const set = d ?? domain;
  const q = new URLSearchParams();
  const dom = set === undefined ? carried() : set;
  if (dom) q.set('d', dom);
  for (const [k, v] of Object.entries(rest)) if (v) q.set(k, v);
  const s = q.toString();
  return `#${path}${s ? `?${s}` : ''}`;
}

export const href = {
  exec: (quarter?: string) => build('/', { q: quarter }),
  /** The Domains tab: the chooser. */
  domains: () => build('/domains'),
  /** A domain's deep dive. Its domain is the path; the global filter d is carried as it is, never set. */
  domain: (id: string) => build(`/domains/${encodeURIComponent(id)}`),
  /** Products search text is `s` (until 2026-11 `q`, which the overview uses for the quarter). */
  products: (params: Params = {}) => build('/products', params),
  product: (urn: string) => build(`/products/${encodeURIComponent(urn)}`),
  definitions: () => build('/definitions'),
  delivery: (params: Params = {}) => build('/delivery', params),
  /** The interaction map (1.7); p=<node id> lights one product's links on arrival. */
  dependencies: (params: Params = {}) => build('/dependencies', params),
};
