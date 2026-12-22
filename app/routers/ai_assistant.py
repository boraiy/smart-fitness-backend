"""AI Assistant Router — Smart Adaptive Gym Chatbot.

Replaces the stub endpoint with the full Chatbot Engine that:
- Understands Arabic & English natural language.
- Applies deterministic RAG (Retrieval-Augmented Generation) from Egyptian food
  and exercise datasets — zero hallucination.
- Calculates BMR/TDEE/Macros via Mifflin-St Jeor (using the recommendation engine).
- Uses Groq (primary) → Gemini (secondary) → Deterministic RAG (fallback).
- Persists every conversation turn to Supabase ai_interactions.
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.core.database import get_supabase_client, is_supabase_configured
from app.core.security import AuthUser, get_current_user, get_optional_user, resolve_owner_id
from app.models.schemas import StandardResponse
from app.services.persistence import save_ai_interaction

logger = logging.getLogger("ai_assistant")
router = APIRouter()

_engine = None
_session_owners: dict[str, str] = {}


def _chatbot_engine():
    """Lazy singleton: importing this router must not build the chatbot."""
    global _engine
    if _engine is None:
        from app.chatbot.chatbot_engine import ChatbotEngine
        _engine = ChatbotEngine()
    return _engine


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000, description="User message in Arabic or English.")
    session_id: Optional[str] = Field(
        default=None,
        description="Existing session UUID to continue a conversation. Leave empty to start a new session.",
    )
    user_id: Optional[str] = Field(
        default=None,
        description="Authenticated user UUID for saving interaction history to Supabase.",
    )
    user_profile: Optional[dict] = Field(
        default=None,
        description="Optional cached biometric profile (weight_kg, height_cm, age, gender, goal, training_days).",
    )


class ChatClearRequest(BaseModel):
    session_id: str = Field(..., description="Session UUID to clear.")


# ---------------------------------------------------------------------------
# Chat endpoint (main)
# ---------------------------------------------------------------------------

@router.post("/chat", response_model=StandardResponse[dict])
async def chat_with_assistant(request: ChatRequest,
                              user: Optional[AuthUser] = Depends(get_optional_user)):
    """Smart Adaptive Gym Chatbot — Arabic / English multilingual AI coach.

    Capabilities:
    - Deterministic BMR / TDEE / Macro calculation (Mifflin-St Jeor).
    - RAG-grounded Egyptian food database search & food alternatives.
    - RAG-grounded gym exercise search (upper/lower body, warmup).
    - Training split recommendations (PPL / Upper-Lower / Full Body).
    - LLM-enhanced responses via Groq or Gemini (if API keys are set in .env).
    - Strict domain guardrails — refuses off-topic questions.
    - Conversation memory per session (last 20 turns).
    """
    owner_id = resolve_owner_id(user, request.user_id)
    if request.session_id and request.session_id in _session_owners:
        if _session_owners[request.session_id] != (owner_id or "guest"):
            raise HTTPException(status_code=403, detail="This chat session belongs to another user.")
    try:
        result = await run_in_threadpool(
            _chatbot_engine().process_message,
            message=request.query,
            session_id=request.session_id,
            user_profile=request.user_profile,
        )
    except Exception:
        logger.exception("Chatbot engine error")
        return StandardResponse(
            success=False,
            message="Chatbot engine encountered an unexpected error.",
            error="chatbot_failed",
        )
    if result.get("session_id"):
        _session_owners[result["session_id"]] = owner_id or "guest"

    response_text = result.get("response", "")
    session_id = result.get("session_id")
    engine_used = result.get("engine_used", "unknown")

    # Persist to Supabase ai_interactions (best-effort — never block the reply)
    saved = save_ai_interaction(
        question=request.query,
        response=response_text,
        interaction_type=f"chatbot_{engine_used}",
        user_id=owner_id,
    )

    if saved.get("saved"):
        message = "Chatbot replied and saved to Supabase."
        error = None
    else:
        message = "Chatbot replied, but interaction could not be saved to Supabase."
        error = saved.get("warning")

    return StandardResponse(
        success=True,
        message=message,
        error=error,
        data={
            "response": response_text,
            "session_id": session_id,
            "engine_used": engine_used,
            "extracted_state": result.get("extracted_state"),
            "data": result.get("data"),
            "interaction_id": saved.get("id"),
        },
    )


# ---------------------------------------------------------------------------
# Session management
# ---------------------------------------------------------------------------

@router.post("/chat/clear", response_model=StandardResponse[dict])
async def clear_chat_session(request: ChatClearRequest,
                             user: Optional[AuthUser] = Depends(get_optional_user)):
    """Clear a conversation session owned by the caller."""
    owner = _session_owners.get(request.session_id)
    if owner is not None and owner != ((user.id if user else None) or "guest"):
        raise HTTPException(status_code=403, detail="This chat session belongs to another user.")
    cleared = _chatbot_engine().clear_session(request.session_id)
    _session_owners.pop(request.session_id, None)
    if cleared:
        return StandardResponse(
            success=True,
            message=f"Session {request.session_id} cleared successfully.",
            data={"session_id": request.session_id, "cleared": True},
        )
    return StandardResponse(
        success=False,
        message=f"Session {request.session_id} not found.",
        data={"session_id": request.session_id, "cleared": False},
    )


# ---------------------------------------------------------------------------
# History (Supabase)
# ---------------------------------------------------------------------------

@router.get("/history", response_model=StandardResponse[list[dict]])
async def interaction_history(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user_id: Optional[str] = Query(None),
    user: AuthUser = Depends(get_current_user),
):
    """Retrieve the signed-in user's own conversation history."""
    if not is_supabase_configured():
        return StandardResponse(
            success=False, message="Supabase is not configured.", error="not_configured"
        )
    try:
        query = (
            get_supabase_client()
            .table("ai_interactions")
            .select("*")
            .order("id", desc=True)
            .range(offset, offset + limit - 1)
        )
        query = query.eq("user_uuid", resolve_owner_id(user, user_id))
        rows = query.execute().data or []
        return StandardResponse(success=True, message="AI interaction history retrieved.", data=rows)
    except Exception as error:
        logger.exception("Failed to retrieve AI history")
        return StandardResponse(
            success=False,
            message="Failed to retrieve AI interaction history.",
            error="database_error",
        )
