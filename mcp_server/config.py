from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class MCPSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Provider toggle: "bedrock" or "openai"
    llm_provider: str = Field(default="bedrock", alias="LLM_PROVIDER")

    # AWS Bedrock
    aws_access_key_id: str = Field(default="", alias="AWS_ACCESS_KEY_ID")
    aws_secret_access_key: str = Field(default="", alias="AWS_SECRET_ACCESS_KEY")
    aws_session_token: str = Field(default="", alias="AWS_SESSION_TOKEN")
    aws_region: str = Field(default="us-east-1", alias="AWS_REGION")
    bedrock_chat_model: str = Field(default="us.anthropic.claude-haiku-4-5-20251001-v1:0", alias="BEDROCK_CHAT_MODEL")
    bedrock_embedding_model: str = Field(default="amazon.titan-embed-text-v2:0", alias="BEDROCK_EMBEDDING_MODEL")

    # OpenAI
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    openai_chat_model: str = Field(default="gpt-4.1-mini", alias="OPENAI_CHAT_MODEL")
    openai_embedding_model: str = Field(default="text-embedding-3-small", alias="OPENAI_EMBEDDING_MODEL")

    # Data paths
    chroma_dir: str = Field(default="./data/chroma", alias="CHROMA_DIR")
    kb_metadata_file: str = Field(default="./data/metadata.json", alias="KB_METADATA_FILE")
    upload_dir: str = Field(default="./data/uploads", alias="UPLOAD_DIR")

    # Server
    mcp_host: str = Field(default="127.0.0.1", alias="MCP_HOST")
    mcp_port: int = Field(default=8001, alias="MCP_PORT")
    # Shared secret for /mcp and /kb/status (empty = endpoints disabled, fails closed)
    mcp_api_key: str = Field(default="", alias="MCP_API_KEY")

    # Limits
    max_upload_mb: int = Field(default=50, alias="MAX_UPLOAD_MB")
    top_k: int = Field(default=10, alias="TOP_K")

    @property
    def chroma_path(self) -> Path:
        return Path(self.chroma_dir)

    @property
    def metadata_path(self) -> Path:
        return Path(self.kb_metadata_file)

    @property
    def upload_path(self) -> Path:
        return Path(self.upload_dir)


def get_mcp_settings() -> MCPSettings:
    return MCPSettings()
