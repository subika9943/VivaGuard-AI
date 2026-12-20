from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.db.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    username = Column(String(100), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False, index=True)  # admin | examiner | student
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    student_profile = relationship("StudentProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    examiner_profile = relationship("ExaminerProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    accessibility_setting = relationship(
        "AccessibilitySetting",
        back_populates="student",
        foreign_keys="AccessibilitySetting.student_id",
        uselist=False,
        cascade="all, delete-orphan",
    )
    notifications = relationship("Notification", back_populates="user", cascade="all, delete-orphan")


class StudentProfile(Base):
    __tablename__ = "student_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    student_code = Column(String(64), unique=True, nullable=False, index=True)
    degree = Column(String(120), default="Not specified", nullable=False)
    department = Column(String(120), default="Computer Science", nullable=False)
    semester = Column(String(32), default="Semester 6", nullable=False)
    consent_given = Column(Boolean, default=False, nullable=False)
    consent_timestamp = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="student_profile")


class ExaminerProfile(Base):
    __tablename__ = "examiner_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    employee_id = Column(String(64), unique=True, nullable=False, index=True)
    department = Column(String(120), default="Computer Science", nullable=False)
    specialization = Column(String(255), default="AI & Systems", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="examiner_profile")


class VivaSession(Base):
    __tablename__ = "viva_sessions"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    subject = Column(String(120), nullable=False, index=True)
    topic = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    examiner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    duration_minutes = Column(Integer, default=30, nullable=False)
    question_count = Column(Integer, default=5, nullable=False)
    status = Column(String(32), default="scheduled", nullable=False, index=True)  # scheduled | active | completed | cancelled
    difficulty_mix = Column(JSON, default=lambda: {"basic": 2, "intermediate": 2, "advanced": 1}, nullable=False)
    allow_ai_followup = Column(Boolean, default=True, nullable=False)
    require_dual_camera = Column(Boolean, default=True, nullable=False)
    start_time = Column(DateTime(timezone=True), nullable=True)
    end_time = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    examiner = relationship("User", foreign_keys=[examiner_id])
    participants = relationship("SessionParticipant", back_populates="session", cascade="all, delete-orphan")
    questions = relationship("Question", back_populates="session", cascade="all, delete-orphan")
    camera_sessions = relationship("CameraSession", back_populates="session", cascade="all, delete-orphan")
    proctoring_events = relationship("ProctoringEvent", back_populates="session", cascade="all, delete-orphan")


