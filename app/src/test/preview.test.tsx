import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen, within } from '@testing-library/react';
import { SnapshotContext } from '@/lib/context';
import ProductPreview from '@/components/ProductPreview';
import { envWindow } from '@/lib/platform';
import { successLine, successShare } from '@/lib/format';
import githubGolden from '../../../tests/fixtures/golden/github-2026-W41.json';
import type { ProductRow, Snapshot } from '@/types/snapshot';

afterEach(cleanup);

// Platform mode (no gate dates), as on the real weeks
const gs = githubGolden as unknown as Snapshot;
const ng = { ...gs, products: gs.products.map((p) => ({ ...p, gates: [] })) } as Snapshot;

const card = (p: ProductRow, s: Snapshot = ng) => {
  render(
    <SnapshotContext.Provider value={s}>
      <ProductPreview product={p} left="0px" top="0px" width={320} />
    </SnapshotContext.Provider>,
  );
  return screen.getByTestId('product-preview');
};

describe('Hover card on the map (user decisions 2026-12-01)', () => {
  const withGithub = ng.products.filter((p) => p.github);

  it('says nothing about production when the product never reached it ("Never" was noise)', () => {
    const never = withGithub.find((p) => !p.github!.lastProdDeploy)!;
    expect(never, 'fixture has a product never in production').toBeTruthy();
    const c = card(never);
    expect(c.textContent).not.toMatch(/Never|Last in production/);
  });

  it('shows the last production deployment when there is one', () => {
    const prod = withGithub.find((p) => p.github!.lastProdDeploy)!;
    expect(card(prod)).toHaveTextContent('Last in production');
  });

  it('shows one line: total deployments and the share that succeeded, no split by environment, never red (2026-12-01)', () => {
    for (const p of withGithub) {
      const c = card(p);
      const line = within(c).getByTestId('preview-deploys');
      expect(c.querySelector('.text-sig-red')).toBeNull();
      expect(c.textContent).not.toContain('NextData');
      const rows = envWindow(ng, p);
      const ok = rows.reduce((a, r) => a + r.ok, 0);
      const total = rows.reduce((a, r) => a + r.ok + r.failed, 0);
      expect(line.textContent).toBe(total === 0 ? 'None' : `${total} · ${successShare(ok, total) ?? ok} succeeded`);
      expect(line.closest('div')).toHaveTextContent('Deployments, 30 days');
      cleanup();
    }
  });

  it('gives a share only from 10 deployments, never 100% with a failure or 0% with a success', () => {
    expect(successLine(1, 2)).toBe('1 of 2 succeeded');
    expect(successLine(9, 9)).toBe('9 of 9 succeeded');
    expect(successLine(43, 50)).toBe('86% of 50 succeeded');
    expect(successLine(1806, 1807)).toBe('99% of 1,807 succeeded');
    expect(successShare(1, 1000)).toBe('1%');
    expect(successShare(0, 12)).toBe('0%');
    expect(successShare(12, 12)).toBe('100%');
  });

  it('envWindow keeps the path order and adds up to the product row', () => {
    for (const p of withGithub) {
      const rows = envWindow(ng, p);
      const order = ['Dev', 'Validation', 'Production'].filter((l) => rows.some((r) => r.label === l));
      expect(rows.map((r) => r.label)).toEqual(order);
      const repo = ng.delivery!.repos.find((r) => r.name === p.github!.repo)!;
      const onPath = repo.envs.filter((e) => ng.delivery!.envs.find((x) => x.id === e.env)?.path);
      expect(rows.reduce((a, r) => a + r.ok + r.failed, 0)).toBe(onPath.reduce((a, e) => a + e.deploys30d, 0));
    }
  });
});

describe('Successful deployments caption keeps one total (user feedback 2026-12-01)', () => {
  it('says who the successes came from out of the same total as the rest of the page', async () => {
    const { deployedCaption } = await import('@/views/DeliveryView');
    expect(deployedCaption(100, 100, 30)).toBe('by all 100 data products');
    expect(deployedCaption(97, 100, 30)).toBe('by 97 data products; 3 had no successful deployment in 30 days');
  });
});
