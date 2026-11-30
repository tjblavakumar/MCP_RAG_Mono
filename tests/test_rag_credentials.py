from types import SimpleNamespace

from mcp_server.services.rag import bedrock_credential_kwargs


def test_empty_keys_use_the_default_chain():
    s = SimpleNamespace(aws_access_key_id="", aws_secret_access_key="", aws_session_token="")
    assert bedrock_credential_kwargs(s) == {}


def test_explicit_keys_are_passed():
    s = SimpleNamespace(aws_access_key_id="AK", aws_secret_access_key="SK", aws_session_token="")
    assert bedrock_credential_kwargs(s) == {"aws_access_key_id": "AK", "aws_secret_access_key": "SK"}
    s.aws_session_token = "TK"
    assert bedrock_credential_kwargs(s)["aws_session_token"] == "TK"
