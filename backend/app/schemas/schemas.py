
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, EmailStr, Field


# --- Auth & Users ---
class UserBase(BaseModel):
    email: EmailStr
    username: str = Field(min_length=3, max_length=64)
    full_name: str = Field(min_length=2, max_length=120)


class RegisterStudentRequest(UserBase):
    password: str = Field(min_length=8, max_length=128)
    roll_number: str = Field(min_length=1, max_length=64)
    degree: str = Field(min_length=2, max_length=120)
    department: str = Field(min_length=2, max_length=120)
    semester: str = Field(min_length=1, max_length=32)


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=2)
    password: str = Field(min_length=1)


class UserUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    is_active: Optional[bool] = None
    department: Optional[str] = None
    semester: Optional[str] = None
    specialization: Optional[str] = None


class AdminCreateUserRequest(UserBase):
    password: str = Field(min_length=8, max_length=128)
    role: str = Field(pattern="^(admin|examiner|student)$")
    department: str = "Computer Science"
    semester: str = "Semester 6"
    specialization: str = "AI & Computer Systems"


class UserResponse(BaseModel):
    id: int
    email: EmailStr
    username: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime
    student_profile: Optional[Dict[str, Any]] = None
    examiner_profile: Optional[Dict[str, Any]] = None

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserResponse


# --- Viva Sessions ---
class VivaSessionCreate(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    subject: str = Field(min_length=2, max_length=120)
    topic: str = Field(min_length=2, max_length=255)
    description: str = ""
    duration_minutes: int = Field(default=30, ge=5, le=240)
    question_count: int = Field(default=5, ge=1, le=50)
    difficulty_mix: Dict[str, int] = Field(
        default_factory=lambda: {
            "basic": 2,
            "intermediate": 2,
            "advanced": 1,
        }
    )
    allow_ai_followup: bool = True
    require_dual_camera: bool = True
    student_ids: List[int] = Field(default_factory=list)


class VivaSessionUpdate(BaseModel):
    title: Optional[str] = None
    topic: Optional[str] = None
    description: Optional[str] = None
    duration_minutes: Optional[int] = Field(default=None, ge=5, le=240)
    question_count: Optional[int] = Field(default=None, ge=1, le=50)
    status: Optional[str] = None
    allow_ai_followup: Optional[bool] = None
    require_dual_camera: Optional[bool] = None


class EnrollStudentsRequest(BaseModel):
    student_ids: List[int]


# --- Questions & Answers ---
class QuestionCreate(BaseModel):
    session_id: Optional[int] = None
    subject: str
    topic: str
    category: str = Field(
        default="conceptual",
        pattern="^(basic|intermediate|advanced|conceptual|application)$",
    )
    difficulty: str = Field(
        default="medium",
        pattern="^(easy|medium|hard)$",
    )
    question_text: str = Field(min_length=5)
    expected_answer_points: str = ""
    is_approved: bool = True


class GenerateQuestionsRequest(BaseModel):
    session_id: Optional[int] = None
    subject: str = Field(min_length=2)
    topic: str = Field(min_length=2)
    count: int = Field(default=5, ge=1, le=20)
    categories: List[str] = Field(
        default_factory=lambda: [
            "basic",
            "intermediate",
            "advanced",
            "conceptual",
            "application",
        ]
    )
    difficulty: str = "mixed"


class QuestionReviewRequest(BaseModel):
    is_approved: bool
    question_text: Optional[str] = None
    category: Optional[str] = None
    difficulty: Optional[str] = None


class SubmitAnswerRequest(BaseModel):
    question_id: int
    answer_text: str = Field(min_length=1)
    request_followup: bool = False


class GradeAnswerRequest(BaseModel):
    score: float = Field(ge=0, le=100)
    examiner_feedback: str = ""


# --- Cameras & Proctoring ---
class CameraConsentRequest(BaseModel):
    camera_source: str = Field(pattern="^(primary|secondary)$")
    consent_given: bool


class CameraHeartbeatRequest(BaseModel):
    camera_source: str = Field(pattern="^(primary|secondary)$")
    status: str = Field(
        pattern="^(connected|connecting|disconnected|obstructed)$"
    )
    pairing_token: Optional[str] = None


class AnalyzeFrameRequest(BaseModel):
    session_id: int
    camera_source: str = Field(
        default="primary",
        pattern="^(primary|secondary)$",
    )
    frame_base64: Optional[str] = None
    demo_scenario: Optional[str] = None


class MobileAnalyzeFrameRequest(BaseModel):
    frame_base64: Optional[str] = None
    demo_scenario: Optional[str] = None


class ReviewProctoringEventRequest(BaseModel):
    review_status: str = Field(
        pattern="^(pending|acknowledged|dismissed|flagged)$"
    )
    examiner_decision: str = ""


# --- Accessibility ---
class AccessibilityUpdateRequest(BaseModel):
    eye_contact_exemption: Optional[bool] = None
    head_movement_exemption: Optional[bool] = None
    head_movement_tolerance: Optional[float] = Field(
        default=None,
        ge=1.0,
        le=5.0,
    )
    extra_time_minutes: Optional[int] = Field(
        default=None,
        ge=0,
        le=120,
    )
    large_font_mode: Optional[bool] = None
    high_contrast_mode: Optional[bool] = None
    screen_reader_optimized: Optional[bool] = None
    keyboard_nav_enhanced: Optional[bool] = None
    approval_status: Optional[str] = Field(
        default=None,
        pattern="^(pending|approved|rejected)$",
    )
    accommodation_notes: Optional[str] = None


# --- PS3 AI Agent Safety & Permission Control ---
class AIAgentCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    agent_identifier: str = Field(min_length=2, max_length=120)
    description: str = ""
    agent_type: str = Field(
        pattern="^(proctoring_cv|question_generator|analytics_assistant|compliance_auditor)$"
    )


class AgentPolicyUpsertRequest(BaseModel):
    resource: str
    action: str
    policy: str = Field(
        pattern="^(allow|deny|require_approval)$"
    )
    scope_constraints: Dict[str, Any] = Field(default_factory=dict)
    expires_hours: Optional[int] = Field(
        default=None,
        ge=1,
        le=8760,
    )


class AgentActionRequest(BaseModel):
    agent_id: int
    resource: str
    action: str
    justification: str = Field(min_length=3)
    payload_summary: Dict[str, Any] = Field(default_factory=dict)


class PermissionDecisionRequest(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    decision_reason: str = ""
    grant_hours: Optional[int] = Field(
        default=24,
        ge=1,
        le=720,
    )


# --- System Settings ---
class SystemSettingUpdateRequest(BaseModel):
    value: Any
    description: Optional[str] = None
