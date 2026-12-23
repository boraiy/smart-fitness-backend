import os
import threading
# Fix OpenBLAS/numpy memory issues on Windows + cap threads on small instances
# (must be set before numpy import).
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.database import is_supabase_configured
from app.routers import ai_assistant, auth, live_cv, nutrition, workouts, recommendation

settings = get_settings()
origins = settings.cors_origins

app = FastAPI(
    title="Forma AI Backend API",
    description="Backend for Forma AI (Smart Fitness) — graduation project 2025-2026, supervised by Dr. Nehal Tarek Hassan.",
    version="1.1.0",
)

# A wildcard origin cannot be combined with credentials; browsers reject that
# combination. Mobile clients are unaffected, and web clients can configure
# explicit origins through CORS_ORIGINS.
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def _warm_pose_model() -> None:
    # Background: health stays instant, first Vision session is warm.
    def _run() -> None:
        try:
            from app.services.cv_engine import warmup_pose_model
            warmup_pose_model()
        except Exception:
            pass
    threading.Thread(target=_run, daemon=True, name="pose-warmup").start()


app.include_router(auth.router, prefix="/api/v1/auth", tags=["Authentication"])
app.include_router(workouts.router, prefix="/api/v1/workouts", tags=["Workouts & CV"])
app.include_router(live_cv.router, prefix="/api/v1/live", tags=["Real-Time CV"])
app.include_router(nutrition.router, prefix="/api/v1/nutrition", tags=["Nutrition & AI Engine"])
app.include_router(ai_assistant.router, prefix="/api/v1/ai", tags=["AI Assistant"])
app.include_router(recommendation.router, prefix="/api/v1/rec", tags=["Recommendation System"])


@app.get("/")
async def root():
    return {
        "message": "Forma AI API is running.",
        "version": app.version,
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health")
async def health():
    """Liveness: process is up. Never loads ML/CV models."""
    return {
        "success": True,
        "service": "smart-fitness-backend",
        "version": app.version,
        "supabase_configured": is_supabase_configured(),
        "auth_configured": settings.auth_configured,
    }


@app.get("/ready")
async def ready():
    """Readiness: required configuration present (no secrets, no model load)."""
    checks = {
        "supabase_configured": is_supabase_configured(),
        "auth_configured": settings.auth_configured,
        "pose_model_present": any(
            os.path.isfile(os.path.join(os.path.dirname(__file__), "services",
                                        "models", name))
            for name in ("pose_landmarker_lite.task",
                         "pose_landmarker_full.task")),
        "ml_model_present": os.path.isfile(
            os.path.join(os.path.dirname(os.path.dirname(__file__)), "models",
                         "progression_model.joblib")),
    }
    # Demo mode can serve public/compute endpoints without Supabase, so
    # readiness only hard-fails when anonymous demo is disabled.
    ok = all(checks.values()) if not settings.ALLOW_ANONYMOUS_DEMO else True
    # Sanitized pose-engine state (loaded variant/model file, warmup,
    # last outcome person/no_person/error, counts). Informational only:
    # it never changes the readiness verdict above.
    try:
        from app.services.cv_engine import pose_engine_status
        pose_engine = pose_engine_status()
    except Exception:
        pose_engine = {"loaded": False, "last_outcome": "error"}
    return JSONResponse(
        status_code=200 if ok else 503,
        content={"success": ok, "service": "smart-fitness-backend",
                 "version": app.version, "checks": checks,
                 "pose_engine": pose_engine},
    )
