from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.db.database import Base, SessionLocal, engine
from app.routers import (
    accessibility,
    ai_agents,
    audit_logs,
    auth,
    cameras,
    examiners,
    notifications,
    permissions,
    proctoring,
    questions,
    reports,
    students,
    users,
    viva,
    websocket,
)
from app.services.seed import seed_initial_data

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure schema tables exist and seed starter accounts idempotently
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_initial_data(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="VivaGuard AI + PS3 Safety API",
    description="Real-time AI Viva Proctoring, Dual-Camera WebRTC Monitoring, Accessibility Accommodations, and Autonomous AI Agent Permission Control System.",
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list + ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(students.router)
app.include_router(examiners.router)
app.include_router(viva.router)
app.include_router(questions.router)
app.include_router(cameras.router)
app.include_router(proctoring.router)
app.include_router(accessibility.router)
app.include_router(ai_agents.router)
app.include_router(permissions.router)
app.include_router(audit_logs.router)
app.include_router(reports.router)
app.include_router(notifications.router)
app.include_router(websocket.router)


@app.get("/health", tags=["Health"])
@app.get("/api/health", tags=["Health"])
def health_check():
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "ai_provider": settings.AI_PROVIDER,
        "save_video_recordings": settings.SAVE_VIDEO_RECORDINGS,
    }
