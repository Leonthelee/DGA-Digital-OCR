from pathlib import Path

import pytest
from pydantic import ValidationError

from src.core.settings import Settings

ROOT = Path(__file__).resolve().parents[2]


def test_flows_defaults():
    settings = Settings(_env_file=None)

    assert settings.flows_ocr_flow_id == "ocrStandard"
    assert settings.model_dir == "/models"
    assert settings.flows_node_grace_seconds == 5.0


def test_a_grace_of_zero_is_refused(monkeypatch):
    monkeypatch.setenv("APP_FLOWS_NODE_GRACE_SECONDS", "0")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_a_flow_id_outside_the_pattern_is_refused_at_startup(monkeypatch):
    monkeypatch.setenv("APP_FLOWS_OCR_FLOW_ID", "Bad-Id")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_the_local_environment_uses_the_python_of_the_image():
    assert (ROOT / ".python-version").read_text(encoding="utf-8").strip() == "3.13"
