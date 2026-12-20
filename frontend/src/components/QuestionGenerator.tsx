import React, { useState } from 'react';
import { Sparkles } from 'lucide-react';
import { apiRequest } from '../services/api';
import { VivaSession } from '../types';

interface Props {
  sessions: VivaSession[];
  onGenerated: () => void;
}

export const QuestionGenerator: React.FC<Props> = ({ sessions, onGenerated }) => {
  const [sessionId, setSessionId] = useState<string>(sessions[0] ? String(sessions[0].id) : '');
  const [subject, setSubject] = useState(sessions[0]?.subject || 'Operating Systems');
  const [topic, setTopic] = useState('Deadlocks & Synchronization');
  const [count, setCount] = useState(4);
  const [difficulty, setDifficulty] = useState('mixed');
  const [loading, setLoading] = useState(false);
  const [statusMsg, setStatusMsg] = useState('');
  const [error, setError] = useState('');

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    setStatusMsg('');
    try {
      const res = await apiRequest<{ provider: string; status_message: string; questions: any[] }>(
        '/api/questions/generate',
        {
          method: 'POST',
          body: JSON.stringify({
            session_id: sessionId ? Number(sessionId) : null,
            subject,
            topic,
            count,
            difficulty,
          }),
        }
      );
      setStatusMsg(`${res.questions.length} questions generated. ${res.status_message}`);
      onGenerated();
    } catch (err: any) {
      setError(err?.message || 'Failed to generate questions.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <form
      onSubmit={handleGenerate}
      className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-[#0F172A]"
    >
      <div className="mb-4 flex items-center gap-2">
        <Sparkles className="h-5 w-5 text-blue-400" />
        <h3 className="text-base font-bold text-slate-900 dark:text-white">AI Viva Question Generator</h3>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-400">Target Viva Session</label>
          <select
            value={sessionId}
            onChange={(e) => {
              setSessionId(e.target.value);
              const found = sessions.find((s) => String(s.id) === e.target.value);
              if (found) setSubject(found.subject);
            }}
            className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
          >
            <option value="">Global Question Bank</option>
            {sessions.map((s) => (
              <option key={s.id} value={s.id}>
                {s.title}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-400">Subject</label>
          <input
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
            required
            className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
          />
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-400">Topic</label>
          <input
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            required
            className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
          />
        </div>

        <div className="grid grid-cols-2 gap-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-400">Count</label>
            <input
              type="number"
              min={1}
              max={15}
              value={count}
              onChange={(e) => setCount(Number(e.target.value))}
              className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-400">Difficulty</label>
            <select
              value={difficulty}
              onChange={(e) => setDifficulty(e.target.value)}
              className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
            >
              <option value="mixed">Mixed</option>
              <option value="easy">Easy</option>
              <option value="medium">Medium</option>
              <option value="hard">Hard</option>
            </select>
          </div>
        </div>
      </div>

      {statusMsg && <p className="mt-3 text-xs text-emerald-400">{statusMsg}</p>}
      {error && <p className="mt-3 text-xs text-rose-400">{error}</p>}

      <div className="mt-4 flex justify-end">
        <button
          type="submit"
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
        >
          <Sparkles className="h-4 w-4" />
          {loading ? 'Generating...' : 'Generate Viva Questions'}
        </button>
      </div>
    </form>
  );
};
