import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import DevBanner from '@/components/DevBanner';
import FeedbackForm, { buildPayload, sendFeedback } from '@/components/FeedbackForm';

afterEach(cleanup);

const URL = 'https://prod.example/flow';

describe('Feedback form (user request 2026-12-01)', () => {
  it('without an endpoint the banner word "here" is a link to the Microsoft Form, no dialog', () => {
    render(<DevBanner endpoint="" />);
    const link = screen.getByTestId('feedback-link');
    expect(link.tagName).toBe('A');
    expect(link.getAttribute('href')).toContain('forms.cloud.microsoft');
    expect(screen.queryByTestId('feedback-dialog')).toBeNull();
  });

  it('with an endpoint the word "here" opens the form and Escape closes it', () => {
    render(<DevBanner endpoint={URL} />);
    const link = screen.getByTestId('feedback-link');
    expect(link.tagName).toBe('BUTTON');
    expect(link.textContent).toBe('here');
    fireEvent.click(link);
    expect(screen.getByRole('dialog')).toBeTruthy();
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByTestId('feedback-dialog')).toBeNull();
  });

  it('asks for a rating and the one thing to fix before it sends anything', () => {
    const send = vi.fn();
    render(<FeedbackForm endpoint={URL} send={send} onClose={() => {}} />);
    fireEvent.click(screen.getByTestId('feedback-submit'));
    expect(screen.getByTestId('feedback-missing')).toBeTruthy();
    expect(send).not.toHaveBeenCalled();
  });

  it('sends the answers, the page and the time, then says thank you', async () => {
    const send = vi.fn().mockResolvedValue(undefined);
    render(<FeedbackForm endpoint={URL} send={send} onClose={() => {}} />);
    fireEvent.click(screen.getByLabelText('4'));
    fireEvent.change(screen.getByTestId('feedback-fix'), { target: { value: '  Show the owner in the list  ' } });
    fireEvent.click(screen.getByTestId('feedback-submit'));
    await waitFor(() => expect(screen.getByTestId('feedback-thanks')).toBeTruthy());
    const [endpoint, payload] = send.mock.calls[0];
    expect(endpoint).toBe(URL);
    expect(payload).toMatchObject({ rating: 4, fix: 'Show the owner in the list', task: '', wrong: '', role: '', email: '' });
    expect(Object.keys(payload).sort()).toEqual(['email', 'fix', 'page', 'rating', 'role', 'submitted', 'task', 'wrong']);
  });

  it('offers the Microsoft Form when sending fails, and keeps what was typed', async () => {
    const send = vi.fn().mockRejectedValue(new Error('offline'));
    render(<FeedbackForm endpoint={URL} send={send} onClose={() => {}} />);
    fireEvent.click(screen.getByLabelText('2'));
    fireEvent.change(screen.getByTestId('feedback-fix'), { target: { value: 'Faster' } });
    fireEvent.click(screen.getByTestId('feedback-submit'));
    await waitFor(() => expect(screen.getByTestId('feedback-failed')).toBeTruthy());
    expect(screen.getByTestId('feedback-failed').querySelector('a')?.getAttribute('href')).toContain('forms.cloud.microsoft');
    expect((screen.getByTestId('feedback-fix') as HTMLTextAreaElement).value).toBe('Faster');
  });

  it('posts plain text JSON without reading the answer, so the browser sends no preflight', async () => {
    const doFetch = vi.fn().mockResolvedValue({}) as unknown as typeof fetch;
    const payload = buildPayload({ rating: 5, fix: 'x', task: '', wrong: '', role: '', email: '' }, '#/', new Date('2026-12-01T10:00:00Z'));
    await sendFeedback(URL, payload, doFetch);
    const [, init] = (doFetch as unknown as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(init.method).toBe('POST');
    expect(init.mode).toBe('no-cors');
    expect(init.headers['Content-Type']).toContain('text/plain');
    expect(JSON.parse(init.body).submitted).toBe('2026-12-01T10:00:00.000Z');
  });
});