class SessionParticipant(Base):
    __tablename__ = "session_participants"
    __table_args__ = (
        UniqueConstraint("session_id", "student_id", name="uq_session_student"),
    )

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("viva_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(32), default="enrolled", nullable=False)  # enrolled | joined | in_progress | completed
    randomized_question_ids = Column(JSON, default=list, nullable=False)
    extra_time_minutes = Column(Integer, default=0, nullable=False)
    score = Column(Float, nullable=True)
    examiner_notes = Column(Text, default="", nullable=False)
    joined_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    session = relationship("VivaSession", back_populates="participants")
    student = relationship("User", foreign_keys=[student_id])


class Question(Base):
    __tablename__ = "questions"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("viva_sessions.id", ondelete="CASCADE"), nullable=True, index=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    subject = Column(String(120), nullable=False, index=True)
    topic = Column(String(255), nullable=False, index=True)
    category = Column(String(64), default="conceptual", nullable=False)  # basic | intermediate | advanced | conceptual | application
    difficulty = Column(String(32), default="medium", nullable=False)  # easy | medium | hard
    question_text = Column(Text, nullable=False)
    expected_answer_points = Column(Text, default="", nullable=False)
    is_approved = Column(Boolean, default=False, nullable=False, index=True)
    is_ai_generated = Column(Boolean, default=False, nullable=False)
    ai_provider = Column(String(64), default="manual", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    session = relationship("VivaSession", back_populates="questions")
    creator = relationship("User", foreign_keys=[created_by])


class Answer(Base):
    __tablename__ = "answers"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("viva_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    question_id = Column(Integer, ForeignKey("questions.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    answer_text = Column(Text, nullable=False)
    score = Column(Float, nullable=True)
    examiner_feedback = Column(Text, default="", nullable=False)
    is_followup = Column(Boolean, default=False, nullable=False)
    parent_question_id = Column(Integer, nullable=True)
    submitted_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    question = relationship("Question", foreign_keys=[question_id])
    student = relationship("User", foreign_keys=[student_id])


class CameraSession(Base):
    __tablename__ = "camera_sessions"
    __table_args__ = (
        UniqueConstraint("session_id", "student_id", name="uq_camera_session_student"),
    )

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("viva_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    pairing_token = Column(String(128), unique=True, nullable=False, index=True)
    primary_status = Column(String(32), default="disconnected", nullable=False)
    secondary_status = Column(String(32), default="disconnected", nullable=False)
    primary_consent = Column(Boolean, default=False, nullable=False)
    secondary_consent = Column(Boolean, default=False, nullable=False)
    disconnection_count = Column(Integer, default=0, nullable=False)
    last_primary_heartbeat = Column(DateTime(timezone=True), nullable=True)
    last_secondary_heartbeat = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    session = relationship("VivaSession", back_populates="camera_sessions")
    student = relationship("User", foreign_keys=[student_id])


class ProctoringEvent(Base):
    __tablename__ = "proctoring_events"
    __table_args__ = (
        Index("ix_proctoring_session_created", "session_id", "created_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("viva_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    camera_source = Column(String(32), default="primary", nullable=False)  # primary | secondary | system
    event_type = Column(String(64), nullable=False, index=True)
    severity = Column(String(32), default="medium", nullable=False, index=True)  # low | medium | high | critical
    confidence = Column(Float, default=0.0, nullable=False)
    description = Column(Text, nullable=False)
    metadata_json = Column(JSON, default=dict, nullable=False)
    is_exempted_by_accessibility = Column(Boolean, default=False, nullable=False)
    review_status = Column(String(32), default="pending", nullable=False, index=True)  # pending | acknowledged | dismissed | flagged
    examiner_decision = Column(Text, default="", nullable=False)
    reviewed_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    session = relationship("VivaSession", back_populates="proctoring_events")
    student = relationship("User", foreign_keys=[student_id])
    reviewer = relationship("User", foreign_keys=[reviewed_by])


class AccessibilitySetting(Base):
    __tablename__ = "accessibility_settings"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    eye_contact_exemption = Column(Boolean, default=False, nullable=False)
    head_movement_exemption = Column(Boolean, default=False, nullable=False)
    head_movement_tolerance = Column(Float, default=1.0, nullable=False)
    extra_time_minutes = Column(Integer, default=0, nullable=False)
    large_font_mode = Column(Boolean, default=False, nullable=False)
    high_contrast_mode = Column(Boolean, default=False, nullable=False)
    screen_reader_optimized = Column(Boolean, default=False, nullable=False)
    keyboard_nav_enhanced = Column(Boolean, default=True, nullable=False)
    approval_status = Column(String(32), default="approved", nullable=False)  # pending | approved | rejected
    approved_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    accommodation_notes = Column(Text, default="", nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    student = relationship("User", back_populates="accessibility_setting", foreign_keys=[student_id])
    approver = relationship("User", foreign_keys=[approved_by])


class AIAgent(Base):
    __tablename__ = "ai_agents"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    agent_identifier = Column(String(120), unique=True, nullable=False, index=True)
    description = Column(Text, default="", nullable=False)
    agent_type = Column(String(64), nullable=False)  # proctoring_cv | question_generator | analytics_assistant | compliance_auditor
    status = Column(String(32), default="active", nullable=False, index=True)  # active | suspended | revoked
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    last_active_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    permissions = relationship("AgentPermission", back_populates="agent", cascade="all, delete-orphan")
    permission_requests = relationship("PermissionRequest", back_populates="agent", cascade="all, delete-orphan")


class AgentPermission(Base):
    __tablename__ = "agent_permissions"
    __table_args__ = (
        UniqueConstraint("agent_id", "resource", "action", name="uq_agent_resource_action"),
    )

    id = Column(Integer, primary_key=True, index=True)
    agent_id = Column(Integer, ForeignKey("ai_agents.id", ondelete="CASCADE"), nullable=False, index=True)
    resource = Column(String(64), nullable=False, index=True)
    action = Column(String(64), nullable=False, index=True)
    policy = Column(String(32), default="require_approval", nullable=False)  # allow | deny | require_approval
    scope_constraints = Column(JSON, default=dict, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    granted_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    agent = relationship("AIAgent", back_populates="permissions")


class PermissionRequest(Base):
    __tablename__ = "permission_requests"

    id = Column(Integer, primary_key=True, index=True)
    agent_id = Column(Integer, ForeignKey("ai_agents.id", ondelete="CASCADE"), nullable=False, index=True)
    resource = Column(String(64), nullable=False)
    action = Column(String(64), nullable=False)
    justification = Column(Text, nullable=False)
    payload_summary = Column(JSON, default=dict, nullable=False)
    status = Column(String(32), default="pending", nullable=False, index=True)  # pending | approved | rejected | expired
    requested_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    decision_reason = Column(Text, default="", nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)

    agent = relationship("AIAgent", back_populates="permission_requests")
    reviewer = relationship("User", foreign_keys=[reviewed_by])


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_created", "created_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    actor_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    actor_agent_id = Column(Integer, ForeignKey("ai_agents.id", ondelete="SET NULL"), nullable=True, index=True)
    actor_type = Column(String(32), default="user", nullable=False)  # user | agent | system
    action = Column(String(128), nullable=False, index=True)
    resource_type = Column(String(64), nullable=False)
    resource_id = Column(String(64), default="", nullable=False)
    status = Column(String(32), default="success", nullable=False)  # success | denied | pending
    details = Column(JSON, default=dict, nullable=False)
    ip_address = Column(String(64), default="", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    notification_type = Column(String(32), default="info", nullable=False)  # info | warning | alert | success | permission
    link = Column(String(255), default="", nullable=False)
    is_read = Column(Boolean, default=False, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="notifications")


class SystemSetting(Base):
    __tablename__ = "system_settings"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(120), unique=True, nullable=False, index=True)
    value = Column(JSON, nullable=False)
    description = Column(Text, default="", nullable=False)
    updated_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
