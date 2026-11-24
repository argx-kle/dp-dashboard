import { useSnapshot } from '@/lib/context';
import { fmtDateTime, fmtDateTimeZone } from '@/lib/format';
import { href } from '@/lib/router';

export default function Footer() {
  const s = useSnapshot();
  return (
    <footer className="mt-12 border-t border-line pt-5 pb-8 text-small text-ink-3 print:mt-3 print:pt-2 print:pb-0">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5">
        <span>
          Last updated <time dateTime={s.generatedAt} className="text-ink-2">{fmtDateTimeZone(s.generatedAt)}</time> · view only
        </span>
        {/* A draft says nothing (user decision 2026-11-24); a signed-off pack says who signed. */}
        {s.signOff.status === 'approved' && (
          <span>
            Signed off by <span className="text-ink-2">{s.signOff.approvedBy}</span>, {fmtDateTime(s.signOff.approvedAt)}
          </span>
        )}
        {/* Pages with their own address but no tab (roadmap 1.2): also reached from the Domains tab. */}
        {s.delivery && (
          <a href={href.delivery()} data-testid="footer-delivery">
            Every repository (Delivery)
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
