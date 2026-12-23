"""Signup/login behaviour with publishable key, and with server key only.

All Supabase calls are mocked: these tests pin the request shapes and the
error mapping, including the deployed configuration where only
SUPABASE_URL + SUPABASE_KEY (secret/service key) are set and there is no
SUPABASE_ANON_KEY.
"""
from __future__ import annotations

import os
import unittest
import uuid
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app

client = TestClient(app)
USER_ID = str(uuid.uuid4())
EMAIL = "athlete@example.com"
PASSWORD = "StrongPass123"


class FakeAuthError(Exception):
    """Shape of supabase_auth AuthApiError (message/status/code)."""

    def __init__(self, message: str, code: str | None = None, status: int = 400):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status


def _user(**overrides):
    base = {"id": USER_ID, "email": EMAIL,
            "user_metadata": {"full_name": "Athlete One"},
            "identities": [{"id": USER_ID}]}
    base.update(overrides)
    return SimpleNamespace(**base)


def _session():
    return SimpleNamespace(access_token="access-jwt", refresh_token="refresh-jwt",
                           token_type="bearer", expires_at=1893456000,
                           expires_in=3600)


def _response(user=None, session=None):
    return SimpleNamespace(user=user, session=session)


class AuthFlowTests(unittest.TestCase):
    def _patch(self, *, anon: bool, admin_client=None, auth_client=None,
               profile=None):
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch(
            "app.routers.auth.is_supabase_auth_configured", return_value=True))
        stack.enter_context(patch(
            "app.routers.auth.is_supabase_configured", return_value=True))
        stack.enter_context(patch(
            "app.routers.auth.has_supabase_anon_key", return_value=anon))
        stack.enter_context(patch(
            "app.routers.auth.get_supabase_admin_client",
            return_value=admin_client or MagicMock()))
        stack.enter_context(patch(
            "app.routers.auth.get_supabase_auth_client",
            return_value=auth_client or MagicMock()))
        stack.enter_context(patch(
            "app.routers.auth.fetch_profile",
            return_value=profile or {"found": False, "row": None}))
        return stack

    def _signup(self):
        return client.post("/api/v1/auth/signup", json={
            "email": EMAIL, "password": PASSWORD, "full_name": "Athlete One"})

    def _login(self):
        return client.post("/api/v1/auth/login", json={
            "email": EMAIL, "password": PASSWORD})

    # -- server-key-only signup (deployed configuration) -------------------
    def test_signup_server_key_only_admin_create_then_password_grant(self):
        admin_client, auth_client = MagicMock(), MagicMock()
        admin_client.auth.admin.create_user.return_value = _response(user=_user())
        auth_client.auth.sign_in_with_password.return_value = _response(
            user=_user(), session=_session())
        self._patch(anon=False, admin_client=admin_client, auth_client=auth_client)

        body = self._signup().json()

        self.assertTrue(body["success"], body)
        self.assertEqual(body["data"]["user_id"], USER_ID)
        self.assertEqual(body["data"]["access_token"], "access-jwt")
        self.assertEqual(body["data"]["refresh_token"], "refresh-jwt")
        self.assertTrue(body["data"]["needs_onboarding"])
        self.assertFalse(body["data"]["needs_email_confirmation"])
        created = admin_client.auth.admin.create_user.call_args.args[0]
        self.assertEqual(created["email"], EMAIL)
        self.assertEqual(created["password"], PASSWORD)
        self.assertTrue(created["email_confirm"])
        self.assertEqual(created["user_metadata"]["full_name"], "Athlete One")
        auth_client.auth.sign_up.assert_not_called()
        auth_client.auth.sign_in_with_password.assert_called_once_with(
            {"email": EMAIL, "password": PASSWORD})

    def test_signup_server_key_only_magic_link_fallback(self):
        """Token endpoint rejects the server key -> generate_link + verify."""
        admin_client, auth_client = MagicMock(), MagicMock()
        admin_client.auth.admin.create_user.return_value = _response(user=_user())
        admin_client.auth.admin.generate_link.return_value = SimpleNamespace(
            user=_user(),
            properties=SimpleNamespace(hashed_token="hashed-token",
                                       verification_type="magiclink"))
        auth_client.auth.sign_in_with_password.side_effect = FakeAuthError(
            "Invalid API key", code=None, status=401)
        auth_client.auth.verify_otp.return_value = _response(
            user=_user(), session=_session())
        self._patch(anon=False, admin_client=admin_client, auth_client=auth_client)

        body = self._signup().json()

        self.assertTrue(body["success"], body)
        self.assertEqual(body["data"]["access_token"], "access-jwt")
        admin_client.auth.admin.generate_link.assert_called_once_with(
            {"type": "magiclink", "email": EMAIL})
        auth_client.auth.verify_otp.assert_called_once_with(
            {"token_hash": "hashed-token", "type": "magiclink"})

    def test_signup_account_created_but_session_unavailable(self):
        admin_client, auth_client = MagicMock(), MagicMock()
        admin_client.auth.admin.create_user.return_value = _response(user=_user())
        admin_client.auth.admin.generate_link.side_effect = FakeAuthError(
            "boom", code="unexpected_failure", status=500)
        auth_client.auth.sign_in_with_password.side_effect = FakeAuthError(
            "Invalid API key", status=401)
        self._patch(anon=False, admin_client=admin_client, auth_client=auth_client)

        body = self._signup().json()

        self.assertTrue(body["success"], body)
        self.assertEqual(body["data"]["user_id"], USER_ID)
        self.assertIsNone(body["data"]["access_token"])
        self.assertTrue(body["data"]["session_unavailable"])
        self.assertTrue(body["data"]["needs_login"])

    def test_signup_already_registered_bilingual(self):
        admin_client = MagicMock()
        admin_client.auth.admin.create_user.side_effect = FakeAuthError(
            "A user with this email address has already been registered",
            code="email_exists", status=422)
        self._patch(anon=False, admin_client=admin_client)

        body = self._signup().json()

        self.assertFalse(body["success"])
        self.assertEqual(body["error"], "email_already_registered")
        self.assertIn("already registered", body["message"])
        self.assertIn("مسجل بالفعل", body["message"])

    def test_signup_weak_password_bilingual(self):
        admin_client = MagicMock()
        admin_client.auth.admin.create_user.side_effect = FakeAuthError(
            "Password should be at least 8 characters.",
            code="weak_password", status=422)
        self._patch(anon=False, admin_client=admin_client)

        body = self._signup().json()

        self.assertFalse(body["success"])
        self.assertEqual(body["error"], "weak_password")
        self.assertIn("too weak", body["message"])
        self.assertIn("ضعيفة", body["message"])

    # -- publishable/anon key preferred when set ---------------------------
    def test_signup_prefers_anon_client(self):
        admin_client, auth_client = MagicMock(), MagicMock()
        auth_client.auth.sign_up.return_value = _response(
            user=_user(), session=_session())
        self._patch(anon=True, admin_client=admin_client, auth_client=auth_client)

        body = self._signup().json()

        self.assertTrue(body["success"], body)
        self.assertEqual(body["data"]["access_token"], "access-jwt")
        admin_client.auth.admin.create_user.assert_not_called()
        sent = auth_client.auth.sign_up.call_args.args[0]
        self.assertEqual(sent["options"]["data"]["full_name"], "Athlete One")

    def test_signup_anon_confirmation_required_is_clear(self):
        auth_client = MagicMock()
        auth_client.auth.sign_up.return_value = _response(user=_user(), session=None)
        auth_client.auth.sign_in_with_password.side_effect = FakeAuthError(
            "Email not confirmed", code="email_not_confirmed", status=400)
        self._patch(anon=True, auth_client=auth_client)

        body = self._signup().json()

        self.assertFalse(body["success"])
        self.assertEqual(body["error"], "email_not_confirmed")
        self.assertTrue(body["data"]["needs_email_confirmation"])
        self.assertIn("confirm your email", body["message"])
        self.assertIn("أكّد بريدك", body["message"])

    def test_signup_anon_obfuscated_existing_user(self):
        auth_client = MagicMock()
        auth_client.auth.sign_up.return_value = _response(
            user=_user(identities=[]), session=None)
        self._patch(anon=True, auth_client=auth_client)

        body = self._signup().json()

        self.assertFalse(body["success"])
        self.assertEqual(body["error"], "email_already_registered")

    # -- login --------------------------------------------------------------
    def test_login_server_key_only_password_grant_with_profile(self):
        admin_client, auth_client = MagicMock(), MagicMock()
        auth_client.auth.sign_in_with_password.return_value = _response(
            user=_user(), session=_session())
        profile = {"found": True, "row": {
            "id": USER_ID, "full_name": "Athlete One",
            "onboarding_completed": True, "training_location": "home",
            "training_days": 3}}
        self._patch(anon=False, admin_client=admin_client,
                    auth_client=auth_client, profile=profile)

        body = self._login().json()

        self.assertTrue(body["success"], body)
        self.assertEqual(body["data"]["access_token"], "access-jwt")
        self.assertTrue(body["data"]["onboarding_complete"])
        self.assertFalse(body["data"]["needs_onboarding"])
        self.assertEqual(body["data"]["training_location"], "home")
        # Login must never mint a session without the password.
        admin_client.auth.admin.generate_link.assert_not_called()
        auth_client.auth.verify_otp.assert_not_called()

    def test_login_invalid_credentials_and_unconfirmed_are_distinct(self):
        for code, expected in (("invalid_credentials", "invalid_credentials"),
                               ("email_not_confirmed", "email_not_confirmed")):
            with self.subTest(code=code):
                auth_client = MagicMock()
                auth_client.auth.sign_in_with_password.side_effect = FakeAuthError(
                    "Invalid login credentials" if code == "invalid_credentials"
                    else "Email not confirmed", code=code)
                self._patch(anon=False, auth_client=auth_client)
                body = self._login().json()
                self.assertFalse(body["success"])
                self.assertEqual(body["error"], expected)
                self.assertRegex(body["message"], r"[\u0600-\u06FF]")

    def test_login_survives_profile_fetch_failure(self):
        auth_client = MagicMock()
        auth_client.auth.sign_in_with_password.return_value = _response(
            user=_user(), session=_session())
        self._patch(anon=False, auth_client=auth_client)
        with patch("app.routers.auth.fetch_profile",
                   side_effect=RuntimeError("db down")):
            body = self._login().json()
        self.assertTrue(body["success"], body)
        self.assertTrue(body["data"]["needs_onboarding"])

    def test_signup_invalid_email_and_missing_credentials(self):
        self._patch(anon=False)
        body = client.post("/api/v1/auth/signup", json={
            "email": "not-an-email", "password": PASSWORD}).json()
        self.assertEqual(body["error"], "invalid_email")
        body = client.post("/api/v1/auth/signup").json()
        self.assertFalse(body["success"])
        self.assertEqual(body["error"], "missing_credentials")


