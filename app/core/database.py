"""Supabase client factories.

Three deliberately separate clients:

- ``get_supabase_client()`` — the shared server-key (service_role / secret)
  client for database work. It must NEVER be used to sign a user in: the
  supabase-py client saves the session and rewrites its ``Authorization``
  header to that user's JWT, which silently downgrades every later
  server-key query to that user (RLS applies, cross-user leakage, and
  subsequent sign-ups go out carrying someone else's token).
- ``get_supabase_auth_client()`` — a FRESH client per signup/login request
  for the public Auth endpoints. Prefers the publishable/anon key when
  ``SUPABASE_ANON_KEY`` (or ``SUPABASE_PUBLISHABLE_KEY``) is set; otherwise
  falls back to a fresh server-key client, whose password grant
  (``sign_in_with_password``) still returns a real user session/JWT.
- ``get_supabase_admin_client()`` — a FRESH server-key client for
  ``auth.admin.*`` calls (e.g. creating an already-confirmed user when no
  publishable key is configured). Fresh so an admin call can never inherit
  a user session left on a shared client (``not_admin`` errors).
"""

from supabase import Client, create_client

from app.core.config import get_settings

_client: Client | None = None


def _fresh_client(key: str) -> Client:
    settings = get_settings()
    return create_client(settings.SUPABASE_URL, key)


def get_supabase_client() -> Client:
    """Shared server-key client for database work (never for user sign-in).

    Raising a clear error is safer than returning a fake client: callers can
    report the real integration failure instead of a misleading success.
    """
    global _client
    if _client is None:
        settings = get_settings()
        if not settings.supabase_configured:
            raise RuntimeError(
                "Supabase credentials are not configured. Set SUPABASE_URL and "
                "SUPABASE_KEY in the backend .env file."
            )
        _client = create_client(settings.SUPABASE_URL, settings.SUPABASE_KEY)
    return _client


def get_supabase_admin_client() -> Client:
    """Fresh server-key client for ``auth.admin.*`` operations."""
    settings = get_settings()
    if not settings.supabase_configured:
        raise RuntimeError(
            "Supabase server key is not configured. Set SUPABASE_URL and "
            "SUPABASE_KEY in the backend .env file."
        )
    return _fresh_client(settings.SUPABASE_KEY)


def get_supabase_auth_client() -> Client:
    """Fresh client for public Auth endpoints (sign_up / password grant).

    Prefers the publishable/anon key; with only a server key configured it
    returns a fresh server-key client so login still works deployed.
    """
    settings = get_settings()
    if settings.has_supabase_anon_key:
        return _fresh_client(settings.SUPABASE_ANON_KEY)
    if settings.supabase_configured:
        return _fresh_client(settings.SUPABASE_KEY)
    raise RuntimeError(
        "Supabase Auth is not configured. Set SUPABASE_URL and SUPABASE_KEY "
        "(and optionally SUPABASE_ANON_KEY) in the backend .env file."
    )


def is_supabase_configured() -> bool:
    return get_settings().supabase_configured


def is_supabase_auth_configured() -> bool:
    return get_settings().supabase_auth_configured


def has_supabase_anon_key() -> bool:
    return get_settings().has_supabase_anon_key


# Kept for backwards compatibility with existing imports.  Prefer
# get_supabase_client() in new code so configuration errors are explicit.
try:
    supabase: Client | None = get_supabase_client()
except Exception:
    supabase = None
