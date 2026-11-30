"""Test environment. Values here are dummies for tests only; no real secret is ever committed."""
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="yoda-tests-")

os.environ.update(
    {
        "CHROMA_DIR": os.path.join(_TMP, "chroma"),
        "KB_METADATA_FILE": os.path.join(_TMP, "metadata.json"),
        "UPLOAD_DIR": os.path.join(_TMP, "uploads"),
        "ACCESS_CONTROL_DB": os.path.join(_TMP, "access.db"),
        "MCP_API_KEY": "test-mcp-key-dummy",
        "WEB_APP_PASSWORD": "test-web-password-dummy",
        "SESSION_SECRET_KEY": "test-session-secret-dummy",
        "AWS_REGION": "us-east-1",
        "AWS_ACCESS_KEY_ID": "",
        "AWS_SECRET_ACCESS_KEY": "",
        "AWS_SESSION_TOKEN": "",
        "LLM_PROVIDER": "bedrock",
    }
)