class ConfigAndClientFactoryTests(unittest.TestCase):
    def test_key_aliases_from_environment(self):
        env = {"SUPABASE_URL": "https://example.supabase.co",
               "SUPABASE_SECRET_KEY": "server-key",
               "SUPABASE_PUBLISHABLE_KEY": "publishable-key"}
        with patch.dict(os.environ, env, clear=False):
            for name in ("SUPABASE_KEY", "SUPABASE_SERVICE_ROLE_KEY",
                         "SUPABASE_ANON_KEY"):
                os.environ.pop(name, None)
            settings = Settings(_env_file=None)
        self.assertEqual(settings.SUPABASE_KEY, "server-key")
        self.assertEqual(settings.SUPABASE_ANON_KEY, "publishable-key")
        self.assertTrue(settings.supabase_auth_configured)
        self.assertTrue(settings.has_supabase_anon_key)

    def test_auth_configured_with_server_key_only(self):
        settings = Settings(_env_file=None,
                            SUPABASE_URL="https://example.supabase.co",
                            SUPABASE_KEY="server-key")
        self.assertTrue(settings.supabase_auth_configured)
        self.assertFalse(settings.has_supabase_anon_key)

    def test_fresh_clients_and_key_selection(self):
        from app.core import database

        settings = Settings(_env_file=None,
                            SUPABASE_URL="https://example.supabase.co",
                            SUPABASE_KEY="server-key",
                            SUPABASE_ANON_KEY="publishable-key")
        with patch.object(database, "get_settings", return_value=settings), \
                patch.object(database, "create_client",
                             side_effect=lambda url, key: (url, key)) as create:
            self.assertEqual(database.get_supabase_auth_client(),
                             ("https://example.supabase.co", "publishable-key"))
            self.assertEqual(database.get_supabase_admin_client(),
                             ("https://example.supabase.co", "server-key"))
            database.get_supabase_auth_client()
            self.assertEqual(create.call_count, 3)  # fresh every call

        server_only = Settings(_env_file=None,
                               SUPABASE_URL="https://example.supabase.co",
                               SUPABASE_KEY="server-key")
        with patch.object(database, "get_settings", return_value=server_only), \
                patch.object(database, "create_client",
                             side_effect=lambda url, key: (url, key)):
            self.assertEqual(database.get_supabase_auth_client(),
                             ("https://example.supabase.co", "server-key"))


if __name__ == "__main__":
    unittest.main()
