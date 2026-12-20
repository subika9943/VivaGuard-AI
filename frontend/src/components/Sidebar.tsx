import React from 'react';
import { NavLink } from 'react-router-dom';
import { ShieldCheck, X } from 'lucide-react';
import { UserRole } from '../types';

export interface NavItem {
  label: string;
  to: string;
  icon: React.ReactNode;
}

interface SidebarProps {
  role: UserRole;
  items: NavItem[];
  mobileOpen: boolean;
  onClose: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({ role, items, mobileOpen, onClose }) => {
  const roleLabel =
    role === 'admin' ? 'Super Admin Console' : role === 'examiner' ? 'Examiner Workspace' : 'Student Exam Portal';

  const content = (
    <div className="flex h-full flex-col border-r border-slate-200 bg-white dark:border-slate-800/80 dark:bg-[#0B1221]">
      <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4 dark:border-slate-800/80">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-blue-600 to-indigo-600 text-white shadow-lg shadow-blue-500/25">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-bold tracking-tight text-slate-900 dark:text-white">VivaGuard AI</p>
            <p className="text-[11px] font-medium text-blue-600 dark:text-blue-400">{roleLabel}</p>
          </div>
        </div>
        <button
          onClick={onClose}
          aria-label="Close navigation"
          className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 lg:hidden"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4" aria-label="Primary Sidebar Navigation">
        {items.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to.split('/').length <= 2}
            onClick={onClose}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-all ${
                isActive
                  ? 'bg-blue-600 text-white shadow-md shadow-blue-600/25'
                  : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800/70 dark:hover:text-white'
              }`
            }
          >
            {item.icon}
            <span>{item.label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-slate-200 p-4 dark:border-slate-800/80">
        <div className="rounded-xl bg-slate-100 p-3 dark:bg-slate-900/90">
          <p className="text-xs font-semibold text-slate-700 dark:text-slate-200">PS3 Safety Gate Active</p>
          <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
            Zero-trust AI permission enforcement & live privacy guard enabled.
          </p>
        </div>
      </div>
    </div>
  );

  return (
    <>
      <aside className="hidden w-64 shrink-0 lg:block">{content}</aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-slate-950/60 backdrop-blur-sm" onClick={onClose} />
          <aside className="relative z-10 w-64">{content}</aside>
        </div>
      )}
    </>
  );
};
