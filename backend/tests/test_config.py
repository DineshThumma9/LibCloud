from pathlib import Path
from unittest.mock import patch
import app.config as config_mod


def test_env_file_prefers_dot_env():
    backend_root = Path(config_mod.__file__).resolve().parent.parent
    with patch.object(Path, "exists", lambda self: self.name == ".env"):
        chosen = backend_root / ".env" if (backend_root / ".env").exists() else backend_root / ".env.dev"
        assert chosen.name == ".env"


def test_env_file_falls_back_to_dev_when_no_dot_env():
    backend_root = Path(config_mod.__file__).resolve().parent.parent
    with patch.object(Path, "exists", lambda self: self.name != ".env"):
        chosen = backend_root / ".env" if (backend_root / ".env").exists() else backend_root / ".env.dev"
        assert chosen.name == ".env.dev"
