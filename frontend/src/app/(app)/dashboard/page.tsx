'use client';

import { useQuery } from '@tanstack/react-query';
import { getSummary } from '@/lib/api';
import { LiveFeedPanel } from '@/components/live-feed/LiveFeedPanel';
import { DefectRateChart } from '@/components/analytics/DefectRateChart';

function StatCard({
  label,
  value,
  sub,
  accent,
}: {
  label: string;
  value: string | number;
  sub?: string;
  accent?: string;
}) {
  return (
    <div className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm">
      <p className="text-xs font-medium uppercase tracking-wide text-gray-500">{label}</p>
      <p className={`mt-2 text-2xl font-bold ${accent ?? 'text-gray-800'}`}>{value}</p>
      {sub && <p className="mt-0.5 text-xs text-gray-500">{sub}</p>}
    </div>
  );
}

export default function DashboardPage() {
  const midnight = new Date();
  midnight.setHours(0, 0, 0, 0);
  const since = midnight.toISOString();

  // Counted by the database: a page of rows would stop at the page size
  const { data: today } = useQuery({
    queryKey: ['summary', since],
    queryFn: () => getSummary(since),
    refetchInterval: 30_000,
  });

  const defectRate = today?.inspections ? (today.defects / today.inspections) * 100 : null;
  const avgTime = today?.avg_processing_time_ms ?? null;

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-bold text-gray-900">Dashboard</h1>
        <p className="mt-1 text-sm text-gray-500">
          {new Date().toLocaleDateString('en-US', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' })}
        </p>
      </div>

      {/* Stat cards */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard
          label="Inspections Today"
          value={today ? today.inspections.toLocaleString() : '—'}
          sub="Since midnight"
        />
        <StatCard
          label="Defect Rate"
          value={defectRate === null ? '—' : `${defectRate.toFixed(1)}%`}
          sub="Of today's inspections"
          accent={
            defectRate === null ? undefined : defectRate > 10 ? 'text-red-600' : 'text-green-600'
          }
        />
        <StatCard
          label="Active Cameras"
          value={today?.active_cameras ?? '—'}
          sub="Cameras with a result today"
        />
        <StatCard
          label="Avg Latency"
          value={avgTime === null ? '—' : `${avgTime.toFixed(0)} ms`}
          sub="Per inspection, all three models"
        />
      </div>

      {/* Main grid */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Chart spans 2 cols */}
        <div className="lg:col-span-2">
          <DefectRateChart />
        </div>

        {/* Live feed */}
        <div className="min-h-0 lg:h-[360px]">
          <LiveFeedPanel />
        </div>
      </div>
    </div>
  );
}
