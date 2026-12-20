import React from 'react';
import { AlertTriangle, CheckCircle2, EyeOff, ShieldAlert } from 'lucide-react';
import { ProctoringEventItem } from '../types';

interface Props {
  events: ProctoringEventItem[];
  onReview?: (eventId: number, status: 'acknowledged' | 'dismissed' | 'flagged', decision: string) => Promise<void>;
}

const SEVERITY_BADGE: Record<string, string> = {
  low: 'bg-sky-500/10 text-sky-400 border-sky-500/30',
  medium: 'bg-amber-500/10 text-amber-400 border-amber-500/30',
  high: 'bg-orange-500/10 text-orange-400 border-orange-500/30',
  critical: 'bg-red-500/10 text-red-400 border-red-500/30',
};

export const EventTimeline: React.FC<Props> = ({ events, onReview }) => {
  if (events.length === 0) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-400 dark:border-slate-800/80 dark:bg-[#0F172A]">
        No proctoring events recorded in this view.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {events.map((ev) => (
        <div
          key={ev.id}
          className="rounded-2xl border border-slate-200 bg-white p-4 transition hover:border-blue-500/40 dark:border-slate-800/80 dark:bg-[#0F172A]"
        >
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1 text-xs font-bold uppercase tracking-wide text-slate-900 dark:text-white">
                  {ev.severity === 'high' || ev.severity === 'critical' ? (
                    <ShieldAlert className="h-4 w-4 text-orange-400" />
                  ) : (
                    <AlertTriangle className="h-4 w-4 text-amber-400" />
                  )}
                  {ev.event_type.replace(/_/g, ' ')}
                </span>
                <span className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold ${SEVERITY_BADGE[ev.severity] || SEVERITY_BADGE.medium}`}>
                  {ev.severity}
                </span>
                <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                  {ev.camera_source} cam
                </span>
                <span className="text-xs font-medium text-blue-500">{ev.student_name}</span>
              </div>
              <p className="text-sm text-slate-700 dark:text-slate-300">{ev.description}</p>
              <div className="flex flex-wrap items-center gap-3 text-xs text-slate-400">
                <span>{new Date(ev.created_at).toLocaleString()}</span>
                <span>Confidence: {(ev.confidence * 100).toFixed(0)}%</span>
                <span>Status: <strong className="text-slate-200">{ev.review_status}</strong></span>
              </div>
              {ev.examiner_decision && (
                <p className="mt-1 text-xs text-emerald-400">Examiner decision: {ev.examiner_decision}</p>
              )}
            </div>

            {onReview && ev.review_status === 'pending' && (
              <div className="flex flex-wrap gap-2">
                <button
                  onClick={() => onReview(ev.id, 'acknowledged', 'Reviewed by examiner — noted for follow-up.')}
                  className="inline-flex items-center gap-1 rounded-xl bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-500"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" /> Acknowledge
                </button>
                <button
                  onClick={() => onReview(ev.id, 'dismissed', 'False positive / benign environment activity.')}
                  className="inline-flex items-center gap-1 rounded-xl border border-slate-600 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-800"
                >
                  <EyeOff className="h-3.5 w-3.5" /> Dismiss
                </button>
                <button
                  onClick={() => onReview(ev.id, 'flagged', 'Escalated for academic integrity review.')}
                  className="inline-flex items-center gap-1 rounded-xl bg-rose-600/90 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-500"
                >
                  Flag
                </button>
              </div>
            )}
          </div>
        </div>
      ))}
    </div>
  );
};
