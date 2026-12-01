/* In-app feedback form (user request 2026-12-01): a small dialog opened from the development banner.
   The page has no server. The answers go as one POST to FEEDBACK_ENDPOINT, a Power Automate flow ("When an HTTP request
   is received") that adds a row to an Excel table; see README, "Feedback form". Without an endpoint the banner opens the
   Microsoft Form instead (FEEDBACK_URL), so the link always works.
   Sent: the answers, the page (hash route) and the time. Never read from the page or the data: names, logins, the
   product list. The e-mail is optional and typed by the respondent. */

import { useEffect, useRef, useState, type FormEvent } from 'react';
import { CloseIcon } from '@/components/Icons';

/** The Microsoft Form: opened when no endpoint is set, and offered when sending fails. */
export const FEEDBACK_URL = 'https://forms.cloud.microsoft/Pages/ResponsePage.aspx?id=iczfKI72E0qyl_yn_DNPKTJ894DrZD1HudGz6Rmbo7dURVBUUExDUDcwNDhBQTNKRFgyRE1CTFBaSy4u';

/** The Power Automate HTTP trigger address. Empty until the flow exists: then the banner links to the Microsoft Form. */
export const FEEDBACK_ENDPOINT = '';

export const ROLES = ['Executive or leadership', 'Domain lead', 'Data product owner (DPO)', 'Engineer or platform', 'Other'] as const;
export const TASK_ANSWERS = ['Yes, easily', 'Yes, but it took effort', 'No, I got stuck', 'I was just looking around'] as const;

export type FeedbackAnswers = { rating: number; fix: string; task: string; wrong: string; role: string; email: string };

export function buildPayload(a: FeedbackAnswers, page: string, now = new Date()) {
  return { submitted: now.toISOString(), page, rating: a.rating, fix: a.fix.trim(), task: a.task, wrong: a.wrong.trim(), role: a.role, email: a.email.trim() };
}

/** Plain text, so the browser sends no preflight; the flow reads the body as JSON. The answer is opaque (no-cors): a
    failure to connect throws, anything else counts as sent. */
export async function sendFeedback(endpoint: string, payload: object, doFetch: typeof fetch = fetch): Promise<void> {
  await doFetch(endpoint, { method: 'POST', mode: 'no-cors', headers: { 'Content-Type': 'text/plain;charset=UTF-8' }, body: JSON.stringify(payload) });
}

const field = 'w-full rounded-control border border-line-strong bg-panel px-3 py-2 text-ink placeholder:text-ink-3 focus:border-clear focus:outline-none';

