import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  Accessibility,
  ArrowLeft,
  BookOpen,
  Clock,
  Download,
  Play,
  Plus,
  Shuffle,
  Sparkles,
  Square,
  UserCheck,
  Users,
  Video,
} from 'lucide-react';
import { DashboardCards, StatCardItem } from '../components/DashboardCards';
import { Column, DataTable } from '../components/DataTables';
import { DualCameraMonitor } from '../components/DualCameraMonitor';
import { EventTimeline } from '../components/EventTimeline';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { QuestionCard } from '../components/QuestionCard';
import { useAuth } from '../context/AuthContext';
import { useEventWebSocket } from '../hooks/useWebSocket';
import { apiRequest, downloadFile } from '../services/api';
import { ProctoringEventItem, QuestionItem, User } from '../types';

export const VivaSessionDetailsPage: React.FC = () => {
  const { sessionId } = useParams<{ sessionId: string }>();
  const navigate = useNavigate();
  const { user } = useAuth();

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [banner, setBanner] = useState('');
  const [detail, setDetail] = useState<any>(null);
  const [events, setEvents] = useState<ProctoringEventItem[]>([]);
  const [allStudents, setAllStudents] = useState<User[]>([]);
  const [enrollStudentId, setEnrollStudentId] = useState<string>('');
  const [activeSection, setActiveSection] = useState<'overview' | 'questions' | 'monitor'>('overview');
  const [busyAction, setBusyAction] = useState(false);

  const canViewSessionDetails = user?.role === 'examiner' || user?.role === 'admin';

  const loadDetail = useCallback(async () => {
    if (!sessionId || !canViewSessionDetails) {
      setLoading(false);
      return;
    }
    try {
      setError('');
      const [det, evs, stus] = await Promise.all([
        apiRequest(`/api/viva/${sessionId}`),
        apiRequest<ProctoringEventItem[]>(`/api/proctoring/events?session_id=${sessionId}`),
        apiRequest<User[]>('/api/students/'),
      ]);
      setDetail(det);
      setEvents(evs);
      setAllStudents(stus);
    } catch (err: any) {
      setError(err?.message || 'Failed to load viva session details.');
    } finally {
      setLoading(false);
    }
  }, [sessionId, canViewSessionDetails]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  const { connected: wsConnected } = useEventWebSocket(sessionId || null, (msg) => {
    if (msg.event && msg.event !== 'connected') {
      loadDetail();
    }
  });

  useEffect(() => {
    if (wsConnected || activeSection === 'monitor') {
      loadDetail();
    }
  }, [wsConnected, activeSection, loadDetail]);

  if (loading) return <LoadingSpinner label="Loading Viva Session Details..." />;

  if (error || !detail) {
    return (
      <div className="space-y-4">
        <button
          onClick={() => navigate(user?.role === 'admin' ? '/admin/sessions' : '/examiner')}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-700 px-3.5 py-2 text-xs font-semibold hover:bg-slate-800"
        >
          <ArrowLeft className="h-4 w-4" /> Back to Viva Sessions
        </button>
        <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 text-sm text-rose-300">
          {error || 'Session not found.'}
        </div>
      </div>
    );
  }

  const backPath = user?.role === 'admin' ? '/admin/sessions' : '/examiner';

  const handleStartSession = async () => {
    setBusyAction(true);
    try {
      await apiRequest(`/api/viva/${detail.id}/start`, { method: 'POST' });
      setBanner('Session started and live for enrolled students.');
      await loadDetail();
    } finally {
      setBusyAction(false);
    }
  };

  const handleEndSession = async () => {
    setBusyAction(true);
    try {
      await apiRequest(`/api/viva/${detail.id}/end`, { method: 'POST' });
      setBanner('Session marked as completed.');
      await loadDetail();
    } finally {
      setBusyAction(false);
    }
  };

  const handleRandomize = async () => {
    setBusyAction(true);
    try {
      await apiRequest(`/api/viva/${detail.id}/randomize`, { method: 'POST' });
      setBanner('Randomized unique question sequences assigned to all enrolled students.');
      await loadDetail();
    } finally {
      setBusyAction(false);
    }
  };

  const handleEnrollStudent = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!enrollStudentId) return;
    setBusyAction(true);
    try {
      await apiRequest(`/api/viva/${detail.id}/enroll`, {
        method: 'POST',
        body: JSON.stringify({ student_ids: [Number(enrollStudentId)] }),
      });
      setEnrollStudentId('');
      setBanner('Student enrolled and assigned randomized questions + QR pairing token.');
      await loadDetail();
    } finally {
      setBusyAction(false);
    }
  };

  const handleGenerateQuestions = async () => {
    setBusyAction(true);
    try {
      const res = await apiRequest<{ questions: any[]; status_message: string }>('/api/questions/generate', {
        method: 'POST',
        body: JSON.stringify({
          session_id: detail.id,
          subject: detail.subject,
          topic: detail.topic,
          count: 3,
          difficulty: 'mixed',
        }),
      });
      setBanner(`Generated ${res.questions.length} questions. ${res.status_message}`);
      setActiveSection('questions');
      await loadDetail();
    } finally {
      setBusyAction(false);
    }
  };

  const handleApproveQuestion = async (qId: number, approved: boolean) => {
    await apiRequest(`/api/questions/${qId}/review`, {
      method: 'PATCH',
      body: JSON.stringify({ is_approved: approved }),
    });
    await loadDetail();
  };

  const handleDeleteQuestion = async (qId: number) => {
    await apiRequest(`/api/questions/${qId}`, { method: 'DELETE' });
    await loadDetail();
  };

  const handleReviewEvent = async (
    eventId: number,
    reviewStatus: 'acknowledged' | 'dismissed' | 'flagged',
    decision: string
  ) => {
    await apiRequest(`/api/proctoring/events/${eventId}/review`, {
      method: 'PATCH',
      body: JSON.stringify({ review_status: reviewStatus, examiner_decision: decision }),
    });
    await loadDetail();
  };

  const participants: any[] = detail.participants || [];
  const questions: QuestionItem[] = detail.questions || [];
  const enrolledIds = new Set(participants.map((p) => p.student_id));
  const availableStudents = allStudents.filter((s) => !enrolledIds.has(s.id));

  const statusColors: Record<string, string> = {
    scheduled: 'bg-amber-500/15 text-amber-400 border-amber-500/30',
    active: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
    completed: 'bg-blue-500/15 text-blue-400 border-blue-500/30',
    cancelled: 'bg-rose-500/15 text-rose-400 border-rose-500/30',
  };

  const statCards: StatCardItem[] = [
    {
      label: 'Examiner',
      value: detail.examiner_name || 'Assigned Examiner',
      subtext: detail.subject,
      icon: <UserCheck className="h-5 w-5" />,
      accent: 'indigo',
    },
    {
      label: 'Duration',
      value: `${detail.duration_minutes} min`,
      subtext: detail.require_dual_camera ? 'Dual-Camera Required' : 'Primary Camera',
      icon: <Clock className="h-5 w-5" />,
      accent: 'blue',
    },
    {
      label: 'Enrolled Students',
      value: participants.length,
      subtext: `${participants.filter((p) => p.status === 'completed').length} completed`,
      icon: <Users className="h-5 w-5" />,
      accent: 'emerald',
    },
    {
      label: 'Session Questions',
      value: `${questions.filter((q) => q.is_approved).length} / ${questions.length}`,
      subtext: `Target: ${detail.question_count} per student`,
      icon: <BookOpen className="h-5 w-5" />,
      accent: 'amber',
    },
  ];

  const participantCols: Column<any>[] = [
    {
      key: 'student',
      header: 'Student',
      render: (p) => (
        <div>
          <p className="font-semibold">{p.student_name}</p>
          <p className="text-xs text-slate-400">
            {p.student_code} • {p.student_email}
          </p>
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Exam Status',
      render: (p) => (
        <span className="rounded-full bg-blue-500/10 px-2.5 py-0.5 text-xs font-semibold capitalize text-blue-400">
          {p.status}
        </span>
      ),
    },
    {
      key: 'cameras',
      header: 'Cameras (Primary / Mobile)',
      render: (p) => (
        <div className="flex items-center gap-2 text-xs">
          <span className={p.camera?.primary_status === 'connected' ? 'text-emerald-400' : 'text-slate-400'}>
            Primary: {p.camera?.primary_status || 'disconnected'}
          </span>
          <span className="text-slate-600">|</span>
          <span className={p.camera?.secondary_status === 'connected' ? 'text-emerald-400' : 'text-slate-400'}>
            Mobile: {p.camera?.secondary_status || 'disconnected'}
          </span>
        </div>
      ),
    },
    {
      key: 'accessibility',
      header: 'Accommodations',
      render: (p) =>
        p.accessibility?.eye_contact_exemption || p.accessibility?.head_movement_exemption || p.extra_time_minutes > 0 ? (
          <span className="inline-flex items-center gap-1 rounded-full bg-indigo-500/15 px-2.5 py-0.5 text-xs font-medium text-indigo-300">
            <Accessibility className="h-3.5 w-3.5" /> +{p.extra_time_minutes}m
          </span>
        ) : (
          <span className="text-xs text-slate-400">Standard</span>
        ),
    },
    {
      key: 'score',
      header: 'Score',
      render: (p) => (p.score !== null && p.score !== undefined ? `${p.score}%` : 'Pending'),
    },
  ];

  return (
    <div className="space-y-6">
      {/* Top Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          onClick={() => navigate(backPath)}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
        >
          <ArrowLeft className="h-4 w-4" /> Back to Viva Sessions
        </button>

        {/* Status-driven Action Buttons */}
        <div className="flex flex-wrap items-center gap-2">
          {detail.status === 'scheduled' && (
            <button
              disabled={busyAction}
              onClick={handleStartSession}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
            >
              <Play className="h-4 w-4" /> Start Session
            </button>
          )}
          {detail.status === 'active' && (
            <>
              <button
                onClick={() => setActiveSection('monitor')}
                className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500"
              >
                <Video className="h-4 w-4" /> Join Live Monitor
              </button>
              <button
                disabled={busyAction}
                onClick={handleEndSession}
                className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-500 disabled:opacity-50"
              >
                <Square className="h-4 w-4" /> End Session
              </button>
            </>
          )}
          <button
            disabled={busyAction}
            onClick={handleRandomize}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800 disabled:opacity-50"
          >
            <Shuffle className="h-4 w-4 text-blue-400" /> Randomize Questions
          </button>
          <button
            onClick={() => downloadFile(`/api/reports/export/csv?session_id=${detail.id}`, `session_${detail.id}_report.csv`)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800"
          >
            <Download className="h-4 w-4 text-emerald-400" /> CSV
          </button>
          <button
            onClick={() => downloadFile(`/api/reports/export/pdf?session_id=${detail.id}`, `session_${detail.id}_report.pdf`)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800"
          >
            <Download className="h-4 w-4 text-blue-400" /> PDF
          </button>
        </div>
      </div>

      {banner && (
        <div className="flex items-center justify-between rounded-xl border border-blue-500/30 bg-blue-500/10 px-4 py-3 text-xs font-medium text-blue-300">
          <span>{banner}</span>
          <button onClick={() => setBanner('')} className="hover:underline">Dismiss</button>
        </div>
      )}

      {/* Header Card */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-[#0F172A]">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="rounded-lg bg-blue-600/15 px-2.5 py-1 font-mono text-xs font-bold text-blue-400">
                Session #{detail.id}
              </span>
              <span
                className={`rounded-full border px-3 py-0.5 text-xs font-semibold uppercase ${
                  statusColors[detail.status] || statusColors.scheduled
                }`}
              >
                {detail.status}
              </span>
            </div>
            <h1 className="mt-2 text-2xl font-bold text-slate-900 dark:text-white">{detail.title}</h1>
            <p className="mt-1 text-sm text-slate-400">
              {detail.subject} • {detail.topic}
            </p>
            {detail.description && (
              <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">{detail.description}</p>
            )}
          </div>
          <div className="text-right text-xs text-slate-400">
            {detail.start_time && <p>Started: {new Date(detail.start_time).toLocaleString()}</p>}
            {detail.end_time && <p>Ended: {new Date(detail.end_time).toLocaleString()}</p>}
          </div>
        </div>
      </div>

      <DashboardCards cards={statCards} />

      {/* Section Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3 dark:border-slate-800">
        {[
          { id: 'overview' as const, label: `Students (${participants.length})` },
          { id: 'questions' as const, label: `Questions (${questions.length})` },
          { id: 'monitor' as const, label: `Live Cameras & Events (${events.length})` },
        ].map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveSection(tab.id)}
            className={`rounded-xl px-4 py-2 text-xs font-semibold transition ${
              activeSection === tab.id
                ? 'bg-blue-600 text-white'
                : 'bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Students Section */}
      {activeSection === 'overview' && (
        <div className="space-y-4">
          {availableStudents.length > 0 && (
            <form
              onSubmit={handleEnrollStudent}
              className="flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-[#0F172A]"
            >
              <span className="text-xs font-semibold text-slate-400">Enroll Additional Student:</span>
              <select
                value={enrollStudentId}
                onChange={(e) => setEnrollStudentId(e.target.value)}
                required
                className="rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-900"
              >
                <option value="">Select student...</option>
                {availableStudents.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.full_name} ({s.email})
                  </option>
                ))}
              </select>
              <button
                type="submit"
                disabled={busyAction}
                className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-blue-500"
              >
                <Plus className="h-3.5 w-3.5" /> Enroll Student
              </button>
            </form>
          )}
          <DataTable
            data={participants}
            columns={participantCols}
            emptyText="No students enrolled in this session yet."
          />
        </div>
      )}

      {/* Questions Section */}
      {activeSection === 'questions' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-base font-bold">Session Viva Questions ({questions.length})</h3>
            <button
              disabled={busyAction}
              onClick={handleGenerateQuestions}
              className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
            >
              <Sparkles className="h-4 w-4" /> Generate 3 AI Questions
            </button>
          </div>
          {questions.length === 0 ? (
            <div className="rounded-2xl border border-slate-800 bg-[#0F172A] p-8 text-center text-sm text-slate-400">
              No questions assigned to this session yet. Click "Generate 3 AI Questions" above to add some.
            </div>
          ) : (
            <div className="space-y-3">
              {questions.map((q) => (
                <QuestionCard
                  key={q.id}
                  question={q}
                  onApprove={handleApproveQuestion}
                  onDelete={handleDeleteQuestion}
                />
              ))}
            </div>
          )}
        </div>
      )}

      {/* Live Cameras & Events Section */}
      {activeSection === 'monitor' && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            {participants.map((p) => (
              <DualCameraMonitor
                key={p.id}
                studentName={p.student_name}
                pairingToken={p.camera?.pairing_token || ''}
                primaryStatus={p.camera?.primary_status || 'disconnected'}
                secondaryStatus={p.camera?.secondary_status || 'disconnected'}
                disconnectionCount={p.camera?.disconnection_count || 0}
              />
            ))}
          </div>
          <div>
            <h3 className="mb-3 text-base font-bold">Proctoring Event Timeline</h3>
            <EventTimeline events={events} onReview={handleReviewEvent} />
          </div>
        </div>
      )}
    </div>
  );
};
