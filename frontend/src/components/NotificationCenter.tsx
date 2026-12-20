import React from 'react';
import { CheckCheck, X } from 'lucide-react';
import { apiRequest } from '../services/api';
import { NotificationItem } from '../types';

interface Props {
  notifications: NotificationItem[];
  onClose: () => void;
  onUpdated: () => void;
}

export const NotificationCenter: React.FC<Props> = ({ notifications, onClose, onUpdated }) => {
  const markRead = async (id: number) => {
    await apiRequest(`/api/notifications/${id}/read`, { method: 'PATCH' });
    onUpdated();
  };

  const markAllRead = async () => {
    await apiRequest('/api/notifications/read-all', { method: 'POST' });
    onUpdated();
  };

  return (
    <div className="absolute right-0 mt-2 w-80 sm:w-96 rounded-2xl border border-slate-200 bg-white p-4 shadow-2xl dark:border-slate-700 dark:bg-[#0F172A] z-50">
      <div className="mb-3 flex items-center justify-between">
        <h4 className="text-sm font-semibold text-slate-900 dark:text-white">Notifications</h4>
        <div className="flex items-center gap-2">
          <button
            onClick={markAllRead}
            className="inline-flex items-center gap-1 text-xs font-medium text-blue-500 hover:text-blue-400"
          >
            <CheckCheck className="h-3.5 w-3.5" /> Read all
          </button>
          <button onClick={onClose} aria-label="Close notifications" className="text-slate-400 hover:text-slate-200">
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>
      <div className="max-h-72 space-y-2 overflow-y-auto">
        {notifications.length === 0 ? (
          <p className="py-6 text-center text-xs text-slate-400">No notifications yet.</p>
        ) : (
          notifications.map((n) => (
            <div
              key={n.id}
              onClick={() => !n.is_read && markRead(n.id)}
              className={`cursor-pointer rounded-xl border p-3 transition ${
                n.is_read
                  ? 'border-slate-200/70 bg-slate-50/50 opacity-70 dark:border-slate-800 dark:bg-slate-900/40'
                  : 'border-blue-500/30 bg-blue-500/5 dark:bg-blue-500/10'
              }`}
            >
              <p className="text-xs font-semibold text-slate-900 dark:text-white">{n.title}</p>
              <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-300">{n.message}</p>
              <p className="mt-1 text-[10px] text-slate-400">
                {new Date(n.created_at).toLocaleString()}
              </p>
            </div>
          ))
        )}
      </div>
    </div>
  );
};
