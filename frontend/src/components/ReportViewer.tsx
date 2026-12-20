import React from 'react';
import { Download, FileSpreadsheet, FileText } from 'lucide-react';
import { downloadFile } from '../services/api';
import { AnalyticsCharts } from './AnalyticsCharts';
import { Column, DataTable } from './DataTables';

interface ReportViewerProps {
  summary: {
    session_count: number;
    participant_count: number;
    total_answers: number;
    total_non_exempt_alerts: number;
    event_breakdown: { event_type: string; count: number }[];
    permission_summary: { total: number; approved: number; pending: number; rejected: number };
    student_reports: {
      session_id: number;
      session_title: string;
      student_id: number;
      student_name: string;
      status: string;
      score: number | null;
      answers_submitted: number;
      proctoring_alerts: number;
      camera_disconnections: number;
      extra_time_minutes: number;
    }[];
  } | null;
  selectedSessionId?: string;
}

export const ReportViewer: React.FC<ReportViewerProps> = ({ summary, selectedSessionId }) => {
  if (!summary) return null;

  const query = selectedSessionId ? `?session_id=${selectedSessionId}` : '';

  const columns: Column<(typeof summary.student_reports)[0]>[] = [
    { key: 'session_title', header: 'Viva Session', render: (r) => <span className="font-medium">{r.session_title}</span> },
    { key: 'student_name', header: 'Student', render: (r) => r.student_name },
    {
      key: 'status',
      header: 'Status',
      render: (r) => (
        <span className="rounded-full bg-blue-500/10 px-2.5 py-0.5 text-xs font-semibold capitalize text-blue-400">
          {r.status}
        </span>
      ),
    },
    { key: 'score', header: 'Score', render: (r) => (r.score !== null ? `${r.score}%` : 'Ungraded') },
    { key: 'answers_submitted', header: 'Answers', render: (r) => r.answers_submitted },
    { key: 'proctoring_alerts', header: 'Alerts', render: (r) => r.proctoring_alerts },
    { key: 'camera_disconnections', header: 'Cam Drops', render: (r) => r.camera_disconnections },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-[#0F172A]">
        <div>
          <h3 className="text-base font-bold text-slate-900 dark:text-white">Examination & Compliance Reports</h3>
          <p className="text-xs text-slate-400">
            Sessions: {summary.session_count} • Participants: {summary.participant_count} • Answers: {summary.total_answers}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => downloadFile(`/api/reports/export/csv${query}`, 'vivaguard_report.csv')}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-700"
          >
            <FileSpreadsheet className="h-4 w-4 text-emerald-400" /> Export CSV
          </button>
          <button
            onClick={() => downloadFile(`/api/reports/export/pdf${query}`, 'vivaguard_report.pdf')}
            className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-500"
          >
            <FileText className="h-4 w-4" /> <Download className="h-3.5 w-3.5" /> Export PDF
          </button>
        </div>
      </div>

      <AnalyticsCharts
        eventBreakdown={summary.event_breakdown}
        permissionSummary={summary.permission_summary}
      />

      <DataTable data={summary.student_reports} columns={columns} emptyText="No student examination reports available." />
    </div>
  );
};
