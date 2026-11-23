/* #/  Executive overview, for the quarter chosen in the bar at the top (#/?q=2026-Q3; the current quarter by
   default). Row one answers "is the quarter on track, which domain is not"; then every product by domain and
   lifecycle stage beside what needs attention; technical readiness (current week, when the platform files are in
   the inbox); delivery (with a GitHub extract); speed and adoption; the trend by quarter or by week; and how
   complete the inputs are.

   While the register has no gate dates, the gate-based parts (quarter, lifecycle stages, flags, speed and
   adoption, trend) say nothing, so the overview is built from the platform instead. The first screen (16:9) holds
   three headline numbers (on the platform, reached validation, in production) and the hive of products by
   platform stage, sized to fit; below it momentum beside the latest milestones, technical readiness, and
   platform coverage. Deployment reliability (failures) lives at the end of the Delivery view. */

import { useMemo } from 'react';
import QuarterSummary from '@/components/QuarterSummary';
import ReportingStrip from '@/components/Coverage';
import DomainHive from '@/components/DomainHive';
import AttentionList, { DeliveredList, MilestonesList } from '@/components/AttentionList';
import StatStrip, { TechnicalReadiness } from '@/components/StatStrip';
import TrendChart from '@/components/TrendChart';
import { DeliverySummary, KeyMetrics, Momentum } from '@/views/DeliveryView';
import { SnapshotContext, useSnapshot } from '@/lib/context';
import { hasGates } from '@/lib/platform';
import { QuarterContext, pickQuarter, quarterOptions, quarterSnapshot, type QuarterState } from '@/lib/quarter';

/* The first screen (16:9) holds the three headline numbers and the map of products; the rest scrolls. */
function PlatformOverview() {
  return (
    <div className="space-y-6" data-testid="exec-view" data-mode="platform">
      <div className="space-y-4">
        <KeyMetrics />
        <DomainHive />
      </div>
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_380px]">
        <Momentum />
        <MilestonesList />
      </div>
      <TechnicalReadiness />
      <ReportingStrip />
    </div>
  );
}

export default function ExecView({ params }: { params: URLSearchParams }) {
  const s = useSnapshot();
  const quarter = pickQuarter(s, params.get('q'));
  const view = useMemo(() => quarterSnapshot(s, quarter), [s, quarter]);
  const state = useMemo<QuarterState>(() => ({ quarter, current: s.quarter, closed: quarter !== s.quarter, options: quarterOptions(s) }), [quarter, s]);
  if (!hasGates(s)) return <PlatformOverview />;
  return (
    <QuarterContext.Provider value={state}>
      <SnapshotContext.Provider value={view}>
        <div className="space-y-6" data-testid="exec-view" data-quarter={quarter}>
          <QuarterSummary />
          {/* Beside the hive from 1536px only: below that the hive needs the full width to fit one screen. */}
          <div className="grid grid-cols-1 gap-6 2xl:grid-cols-[minmax(0,1fr)_380px]">
            <DomainHive />
            {state.closed ? <DeliveredList from="2xl" /> : <AttentionList from="2xl" />}
          </div>
          <StatStrip />
          <TechnicalReadiness />
          {!state.closed && <DeliverySummary link />}
          <TrendChart />
          <ReportingStrip />
        </div>
      </SnapshotContext.Provider>
    </QuarterContext.Provider>
  );
}
