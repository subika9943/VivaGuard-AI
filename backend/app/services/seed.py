from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.core.security import generate_pairing_token, hash_password
from app.models import (
    AccessibilitySetting,
    AgentPermission,
    AIAgent,
    AuditLog,
    CameraSession,
    ExaminerProfile,
    Notification,
    PermissionRequest,
    Question,
    SessionParticipant,
    StudentProfile,
    SystemSetting,
    User,
    VivaSession,
)


def seed_initial_data(db: Session) -> None:
    """Populate demo accounts and starter academic + PS3 safety data if database is empty."""
    existing_admin = db.query(User).filter(User.role == "admin").first()
    if existing_admin:
        return

    now = datetime.now(timezone.utc)

    # 1. Demo Users (Admin, Examiner, Students)
    admin = User(
        email="admin@vivaguard.ai",
        username="admin",
        hashed_password=hash_password("Admin@123"),
        full_name="Dr. Elena Vance (Super Admin)",
        role="admin",
        is_active=True,
    )
    examiner = User(
        email="examiner@vivaguard.ai",
        username="examiner",
        hashed_password=hash_password("Examiner@123"),
        full_name="Prof. Marcus Sterling",
        role="examiner",
        is_active=True,
    )
    student1 = User(
        email="student@vivaguard.ai",
        username="student",
        hashed_password=hash_password("Student@123"),
        full_name="Aarav Sharma",
        role="student",
        is_active=True,
    )
    student2 = User(
        email="maya@vivaguard.ai",
        username="maya",
        hashed_password=hash_password("Student@123"),
        full_name="Maya Lin",
        role="student",
        is_active=True,
    )
    db.add_all([admin, examiner, student1, student2])
    db.flush()

    db.add(
        ExaminerProfile(
            user_id=examiner.id,
            employee_id="EXM-2026-001",
            department="Computer Science & AI",
            specialization="Distributed Systems & Autonomous Safety",
        )
    )
    db.add_all(
        [
            StudentProfile(
                user_id=student1.id,
                student_code="STU-2026-101",
                department="Computer Science",
                semester="Semester 7",
                consent_given=False,
            ),
            StudentProfile(
                user_id=student2.id,
                student_code="STU-2026-102",
                department="Artificial Intelligence",
                semester="Semester 7",
                consent_given=False,
            ),
        ]
    )

    # 2. Accessibility Settings
    db.add_all(
        [
            AccessibilitySetting(
                student_id=student1.id,
                eye_contact_exemption=False,
                head_movement_exemption=False,
                head_movement_tolerance=1.0,
                extra_time_minutes=0,
                approval_status="approved",
                approved_by=examiner.id,
                accommodation_notes="Standard monitoring configuration.",
            ),
            AccessibilitySetting(
                student_id=student2.id,
                eye_contact_exemption=True,
                head_movement_exemption=True,
                head_movement_tolerance=2.5,
                extra_time_minutes=10,
                large_font_mode=True,
                high_contrast_mode=False,
                screen_reader_optimized=True,
                keyboard_nav_enhanced=True,
                approval_status="approved",
                approved_by=examiner.id,
                accommodation_notes="Approved neurodiversity eye-contact & posture exemption + 10 min extension.",
            ),
        ]
    )

    # 3. Viva Sessions
    session1 = VivaSession(
        title="Operating Systems & Concurrency Viva",
        subject="Operating Systems",
        topic="Deadlocks, Process Scheduling, Virtual Memory",
        description="Oral viva examination covering deadlock prevention, CPU scheduling, and paging.",
        examiner_id=examiner.id,
        duration_minutes=30,
        question_count=5,
        status="active",
        difficulty_mix={"basic": 2, "intermediate": 2, "advanced": 1},
        allow_ai_followup=True,
        require_dual_camera=True,
        start_time=now - timedelta(minutes=5),
    )
    session2 = VivaSession(
        title="AI Safety & Autonomous Agent Governance",
        subject="Artificial Intelligence",
        topic="Permission Boundaries, Policy Engines, Alignment",
        description="Assessment on autonomous agent permission layers, least privilege, and auditability.",
        examiner_id=examiner.id,
        duration_minutes=25,
        question_count=4,
        status="scheduled",
        difficulty_mix={"basic": 1, "intermediate": 2, "advanced": 1},
        allow_ai_followup=True,
        require_dual_camera=True,
    )
    db.add_all([session1, session2])
    db.flush()

    # 4. Questions for Session 1
    starter_questions = [
        Question(
            session_id=session1.id,
            created_by=examiner.id,
            subject="Operating Systems",
            topic="Deadlocks",
            category="basic",
            difficulty="easy",
            question_text="What are the four Coffman conditions required for a deadlock to occur in an operating system?",
            expected_answer_points="Mutual exclusion, hold and wait, no preemption, circular wait.",
            is_approved=True,
            is_ai_generated=False,
            ai_provider="manual",
        ),
        Question(
            session_id=session1.id,
            created_by=examiner.id,
            subject="Operating Systems",
            topic="Process Scheduling",
            category="intermediate",
            difficulty="medium",
            question_text="Compare Preemptive Shortest Remaining Time First (SRTF) against Round Robin scheduling in terms of starvation and response time.",
            expected_answer_points="SRTF minimizes average waiting time but risks starvation; Round Robin guarantees bounded response time via time quantum.",
            is_approved=True,
            is_ai_generated=False,
            ai_provider="manual",
        ),
        Question(
            session_id=session1.id,
            created_by=examiner.id,
            subject="Operating Systems",
            topic="Virtual Memory",
            category="conceptual",
            difficulty="medium",
            question_text="Explain how thrashing happens in demand-paged virtual memory and how the working-set model mitigates it.",
            expected_answer_points="Excessive page faults over execution; working set tracks active locality pages per process.",
            is_approved=True,
            is_ai_generated=False,
            ai_provider="manual",
        ),
        Question(
            session_id=session1.id,
            created_by=examiner.id,
            subject="Operating Systems",
            topic="Synchronization",
            category="application",
            difficulty="hard",
            question_text="Design a deadlock-free solution to the Dining Philosophers problem using resource hierarchy or an asymmetric monitor.",
            expected_answer_points="Number forks and acquire lower-index first, or use mutex + condition variables for atomic state checks.",
            is_approved=True,
            is_ai_generated=False,
            ai_provider="manual",
        ),
        Question(
            session_id=session1.id,
            created_by=examiner.id,
            subject="Operating Systems",
            topic="Deadlocks",
            category="advanced",
            difficulty="hard",
            question_text="Walk through how the Banker's Algorithm determines whether a resource allocation state is safe and discuss its practical limitations.",
            expected_answer_points="Simulates Need <= Work loop; requires knowing max claim in advance and fixed resource counts.",
            is_approved=True,
            is_ai_generated=False,
            ai_provider="manual",
        ),
        Question(
            session_id=session1.id,
            created_by=examiner.id,
            subject="Operating Systems",
            topic="Virtual Memory",
            category="basic",
            difficulty="easy",
            question_text="What is the role of the Translation Lookaside Buffer (TLB) during virtual-to-physical address translation?",
            expected_answer_points="Hardware associative cache storing recent page table entries to avoid extra memory lookups.",
            is_approved=True,
            is_ai_generated=False,
            ai_provider="manual",
        ),
        Question(
            session_id=session2.id,
            created_by=examiner.id,
            subject="Artificial Intelligence",
            topic="Permission Boundaries",
            category="conceptual",
            difficulty="medium",
            question_text="Why must an autonomous AI agent operate behind a default-deny or human-in-the-loop permission policy layer rather than prompt-only guardrails?",
            expected_answer_points="Prompt instructions can be bypassed or drifted; enforced policy layer guarantees deterministic enforcement and auditability.",
            is_approved=True,
            is_ai_generated=False,
            ai_provider="manual",
        ),
        Question(
            session_id=session2.id,
            created_by=examiner.id,
            subject="Artificial Intelligence",
            topic="Policy Engines",
            category="application",
            difficulty="hard",
            question_text="How would you structure expiring scoped permissions for an AI grading assistant accessing examination records?",
            expected_answer_points="Time-bounded tokens, resource-action granularity, mandatory audit trails, human approval for exports/writes.",
            is_approved=True,
            is_ai_generated=False,
            ai_provider="manual",
        ),
    ]
    db.add_all(starter_questions)
    db.flush()

    # 5. Enroll Students in Session 1 & 2 + Camera Sessions
    s1_q_ids = [q.id for q in starter_questions if q.session_id == session1.id][:5]
    s2_q_ids = [q.id for q in starter_questions if q.session_id == session2.id]

    db.add_all(
        [
            SessionParticipant(
                session_id=session1.id,
                student_id=student1.id,
                status="enrolled",
                randomized_question_ids=s1_q_ids,
                extra_time_minutes=0,
            ),
            SessionParticipant(
                session_id=session1.id,
                student_id=student2.id,
                status="enrolled",
                randomized_question_ids=list(reversed(s1_q_ids)),
                extra_time_minutes=10,
            ),
            SessionParticipant(
                session_id=session2.id,
                student_id=student1.id,
                status="enrolled",
                randomized_question_ids=s2_q_ids,
                extra_time_minutes=0,
            ),
            CameraSession(
                session_id=session1.id,
                student_id=student1.id,
                pairing_token=generate_pairing_token(),
            ),
            CameraSession(
                session_id=session1.id,
                student_id=student2.id,
                pairing_token=generate_pairing_token(),
            ),
            CameraSession(
                session_id=session2.id,
                student_id=student1.id,
                pairing_token=generate_pairing_token(),
            ),
        ]
    )

    # 6. PS3 Autonomous AI Agents & Permission Policies
    cv_agent = AIAgent(
        name="Sentinel Vision Proctor",
        agent_identifier="agent-cv-proctor-v1",
        description="Analyzes consented primary and secondary camera frames for face presence, multiple people, and obstruction events.",
        agent_type="proctoring_cv",
        status="active",
        created_by=admin.id,
        last_active_at=now,
    )
    q_agent = AIAgent(
        name="VivaQuestion Generator",
        agent_identifier="agent-question-gen-v1",
        description="Generates candidate viva questions and follow-ups subject to examiner approval.",
        agent_type="question_generator",
        status="active",
        created_by=admin.id,
        last_active_at=now,
    )
    analytics_agent = AIAgent(
        name="Audit & Analytics Copilot",
        agent_identifier="agent-analytics-v1",
        description="Requests read/export access to examination reports and student performance records.",
        agent_type="analytics_assistant",
        status="active",
        created_by=admin.id,
    )
    db.add_all([cv_agent, q_agent, analytics_agent])
    db.flush()

    db.add_all(
        [
            AgentPermission(
                agent_id=cv_agent.id,
                resource="proctoring_events",
                action="flag",
                policy="allow",
                scope_constraints={"auto_penalize": False, "requires_human_review": True},
                granted_by=admin.id,
            ),
            AgentPermission(
                agent_id=cv_agent.id,
                resource="camera_feeds",
                action="write",
                policy="deny",
                scope_constraints={"save_recordings": False},
                granted_by=admin.id,
            ),
            AgentPermission(
                agent_id=q_agent.id,
                resource="questions",
                action="generate",
                policy="allow",
                scope_constraints={"requires_examiner_approval": True},
                granted_by=admin.id,
            ),
            AgentPermission(
                agent_id=analytics_agent.id,
                resource="student_records",
                action="read",
                policy="require_approval",
                scope_constraints={"pii_masked": True},
                granted_by=admin.id,
            ),
            AgentPermission(
                agent_id=analytics_agent.id,
                resource="reports",
                action="export",
                policy="require_approval",
                scope_constraints={"format": ["csv", "pdf"]},
                granted_by=admin.id,
            ),
        ]
    )

    db.add(
        PermissionRequest(
            agent_id=analytics_agent.id,
            resource="student_records",
            action="read",
            justification="Compile anonymized cohort readiness summary for Operating Systems Viva.",
            payload_summary={"session_id": session1.id, "fields": ["score", "duration"]},
            status="pending",
            requested_by_user_id=examiner.id,
            expires_at=now + timedelta(hours=24),
        )
    )

    # 7. System Settings
    db.add_all(
        [
            SystemSetting(
                key="save_video_recordings",
                value={"enabled": False},
                description="Never store raw video recordings by default for student privacy.",
                updated_by=admin.id,
            ),
            SystemSetting(
                key="cv_demo_mode_allowed",
                value={"enabled": True},
                description="Allow explicitly labeled demo simulation mode when webcam or model weights are unavailable.",
                updated_by=admin.id,
            ),
            SystemSetting(
                key="default_agent_policy",
                value={"policy": "require_approval"},
                description="Default fallback policy when an AI agent requests an unlisted resource action.",
                updated_by=admin.id,
            ),
        ]
    )

    # 8. Initial Audit Log & Notification
    db.add(
        AuditLog(
            actor_user_id=admin.id,
            actor_type="system",
            action="system.bootstrap",
            resource_type="platform",
            resource_id="vivaguard-v1",
            status="success",
            details={"message": "Initialized VivaGuard AI + PS3 Safety platform with demo seed data."},
        )
    )
    db.add(
        Notification(
            user_id=admin.id,
            title="Pending AI Agent Permission Request",
            message="Audit & Analytics Copilot requested read access to student_records.",
            notification_type="permission",
            link="/admin/permissions",
        )
    )

    db.commit()
