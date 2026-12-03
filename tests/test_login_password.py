import copy

import pytest
from fastapi.testclient import TestClient

from web_app.main import app
from web_app.routers import auth as auth_module

PASSWORD = "test-web-password-dummy"  # dummy value set in conftest.py


@pytest.fixture(autouse=True)
def no_delay(monkeypatch):
    monkeypatch.setattr(auth_module.time, "sleep", lambda seconds: None)


@pytest.fixture()
def client():
    return TestClient(app, follow_redirects=False)


def login(client, user="admin", password=None):
    data = {"user_id": user}
    if password is not None:
        data["password"] = password
    return client.post("/login", data=data)


def test_login_page_asks_for_password(client):
    r = client.get("/login")
    assert r.status_code == 200 and 'id="password"' in r.text


def test_correct_password_logs_in(client):
    r = login(client, password=PASSWORD)
    assert r.status_code == 303 and r.headers["location"] == "/admin"
    assert client.get("/admin").status_code == 200


@pytest.mark.parametrize("password", [None, "", "wrong", PASSWORD + "x", PASSWORD[:-1], "x" * 1000])
def test_wrong_or_empty_password_is_refused(client, password):
    r = login(client, password=password)
    assert r.status_code == 200
    assert "User ID or password is incorrect." in r.text
    assert "session=" not in r.headers.get("set-cookie", "")
    assert client.get("/admin").status_code == 302  # still not signed in


def test_unknown_user_gets_the_same_message(client):
    r = login(client, user="nobody", password=PASSWORD)
    assert r.status_code == 200 and "User ID or password is incorrect." in r.text


def test_no_password_configured_keeps_local_dev_behaviour(client, monkeypatch):
    settings = copy.copy(auth_module.settings)
    settings.web_app_password = ""
    monkeypatch.setattr(auth_module, "settings", settings)
    assert login(client).status_code == 303
    assert 'id="password"' not in client.get("/login").text


def test_password_can_come_from_a_file(tmp_path, monkeypatch):
    from web_app.config import get_settings

    secret_file = tmp_path / "pw.txt"
    secret_file.write_text("file-password-dummy\n", encoding="utf-8")
    monkeypatch.setenv("WEB_APP_PASSWORD", "")
    monkeypatch.setenv("WEB_APP_PASSWORD_FILE", str(secret_file))
    assert get_settings().web_app_password == "file-password-dummy"


def test_empty_or_missing_password_file_fails_startup(monkeypatch, tmp_path):
    from web_app.config import get_settings

    monkeypatch.setenv("WEB_APP_PASSWORD", "")
    empty = tmp_path / "pw"
    empty.write_text("\n", encoding="utf-8")
    monkeypatch.setenv("WEB_APP_PASSWORD_FILE", str(empty))
    with pytest.raises(ValueError):
        get_settings()
    monkeypatch.setenv("WEB_APP_PASSWORD_FILE", str(tmp_path / "missing"))
    with pytest.raises(ValueError):
        get_settings()
    empty.write_text("from-file\n", encoding="utf-8")
    monkeypatch.setenv("WEB_APP_PASSWORD_FILE", str(empty))
    assert get_settings().web_app_password == "from-file"
