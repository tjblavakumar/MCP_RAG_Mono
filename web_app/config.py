from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # MCP Server connection
    mcp_server_base_url: str = Field(default="http://127.0.0.1:8001", alias="MCP_SERVER_BASE_URL")

    # Web app server
    app_host: str = Field(default="127.0.0.1", alias="APP_HOST")
    app_port: int = Field(default=8002, alias="APP_PORT")

    # Upload settings (web app saves files locally then tells MCP to ingest)
    upload_dir: str = Field(default="./data/uploads", alias="UPLOAD_DIR")
    max_upload_mb: int = Field(default=50, alias="MAX_UPLOAD_MB")
    top_k: int = Field(default=10, alias="TOP_K")

    # Access control
    session_secret_key: str = Field(default="change-me-in-production", alias="SESSION_SECRET_KEY")
    access_control_db: str = Field(default="./data/access_control.db", alias="ACCESS_CONTROL_DB")

    @property
    def upload_path(self) -> Path:
        return Path(self.upload_dir)

    @property
    def access_control_db_path(self) -> Path:
        return Path(self.access_control_db)


def get_settings() -> Settings:
    return Settings()
