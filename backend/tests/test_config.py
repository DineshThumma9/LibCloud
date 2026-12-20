import importlib
from pathlib import Path
from unittest.mock import patch
import app.config as config_mod


def test_env_file_prefers_dot_env(monkeypatch):
    monkeypatch.delenv("ENV", raising=False)
    try:
        with patch.object(Path, "exists", lambda self: self.name in (".env", ".env.dev")):
            reloaded = importlib.reload(config_mod)
            assert reloaded.env_file.name == ".env"
    finally:
        importlib.reload(config_mod)


def test_env_file_uses_dev_when_env_is_dev(monkeypatch):
    monkeypatch.setenv("ENV", "dev")
    try:
        with patch.object(Path, "exists", lambda self: self.name in (".env", ".env.dev")):
            reloaded = importlib.reload(config_mod)
            assert reloaded.env_file.name == ".env.dev"
    finally:
        monkeypatch.delenv("ENV", raising=False)
        importlib.reload(config_mod)


def test_env_file_falls_back_to_dev_when_no_dot_env(monkeypatch):
    monkeypatch.delenv("ENV", raising=False)
    try:
        with patch.object(Path, "exists", lambda self: self.name != ".env"):
            reloaded = importlib.reload(config_mod)
            assert reloaded.env_file.name == ".env.dev"
    finally:
        importlib.reload(config_mod)


def test_real_env_var_not_overwritten_by_dotenv(monkeypatch):
    monkeypatch.setenv("MONGO_DB_NAME", "env_override_db")
    try:
        reloaded = importlib.reload(config_mod)
        assert reloaded.settings.mongo_db_name == "env_override_db"
    finally:
        monkeypatch.delenv("MONGO_DB_NAME", raising=False)
        importlib.reload(config_mod)


def test_oauth_credentials_are_trimmed():
    settings = config_mod.Settings(
        github_client_id="  client-id  ",
        github_client_secret="\tclient-secret\n",
        oauth_session_secret="   ",
    )
    assert settings.github_client_id == "client-id"
    assert settings.github_client_secret == "client-secret"
    assert settings.oauth_session_secret is None


def test_public_urls_ignore_pasted_extra_env_lines():
    settings = config_mod.Settings(
        frontend_url="https://frontend.example\n" + " " * 160 + "OPS_USER=admin",
        app_public_url="https://public.example/",
    )
    assert settings.frontend_url == "https://frontend.example"
    assert settings.app_public_url == "https://public.example"
    assert config_mod.sanitize_public_url("not-a-url") == ""
    assert config_mod.sanitize_public_url("https://host.example%20ops_user=admin") == ""
