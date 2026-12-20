import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Activity,
  Bot,
  CheckCircle2,
  Download,
  Eye,
  FileBarChart2,
  Play,
  Plus,
  ScrollText,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Square,
  Users,
  Video,
} from 'lucide-react';
import { AuditLogTable } from '../../components/AuditLogTable';
import { DashboardCards, StatCardItem } from '../../components/DashboardCards';
import { Column, DataTable } from '../../components/DataTables';
import { LoadingSpinner } from '../../components/LoadingSpinner';
import { PermissionRequestModal } from '../../components/PermissionRequestModal';
import { ReportViewer } from '../../components/ReportViewer';
import { apiRequest, downloadFile } from '../../services/api';
import {
  AgentPermissionPolicy,
  AIAgentItem,
  AuditLogItem,
  PermissionRequestItem,
  User,
  VivaSession,
} from '../../types';

export type AdminTab =
  | 'overview'
  | 'users'
  | 'sessions'
  | 'permissions'
  | 'audit'
  | 'reports'
  | 'settings';

export const AdminDashboard: React.FC<{ activeTab: AdminTab }> = ({ activeTab }) => {
  const navigate = useNavigate();
  const [loading, setLoading] = useState(true);
  const [overview, setOverview] = useState<any>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [sessions, setSessions] = useState<VivaSession[]>([]);
  const [agents, setAgents] = useState<AIAgentItem[]>([]);
  const [policies, setPolicies] = useState<AgentPermissionPolicy[]>([]);
  const [requests, setRequests] = useState<PermissionRequestItem[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);
  const [reportSummary, setReportSummary] = useState<any>(null);
  const [sysSettings, setSysSettings] = useState<any[]>([]);
  const [selectedReq, setSelectedReq] = useState<PermissionRequestItem | null>(null);
  const [banner, setBanner] = useState('');

  // Create User form state
  const [newUser, setNewUser] = useState({
    full_name: '',
    username: '',
    email: '',
    password: '',
    role: 'examiner',
    department: 'Computer Science',
  });

  // Register AI Agent form state
  const [newAgent, setNewAgent] = useState({
    name: '',
    agent_identifier: '',
    agent_type: 'analytics_assistant',
    description: '',
  });

  // Upsert policy form
  const [policyForm, setPolicyForm] = useState({
    agent_id: '',
    resource: 'student_records',
    action: 'read',
    policy: 'require_approval',
    expires_hours: '24',
  });

  // Simulate agent request test form
  const [testAction, setTestAction] = useState({
    agent_id: '',
    resource: 'reports',
    action: 'export',
    justification: 'Automated compliance check summary.',
  });

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [ov, us, vs, ag, pol, reqs, aud, rep, stg] = await Promise.all([
        apiRequest('/api/users/admin/overview'),
        apiRequest<User[]>('/api/users/'),
        apiRequest<VivaSession[]>('/api/viva/'),
        apiRequest<AIAgentItem[]>('/api/ai-agents/'),
        apiRequest<AgentPermissionPolicy[]>('/api/permissions/policies'),
        apiRequest<PermissionRequestItem[]>('/api/permissions/requests'),
        apiRequest<AuditLogItem[]>('/api/audit-logs/'),
        apiRequest('/api/reports/summary'),
        apiRequest<any[]>('/api/users/settings/system'),
      ]);
      setOverview(ov);
      setUsers(us);
      setSessions(vs);
      setAgents(ag);
      setPolicies(pol);
      setRequests(reqs);
      setAuditLogs(aud);
      setReportSummary(rep);
      setSysSettings(stg);
      if (ag.length > 0 && !policyForm.agent_id) {
        setPolicyForm((p) => ({ ...p, agent_id: String(ag[0].id) }));
        setTestAction((t) => ({ ...t, agent_id: String(ag[0].id) }));
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  if (loading && !overview) return <LoadingSpinner label="Loading Admin Control Center..." />;

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiRequest('/api/users/', { method: 'POST', body: JSON.stringify(newUser) });
    setNewUser({ full_name: '', username: '', email: '', password: '', role: 'examiner', department: 'Computer Science' });
    setBanner('User account created successfully.');
    await loadAll();
  };

  const toggleUserActive = async (u: User) => {
    await apiRequest(`/api/users/${u.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ is_active: !u.is_active }),
    });
    await loadAll();
  };

  const handleRegisterAgent = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiRequest('/api/ai-agents/', { method: 'POST', body: JSON.stringify(newAgent) });
    setNewAgent({ name: '', agent_identifier: '', agent_type: 'analytics_assistant', description: '' });
    setBanner('AI Agent registered in PS3 Safety Registry.');
    await loadAll();
  };

  const handleToggleAgentStatus = async (agent: AIAgentItem) => {
    const next = agent.status === 'active' ? 'suspended' : 'active';
    await apiRequest(`/api/ai-agents/${agent.id}/status?status_value=${next}`, { method: 'PATCH' });
    await loadAll();
  };

  const handleUpsertPolicy = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiRequest(`/api/permissions/policies/${policyForm.agent_id}`, {
      method: 'PUT',
      body: JSON.stringify({
        resource: policyForm.resource,
        action: policyForm.action,
        policy: policyForm.policy,
        expires_hours: policyForm.expires_hours ? Number(policyForm.expires_hours) : null,
      }),
    });
    setBanner('Agent permission policy updated.');
    await loadAll();
  };

  const handleExecuteAgentTest = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await apiRequest('/api/permissions/execute', {
      method: 'POST',
      body: JSON.stringify({
        agent_id: Number(testAction.agent_id),
        resource: testAction.resource,
        action: testAction.action,
        justification: testAction.justification,
      }),
    });
    setBanner(`PS3 Gate Result: ${res.decision.toUpperCase()} — ${res.reason}`);
    await loadAll();
  };

  const handleDecideRequest = async (
    requestId: number,
    decision: 'approved' | 'rejected',
    reason: string,
    hours: number
  ) => {
    await apiRequest(`/api/permissions/requests/${requestId}/decision`, {
      method: 'POST',
      body: JSON.stringify({ decision, decision_reason: reason, grant_hours: hours }),
    });
    setBanner(`Permission request #${requestId} ${decision}.`);
    await loadAll();
  };

  const handleToggleSetting = async (item: any) => {
    const nextVal = { ...item.value, enabled: !item.value?.enabled };
    await apiRequest(`/api/users/settings/system/${item.key}`, {
      method: 'PUT',
      body: JSON.stringify({ value: nextVal }),
    });
    await loadAll();
  };

  const stats = overview?.stats || {};
  const cards: StatCardItem[] = [
    { label: 'Total Students', value: stats.total_students ?? 0, icon: <Users className="h-5 w-5" />, accent: 'blue' },
    { label: 'Total Examiners', value: stats.total_examiners ?? 0, icon: <CheckCircle2 className="h-5 w-5" />, accent: 'indigo' },
    { label: 'Active Viva Sessions', value: stats.active_viva_sessions ?? 0, subtext: `${stats.completed_sessions ?? 0} completed`, icon: <Video className="h-5 w-5" />, accent: 'emerald' },
    { label: 'Suspicious Alerts', value: stats.suspicious_activity_alerts ?? 0, subtext: `${stats.pending_alerts ?? 0} pending review`, icon: <ShieldAlert className="h-5 w-5" />, accent: 'amber' },
    { label: 'Active AI Agents', value: `${stats.active_ai_agents ?? 0} / ${stats.total_ai_agents ?? 0}`, icon: <Bot className="h-5 w-5" />, accent: 'blue' },
    { label: 'Pending Agent Approvals', value: stats.pending_permission_requests ?? 0, icon: <ShieldCheck className="h-5 w-5" />, accent: 'rose' },
    { label: 'API & DB Health', value: overview?.system_health?.api_status?.toUpperCase() || 'OK', subtext: overview?.system_health?.cv_engine, icon: <Activity className="h-5 w-5" />, accent: 'emerald' },
    { label: 'Reports Generated', value: reportSummary?.participant_count ?? 0, icon: <FileBarChart2 className="h-5 w-5" />, accent: 'indigo' },
  ];

  const userCols: Column<User>[] = [
    { key: 'full_name', header: 'Name', render: (u) => <div><p className="font-semibold">{u.full_name}</p><p className="text-xs text-slate-400">{u.email}</p></div> },
    { key: 'username', header: 'Username', render: (u) => <span className="font-mono text-xs">{u.username}</span> },
    { key: 'role', header: 'Role', render: (u) => <span className="rounded-full bg-blue-500/10 px-2.5 py-0.5 text-xs font-semibold capitalize text-blue-400">{u.role}</span> },
    { key: 'status', header: 'Status', render: (u) => <span className={u.is_active ? 'text-emerald-400 text-xs font-semibold' : 'text-rose-400 text-xs font-semibold'}>{u.is_active ? 'Active' : 'Disabled'}</span> },
    {
      key: 'actions',
      header: 'Actions',
      render: (u) => (
        <button
          onClick={() => toggleUserActive(u)}
          className="rounded-lg border border-slate-700 px-2.5 py-1 text-xs hover:bg-slate-800"
        >
          {u.is_active ? 'Deactivate' : 'Activate'}
        </button>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      {banner && (
        <div className="flex items-center justify-between rounded-xl border border-blue-500/30 bg-blue-500/10 px-4 py-3 text-xs font-medium text-blue-300">
          <span>{banner}</span>
          <button onClick={() => setBanner('')} className="text-blue-400 hover:underline">Dismiss</button>
        </div>
      )}

      {activeTab === 'overview' && (
        <>
          <div>
            <h1 className="text-2xl font-bold tracking-tight">Super Admin Command Center</h1>
            <p className="text-sm text-slate-400">Live platform telemetry, proctoring posture, and PS3 AI agent governance.</p>
          </div>
          <DashboardCards cards={cards} />

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-[#0F172A]">
              <h3 className="mb-3 text-sm font-bold">Pending AI Permission Requests</h3>
              {requests.filter((r) => r.status === 'pending').length === 0 ? (
                <p className="text-xs text-slate-400">All permission requests have been reviewed.</p>
              ) : (
                <div className="space-y-2.5">
                  {requests
                    .filter((r) => r.status === 'pending')
                    .map((r) => (
                      <div key={r.id} className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900/60 p-3">
                        <div>
                          <p className="text-xs font-semibold text-white">{r.agent_name} → <span className="text-blue-400">{r.resource}:{r.action}</span></p>
                          <p className="text-[11px] text-slate-400">{r.justification}</p>
                        </div>
                        <button
                          onClick={() => setSelectedReq(r)}
                          className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-500"
                        >
                          Review
                        </button>
                      </div>
                    ))}
                </div>
              )}
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-[#0F172A]">
              <h3 className="mb-3 text-sm font-bold">Recent System Activities</h3>
              <div className="space-y-2">
                {(overview?.recent_activities || []).slice(0, 6).map((act: any) => (
                  <div key={act.id} className="flex items-center justify-between border-b border-slate-800/70 pb-2 text-xs">
                    <div>
                      <span className="font-mono text-blue-400">{act.action}</span>
                      <span className="ml-2 text-slate-400">({act.resource_type})</span>
                    </div>
                    <span className={act.status === 'denied' ? 'text-rose-400' : 'text-emerald-400'}>{act.status}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </>
      )}

      {activeTab === 'users' && (
        <div className="space-y-6">
          <h1 className="text-xl font-bold">User & Examiner Management</h1>
          <form onSubmit={handleCreateUser} className="grid grid-cols-1 gap-3 rounded-2xl border border-slate-800 bg-[#0F172A] p-5 sm:grid-cols-3 lg:grid-cols-6">
            <input required placeholder="Full Name" value={newUser.full_name} onChange={(e) => setNewUser({ ...newUser, full_name: e.target.value })} className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
            <input required placeholder="Username" value={newUser.username} onChange={(e) => setNewUser({ ...newUser, username: e.target.value })} className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
            <input required type="email" placeholder="Email" value={newUser.email} onChange={(e) => setNewUser({ ...newUser, email: e.target.value })} className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
            <input required type="password" minLength={6} placeholder="Password" value={newUser.password} onChange={(e) => setNewUser({ ...newUser, password: e.target.value })} className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
            <select value={newUser.role} onChange={(e) => setNewUser({ ...newUser, role: e.target.value })} className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm">
              <option value="examiner">Examiner</option>
              <option value="student">Student</option>
              <option value="admin">Admin</option>
            </select>
            <button type="submit" className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500">
              <Plus className="h-4 w-4" /> Add User
            </button>
          </form>
          <DataTable data={users} columns={userCols} />
        </div>
      )}

      {activeTab === 'sessions' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h1 className="text-xl font-bold">All Viva Sessions</h1>
              <p className="text-xs text-slate-400">Click any session row or title to view full details, students, questions, and live controls.</p>
            </div>
          </div>
          <DataTable
            data={sessions}
            onRowClick={(s) => navigate(`/admin/sessions/${s.id}`)}
            columns={[
              {
                key: 'title',
                header: 'Session',
                render: (s) => (
                  <div>
                    <p className="font-semibold text-blue-500 hover:underline dark:text-blue-400">{s.title}</p>
                    <p className="text-xs text-slate-400">{s.subject} • {s.topic}</p>
                  </div>
                ),
              },
              { key: 'examiner', header: 'Examiner', render: (s) => s.examiner_name || '-' },
              { key: 'duration', header: 'Duration', render: (s) => `${s.duration_minutes} min (${s.question_count} Qs)` },
              { key: 'participants', header: 'Students', render: (s) => s.participant_count ?? 0 },
              {
                key: 'status',
                header: 'Status',
                render: (s) => (
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-semibold uppercase ${
                      s.status === 'active'
                        ? 'bg-emerald-500/15 text-emerald-400'
                        : s.status === 'completed'
                        ? 'bg-blue-500/15 text-blue-400'
                        : 'bg-amber-500/15 text-amber-400'
                    }`}
                  >
                    {s.status}
                  </span>
                ),
              },
              {
                key: 'actions',
                header: 'Actions',
                render: (s) => (
                  <div className="flex flex-wrap items-center gap-2" onClick={(e) => e.stopPropagation()}>
                    <button
                      type="button"
                      onClick={() => navigate(`/admin/sessions/${s.id}`)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs font-semibold text-slate-200 hover:bg-slate-800"
                    >
                      <Eye className="h-3.5 w-3.5 text-blue-400" /> View Details
                    </button>
                    {s.status === 'scheduled' && (
                      <button
                        type="button"
                        onClick={async () => {
                          await apiRequest(`/api/viva/${s.id}/start`, { method: 'POST' });
                          setBanner(`Session "${s.title}" started.`);
                          await loadAll();
                        }}
                        className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-emerald-500"
                      >
                        <Play className="h-3.5 w-3.5" /> Start Session
                      </button>
                    )}
                    {s.status === 'active' && (
                      <button
                        type="button"
                        onClick={async () => {
                          await apiRequest(`/api/viva/${s.id}/end`, { method: 'POST' });
                          setBanner(`Session "${s.title}" ended.`);
                          await loadAll();
                        }}
                        className="inline-flex items-center gap-1 rounded-lg bg-rose-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-rose-500"
                      >
                        <Square className="h-3.5 w-3.5" /> End Session
                      </button>
                    )}
                    {s.status === 'completed' && (
                      <button
                        type="button"
                        onClick={() => downloadFile(`/api/reports/export/csv?session_id=${s.id}`, `session_${s.id}_report.csv`)}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-xs font-semibold text-emerald-400 hover:bg-slate-800"
                      >
                        <Download className="h-3.5 w-3.5" /> Report
                      </button>
                    )}
                  </div>
                ),
              },
            ]}
          />
        </div>
      )}

      {activeTab === 'permissions' && (
        <div className="space-y-6">
          <div>
            <h1 className="text-xl font-bold">PS3: Autonomous AI Agent Safety & Permission Control</h1>
            <p className="text-xs text-slate-400">Every AI agent action passes through the policy engine (`allow`, `deny`, `require_approval`).</p>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Register Agent */}
            <form onSubmit={handleRegisterAgent} className="space-y-3 rounded-2xl border border-slate-800 bg-[#0F172A] p-5">
              <h3 className="text-sm font-bold">Register Autonomous AI Agent</h3>
              <div className="grid grid-cols-2 gap-3">
                <input required placeholder="Agent Name" value={newAgent.name} onChange={(e) => setNewAgent({ ...newAgent, name: e.target.value })} className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
                <input required placeholder="Identifier (e.g. agent-audit-1)" value={newAgent.agent_identifier} onChange={(e) => setNewAgent({ ...newAgent, agent_identifier: e.target.value })} className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <select value={newAgent.agent_type} onChange={(e) => setNewAgent({ ...newAgent, agent_type: e.target.value })} className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm">
                  <option value="proctoring_cv">Proctoring CV</option>
                  <option value="question_generator">Question Generator</option>
                  <option value="analytics_assistant">Analytics Assistant</option>
                  <option value="compliance_auditor">Compliance Auditor</option>
                </select>
                <input placeholder="Description" value={newAgent.description} onChange={(e) => setNewAgent({ ...newAgent, description: e.target.value })} className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
              </div>
              <button type="submit" className="rounded-xl bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500">
                Register Agent
              </button>
            </form>

            {/* Test Permission Gate */}
            <form onSubmit={handleExecuteAgentTest} className="space-y-3 rounded-2xl border border-slate-800 bg-[#0F172A] p-5">
              <h3 className="text-sm font-bold">Simulate / Execute Agent Action via Permission Gate</h3>
              <div className="grid grid-cols-3 gap-2">
                <select value={testAction.agent_id} onChange={(e) => setTestAction({ ...testAction, agent_id: e.target.value })} className="rounded-xl border border-slate-700 bg-slate-900 px-2.5 py-2 text-xs">
                  {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
                </select>
                <input value={testAction.resource} onChange={(e) => setTestAction({ ...testAction, resource: e.target.value })} placeholder="Resource" className="rounded-xl border border-slate-700 bg-slate-900 px-2.5 py-2 text-xs" />
                <input value={testAction.action} onChange={(e) => setTestAction({ ...testAction, action: e.target.value })} placeholder="Action" className="rounded-xl border border-slate-700 bg-slate-900 px-2.5 py-2 text-xs" />
              </div>
              <input value={testAction.justification} onChange={(e) => setTestAction({ ...testAction, justification: e.target.value })} placeholder="Justification" className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs" />
              <button type="submit" className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500">
                Run Through PS3 Permission Gate
              </button>
            </form>
          </div>

          {/* Configure Policy */}
          <form onSubmit={handleUpsertPolicy} className="grid grid-cols-1 gap-3 rounded-2xl border border-slate-800 bg-[#0F172A] p-5 sm:grid-cols-6">
            <select value={policyForm.agent_id} onChange={(e) => setPolicyForm({ ...policyForm, agent_id: e.target.value })} className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs">
              {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
            <input value={policyForm.resource} onChange={(e) => setPolicyForm({ ...policyForm, resource: e.target.value })} placeholder="Resource" className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs" />
            <input value={policyForm.action} onChange={(e) => setPolicyForm({ ...policyForm, action: e.target.value })} placeholder="Action" className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs" />
            <select value={policyForm.policy} onChange={(e) => setPolicyForm({ ...policyForm, policy: e.target.value })} className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs">
              <option value="allow">ALLOW</option>
              <option value="require_approval">REQUIRE APPROVAL</option>
              <option value="deny">DENY</option>
            </select>
            <input type="number" value={policyForm.expires_hours} onChange={(e) => setPolicyForm({ ...policyForm, expires_hours: e.target.value })} placeholder="TTL hrs" className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs" />
            <button type="submit" className="rounded-xl bg-emerald-600 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-500">Save Policy</button>
          </form>

          {/* Registered Agents Table */}
          <DataTable
            data={agents}
            columns={[
              { key: 'name', header: 'AI Agent', render: (a) => <div><p className="font-semibold">{a.name}</p><p className="font-mono text-xs text-slate-400">{a.agent_identifier}</p></div> },
              { key: 'type', header: 'Type', render: (a) => a.agent_type },
              { key: 'status', header: 'Status', render: (a) => <span className={a.status === 'active' ? 'text-emerald-400 font-semibold text-xs' : 'text-rose-400 font-semibold text-xs'}>{a.status.toUpperCase()}</span> },
              { key: 'perms', header: 'Policies', render: (a) => a.permission_count },
              { key: 'toggle', header: 'Control', render: (a) => <button onClick={() => handleToggleAgentStatus(a)} className="rounded-lg border border-slate-700 px-2.5 py-1 text-xs hover:bg-slate-800">{a.status === 'active' ? 'Suspend' : 'Activate'}</button> },
            ]}
          />

          {/* Permission Requests Table */}
          <h3 className="text-base font-bold">Permission Approval Queue</h3>
          <DataTable
            data={requests}
            columns={[
              { key: 'agent', header: 'Agent', render: (r) => r.agent_name },
              { key: 'res', header: 'Scope', render: (r) => <span className="font-mono text-xs text-blue-400">{r.resource}:{r.action}</span> },
              { key: 'just', header: 'Justification', render: (r) => <span className="text-xs">{r.justification}</span> },
              { key: 'status', header: 'Status', render: (r) => <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-xs font-semibold uppercase">{r.status}</span> },
              {
                key: 'act',
                header: 'Review',
                render: (r) =>
                  r.status === 'pending' ? (
                    <button onClick={() => setSelectedReq(r)} className="rounded-lg bg-blue-600 px-3 py-1 text-xs font-semibold text-white">
                      Decide
                    </button>
                  ) : (
                    <span className="text-xs text-slate-400">{r.decision_reason || 'Resolved'}</span>
                  ),
              },
            ]}
          />

          {/* Active Policies */}
          <h3 className="text-base font-bold">Configured Agent Policies</h3>
          <DataTable
            data={policies}
            columns={[
              { key: 'agent', header: 'Agent', render: (p) => p.agent_name },
              { key: 'scope', header: 'Resource : Action', render: (p) => <span className="font-mono text-xs">{p.resource}:{p.action}</span> },
              { key: 'policy', header: 'Policy', render: (p) => <span className={`font-semibold text-xs uppercase ${p.policy === 'allow' ? 'text-emerald-400' : p.policy === 'deny' ? 'text-rose-400' : 'text-amber-400'}`}>{p.policy}</span> },
              { key: 'exp', header: 'Expires', render: (p) => p.expires_at ? new Date(p.expires_at).toLocaleString() : 'Never' },
            ]}
          />
        </div>
      )}

      {activeTab === 'audit' && (
        <div className="space-y-4">
          <div className="flex items-center gap-2">
            <ScrollText className="h-5 w-5 text-blue-400" />
            <h1 className="text-xl font-bold">Immutable Security & Agent Audit Logs</h1>
          </div>
          <AuditLogTable logs={auditLogs} />
        </div>
      )}

      {activeTab === 'reports' && <ReportViewer summary={reportSummary} />}

      {activeTab === 'settings' && (
        <div className="space-y-4">
          <div className="flex items-center gap-2">
            <Settings className="h-5 w-5 text-blue-400" />
            <h1 className="text-xl font-bold">Platform Privacy & Safety Settings</h1>
          </div>
          <div className="space-y-3">
            {sysSettings.map((s) => (
              <div key={s.key} className="flex items-center justify-between rounded-2xl border border-slate-800 bg-[#0F172A] p-4">
                <div>
                  <p className="font-mono text-sm font-semibold text-white">{s.key}</p>
                  <p className="text-xs text-slate-400">{s.description}</p>
                </div>
                {typeof s.value?.enabled === 'boolean' ? (
                  <button
                    onClick={() => handleToggleSetting(s)}
                    className={`rounded-xl px-4 py-2 text-xs font-semibold ${
                      s.value.enabled ? 'bg-emerald-600 text-white' : 'bg-slate-800 text-slate-300'
                    }`}
                  >
                    {s.value.enabled ? 'Enabled' : 'Disabled'}
                  </button>
                ) : (
                  <span className="rounded-xl bg-slate-800 px-3 py-1.5 font-mono text-xs text-blue-400">
                    {JSON.stringify(s.value)}
                  </span>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      <PermissionRequestModal
        request={selectedReq}
        onClose={() => setSelectedReq(null)}
        onDecide={handleDecideRequest}
      />
    </div>
  );
};
