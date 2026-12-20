
import React, { useCallback, useEffect, useState } from 'react';
import {
  Accessibility,
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  ClipboardCheck,
  Play,
  Plus,
  Shuffle,
  Square,
  Users,
  Video,
} from 'lucide-react';
import { AccessibilityPanel } from '../../components/AccessibilityPanel';
import { DashboardCards, StatCardItem } from '../../components/DashboardCards';
import { DualCameraMonitor } from '../../components/DualCameraMonitor';
import { EventTimeline } from '../../components/EventTimeline';
import { LoadingSpinner } from '../../components/LoadingSpinner';
import { QuestionCard } from '../../components/QuestionCard';
import { QuestionGenerator } from '../../components/QuestionGenerator';
import { ReportViewer } from '../../components/ReportViewer';
import { useAuth } from '../../context/AuthContext';
import { useEventWebSocket } from '../../hooks/useWebSocket';
import { apiRequest } from '../../services/api';
import {
  AccessibilityConfig,
  ProctoringEventItem,
  QuestionItem,
  User,
  VivaSession,
} from '../../types';

export type ExaminerTab =
  | 'overview'
  | 'monitor'
  | 'questions'
  | 'answers'
  | 'accessibility'
  | 'reports';

const DEFAULT_SESSION = {
  title: '',
  subject: 'Operating Systems',
  topic: '',
  duration_minutes: 30,
  question_count: 5,
  difficulty_mix: {
    basic: 2,
    intermediate: 2,
    advanced: 1,
  },
  student_ids: [] as number[],
};