export default function FeedbackForm({ endpoint = FEEDBACK_ENDPOINT, send = sendFeedback, onClose }: { endpoint?: string; send?: typeof sendFeedback; onClose: () => void }) {
  const [rating, setRating] = useState(0);
  const [fix, setFix] = useState('');
  const [task, setTask] = useState('');
  const [wrong, setWrong] = useState('');
  const [role, setRole] = useState('');
  const [email, setEmail] = useState('');
  const [state, setState] = useState<'edit' | 'sending' | 'sent' | 'failed'>('edit');
  const [missing, setMissing] = useState(false);
  const first = useRef<HTMLInputElement>(null);

  useEffect(() => {
    first.current?.focus();
    const key = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    document.addEventListener('keydown', key);
    return () => document.removeEventListener('keydown', key);
  }, [onClose]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!rating || !fix.trim()) return setMissing(true);
    setMissing(false);
    setState('sending');
    try {
      await send(endpoint, buildPayload({ rating, fix, task, wrong, role, email }, window.location.hash || '#/'));
      setState('sent');
    } catch {
      setState('failed');
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-bg/80 p-4 sm:items-center" onMouseDown={(e) => e.target === e.currentTarget && onClose()} data-testid="feedback-backdrop">
      <div role="dialog" aria-modal="true" aria-labelledby="feedback-title" className="no-print w-full max-w-lg rounded-xl border text-left border-line-strong bg-panel-2 p-5 shadow-2xl" data-testid="feedback-dialog">
        <div className="flex items-start justify-between gap-4">
          <h2 id="feedback-title" className="text-lead font-semibold text-ink">Your feedback</h2>
          <button type="button" onClick={onClose} aria-label="Close" className="flex h-7 w-7 shrink-0 cursor-pointer items-center justify-center rounded-full text-ink-3 hover:bg-panel-3 hover:text-ink">
            <CloseIcon width={16} height={16} />
          </button>
        </div>

        {state === 'sent' ? (
          <div className="mt-4" data-testid="feedback-thanks">
            <p className="text-ink">Thank you. We read every answer.</p>
            <button type="button" onClick={onClose} className="mt-4 h-10 cursor-pointer rounded-control bg-clear px-4 font-semibold text-on-light">Close</button>
          </div>
        ) : (
          <form onSubmit={submit} className="mt-3 space-y-4 text-small text-ink-2" noValidate>
            <p>About two minutes. Only the first two questions are required.</p>

            <fieldset>
              <legend className="mb-1 font-semibold text-ink">How useful is the dashboard for what you need to do? *</legend>
              <div className="flex gap-2" role="radiogroup" aria-label="Usefulness, 1 not useful to 5 very useful">
                {[1, 2, 3, 4, 5].map((n) => (
                  <label key={n} className={`flex h-10 w-10 cursor-pointer items-center justify-center rounded-control border font-semibold ${rating === n ? 'border-clear bg-clear text-on-light' : 'border-line-strong text-ink hover:bg-panel-3'}`}>
                    <input ref={n === 1 ? first : undefined} type="radio" name="rating" value={n} checked={rating === n} onChange={() => setRating(n)} className="sr-only" />
                    {n}
                  </label>
                ))}
              </div>
              <div className="mt-1 flex max-w-[15rem] justify-between text-ink-3"><span>Not useful</span><span>Very useful</span></div>
            </fieldset>

            <label className="block">
              <span className="mb-1 block font-semibold text-ink">What is the one thing we should fix or add first? *</span>
              <textarea value={fix} onChange={(e) => setFix(e.target.value)} rows={3} maxLength={1500} className={field} data-testid="feedback-fix" />
            </label>

            <label className="block">
              <span className="mb-1 block font-semibold text-ink">Did you manage to do what you came for?</span>
              <select value={task} onChange={(e) => setTask(e.target.value)} className={field}>
                <option value="">Choose</option>
                {TASK_ANSWERS.map((t) => <option key={t}>{t}</option>)}
              </select>
            </label>

            <label className="block">
              <span className="mb-1 block font-semibold text-ink">Does any data look wrong or missing? Which product or domain?</span>
              <textarea value={wrong} onChange={(e) => setWrong(e.target.value)} rows={2} maxLength={1500} className={field} />
            </label>

            <div className="grid gap-4 sm:grid-cols-2">
              <label className="block">
                <span className="mb-1 block font-semibold text-ink">Your role</span>
                <select value={role} onChange={(e) => setRole(e.target.value)} className={field}>
                  <option value="">Choose</option>
                  {ROLES.map((r) => <option key={r}>{r}</option>)}
                </select>
              </label>
              <label className="block">
                <span className="mb-1 block font-semibold text-ink">E-mail, if you want a reply</span>
                <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} maxLength={200} autoComplete="off" className={field} />
              </label>
            </div>

            {missing && <p role="alert" className="font-semibold text-sig-orange" data-testid="feedback-missing">Please give a rating and tell us what to fix or add first.</p>}
            {state === 'failed' && (
              <p role="alert" className="font-semibold text-sig-orange" data-testid="feedback-failed">
                It could not be sent. Try again, or <a href={FEEDBACK_URL} target="_blank" rel="noopener noreferrer">answer in the Microsoft Form</a>.
              </p>
            )}

            <div className="flex items-center gap-3">
              <button type="submit" disabled={state === 'sending'} className="h-10 cursor-pointer rounded-control bg-clear px-4 font-semibold text-on-light disabled:opacity-60" data-testid="feedback-submit">
                {state === 'sending' ? 'Sending' : 'Send'}
              </button>
              <button type="button" onClick={onClose} className="h-10 cursor-pointer px-2 text-ink-2 hover:text-ink">Cancel</button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
