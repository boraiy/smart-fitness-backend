from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    SUPABASE_URL: str = ""
    # Server-side key only (service_role / secret key). Never ship to clients.
    # Aliases cover the names hosting dashboards / Supabase docs also use.
    SUPABASE_KEY: str = Field(
        default="",
        validation_alias=AliasChoices(
            "SUPABASE_KEY", "SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_SECRET_KEY"),
    )
    # Publishable / anon key. Optional: signup/login also work with only the
    # server key (admin create + password grant). When set it is preferred
    # for the public Auth endpoints (sign_up / sign_in_with_password).
    SUPABASE_ANON_KEY: str = Field(
        default="",
        validation_alias=AliasChoices(
            "SUPABASE_ANON_KEY", "SUPABASE_PUBLISHABLE_KEY"),
    )
    # JWT verification: JWKS is derived from SUPABASE_URL when not set.
    # SUPABASE_JWT_SECRET is only needed for legacy HS256 projects.
    SUPABASE_JWT_SECRET: str = ""
    SUPABASE_JWKS_URL: str = ""
    SUPABASE_JWT_ISSUER: str = ""
    SUPABASE_JWT_AUDIENCE: str = "authenticated"

    # Public origin of this backend, e.g. https://smart-fitness.onrender.com
    # Used to build absolute WebSocket URLs; request Host is used when unset.
    PUBLIC_BASE_URL: str = ""
    # Comma-separated origins, e.g. "https://app.example.com,http://localhost:3000".
    CORS_ORIGINS: str = "*"
    MAX_UPLOAD_MB: int = 25
    TEMP_VIDEO_DIR: str = "temp_videos"

    # Guest/demo compute endpoints (recommend/chat/live CV) stay usable without
    # a token for the graduation demo, but any claimed user_id is ignored for
    # guests. Set to false in production to require auth everywhere personal.
    ALLOW_ANONYMOUS_DEMO: bool = True
    # Retraining is an admin/DoS-sensitive operation: off unless explicitly on.
    ENABLE_ML_TRAINING: bool = False

    # Live CV frame limits (protects 512 MB free-tier instances).
    MAX_FRAME_BYTES: int = 2 * 1024 * 1024
    MAX_FRAME_DIMENSION: int = 640
    MAX_WS_SESSION_SECONDS: int = 1800
    MAX_WS_FRAMES: int = 10000
    MAX_WS_CONNECTIONS: int = 4
    # Lite is materially faster on 1 vCPU; set POSE_MODEL_VARIANT=full to revert.
    POSE_MODEL_VARIANT: str = "lite"

    GROQ_API_KEY: str = ""
    GEMINI_API_KEY: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    @property
    def cors_origins(self) -> list[str]:
        origins = [item.strip() for item in self.CORS_ORIGINS.split(",") if item.strip()]
        return origins or ["*"]

    @property
    def supabase_configured(self) -> bool:
        """Server-key (database/admin) access is configured."""
        return bool(self.SUPABASE_URL and self.SUPABASE_KEY)

    @property
    def has_supabase_anon_key(self) -> bool:
        return bool(self.SUPABASE_URL and self.SUPABASE_ANON_KEY)

    @property
    def supabase_auth_configured(self) -> bool:
        """Signup/login can run: publishable key, or server key alone."""
        return bool(self.SUPABASE_URL
                    and (self.SUPABASE_ANON_KEY or self.SUPABASE_KEY))

    @property
    def jwt_issuer(self) -> str:
        if self.SUPABASE_JWT_ISSUER:
            return self.SUPABASE_JWT_ISSUER.rstrip("/")
        if self.SUPABASE_URL:
            return self.SUPABASE_URL.rstrip("/") + "/auth/v1"
        return ""

    @property
    def jwks_url(self) -> str:
        if self.SUPABASE_JWKS_URL:
            return self.SUPABASE_JWKS_URL
        if self.SUPABASE_URL:
            return self.SUPABASE_URL.rstrip("/") + "/auth/v1/.well-known/jwks.json"
        return ""

    @property
    def auth_configured(self) -> bool:
        return bool(self.jwks_url or self.SUPABASE_JWT_SECRET)


@lru_cache()
def get_settings() -> Settings:
    return Settings()