export const ExaminerDashboard: React.FC<{ activeTab: ExaminerTab }> = ({ activeTab }) => {
  const { user } = useAuth();
  const canFetchExaminerData = user?.role === 'examiner' || user?.role === 'admin';

  const [loading, setLoading] = useState(true);
  const [overview, setOverview] = useState<any>(null);
  const [sessions, setSessions] = useState<VivaSession[]>([]);
  const [selectedSessionId, setSelectedSessionId] = useState<number | null>(null);
  const [sessionDetail, setSessionDetail] = useState<any>(null);
  const [students, setStudents] = useState<User[]>([]);
  const [questions, setQuestions] = useState<QuestionItem[]>([]);
  const [events, setEvents] = useState<ProctoringEventItem[]>([]);
  const [answers, setAnswers] = useState<any[]>([]);
  const [a11yList, setA11yList] = useState<AccessibilityConfig[]>([]);
  const [selectedA11y, setSelectedA11y] = useState<AccessibilityConfig | null>(null);
  const [reportSummary, setReportSummary] = useState<any>(null);
  const [banner, setBanner] = useState('');

  // Create session form
  const [newSession, setNewSession] = useState(DEFAULT_SESSION);

  // Manual question form
  const [manualQ, setManualQ] = useState({
    subject: 'Operating Systems',
    topic: '',
    category: 'conceptual',
    difficulty: 'medium',
    question_text: '',
    expected_answer_points: '',
  });

  // Grade draft state
  const [gradeDrafts, setGradeDrafts] = useState<
    Record<number, { score: string; feedback: string }>
  >({});

  const difficultyTotal =
    newSession.difficulty_mix.basic +
    newSession.difficulty_mix.intermediate +
    newSession.difficulty_mix.advanced;

  const difficultyIsValid = difficultyTotal === newSession.question_count;

  const loadBase = useCallback(async () => {
    if (!canFetchExaminerData) {
      setLoading(false);
      return;
    }

    setLoading(true);

    try {
      const [ov, vs, stus, qs, evs, a11y, rep] = await Promise.all([
        apiRequest('/api/examiners/overview'),
        apiRequest<VivaSession[]>('/api/viva/'),
        apiRequest<User[]>('/api/students/'),
        apiRequest<QuestionItem[]>('/api/questions/'),
        apiRequest<ProctoringEventItem[]>('/api/proctoring/events'),
        apiRequest<AccessibilityConfig[]>('/api/accessibility/'),
        apiRequest('/api/reports/summary'),
      ]);

      setOverview(ov);
      setSessions(vs);
      setStudents(stus);
      setQuestions(qs);
      setEvents(evs);
      setA11yList(a11y);
      setReportSummary(rep);

      if (a11y.length > 0) {
        setSelectedA11y((prev) => prev || a11y[0]);
      }

      if (vs.length > 0) {
        const active = vs.find((s) => s.status === 'active') || vs[0];
        setSelectedSessionId((prev) => (prev === null ? active.id : prev));
      }
    } catch (err: any) {
      console.error(
        '[ExaminerDashboard] Failed to load dashboard data:',
        err?.message || err
      );
    } finally {
      setLoading(false);
    }
  }, [canFetchExaminerData]);

  const loadSessionSpecific = useCallback(
    async (sid: number | null) => {
      if (!sid || !canFetchExaminerData) return;

      try {
        const [det, ans, evs] = await Promise.all([
          apiRequest(`/api/viva/${sid}`),
          apiRequest<any[]>(`/api/viva/${sid}/answers`),
          apiRequest<ProctoringEventItem[]>(
            `/api/proctoring/events?session_id=${sid}`
          ),
        ]);

        setSessionDetail(det);
        setAnswers(ans);
        setEvents(evs);
      } catch (err: any) {
        console.warn(
          '[ExaminerDashboard] Failed to load session details:',
          err?.message || err
        );
      }
    },
    [canFetchExaminerData]
  );

  useEffect(() => {
    loadBase();
  }, [loadBase]);

  useEffect(() => {
    loadSessionSpecific(selectedSessionId);
  }, [selectedSessionId, loadSessionSpecific]);

  const { connected: wsConnected } = useEventWebSocket(
    selectedSessionId ? String(selectedSessionId) : 'global',
    (msg) => {
      if (msg.event && msg.event !== 'connected') {
        loadSessionSpecific(selectedSessionId);
        loadBase();
      }
    }
  );

  useEffect(() => {
    if ((wsConnected || activeTab === 'monitor') && selectedSessionId) {
      loadSessionSpecific(selectedSessionId);
    }
  }, [wsConnected, activeTab, selectedSessionId, loadSessionSpecific]);

  const handleCreateSession = async (e: React.FormEvent) => {
    e.preventDefault();

    if (difficultyTotal !== newSession.question_count) {
      setBanner(
        `Please make Easy + Medium + Hard equal Total Questions (${newSession.question_count}).`
      );
      return;
    }

    if (
      newSession.question_count < 1 ||
      newSession.question_count > 30 ||
      newSession.duration_minutes < 5 ||
      newSession.duration_minutes > 180
    ) {
      setBanner('Please enter valid question count and duration.');
      return;
    }

    try {
      const payload = {
        ...newSession,
        difficulty_mix: {
          basic: newSession.difficulty_mix.basic,
          intermediate: newSession.difficulty_mix.intermediate,
          advanced: newSession.difficulty_mix.advanced,
        },
      };

      console.log('[CREATE SESSION] Sending:', payload);

      const created = await apiRequest<{ id: number; title: string }>(
        '/api/viva/',
        {
          method: 'POST',
          body: JSON.stringify(payload),
        }
      );

      console.log('[CREATE SESSION] Success:', created);

      setNewSession({
        ...DEFAULT_SESSION,
        difficulty_mix: { ...DEFAULT_SESSION.difficulty_mix },
        student_ids: [],
      });

      setSelectedSessionId(created.id);
      setBanner(`SUCCESS: Created viva session "${created.title}".`);

      await loadBase();
    } catch (err: any) {
      console.error('[CREATE SESSION ERROR]', err);
      setBanner(`CREATE FAILED: ${err?.message || String(err)}`);
    }
  };

  const handleStartSession = async (id: number) => {
    try {
      await apiRequest(`/api/viva/${id}/start`, { method: 'POST' });
      setBanner('Viva session started and live for enrolled students.');
      await loadBase();
      await loadSessionSpecific(id);
    } catch (err: any) {
      setBanner(`START FAILED: ${err?.message || String(err)}`);
    }
  };

  const handleEndSession = async (id: number) => {
    try {
      await apiRequest(`/api/viva/${id}/end`, { method: 'POST' });
      setBanner('Viva session marked completed.');
      await loadBase();
      await loadSessionSpecific(id);
    } catch (err: any) {
      setBanner(`END FAILED: ${err?.message || String(err)}`);
    }
  };

  const handleRerandomize = async (id: number) => {
    try {
      await apiRequest(`/api/viva/${id}/randomize`, { method: 'POST' });
      setBanner('Assigned randomized unique question sequences to all enrolled students.');
      await loadSessionSpecific(id);
    } catch (err: any) {
      setBanner(`RANDOMIZE FAILED: ${err?.message || String(err)}`);
    }
  };

  const handleReviewEvent = async (
    eventId: number,
    reviewStatus: 'acknowledged' | 'dismissed' | 'flagged',
    decision: string
  ) => {
    await apiRequest(`/api/proctoring/events/${eventId}/review`, {
      method: 'PATCH',
      body: JSON.stringify({
        review_status: reviewStatus,
        examiner_decision: decision,
      }),
    });

    await loadSessionSpecific(selectedSessionId);
  };

  const handleApproveQuestion = async (id: number, approved: boolean) => {
    await apiRequest(`/api/questions/${id}/review`, {
      method: 'PATCH',
      body: JSON.stringify({ is_approved: approved }),
    });

    await loadBase();
  };

  const handleDeleteQuestion = async (id: number) => {
    await apiRequest(`/api/questions/${id}`, { method: 'DELETE' });
    await loadBase();
  };

  const handleAddManualQuestion = async (e: React.FormEvent) => {
    e.preventDefault();

    try {
      await apiRequest('/api/questions/', {
        method: 'POST',
        body: JSON.stringify({
          ...manualQ,
          session_id: selectedSessionId,
          is_approved: true,
        }),
      });

      setManualQ({
        ...manualQ,
        topic: '',
        question_text: '',
        expected_answer_points: '',
      });

      setBanner('Question added and approved.');
      await loadBase();
    } catch (err: any) {
      setBanner(`QUESTION ADD FAILED: ${err?.message || String(err)}`);
    }
  };

  const handleGradeAnswer = async (answerId: number) => {
    const draft = gradeDrafts[answerId] || {
      score: '85',
      feedback: 'Clear explanation.',
    };

    await apiRequest(`/api/viva/answers/${answerId}/grade`, {
      method: 'PATCH',
      body: JSON.stringify({
        score: Number(draft.score),
        examiner_feedback: draft.feedback,
      }),
    });

    setBanner('Answer graded and student score updated.');
    await loadSessionSpecific(selectedSessionId);
  };

  const handleSaveA11y = async () => {
    if (!selectedA11y) return;

    await apiRequest(
      `/api/accessibility/student/${selectedA11y.student_id}`,
      {
        method: 'PUT',
        body: JSON.stringify({
          ...selectedA11y,
          approval_status: 'approved',
        }),
      }
    );

    setBanner(
      `Accessibility accommodation approved for ${selectedA11y.student_name}.`
    );

    await loadBase();
  };

  const cards: StatCardItem[] = [
    {
      label: 'Viva Sessions',
      value: overview?.total_sessions ?? 0,
      subtext: `${overview?.active_sessions ?? 0} active now`,
      icon: <Video className="h-5 w-5" />,
      accent: 'blue',
    },
    {
      label: 'Enrolled Students',
      value: overview?.total_participants ?? 0,
      icon: <Users className="h-5 w-5" />,
      accent: 'indigo',
    },
    {
      label: 'Pending Alerts',
      value: overview?.pending_alerts ?? 0,
      icon: <AlertTriangle className="h-5 w-5" />,
      accent: 'amber',
    },
    {
      label: 'Approved Questions',
      value: questions.filter((q) => q.is_approved).length,
      icon: <BookOpen className="h-5 w-5" />,
      accent: 'emerald',
    },
  ];

  const toggleStudentSelection = (sid: number) => {
    setNewSession((prev) => ({
      ...prev,
      student_ids: prev.student_ids.includes(sid)
        ? prev.student_ids.filter((id) => id !== sid)
        : [...prev.student_ids, sid],
    }));
  };

  if (loading && !overview) {
    return <LoadingSpinner label="Loading Examiner Workspace..." />;
  }

  return (
    <div className="space-y-6">
      {banner && (
        <div className="flex items-center justify-between rounded-xl border border-blue-500/30 bg-blue-500/10 px-4 py-3 text-xs font-medium text-blue-300">
          <span>{banner}</span>
          <button
            onClick={() => setBanner('')}
            className="hover:underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Session Selector Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white px-4 py-3 dark:border-slate-800 dark:bg-[#0F172A]">
        <div className="flex items-center gap-3">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Active Session Context:
          </span>

          <select
            value={selectedSessionId || ''}
            onChange={(e) =>
              setSelectedSessionId(
                e.target.value ? Number(e.target.value) : null
              )
            }
            className="rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium dark:border-slate-700 dark:bg-slate-900"
          >
            <option value="">Select Session</option>
            {sessions.map((s) => (
              <option key={s.id} value={s.id}>
                #{s.id} — {s.title} ({s.status})
              </option>
            ))}
          </select>
        </div>

        {sessionDetail && (
          <div className="flex flex-wrap gap-2">
            {sessionDetail.status !== 'active' && (
              <button
                onClick={() => handleStartSession(sessionDetail.id)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
              >
                <Play className="h-3.5 w-3.5" />
                Start Session
              </button>
            )}

            {sessionDetail.status === 'active' && (
              <button
                onClick={() => handleEndSession(sessionDetail.id)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-500"
              >
                <Square className="h-3.5 w-3.5" />
                End Session
              </button>
            )}

            <button
              onClick={() => handleRerandomize(sessionDetail.id)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 px-3 py-1.5 text-xs font-semibold hover:bg-slate-800"
            >
              <Shuffle className="h-3.5 w-3.5 text-blue-400" />
              Randomize Questions
            </button>
          </div>
        )}
      </div>

      {activeTab === 'overview' && (
        <>
          <DashboardCards cards={cards} />

          <form
            onSubmit={handleCreateSession}
            className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-[#0F172A]"
          >
            <h3 className="text-base font-bold">
              Create New Viva Examination Session
            </h3>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
              <input
                required
                placeholder="Session Title"
                value={newSession.title}
                onChange={(e) =>
                  setNewSession({ ...newSession, title: e.target.value })
                }
                className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
              />

              <input
                required
                placeholder="Subject"
                value={newSession.subject}
                onChange={(e) =>
                  setNewSession({ ...newSession, subject: e.target.value })
                }
                className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
              />

              <input
                required
                placeholder="Topics (comma separated if multiple)"
                value={newSession.topic}
                onChange={(e) =>
                  setNewSession({ ...newSession, topic: e.target.value })
                }
                className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
              />

              <input
                type="number"
                min={5}
                max={180}
                required
                value={newSession.duration_minutes}
                onChange={(e) =>
                  setNewSession({
                    ...newSession,
                    duration_minutes: Number(e.target.value),
                  })
                }
                placeholder="Minutes"
                className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
              />

              <input
                type="number"
                min={1}
                max={30}
                required
                value={newSession.question_count}
                onChange={(e) =>
                  setNewSession({
                    ...newSession,
                    question_count: Number(e.target.value),
                  })
                }
                placeholder="Total Questions"
                className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
              />
            </div>

            {/* Difficulty selection */}
            <div className="rounded-xl border border-slate-700 bg-slate-900/70 p-4">
              <h4 className="mb-1 text-sm font-bold text-white">
                Select Question Difficulty
              </h4>

              <p className="mb-3 text-xs text-slate-400">
                Choose how many Easy, Medium and Hard questions you want.
                Their total must match Total Questions.
              </p>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <label className="space-y-1 text-xs font-semibold text-emerald-300">
                  Easy Questions
                  <input
                    type="number"
                    min={0}
                    max={30}
                    value={newSession.difficulty_mix.basic}
                    onChange={(e) =>
                      setNewSession({
                        ...newSession,
                        difficulty_mix: {
                          ...newSession.difficulty_mix,
                          basic: Math.max(0, Number(e.target.value)),
                        },
                      })
                    }
                    className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                  />
                </label>

                <label className="space-y-1 text-xs font-semibold text-amber-300">
                  Medium Questions
                  <input
                    type="number"
                    min={0}
                    max={30}
                    value={newSession.difficulty_mix.intermediate}
                    onChange={(e) =>
                      setNewSession({
                        ...newSession,
                        difficulty_mix: {
                          ...newSession.difficulty_mix,
                          intermediate: Math.max(0, Number(e.target.value)),
                        },
                      })
                    }
                    className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                  />
                </label>

                <label className="space-y-1 text-xs font-semibold text-rose-300">
                  Hard Questions
                  <input
                    type="number"
                    min={0}
                    max={30}
                    value={newSession.difficulty_mix.advanced}
                    onChange={(e) =>
                      setNewSession({
                        ...newSession,
                        difficulty_mix: {
                          ...newSession.difficulty_mix,
                          advanced: Math.max(0, Number(e.target.value)),
                        },
                      })
                    }
                    className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                  />
                </label>
              </div>

              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="text-slate-300">
                  Selected: Easy {newSession.difficulty_mix.basic}
                  {' + '}Medium {newSession.difficulty_mix.intermediate}
                  {' + '}Hard {newSession.difficulty_mix.advanced}
                  {' = '}Total {difficultyTotal}
                </span>

                <span
                  className={
                    difficultyIsValid
                      ? 'font-semibold text-emerald-400'
                      : 'font-semibold text-rose-400'
                  }
                >
                  {difficultyIsValid
                    ? 'Question count matched'
                    : `Must equal ${newSession.question_count}`}
                </span>
              </div>
            </div>

            <div>
              <p className="mb-2 text-xs font-semibold text-slate-400">
                Enroll Students:
              </p>

              <div className="flex flex-wrap gap-2">
                {students.map((st) => (
                  <label
                    key={st.id}
                    className="inline-flex cursor-pointer items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs"
                  >
                    <input
                      type="checkbox"
                      checked={newSession.student_ids.includes(st.id)}
                      onChange={() => toggleStudentSelection(st.id)}
                    />
                    <span>{st.full_name}</span>
                  </label>
                ))}
              </div>
            </div>

            <button
              type="submit"
              disabled={!difficultyIsValid}
              className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Plus className="h-4 w-4" />
              Create Viva Session
            </button>
          </form>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {sessions.map((s) => (
              <div
                key={s.id}
                className="rounded-2xl border border-slate-800 bg-[#0F172A] p-5"
              >
                <div className="flex items-start justify-between">
                  <div>
                    <h4 className="text-base font-bold text-white">
                      {s.title}
                    </h4>
                    <p className="text-xs text-slate-400">
                      {s.subject} • {s.topic}
                    </p>
                  </div>

                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-semibold uppercase ${
                      s.status === 'active'
                        ? 'bg-emerald-500/15 text-emerald-400'
                        : 'bg-slate-800 text-slate-300'
                    }`}
                  >
                    {s.status}
                  </span>
                </div>

                <div className="mt-3 flex flex-wrap gap-3 text-xs text-slate-300">
                  <span>Duration: {s.duration_minutes}m</span>
                  <span>Questions: {s.question_count}</span>
                  <span>Enrolled: {s.participant_count}</span>
                </div>
              </div>
            ))}
          </div>
        </>
      )}

      {activeTab === 'monitor' && (
        <div className="space-y-6">
          <div>
            <h1 className="text-xl font-bold">
              Real-Time 360° Dual-Camera Proctoring Monitor
            </h1>
            <p className="text-xs text-slate-400">
              Single detections never auto-penalize students. Review incoming
              events and verify accommodations.
            </p>
          </div>

          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            {(sessionDetail?.participants || []).map((p: any) => (
              <div key={p.id} className="space-y-2">
                {(p.accessibility?.eye_contact_exemption ||
                  p.accessibility?.head_movement_exemption) && (
                  <div className="inline-flex items-center gap-1.5 rounded-xl border border-indigo-500/30 bg-indigo-500/10 px-3 py-1 text-xs font-medium text-indigo-300">
                    <Accessibility className="h-3.5 w-3.5" />
                    Accessibility Accommodations Active (Eye/Head Exemptions •
                    +{p.extra_time_minutes}m)
                  </div>
                )}

                <DualCameraMonitor
                  studentName={p.student_name}
                  pairingToken={p.camera?.pairing_token || ''}
                  primaryStatus={p.camera?.primary_status || 'disconnected'}
                  secondaryStatus={p.camera?.secondary_status || 'disconnected'}
                  disconnectionCount={p.camera?.disconnection_count || 0}
                />
              </div>
            ))}
          </div>

          <div className="space-y-3">
            <h3 className="text-base font-bold">
              Live Proctoring Event Timeline
            </h3>
            <EventTimeline events={events} onReview={handleReviewEvent} />
          </div>
        </div>
      )}

      {activeTab === 'questions' && (
        <div className="space-y-6">
          <QuestionGenerator sessions={sessions} onGenerated={loadBase} />

          <form
            onSubmit={handleAddManualQuestion}
            className="space-y-3 rounded-2xl border border-slate-800 bg-[#0F172A] p-5"
          >
            <h3 className="text-sm font-bold">
              Add Manual Question to Session #{selectedSessionId}
            </h3>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
              <input
                required
                placeholder="Subject"
                value={manualQ.subject}
                onChange={(e) =>
                  setManualQ({ ...manualQ, subject: e.target.value })
                }
                className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
              />

              <input
                required
                placeholder="Topic"
                value={manualQ.topic}
                onChange={(e) =>
                  setManualQ({ ...manualQ, topic: e.target.value })
                }
                className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
              />

              <select
                value={manualQ.category}
                onChange={(e) =>
                  setManualQ({ ...manualQ, category: e.target.value })
                }
                className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
              >
                <option value="basic">Basic</option>
                <option value="intermediate">Intermediate</option>
                <option value="advanced">Advanced</option>
                <option value="conceptual">Conceptual</option>
                <option value="application">Application</option>
              </select>

              <select
                value={manualQ.difficulty}
                onChange={(e) =>
                  setManualQ({ ...manualQ, difficulty: e.target.value })
                }
                className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
              >
                <option value="easy">Easy</option>
                <option value="medium">Medium</option>
                <option value="hard">Hard</option>
              </select>
            </div>

            <textarea
              required
              rows={2}
              placeholder="Question text..."
              value={manualQ.question_text}
              onChange={(e) =>
                setManualQ({ ...manualQ, question_text: e.target.value })
              }
              className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
            />

            <input
              placeholder="Expected answer rubric points..."
              value={manualQ.expected_answer_points}
              onChange={(e) =>
                setManualQ({
                  ...manualQ,
                  expected_answer_points: e.target.value,
                })
              }
              className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
            />

            <button
              type="submit"
              className="rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500"
            >
              Add & Approve Question
            </button>
          </form>

          <div className="space-y-3">
            <h3 className="text-base font-bold">
              Question Bank ({questions.length})
            </h3>

            {questions.map((q) => (
              <QuestionCard
                key={q.id}
                question={q}
                onApprove={handleApproveQuestion}
                onDelete={handleDeleteQuestion}
              />
            ))}
          </div>
        </div>
      )}

      {activeTab === 'answers' && (
        <div className="space-y-4">
          <div className="flex items-center gap-2">
            <ClipboardCheck className="h-5 w-5 text-blue-400" />
            <h1 className="text-xl font-bold">
              Student Answers & Evaluation
            </h1>
          </div>

          {answers.length === 0 ? (
            <div className="rounded-2xl border border-slate-800 bg-[#0F172A] p-8 text-center text-sm text-slate-400">
              No answers submitted for this session yet.
            </div>
          ) : (
            answers.map((a) => {
              const draft = gradeDrafts[a.id] || {
                score: a.score !== null ? String(a.score) : '85',
                feedback: a.examiner_feedback || '',
              };

              return (
                <div
                  key={a.id}
                  className="space-y-3 rounded-2xl border border-slate-800 bg-[#0F172A] p-5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-sm font-bold text-blue-400">
                      {a.student_name}
                    </span>
                    <span className="text-xs text-slate-400">
                      {new Date(a.submitted_at).toLocaleString()}
                    </span>
                  </div>

                  <p className="text-xs font-semibold text-slate-300">
                    Q: {a.question_text}
                  </p>

                  <p className="rounded-xl bg-slate-900 p-3 text-sm text-white">
                    {a.answer_text}
                  </p>

                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      type="number"
                      min={0}
                      max={100}
                      value={draft.score}
                      onChange={(e) =>
                        setGradeDrafts({
                          ...gradeDrafts,
                          [a.id]: {
                            ...draft,
                            score: e.target.value,
                          },
                        })
                      }
                      className="w-24 rounded-xl border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm"
                      placeholder="Score"
                    />

                    <input
                      value={draft.feedback}
                      onChange={(e) =>
                        setGradeDrafts({
                          ...gradeDrafts,
                          [a.id]: {
                            ...draft,
                            feedback: e.target.value,
                          },
                        })
                      }
                      className="flex-1 rounded-xl border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm"
                      placeholder="Examiner feedback..."
                    />

                    <button
                      onClick={() => handleGradeAnswer(a.id)}
                      className="inline-flex items-center gap-1 rounded-xl bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Save Grade
                    </button>
                  </div>
                </div>
              );
            })
          )}
        </div>
      )}

      {activeTab === 'accessibility' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <label className="text-sm font-semibold">
              Select Student:
            </label>

            <select
              value={selectedA11y?.student_id || ''}
              onChange={(e) => {
                const found = a11yList.find(
                  (item) => item.student_id === Number(e.target.value)
                );

                if (found) setSelectedA11y(found);
              }}
              className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            >
              {a11yList.map((a) => (
                <option key={a.student_id} value={a.student_id}>
                  {a.student_name || `Student #${a.student_id}`} (
                  {a.approval_status})
                </option>
              ))}
            </select>
          </div>

          {selectedA11y && (
            <AccessibilityPanel
              config={selectedA11y}
              onChange={setSelectedA11y}
              onSave={handleSaveA11y}
              isExaminer
            />
          )}
        </div>
      )}

      {activeTab === 'reports' && (
        <ReportViewer
          summary={reportSummary}
          selectedSessionId={
            selectedSessionId ? String(selectedSessionId) : undefined
          }
        />
      )}
    </div>
  );
};
