import React from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

const COLORS = ['#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6'];

interface AnalyticsChartsProps {
  eventBreakdown: { event_type: string; count: number }[];
  permissionSummary?: { approved: number; pending: number; rejected: number };
}

export const AnalyticsCharts: React.FC<AnalyticsChartsProps> = ({
  eventBreakdown,
  permissionSummary,
}) => {
  const permData = permissionSummary
    ? [
        { name: 'Approved', value: permissionSummary.approved },
        { name: 'Pending', value: permissionSummary.pending },
        { name: 'Rejected', value: permissionSummary.rejected },
      ]
    : [];

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800/80 dark:bg-[#0F172A]">
        <h3 className="mb-4 text-sm font-semibold text-slate-900 dark:text-white">
          Proctoring Event Distribution
        </h3>
        {eventBreakdown.length === 0 ? (
          <div className="flex h-56 items-center justify-center text-sm text-slate-400">
            No proctoring alerts recorded yet.
          </div>
        ) : (
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={eventBreakdown}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.25} />
                <XAxis dataKey="event_type" tick={{ fontSize: 11, fill: '#94a3b8' }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#94a3b8' }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#0f172a',
                    borderColor: '#334155',
                    borderRadius: '12px',
                    color: '#f8fafc',
                  }}
                />
                <Bar dataKey="count" radius={[6, 6, 0, 0]} fill="#3b82f6" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {permissionSummary && (
        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800/80 dark:bg-[#0F172A]">
          <h3 className="mb-4 text-sm font-semibold text-slate-900 dark:text-white">
            PS3 AI Agent Permission Decisions
          </h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={permData} dataKey="value" nameKey="name" cx="50%" cy="50%" innerRadius={48} outerRadius={80} paddingAngle={4}>
                  {permData.map((_, idx) => (
                    <Cell key={idx} fill={COLORS[idx % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#0f172a',
                    borderColor: '#334155',
                    borderRadius: '12px',
                    color: '#f8fafc',
                  }}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}
    </div>
  );
};
