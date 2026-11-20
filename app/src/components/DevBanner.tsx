/* Development status strip above the header on every view, the no-data screen and the print.
   Not sticky, no close control: it scrolls away with the page and the sticky header stays the only fixed bar.
   Remove it when the metric definitions are signed off and the CDP app is live for Data & AI leads, confirmed by the
   program lead and logged in BOARD.md (Roadmap decisions, item 1.6). */

export const DEV_BANNER_TEXT = 'In development. Views and definitions can change.';

export default function DevBanner() {
  return (
    <aside aria-label="Development status" data-testid="dev-banner" className="w-full border-b border-line bg-panel-3 px-4 py-2 text-center text-small text-ink">
      {DEV_BANNER_TEXT}
    </aside>
  );
}
