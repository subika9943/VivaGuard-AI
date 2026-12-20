import React from 'react';
import { Check, Sparkles, Trash2 } from 'lucide-react';
import { QuestionItem } from '../types';

interface Props {
  question: QuestionItem;
  onApprove?: (id: number, approved: boolean) => void;
  onDelete?: (id: number) => void;
}

export const QuestionCard: React.FC<Props> = ({ question, onApprove, onDelete }) => {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-[#0F172A]">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded-full bg-blue-500/10 px-2.5 py-0.5 text-xs font-semibold capitalize text-blue-400">
            {question.category}
          </span>
          <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium capitalize text-slate-600 dark:bg-slate-800 dark:text-slate-300">
            {question.difficulty}
          </span>
          <span className="text-xs text-slate-400">{question.subject} • {question.topic}</span>
          {question.is_ai_generated && (
            <span className="inline-flex items-center gap-1 rounded-full bg-purple-500/10 px-2 py-0.5 text-[11px] font-medium text-purple-400">
              <Sparkles className="h-3 w-3" /> {question.ai_provider}
            </span>
          )}
        </div>

        <span
          className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
            question.is_approved
              ? 'bg-emerald-500/10 text-emerald-400'
              : 'bg-amber-500/10 text-amber-400'
          }`}
        >
          {question.is_approved ? 'Approved' : 'Pending Review'}
        </span>
      </div>

      <p className="text-sm font-medium text-slate-900 dark:text-slate-100">{question.question_text}</p>
      {question.expected_answer_points && (
        <p className="mt-2 rounded-xl bg-slate-50 p-2.5 text-xs text-slate-600 dark:bg-slate-900/80 dark:text-slate-400">
          <strong className="text-slate-700 dark:text-slate-300">Expected Points:</strong> {question.expected_answer_points}
        </p>
      )}

      {(onApprove || onDelete) && (
        <div className="mt-3 flex flex-wrap justify-end gap-2">
          {onApprove && (
            <button
              onClick={() => onApprove(question.id, !question.is_approved)}
              className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold ${
                question.is_approved
                  ? 'border border-slate-700 text-slate-300 hover:bg-slate-800'
                  : 'bg-emerald-600 text-white hover:bg-emerald-500'
              }`}
            >
              <Check className="h-3.5 w-3.5" /> {question.is_approved ? 'Unapprove' : 'Approve Question'}
            </button>
          )}
          {onDelete && (
            <button
              onClick={() => onDelete(question.id)}
              className="inline-flex items-center gap-1 rounded-xl border border-rose-500/30 px-3 py-1.5 text-xs font-medium text-rose-400 hover:bg-rose-500/10"
            >
              <Trash2 className="h-3.5 w-3.5" /> Delete
            </button>
          )}
        </div>
      )}
    </div>
  );
};
