from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_DIR = PACKAGE_DIR.parent.parent.parent
DATA_DIR = REPO_DIR / "data"
DEV_SECRET = "fieldline-dev-only-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    secret_key: str = Field(default=DEV_SECRET, alias="FIELDLINE_SECRET_KEY")
    llm: str = Field(default="auto", alias="FIELDLINE_LLM")
    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o-mini", alias="OPENAI_MODEL")
    database_url: str = Field(
        default=f"sqlite:///{(DATA_DIR / 'fieldline.db').as_posix()}",
        alias="FIELDLINE_DATABASE_URL",
    )
    cors_origins: str = Field(default="http://localhost:3000", alias="FIELDLINE_CORS_ORIGINS")
    demo_password: str = Field(default="fieldline-demo", alias="FIELDLINE_DEMO_PASSWORD")
    cookie_secure: bool = Field(default=False, alias="FIELDLINE_COOKIE_SECURE")
    environment: str = Field(default="development", alias="FIELDLINE_ENV")
    knowledge_dir: Path = PACKAGE_DIR / "corpus"

    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    def llm_mode(self) -> str:
        mode = self.llm.lower()
        if mode == "auto":
            return "openai" if self.openai_api_key else "tools_only"
        return mode


@lru_cache
def get_settings() -> Settings:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    settings = Settings()
    if settings.environment == "production" and settings.secret_key == DEV_SECRET:
        raise RuntimeError("FIELDLINE_SECRET_KEY must be set in production.")
    return settings
