from supabase import Client, create_client

from app.core.config import get_settings

settings = get_settings()

_client: Client | None = None


def get_supabase_client() -> Client:
    """Return a lazily-created Supabase client.

    Raising a clear error is safer than returning a fake client: callers can
    report the real integration failure instead of a misleading success.
    """
    global _client
    if _client is None:
        if not settings.supabase_configured:
            raise RuntimeError(
                "Supabase credentials are not configured. Set SUPABASE_URL and "
                "SUPABASE_KEY in the backend .env file."
            )
        _client = create_client(settings.SUPABASE_URL, settings.SUPABASE_KEY)
    return _client


def is_supabase_configured() -> bool:
    return settings.supabase_configured


# Kept for backwards compatibility with existing imports.  Prefer
# get_supabase_client() in new code so configuration errors are explicit.
try:
    supabase: Client | None = get_supabase_client()
except Exception:
    supabase = None
