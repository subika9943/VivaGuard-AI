
import React, { useCallback, useEffect, useState } from 'react';
import {
  Accessibility,
  CheckCircle2,
  Clock,
  FlaskConical,
  PlayCircle,
  QrCode,
  Send,
  ShieldCheck,
  Sparkles,
  User as UserIcon,
} from 'lucide-react';
import { AccessibilityPanel } from '../../components/AccessibilityPanel';
import { CameraFeed } from '../../components/CameraFeed';
import { LoadingSpinner } from '../../components/LoadingSpinner';
import { QRCodeModal } from '../../components/QRCodeModal';
import { useAuth } from '../../context/AuthContext';
import { useTheme } from '../../context/ThemeContext';
import { apiRequest } from '../../services/api';
import { AccessibilityConfig } from '../../types';

export type StudentTab = 'overview' | 'exam' | 'accessibility';

export const StudentDashboard: React.FC<{
  activeTab: StudentTab;
  onSwitchToExam: () => void;
}> = ({ activeTab, onSwitchToExam }) => {
  const { user, refreshUser } = useAuth();
  const { setA11yModes } = useTheme();

  const [loading, setLoading] = useState(true);
  const [sessions, setSessions] = useState<any[]>([]);
  const [activeExamId, setActiveExamId] = useState<number | null>(null);
  const [examData, setExamData] = useState<any>(null);

  const [pairing, setPairing] = useState<any>(null);
  const [pairingError, setPairingError] = useState('');
  const [qrOpen, setQrOpen] = useState(false);

  const [a11y, setA11y] = useState<AccessibilityConfig | null>(null);
  const [savingA11y, setSavingA11y] = useState(false);
  const [answerDrafts, setAnswerDrafts] = useState<Record<number, string>>({});
  const [requestFollowup, setRequestFollowup] = useState(false);
  const [secondsLeft, setSecondsLeft] = useState<number>(0);
  const [banner, setBanner] = useState('');
  const [cvStatusText, setCvStatusText] = useState('Awaiting camera frame...');
  const [profileName, setProfileName] = useState(user?.full_name || '');

  const loadStudentData = useCallback(async () => {
    setLoading(true);

    try {
      const [mySessions, myA11y] = await Promise.all([
        apiRequest<any[]>('/api/students/my-sessions'),
        apiRequest<AccessibilityConfig>('/api/accessibility/me'),
      ]);

      setSessions(mySessions);
      setA11y(myA11y);

      setA11yModes({
        largeFont: myA11y.large_font_mode,
        highContrast: myA11y.high_contrast_mode,
      });

      if (mySessions.length > 0 && activeExamId === null) {
        const running =
          mySessions.find((s) => s.session_status === 'active') ||
          mySessions[0];

        setActiveExamId(running.session_id);
      }
    } finally {
      setLoading(false);
    }
  }, [activeExamId, setA11yModes]);

  useEffect(() => {
    loadStudentData();
  }, [loadStudentData]);

  // Fetch camera pairing while the student is in the exam tab.
  // Pairing failure must not hide the viva exam or stop the timer.
  useEffect(() => {
    if (activeTab !== 'exam' || !activeExamId) return;

    let active = true;

    const fetchPairing = async () => {
      try {
        const origin = encodeURIComponent(window.location.origin);

        const result = await apiRequest(
          `/api/cameras/session/${activeExamId}/pairing?origin_url=${origin}`
        );

        if (!active) return;

        setPairing(result);
        setPairingError('');
      } catch (err: any) {
        if (!active) return;

        setPairingError(
          err?.message || 'Camera pairing is not available right now.'
        );
      }
    };

    void fetchPairing();

    const timer = window.setInterval(() => {
      void fetchPairing();
    }, 5000);

    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [activeTab, activeExamId]);

  // Countdown timer
  useEffect(() => {
    if (!examData || secondsLeft <= 0) return;

    const timer = window.setInterval(() => {
      setSecondsLeft((current) => (current > 0 ? current - 1 : 0));
    }, 1000);

    return () => window.clearInterval(timer);
  }, [examData, secondsLeft]);

  // Student performance calculations
  const completedSessions = sessions.filter(
    (s) => s.participant_status === 'completed'
  );

  const scoredSessions = completedSessions.filter(
    (s) => s.score !== null && s.score !== undefined
  );

  const averageScore =
    scoredSessions.length > 0
      ? Math.round(
          scoredSessions.reduce(
            (total, s) => total + Number(s.score),
            0
          ) / scoredSessions.length
        )
      : 0;

  if (loading) {
    return <LoadingSpinner label="Loading Student Portal..." />;
  }

  // Join viva first. Camera pairing is handled separately so that
  // a camera URL problem cannot prevent the student from entering the exam.
  const handleJoinSession = async (sessionId: number) => {
    setActiveExamId(sessionId);
    setPairing(null);
    setPairingError('');
    setQrOpen(false);

    try {
      const data = await apiRequest(`/api/viva/${sessionId}/join`, {
        method: 'POST',
      });

      setExamData(data);

      const totalMinutes =
        (data.duration_minutes || 30) +
        (data.extra_time_minutes || 0);

      setSecondsLeft(totalMinutes * 60);

      // Switch to the exam screen even if camera pairing is unavailable.
      onSwitchToExam();

      try {
        const origin = encodeURIComponent(window.location.origin);

        const result = await apiRequest(
          `/api/cameras/session/${sessionId}/pairing?origin_url=${origin}`
        );

        setPairing(result);
        setPairingError('');
      } catch (cameraError: any) {
        setPairingError(
          cameraError?.message ||
            'Camera pairing could not be loaded. You can continue the viva.'
        );
      }
    } catch (err: any) {
      setBanner(
        err?.message || 'Unable to join the viva examination.'
      );
    }
  };

  const handleSubmitAnswer = async (questionId: number) => {
    if (!activeExamId) return;

    const text = (answerDrafts[questionId] || '').trim();

    if (!text) return;

    try {
      const result = await apiRequest(
        `/api/viva/${activeExamId}/answers`,
        {
          method: 'POST',
          body: JSON.stringify({
            question_id: questionId,
            answer_text: text,
            request_followup: requestFollowup,
          }),
        }
      );

      setBanner('Answer submitted successfully.');

      const refreshed = await apiRequest(
        `/api/viva/${activeExamId}/join`,
        { method: 'POST' }
      );

      setExamData(refreshed);

      if (result.followup_question) {
        setBanner(
          'Answer recorded + dynamic AI follow-up question added below.'
        );
      }
    } catch (err: any) {
      setBanner(err?.message || 'Unable to submit your answer.');
    }
  };

  const handleCompleteViva = async () => {
    if (!activeExamId) return;

    try {
      await apiRequest(`/api/viva/${activeExamId}/complete`, {
        method: 'POST',
      });

      setBanner('Examination completed and submitted.');
      setExamData(null);
      setPairing(null);
      setQrOpen(false);

      await loadStudentData();
    } catch (err: any) {
      setBanner(err?.message || 'Unable to complete the examination.');
    }
  };

  const handleSaveA11y = async () => {
    if (!a11y) return;

    setSavingA11y(true);

    try {
      const updated = await apiRequest<AccessibilityConfig>(
        '/api/accessibility/me',
        {
          method: 'PUT',
          body: JSON.stringify(a11y),
        }
      );

      setA11y(updated);

      setA11yModes({
        largeFont: updated.large_font_mode,
        highContrast: updated.high_contrast_mode,
      });

      setBanner('Accessibility settings saved.');
    } catch (err: any) {
      setBanner(err?.message || 'Unable to save accessibility settings.');
    } finally {
      setSavingA11y(false);
    }
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();

    try {
      await apiRequest('/api/auth/me', {
        method: 'PUT',
        body: JSON.stringify({ full_name: profileName }),
      });

      await refreshUser();
      setBanner('Profile updated.');
    } catch (err: any) {
      setBanner(err?.message || 'Unable to update profile.');
    }
  };

  const triggerExplicitDemoCV = async (scenario: string) => {
    if (!activeExamId) return;

    try {
      const result = await apiRequest('/api/proctoring/analyze-frame', {
        method: 'POST',
        body: JSON.stringify({
          session_id: activeExamId,
          camera_source: 'primary',
          demo_scenario: scenario,
        }),
      });

      if (result.exempted_by_accessibility?.length > 0) {
        setCvStatusText(
          `DEMO: ${scenario} was EXEMPTED by your approved Accessibility profile (0 alerts raised).`
        );
      } else {
        setCvStatusText(
          `DEMO: Sent labeled '${scenario}' event to Examiner for human review.`
        );
      }
    } catch (err: any) {
      setCvStatusText(
        err?.message || 'Unable to run the CV demo.'
      );
    }
  };

  const formatTimer = (secs: number) => {
    const minutes = Math.floor(secs / 60);
    const seconds = secs % 60;

    return `${String(minutes).padStart(2, '0')}:${String(
      seconds
    ).padStart(2, '0')}`;
  };

  const hasQrCode = Boolean(
    pairing?.qr_code_data_url && pairing?.pair_url
  );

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

      {activeTab === 'overview' && (
        <div className="space-y-6">
          {/* Student Profile Card */}
          <form
            onSubmit={handleSaveProfile}
            className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-[#0F172A]"
          >
            <div className="flex items-center gap-3">
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-blue-600/20 text-blue-400">
                <UserIcon className="h-6 w-6" />
              </div>

              <div>
                <h2 className="text-base font-bold">
                  {user?.full_name}
                </h2>

                <p className="text-xs text-slate-400">
                  {user?.student_profile?.student_code} •{' '}
                  {user?.student_profile?.department} (
                  {user?.student_profile?.semester})
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <input
                value={profileName}
                onChange={(e) => setProfileName(e.target.value)}
                aria-label="Update full name"
                className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm text-white"
              />

              <button
                type="submit"
                className="rounded-xl bg-blue-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-blue-500"
              >
                Update Profile
              </button>
            </div>
          </form>

          {a11y &&
            (a11y.eye_contact_exemption ||
              a11y.head_movement_exemption ||
              a11y.extra_time_minutes > 0) && (
              <div className="flex items-center gap-2 rounded-2xl border border-indigo-500/30 bg-indigo-500/10 px-4 py-3 text-xs text-indigo-300">
                <Accessibility className="h-4 w-4 shrink-0" />

                <span>
                  Approved Accommodations Active:
                  {a11y.eye_contact_exemption &&
                    ' Eye-Contact Exemption •'}
                  {a11y.head_movement_exemption &&
                    ' Head-Movement Exemption •'}
                  {a11y.extra_time_minutes > 0 &&
                    ` +${a11y.extra_time_minutes} min Extra Time`}
                </span>
              </div>
            )}

          {/* Student Performance Overview */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <div className="rounded-2xl border border-slate-800 bg-[#0F172A] p-5">
              <p className="text-xs text-slate-400">Total Exams</p>
              <h3 className="mt-2 text-3xl font-bold text-blue-400">
                {sessions.length}
              </h3>
              <p className="mt-1 text-xs text-slate-500">
                Assigned examinations
              </p>
            </div>

            <div className="rounded-2xl border border-slate-800 bg-[#0F172A] p-5">
              <p className="text-xs text-slate-400">Completed Exams</p>
              <h3 className="mt-2 text-3xl font-bold text-emerald-400">
                {completedSessions.length}
              </h3>
              <p className="mt-1 text-xs text-slate-500">
                Successfully submitted
              </p>
            </div>

            <div className="rounded-2xl border border-slate-800 bg-[#0F172A] p-5">
              <p className="text-xs text-slate-400">Average Score</p>
              <h3 className="mt-2 text-3xl font-bold text-purple-400">
                {scoredSessions.length > 0
                  ? `${averageScore}%`
                  : '--'}
              </h3>
              <p className="mt-1 text-xs text-slate-500">
                Based on evaluated exams
              </p>
            </div>
          </div>

          <div>
            <h3 className="mb-3 text-base font-bold">
              Available Viva Examinations
            </h3>

            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {sessions.map((s) => (
                <div
                  key={s.session_id}
                  className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-[#0F172A]"
                >
                  <div className="flex items-start justify-between">
                    <div>
                      <h4 className="text-base font-bold">
                        {s.title}
                      </h4>

                      <p className="text-xs text-slate-400">
                        {s.subject} • {s.topic}
                      </p>
                    </div>

                    <span
                      className={`rounded-full px-2.5 py-0.5 text-xs font-semibold uppercase ${
                        s.participant_status === 'completed'
                          ? 'bg-emerald-500/15 text-emerald-400'
                          : 'bg-blue-500/15 text-blue-400'
                      }`}
                    >
                      {s.participant_status}
                    </span>
                  </div>

                  <p className="mt-2 text-xs text-slate-400">
                    {s.description}
                  </p>

                  <div className="mt-3 flex flex-wrap gap-3 text-xs text-slate-300">
                    <span>
                      Duration: {s.duration_minutes}m{' '}
                      {s.extra_time_minutes > 0
                        ? `(+${s.extra_time_minutes}m)`
                        : ''}
                    </span>

                    <span>
                      Questions: {s.answered_count}/{s.question_count}
                    </span>

                    {s.score !== null && (
                      <span>
                        Score:{' '}
                        <strong className="text-emerald-400">
                          {s.score}%
                        </strong>
                      </span>
                    )}
                  </div>

                  <div className="mt-4">
                    {s.participant_status === 'completed' ? (
                      <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-400">
                        <CheckCircle2 className="h-4 w-4" />
                        Examination Completed
                      </div>
                    ) : (
                      <button
                        onClick={() =>
                          handleJoinSession(s.session_id)
                        }
                        className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500"
                      >
                        <PlayCircle className="h-4 w-4" />
                        Join Viva Examination
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {activeTab === 'exam' && (
        <div className="space-y-6">
          {!examData ? (
            <div className="rounded-2xl border border-slate-800 bg-[#0F172A] p-8 text-center">
              <p className="mb-4 text-sm text-slate-300">
                Select an active viva examination from your list to
                enter the exam room.
              </p>

              {sessions[0] && (
                <button
                  onClick={() =>
                    handleJoinSession(sessions[0].session_id)
                  }
                  className="rounded-xl bg-blue-600 px-4 py-2 text-xs font-semibold text-white"
                >
                  Enter "{sessions[0].title}"
                </button>
              )}
            </div>
          ) : (
            <>
              {/* Top Exam Timer & Status Bar */}
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-blue-500/30 bg-[#0F172A] p-4">
                <div>
                  <h2 className="text-base font-bold text-white">
                    Live Examination Room — Session #{activeExamId}
                  </h2>

                  <p className="text-xs text-slate-400">
                    {cvStatusText}
                  </p>
                </div>

                <div className="flex items-center gap-3">
                  <div className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 px-4 py-2 font-mono text-base font-bold text-blue-400">
                    <Clock className="h-4 w-4" />
                    {formatTimer(secondsLeft)}
                  </div>

                  <button
                    onClick={handleCompleteViva}
                    className="rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500"
                  >
                    Finish & Submit Exam
                  </button>
                </div>
              </div>

              {/* Camera Pairing Error */}
              {pairingError && (
                <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-xs text-amber-300">
                  Camera pairing message: {pairingError}
                  <p className="mt-1 text-slate-400">
                    You can continue your viva. Camera pairing can be
                    checked again while this exam page is open.
                  </p>
                </div>
              )}

              {/* Dual Camera Setup */}
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                {pairing?.pairing_token && (
                  <CameraFeed
                    sessionId={activeExamId!}
                    pairingToken={pairing.pairing_token}
                    cameraSource="primary"
                    consentGiven={Boolean(pairing.primary_consent)}
                    onConsentGiven={() =>
                      setPairing((previous: any) =>
                        previous
                          ? { ...previous, primary_consent: true }
                          : previous
                      )
                    }
                    onAnalysisResult={(result) => {
                      if (result.diagnostics?.error) {
                        setCvStatusText(
                          `OpenCV Error: ${result.diagnostics.error}`
                        );
                        return;
                      }

                      const faceCount = Number(
                        result.faces_detected ?? 0
                      );

                      setCvStatusText(
                        `Live OpenCV: ${faceCount} face(s) • Brightness ${result.brightness} • Alerts: ${
                          result.recorded_events?.length || 0
                        }`
                      );
                    }}
                  />
                )}

                <div className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-[#0F172A] p-4">
                  <div>
                    <div className="mb-3 flex items-center justify-between">
                      <div>
                        <h4 className="text-sm font-semibold text-white">
                          Secondary Mobile Camera (360° Room View)
                        </h4>

                        <p className="text-xs text-slate-400">
                          Pair your smartphone via QR code for
                          side-angle monitoring
                        </p>
                      </div>

                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-semibold uppercase ${
                          pairing?.secondary_status === 'connected'
                            ? 'bg-emerald-500/15 text-emerald-400'
                            : 'bg-amber-500/15 text-amber-400'
                        }`}
                      >
                        {pairing?.secondary_status || 'disconnected'}
                      </span>
                    </div>

                    <p className="mb-4 text-xs text-slate-300">
                      {hasQrCode
                        ? 'Scan the QR code using your phone browser to connect the mobile side-angle camera.'
                        : 'Mobile QR pairing requires a public HTTPS frontend URL. Your viva and laptop camera can still be used.'}
                    </p>

                    {!pairing?.pairing_token && (
                      <p className="mb-3 text-xs text-slate-400">
                        Waiting for the camera pairing session...
                      </p>
                    )}
                  </div>

                  <div className="space-y-3">
                    <button
                      onClick={() => setQrOpen(true)}
                      disabled={!hasQrCode}
                      className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-semibold text-white hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      <QrCode className="h-4 w-4" />
                      {hasQrCode
                        ? 'Show Mobile QR Pairing Code'
                        : 'Mobile QR Not Available Yet'}
                    </button>

                    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3">
                      <p className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                        <FlaskConical className="h-3.5 w-3.5 text-amber-400" />
                        Explicit CV Demo Simulation (When Webcam Unavailable)
                      </p>

                      <div className="flex flex-wrap gap-2">
                        <button
                          onClick={() =>
                            triggerExplicitDemoCV('eye_gaze_deviation')
                          }
                          className="rounded-lg border border-slate-700 px-2.5 py-1 text-[11px] hover:bg-slate-800"
                        >
                          Demo: Gaze Shift
                        </button>

                        <button
                          onClick={() =>
                            triggerExplicitDemoCV('unusual_head_movement')
                          }
                          className="rounded-lg border border-slate-700 px-2.5 py-1 text-[11px] hover:bg-slate-800"
                        >
                          Demo: Head Movement
                        </button>

                        <button
                          onClick={() =>
                            triggerExplicitDemoCV('multiple_faces')
                          }
                          className="rounded-lg border border-slate-700 px-2.5 py-1 text-[11px] hover:bg-slate-800"
                        >
                          Demo: Multiple Faces
                        </button>
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              {/* Randomized Viva Questions */}
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-base font-bold">
                    Your Randomized Viva Questions (
                    {examData.questions.length}
                    )
                  </h3>

                  <label className="inline-flex items-center gap-2 text-xs text-slate-300">
                    <input type="checkbox" checked={false} disabled />
                    <Sparkles className="h-3.5 w-3.5 text-purple-400" />
                    Request adaptive AI follow-up on submit
                  </label>
                </div>

                {examData.questions.map(
                  (question: any, index: number) => {
                    const existingAnswer = examData.answers?.find(
                      (answer: any) =>
                        answer.question_id === question.id
                    );

                    return (
                      <div
                        key={question.id}
                        className="rounded-2xl border border-slate-800 bg-[#0F172A] p-5"
                      >
                        <div className="mb-2 flex flex-wrap items-center gap-2">
                          <span className="rounded-lg bg-blue-600/20 px-2 py-0.5 text-xs font-bold text-blue-400">
                            Q{index + 1}
                          </span>

                          <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-xs capitalize text-slate-300">
                            {question.category} • {question.difficulty}
                          </span>

                          <span className="text-xs text-slate-400">
                            {question.topic}
                          </span>
                        </div>

                        <p className="mb-3 text-sm font-medium text-white">
                          {question.question_text}
                        </p>

                        {existingAnswer ? (
                          <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-3 text-xs text-emerald-300">
                            <div className="mb-1 flex items-center gap-1.5 font-semibold">
                              <ShieldCheck className="h-4 w-4" />
                              Answer Recorded
                            </div>

                            <p className="text-slate-200">
                              {existingAnswer.answer_text}
                            </p>
                          </div>
                        ) : (
                          <div className="space-y-2">
                            <textarea
                              rows={3}
                              value={answerDrafts[question.id] || ''}
                              onChange={(e) =>
                                setAnswerDrafts((previous) => ({
                                  ...previous,
                                  [question.id]: e.target.value,
                                }))
                              }
                              placeholder="Type your viva response here..."
                              className="w-full rounded-xl border border-slate-700 bg-slate-900 p-3 text-sm text-white"
                            />

                            <button
                              onClick={() =>
                                handleSubmitAnswer(question.id)
                              }
                              className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500"
                            >
                              <Send className="h-3.5 w-3.5" />
                              Submit Answer
                            </button>
                          </div>
                        )}
                      </div>
                    );
                  }
                )}
              </div>
            </>
          )}

          {hasQrCode && (
            <QRCodeModal
              open={qrOpen}
              onClose={() => setQrOpen(false)}
              qrDataUrl={pairing.qr_code_data_url}
              pairUrl={pairing.pair_url}
              secondaryStatus={pairing.secondary_status}
            />
          )}
        </div>
      )}

      {activeTab === 'accessibility' && a11y && (
        <AccessibilityPanel
          config={a11y}
          onChange={setA11y}
          onSave={handleSaveA11y}
          saving={savingA11y}
        />
      )}
    </div>
  );
};
