/* Development status strip above the header on every view, the no-data screen and the print.
   Not sticky, no close control: it scrolls away with the page and the sticky header stays the only fixed bar.
   Remove it when the metric definitions are signed off and the CDP app is live for Data & AI leads, confirmed by the
   program lead and logged in BOARD.md (Roadmap decisions, item 1.6).
   Feedback (user request 2026-11-25, form in the app 2026-12-01): the word "here" opens the feedback form in the app
   when FEEDBACK_ENDPOINT is set, and the Microsoft Form in a new tab until then. */

import { useState } from 'react';
import FeedbackForm, { FEEDBACK_ENDPOINT, FEEDBACK_URL } from '@/components/FeedbackForm';

export { FEEDBACK_URL };
export const DEV_BANNER_TEXT = 'In development. Views and definitions can change.';
export const FEEDBACK_TEXT = 'Please submit your feedback';

const LINK = 'font-semibold underline underline-offset-2';

export default function DevBanner({ endpoint = FEEDBACK_ENDPOINT }: { endpoint?: string }) {
  const [open, setOpen] = useState(false);
  return (
    <aside aria-label="Development status" data-testid="dev-banner" className="w-full border-b border-line bg-panel-3 px-4 py-2 text-center text-small text-ink">
      {DEV_BANNER_TEXT} {FEEDBACK_TEXT}{' '}
      {endpoint ? (
        <button type="button" onClick={() => setOpen(true)} aria-haspopup="dialog" data-testid="feedback-link" className={`cursor-pointer ${LINK}`}>
          here
        </button>
      ) : (
        <a href={FEEDBACK_URL} target="_blank" rel="noopener noreferrer" data-testid="feedback-link" className={LINK}>
          here
        </a>
      )}
      .
      {open && <FeedbackForm endpoint={endpoint} onClose={() => setOpen(false)} />}
    </aside>
  );
}
