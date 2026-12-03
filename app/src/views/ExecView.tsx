/* #/  The Executive tab, "Executive summary" (roadmap 1.2), for the quarter chosen in the bar at the top (#/?q=2026-Q3;
   the current quarter by default). Hard news first: is the quarter on track and which domain is not (the quarter
   summary), every product by domain and lifecycle stage beside what needs attention, then the three headline
   platform numbers, speed and adoption, and the trend.

   While the register has no gate dates, the overview is built from the platform: the three headline numbers (on
   the platform, reached validation, in production) and the hive of products by platform stage, sized to fit the
   first screen, with the recent milestones beside it from 1536px.

   Everything else has one home elsewhere: technical readiness and reporting coverage on the Domain deep dive,
   momentum, teams, every data product and reliability on Delivery (#/delivery), the interaction map on
   Dependencies. */

import { useMemo } from 'react';
import QuarterSummary from '@/components/QuarterSummary';
import DomainHive from '@/components/DomainHive';
import AttentionList, { DeliveredList, MilestonesList } from '@/components/AttentionList';
import StatStrip from '@/components/StatStrip';
import TrendChart from '@/components/TrendChart';
import { KeyMetrics } from '@/views/DeliveryView';
import { SnapshotContext, useSnapshot } from '@/lib/context';
import { hasGates } from '@/lib/platform';
import { QuarterContext, pickQuarter, quarterOptions, quarterSnapshot, type QuarterState } from '@/lib/quarter';

/** The page heading (roadmap 1.2): one line, so the first screen keeps its room for the numbers and the map. */
function Heading() {
  return (
    <h1 className="text-heading font-semibold text-ink" data-testid="page-heading">
      Executive summary
    </h1>
  );
}

/* The first screen (16:9) holds the three headline numbers and the map of products, the recent milestones beside
   it from 1536px. */
function PlatformOverview() {
  return (
    <div className="space-y-4 print:space-y-3" data-testid="exec-view" data-mode="platform" data-print="one-page">
      <Heading />
      <KeyMetrics />
      <div className="grid grid-cols-1 gap-6 2xl:grid-cols-[minmax(0,1fr)_380px]">
        <DomainHive />
        <div className="grid min-w-0" data-print="skip">
          <MilestonesList from="2xl" />
        </div>
      </div>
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
        <div className="space-y-6 print:space-y-3" data-testid="exec-view" data-quarter={quarter} data-print="one-page">
          <div className="space-y-4">
            <Heading />
            <QuarterSummary />
          </div>
          {/* Beside the hive from 1536px only: below that the hive needs the full width to fit one screen. */}
          <div className="grid grid-cols-1 gap-6 2xl:grid-cols-[minmax(0,1fr)_380px]">
            <DomainHive />
            <div className="grid min-w-0" data-print="skip">
              {state.closed ? <DeliveredList from="2xl" /> : <AttentionList from="2xl" />}
            </div>
          </div>
          <KeyMetrics />
          <div data-print="skip">
            <StatStrip />
          </div>
          <div data-print="skip">
            <TrendChart />
          </div>
        </div>
      </SnapshotContext.Provider>
    </QuarterContext.Provider>
  );
}
