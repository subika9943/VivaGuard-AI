export type UserRole = 'admin' | 'examiner' | 'student';

export interface User {
  id: number;
  email: string;
  username: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
  student_profile?: {
    id: number;
    student_code: string;
    department: string;
    semester: string;
    consent_given: boolean;
    consent_timestamp: string | null;
  } | null;
  examiner_profile?: {
    id: number;
    employee_id: string;
    department: string;
    specialization: string;
  } | null;
}

export interface VivaSession {
  id: number;
  title: string;
  subject: string;
  topic: string;
  description: string;
  examiner_id: number;
  examiner_name?: string;
  duration_minutes: number;
  question_count: number;
  status: 'scheduled' | 'active' | 'completed' | 'cancelled';
  difficulty_mix: Record<string, number>;
  allow_ai_followup: boolean;
  require_dual_camera: boolean;
  participant_count?: number;
  approved_questions_count?: number;
  start_time: string | null;
  end_time: string | null;
  created_at?: string;
}

export interface QuestionItem {
  id: number;
  session_id: number | null;
  subject: string;
  topic: string;
  category: 'basic' | 'intermediate' | 'advanced' | 'conceptual' | 'application';
  difficulty: 'easy' | 'medium' | 'hard';
  question_text: string;
  expected_answer_points: string;
  is_approved: boolean;
  is_ai_generated: boolean;
  ai_provider: string;
  created_at?: string;
}

export interface ProctoringEventItem {
  id: number;
  session_id: number;
  student_id: number;
  student_name: string;
  camera_source: 'primary' | 'secondary' | 'system';
  event_type: string;
  severity: 'low' | 'medium' | 'high' | 'critical';
  confidence: number;
  description: string;
  metadata_json: Record<string, unknown>;
  is_exempted_by_accessibility: boolean;
  review_status: 'pending' | 'acknowledged' | 'dismissed' | 'flagged';
  examiner_decision: string;
  reviewed_at: string | null;
  created_at: string;
}

export interface AccessibilityConfig {
  id?: number;
  student_id: number;
  student_name?: string;
  eye_contact_exemption: boolean;
  head_movement_exemption: boolean;
  head_movement_tolerance: number;
  extra_time_minutes: number;
  large_font_mode: boolean;
  high_contrast_mode: boolean;
  screen_reader_optimized: boolean;
  keyboard_nav_enhanced: boolean;
  approval_status: 'pending' | 'approved' | 'rejected';
  accommodation_notes: string;
}

export interface AIAgentItem {
  id: number;
  name: string;
  agent_identifier: string;
  description: string;
  agent_type: string;
  status: 'active' | 'suspended' | 'revoked';
  last_active_at: string | null;
  created_at: string;
  permission_count: number;
}

export interface AgentPermissionPolicy {
  id: number;
  agent_id: number;
  agent_name: string;
  resource: string;
  action: string;
  policy: 'allow' | 'deny' | 'require_approval';
  scope_constraints: Record<string, unknown>;
  expires_at: string | null;
  is_active: boolean;
}

export interface PermissionRequestItem {
  id: number;
  agent_id: number;
  agent_name: string;
  agent_identifier: string;
  resource: string;
  action: string;
  justification: string;
  payload_summary: Record<string, unknown>;
  status: 'pending' | 'approved' | 'rejected' | 'expired';
  decision_reason: string;
  expires_at: string | null;
  created_at: string;
  reviewed_at: string | null;
}

export interface AuditLogItem {
  id: number;
  actor_user_id: number | null;
  actor_agent_id: number | null;
  actor_type: 'user' | 'agent' | 'system';
  action: string;
  resource_type: string;
  resource_id: string;
  status: 'success' | 'denied' | 'pending';
  details: Record<string, unknown>;
  ip_address: string;
  created_at: string;
}

export interface NotificationItem {
  id: number;
  title: string;
  message: string;
  notification_type: string;
  link: string;
  is_read: boolean;
  created_at: string;
}
