import React from 'react';
import { AuditLogItem } from '../types';
import { Column, DataTable } from './DataTables';

export const AuditLogTable: React.FC<{ logs: AuditLogItem[] }> = ({ logs }) => {
  const columns: Column<AuditLogItem>[] = [
    {
      key: 'created_at',
      header: 'Timestamp',
      render: (l) => <span className="text-xs text-slate-400">{new Date(l.created_at).toLocaleString()}</span>,
    },
    {
      key: 'actor_type',
      header: 'Actor',
      render: (l) => (
        <span className="rounded-lg bg-slate-100 px-2 py-1 text-xs font-semibold uppercase dark:bg-slate-800">
          {l.actor_type} #{l.actor_agent_id || l.actor_user_id || 'sys'}
        </span>
      ),
    },
    {
      key: 'action',
      header: 'Action',
      render: (l) => <span className="font-mono text-xs text-blue-500">{l.action}</span>,
    },
    {
      key: 'resource',
      header: 'Resource',
      render: (l) => <span className="text-xs">{l.resource_type} ({l.resource_id || '-'})</span>,
    },
    {
      key: 'status',
      header: 'Status',
      render: (l) => (
        <span
          className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
            l.status === 'success'
              ? 'bg-emerald-500/10 text-emerald-400'
              : l.status === 'denied'
              ? 'bg-red-500/10 text-red-400'
              : 'bg-amber-500/10 text-amber-400'
          }`}
        >
          {l.status}
        </span>
      ),
    },
  ];

  return <DataTable data={logs} columns={columns} emptyText="No audit log entries recorded." />;
};
