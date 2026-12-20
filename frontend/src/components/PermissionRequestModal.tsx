import React, { useState } from 'react';
import { ShieldAlert, X } from 'lucide-react';
import { PermissionRequestItem } from '../types';

interface Props {
  request: PermissionRequestItem | null;
  onClose: () => void;
  onDecide: (requestId: number, decision: 'approved' | 'rejected', reason: string, hours: number) => Promise<void>;
}

export const PermissionRequestModal: React.FC<Props> = ({ request, onClose, onDecide }) => {
  const [reason, setReason] = useState('');
  const [hours, setHours] = useState(24);
  const [busy, setBusy] = useState(false);

  if (!request) return null;

  const submit = async (decision: 'approved' | 'rejected') => {
    setBusy(true);
    try {
      await onDecide(request.id, decision, reason || `${decision} by administrator.`, hours);
      onClose();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-lg rounded-2xl border border-slate-700 bg-[#0F172A] p-6 text-slate-100 shadow-2xl">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2 text-amber-400">
            <ShieldAlert className="h-5 w-5" />
            <h3 className="text-base font-bold text-white">Review AI Agent Permission Request</h3>
          </div>
          <button onClick={onClose} className="rounded-lg p-1 text-slate-400 hover:bg-slate-800">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/80 p-4 text-xs">
          <p><strong className="text-slate-400">Agent:</strong> {request.agent_name} ({request.agent_identifier})</p>
          <p><strong className="text-slate-400">Requested Action:</strong> <span className="font-mono text-blue-400">{request.resource}:{request.action}</span></p>
          <p><strong className="text-slate-400">Justification:</strong> {request.justification}</p>
        </div>

        <div className="mt-4 space-y-3">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-400">Grant Duration (hours, if approved)</label>
            <input
              type="number"
              min={1}
              max={720}
              value={hours}
              onChange={(e) => setHours(Number(e.target.value))}
              className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-400">Decision Reason (recorded in audit log)</label>
            <textarea
              rows={2}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Explain why this permission is granted or denied..."
              className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
          </div>
        </div>

        <div className="mt-5 flex justify-end gap-2">
          <button
            disabled={busy}
            onClick={() => submit('rejected')}
            className="rounded-xl border border-rose-500/40 px-4 py-2 text-xs font-semibold text-rose-400 hover:bg-rose-500/10"
          >
            Reject Request
          </button>
          <button
            disabled={busy}
            onClick={() => submit('approved')}
            className="rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500"
          >
            Approve Scoped Access
          </button>
        </div>
      </div>
    </div>
  );
};
