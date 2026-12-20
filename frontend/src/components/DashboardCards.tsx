import React from 'react';

export interface StatCardItem {
  label: string;
  value: string | number;
  subtext?: string;
  icon: React.ReactNode;
  accent?: 'blue' | 'emerald' | 'amber' | 'rose' | 'indigo';
}

const ACCENTS: Record<string, string> = {
  blue: 'bg-blue-500/10 text-blue-500 border-blue-500/20',
  emerald: 'bg-emerald-500/10 text-emerald-500 border-emerald-500/20',
  amber: 'bg-amber-500/10 text-amber-500 border-amber-500/20',
  rose: 'bg-rose-500/10 text-rose-500 border-rose-500/20',
  indigo: 'bg-indigo-500/10 text-indigo-500 border-indigo-500/20',
};

export const DashboardCards: React.FC<{ cards: StatCardItem[] }> = ({ cards }) => {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {cards.map((c) => {
        const cls = ACCENTS[c.accent || 'blue'];
        return (
          <div
            key={c.label}
            className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-blue-500/40 dark:border-slate-800/80 dark:bg-[#0F172A]"
          >
            <div className="flex items-start justify-between">
              <div>
                <p className="text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  {c.label}
                </p>
                <p className="mt-2 text-2xl font-bold text-slate-900 dark:text-white">{c.value}</p>
                {c.subtext && <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{c.subtext}</p>}
              </div>
              <div className={`flex h-10 w-10 items-center justify-center rounded-xl border ${cls}`}>
                {c.icon}
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
};
