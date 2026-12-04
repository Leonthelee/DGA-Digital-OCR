import types

import pytest

from src.repositories.vision import device_check

pytestmark = pytest.mark.req("REQ-VIS-006")


def _fake_torch(*, available: bool, name: str = "Test GPU") -> types.SimpleNamespace:
    cuda = types.SimpleNamespace(is_available=lambda: available, get_device_name=lambda index: name)
    return types.SimpleNamespace(cuda=cuda)


def test_describes_the_gpu_when_there_is_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(device_check, "torch", _fake_torch(available=True, name="Test GPU 16GB"))

    assert device_check.describe_devices() == {"cuda_available": True, "device_name": "Test GPU 16GB"}


def test_reports_no_device_name_without_a_gpu(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(device_check, "torch", _fake_torch(available=False))

    assert device_check.describe_devices() == {"cuda_available": False, "device_name": None}
