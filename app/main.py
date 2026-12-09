import os
# Fix OpenBLAS/numpy memory issues on Windows (must be set before numpy import)
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.database import is_supabase_configured
from app.routers import ai_assistant, auth, live_cv, nutrition, workouts, recommendation

settings = get_settings()
origins = settings.cors_origins

app = FastAPI(
    title="Smart Fitness Backend API",
    description="Backend for the Smart Fitness graduation project.",
    version="1.0.0",
)

# A wildcard origin cannot be combined with credentials; browsers reject that
# combination.  Mobile clients are unaffected, and web clients can configure
# explicit origins through CORS_ORIGINS.
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include Routers
app.include_router(auth.router, prefix="/api/v1/auth", tags=["Authentication"])
app.include_router(workouts.router, prefix="/api/v1/workouts", tags=["Workouts & CV"])
app.include_router(live_cv.router, prefix="/api/v1/live", tags=["Real-Time CV"])
app.include_router(nutrition.router, prefix="/api/v1/nutrition", tags=["Nutrition & AI Engine"])
app.include_router(ai_assistant.router, prefix="/api/v1/ai", tags=["AI Assistant"])
app.include_router(recommendation.router, prefix="/api/v1/rec", tags=["Recommendation System"])


@app.get("/")
async def root():
    """Health check endpoint."""
    return {
        "message": "Smart Fitness API is running.",
        "supabase_configured": is_supabase_configured(),
    }


@app.get("/health")
async def health():
    return {
        "success": True,
        "service": "smart-fitness-backend",
        "version": app.version,
        "supabase_configured": is_supabase_configured(),
    }
