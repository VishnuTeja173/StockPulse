"""Settings safety: never sign tokens with the public development key on a cloud host."""
import pytest

from app.core.config import DEV_JWT_SECRET, Settings


def test_dev_key_locally_random_key_on_hosts(monkeypatch):
    for name in ("RENDER", "RENDER_SERVICE_ID", "VERCEL", "FLY_APP_NAME", "SPACE_ID", "K_SERVICE", "DYNO"):
        monkeypatch.delenv(name, raising=False)
    local = Settings(jwt_secret_key="", _env_file=None)
    assert local.effective_jwt_secret == DEV_JWT_SECRET

    monkeypatch.setenv("RENDER", "true")
    hosted = Settings(jwt_secret_key="", _env_file=None)
    assert hosted.is_hosted
    assert hosted.effective_jwt_secret != DEV_JWT_SECRET and len(hosted.effective_jwt_secret) >= 32
    assert Settings(jwt_secret_key="configured", _env_file=None).effective_jwt_secret == "configured"


def test_production_requires_a_real_secret():
    with pytest.raises(RuntimeError):
        Settings(APP_ENV="production", jwt_secret_key="", _env_file=None).validate_for_startup()
    with pytest.raises(RuntimeError):
        Settings(APP_ENV="production", jwt_secret_key=DEV_JWT_SECRET, _env_file=None).validate_for_startup()
