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
    # Shared login password (read from the environment, never committed). Empty = no password (local dev only).
    web_app_password: str = Field(default="", alias="WEB_APP_PASSWORD")
    # Alternative to WEB_APP_PASSWORD: path of a file holding the password (for example a Docker secret)
    web_app_password_file: str = Field(default="", alias="WEB_APP_PASSWORD_FILE")
    # Mark the session cookie Secure (set when served over HTTPS, e.g. behind CloudFront)
    session_https_only: bool = Field(default=False, alias="SESSION_HTTPS_ONLY")

    @property
    def upload_path(self) -> Path:
        return Path(self.upload_dir)

    @property
    def access_control_db_path(self) -> Path:
        return Path(self.access_control_db)


def get_settings() -> Settings:
    settings = Settings()
    if not settings.web_app_password and settings.web_app_password_file:
        password_file = Path(settings.web_app_password_file)
        if not password_file.is_file():
            raise ValueError("WEB_APP_PASSWORD_FILE is set but the file does not exist")
        settings.web_app_password = password_file.read_text(encoding="utf-8").strip()
        if not settings.web_app_password:
            raise ValueError("WEB_APP_PASSWORD_FILE is set but the file is empty")
    return settings
