import { useEffect, useRef, useState } from 'react';
import GlareHover from '@/components/reactbits/GlareHover';
import wordmark from '@/assets/brand/argenx-wordmark-white-560.webp';
import { useSnapshot } from '@/lib/context';
import { fmtDateTimeZone, weekOf } from '@/lib/format';
import { href, type Route } from '@/lib/router';
import { C } from '@/lib/theme';
import DomainPicker from '@/components/DomainFilter';

/* Built at render time so every tab carries the domain filter (d) of the page on screen. */
const NAV = [
  { id: 'exec', label: 'Executive', href: () => href.exec() },
  { id: 'products', label: 'Products', href: () => href.products() },
  { id: 'delivery', label: 'Delivery', href: () => href.delivery() },
  { id: 'definitions', label: 'Definitions', href: () => href.definitions() },
] as const;

/** The tab of the view on screen; none for a view without a tab (Dependencies sits in the footer until 1.2). */
function current(route: Route): (typeof NAV)[number]['id'] | null {
  if (route.view === 'dependencies') return null;
  if (route.view === 'products' || route.view === 'product') return 'products';
  if (route.view === 'definitions') return 'definitions';
  if (route.view === 'delivery') return 'delivery';
  return 'exec';
}

function NavTabs({ route }: { route: Route }) {
  const s = useSnapshot();
  const active = current(route);
  const previous = useRef(active);
  const [sweep, setSweep] = useState<string | null>(null);

  // The react-bits glare crosses the newly current tab once when the view changes.
  useEffect(() => {
    if (previous.current === active) return;
    previous.current = active;
    setSweep(null);
    if (!active) return;
    const start = requestAnimationFrame(() => setSweep(active));
    const end = setTimeout(() => setSweep(null), 900);
    return () => {
      cancelAnimationFrame(start);
      clearTimeout(end);
    };
  }, [active]);

  return (
    <nav aria-label="Views" className="no-print">
      <ul className="m-0 flex list-none items-center gap-0.5 p-0 sm:gap-1">
        {NAV.filter((item) => item.id !== 'delivery' || s.delivery).map((item) => {
          const on = item.id === active;
          return (
            <li key={item.id}>
              <GlareHover
                width="auto"
                height="auto"
                background={on ? C.panel3 : 'transparent'}
                borderRadius="999px"
                borderColor={on ? C.lineStrong : 'transparent'}
                glareColor="#D2F1FA"
                glareOpacity={0.32}
                glareAngle={-30}
                glareSize={300}
                transitionDuration={800}
                playOnce
                sweep={sweep === item.id}
              >
                <a
                  href={item.href()}
                  aria-current={on ? 'page' : undefined}
                  data-testid={`nav-${item.id}`}
                  className={`relative block px-2.5 py-1.5 text-body sm:px-4 font-medium no-underline transition-colors duration-150 ${on ? 'text-ink' : 'text-ink-3 hover:text-ink'}`}
                >
                  {item.label}
                </a>
              </GlareHover>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

export default function Header({ route }: { route: Route }) {
  const s = useSnapshot();
  return (
    <header className="sticky top-0 z-40 border-b border-line bg-bg">
      <div className="mx-auto flex min-h-16 max-w-[1440px] flex-wrap items-center gap-x-5 gap-y-2 px-6 py-3 lg:px-10">
        <a href={href.exec()} className="flex items-center gap-4 no-underline" aria-label="argenx Data Product Delivery, executive overview">
          <img src={wordmark} alt="argenx" width={84} height={18} className="h-[18px] w-auto" />
          <span className="h-5 w-px bg-line-strong" aria-hidden="true" />
          <span className="text-lead font-semibold text-ink">
            Data Product <span className="font-accent font-normal italic text-clear">Delivery</span>
          </span>
        </a>
        {/* From 1280 to 1439 px the line breaks after the week, so the domain picker fits the brand row. */}
        <span className="text-small text-ink-3" data-testid="last-updated">
          Week of {weekOf(s.asOfDate)}
          <span className="xl:max-[1439px]:hidden"> · </span>
          <span className="xl:max-[1439px]:block">
            Updated <time dateTime={s.generatedAt}>{fmtDateTimeZone(s.generatedAt)}</time>
          </span>
        </span>
        {s.notice && (
          <span className="max-w-[56ch] truncate rounded-full border border-line-strong px-3 py-1 text-small text-ink-2" title={s.notice} data-testid="notice">
            {s.notice}
          </span>
        )}
        <div className="ml-auto flex flex-wrap items-center justify-end gap-x-5 gap-y-2 max-sm:ml-0 max-sm:w-full max-sm:justify-start">
          <DomainPicker />
          <NavTabs route={route} />
        </div>
      </div>
    </header>
  );
}
