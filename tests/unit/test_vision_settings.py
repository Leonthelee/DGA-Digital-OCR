from src.core.settings import Settings


def test_vision_device_check_is_off_by_default(monkeypatch):
    monkeypatch.delenv("APP_VISION_DEVICE_CHECK", raising=False)
    settings = Settings(_env_file=None)

    assert settings.vision_device_check is False


def test_vision_device_check_can_be_turned_on(monkeypatch):
    monkeypatch.setenv("APP_VISION_DEVICE_CHECK", "true")

    settings = Settings(_env_file=None)

    assert settings.vision_device_check is True
