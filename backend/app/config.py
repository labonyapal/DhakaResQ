"""Application settings (environment-driven, see .env.example)."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parent.parent
_REPO_DIR = _BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(_REPO_DIR / ".env"), str(_BACKEND_DIR / ".env")),
        env_prefix="ERC_",
        extra="ignore",
    )

    # PostgreSQL is the target database. A sqlite:/// URL is accepted for tests/quick demos.
    database_url: str = "postgresql+psycopg://erc:erc_dev_password@localhost:5432/erc"
    data_dir: Path = _REPO_DIR / "data"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # Default solver stopping conditions (identical for every algorithm in a comparison).
    solver_time_limit_s: float = 10.0
    solver_node_limit: int = 200_000
    mc_max_iterations: int = 20_000
    mc_max_restarts: int = 5
    log_level: str = "INFO"


settings = Settings()
