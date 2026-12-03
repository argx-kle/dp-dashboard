import { useSnapshot } from '@/lib/context';
import { fmtDateTimeZone } from '@/lib/format';
import { href } from '@/lib/router';

export default function Footer() {
  const s = useSnapshot();
  return (
    <footer className="mt-12 border-t border-line pt-5 pb-8 text-small text-ink-3 print:mt-3 print:pt-2 print:pb-0">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5">
        {/* The time the data was read, not the time the page was built: a pack rebuilt later (a new link, a fix)
            said "Last updated 1 Dec" over GitHub data of 25 Nov (user feedback 2026-12-01). */}
        <span data-testid="last-data">
          {s.delivery ? 'GitHub data read' : 'Last updated'}{' '}
          <time dateTime={s.delivery?.fetchedAt ?? s.generatedAt} className="text-ink-2">{fmtDateTimeZone(s.delivery?.fetchedAt ?? s.generatedAt)}</time> · view only
        </span>
        {/* No sign-off line, draft or approved (user decision 2026-11-25). The sign-off stays in the snapshot. */}
        {/* Pages with their own address but no tab (roadmap 1.2): also reached from the Domains tab. */}
        {s.delivery && (
          <a href={href.delivery()} data-testid="footer-delivery">
            Every data product (Delivery)
          </a>
        )}
        {s.links && (
          <a href={href.dependencies()} data-testid="footer-dependencies">
            Which product reads which
          </a>
        )}
        <a href={href.definitions()} data-testid="footer-definitions">How each number is defined</a>
      </div>
    </footer>
  );
}
