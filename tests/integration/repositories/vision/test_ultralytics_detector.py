"""The detector on an untrained tiny model. Needs torch and ultralytics, so it runs in the test image (`vision_tools`).

Only the plumbing is proven here (hash check, device check, box mapping, determinism, no network, no leaks in the
logs); that real detections are right and stable is proven with trained weights in `test_trained_weights.py`.
"""

import asyncio
import hashlib
import socket
import time
import types
from dataclasses import replace
from pathlib import Path

import pytest
import torch
from structlog.testing import capture_logs
from ultralytics.models import YOLO

from src.domains.vision.errors import DetectionError, DeviceUnavailableError, ModelIntegrityError
from src.domains.vision.models import DetectorSettings, RawDetection, RenderedPage, VisionClass
from src.infrastructure.gpu import GpuTurn
from src.repositories.vision import ultralytics_detector
from src.repositories.vision.ultralytics_detector import UltralyticsDetector
from tests.network_guard import block_outbound_network  # noqa: F401  # autouse fixture: prepare and detect need no network

pytestmark = [pytest.mark.integration, pytest.mark.vision_tools]

WIDTH, HEIGHT = 96, 128


class FolderStore:
    """The `ModelStore` of a test: `<sha256>.pt` files in a folder, without the hash check of the real store."""

    def __init__(self, root: Path) -> None:
        self._root = root

    def path_of(self, sha256: str) -> Path:
        path = self._root / f"{sha256}.pt"
        if not path.is_file():
            raise FileNotFoundError(sha256)
        return path


def _untrained_weights(folder: Path) -> str:
    """Saves an untrained tiny YOLO named by the SHA-256 of its bytes, as the store expects."""
    model = YOLO("yolov8n.yaml")
    model.model.names = {index: vision_class.value for index, vision_class in enumerate(VisionClass)}
    temporary = folder / "untrained.pt"
    model.save(str(temporary))
    digest = hashlib.sha256(temporary.read_bytes()).hexdigest()
    temporary.rename(folder / f"{digest}.pt")
    return digest


def _settings(sha256: str, **changes: object) -> DetectorSettings:
    base = DetectorSettings(
        weights_sha256=sha256,
        model_name="yolo-test",
        device="cpu",
        seed=0,
        raster_dpi=72,
        image_size=64,
        confidence_threshold=0.25,
        iou_threshold=0.5,
        classes=frozenset(VisionClass),
    )
    return replace(base, **changes)


def _page(number: int = 1) -> RenderedPage:
    return RenderedPage(number, WIDTH, HEIGHT, bytes(range(256)) * (WIDTH * HEIGHT * 3 // 256))


@pytest.fixture
def weights(tmp_path: Path) -> str:
    return _untrained_weights(tmp_path)


@pytest.fixture
def detector(tmp_path: Path, weights: str) -> UltralyticsDetector:
    return UltralyticsDetector(FolderStore(tmp_path), GpuTurn())


def _canned_result(rows: list[tuple[tuple[float, float, float, float], float, int]]) -> types.SimpleNamespace:
    boxes = types.SimpleNamespace(
        xyxy=torch.tensor([row[0] for row in rows]).reshape(-1, 4),
        conf=torch.tensor([row[1] for row in rows]),
        cls=torch.tensor([float(row[2]) for row in rows]),
    )
    return types.SimpleNamespace(boxes=boxes)


@pytest.mark.req("REQ-VIS-003")
async def test_prepare_loads_the_weights_and_detections_map_to_pixel_boxes(
    detector, weights, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(weights)
    await detector.prepare(settings)
    calls: list[dict[str, object]] = []

    def predict(self, **kwargs: object) -> list[types.SimpleNamespace]:
        calls.append(kwargs)
        return [_canned_result([((10.0, 20.5, 60.0, 90.0), 0.9, 3), ((1.0, 2.0, 3.0, 4.0), 0.4, 6)])]

    monkeypatch.setattr(YOLO, "predict", predict)

    found = await detector.detect(_page(), settings)

    assert found == (
        RawDetection("stamp", (10.0, 20.5, 60.0, 90.0), pytest.approx(0.9, abs=1e-6)),
        RawDetection("table", (1.0, 2.0, 3.0, 4.0), pytest.approx(0.4, abs=1e-6)),
    )
    assert calls[0]["imgsz"] == 64
    assert calls[0]["conf"] == 0.25
    assert calls[0]["iou"] == 0.5
    assert calls[0]["half"] is False
    assert calls[0]["source"].shape == (HEIGHT, WIDTH, 3)


@pytest.mark.req("REQ-VIS-003")
async def test_the_array_given_to_ultralytics_is_bgr(detector, weights, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(weights)
    await detector.prepare(settings)
    seen: list[object] = []

    def predict(self, **kwargs: object) -> list[types.SimpleNamespace]:
        seen.append(kwargs["source"])
        return [_canned_result([])]

    monkeypatch.setattr(YOLO, "predict", predict)
    rgb = bytes([10, 20, 30]) * (WIDTH * HEIGHT)

    await detector.detect(RenderedPage(1, WIDTH, HEIGHT, rgb), settings)

    assert seen[0][0, 0].tolist() == [30, 20, 10]


@pytest.mark.req("REQ-VIS-003")
async def test_a_class_name_outside_the_design_is_dropped_and_logged(
    detector, weights, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(weights)
    await detector.prepare(settings)
    detector._models[(weights, "cpu")].model.names = {0: "coffee_stain", 1: "stamp"}
    monkeypatch.setattr(
        YOLO,
        "predict",
        lambda self, **kwargs: [_canned_result([((1.0, 1.0, 5.0, 5.0), 0.9, 0), ((2.0, 2.0, 6.0, 6.0), 0.8, 1)])],
    )

    with capture_logs() as logs:
        found = await detector.detect(_page(), settings)

    assert [detection.class_name for detection in found] == ["stamp"]
    assert [entry["class_name"] for entry in logs if entry["event"] == "unknown_class_dropped"] == ["coffee_stain"]


@pytest.mark.req("REQ-VIS-003")
async def test_a_real_inference_on_the_untrained_model_returns_a_tuple(detector, weights) -> None:
    settings = _settings(weights)
    await detector.prepare(settings)

    found = await detector.detect(_page(), settings)

    assert isinstance(found, tuple)


@pytest.mark.req("REQ-VIS-003")
async def test_a_failure_of_the_library_is_a_detection_error(detector, weights, monkeypatch) -> None:
    settings = _settings(weights)
    await detector.prepare(settings)

    def explode(self, **kwargs: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(YOLO, "predict", explode)

    with pytest.raises(DetectionError) as raised:
        await detector.detect(_page(), settings)
    assert isinstance(raised.value.__cause__, RuntimeError)


@pytest.mark.req("REQ-VIS-003")
async def test_detecting_without_preparing_is_a_detection_error(detector, weights) -> None:
    with pytest.raises(DetectionError):
        await detector.detect(_page(), _settings(weights))


@pytest.mark.req("REQ-VIS-005")
async def test_one_flipped_byte_is_a_model_integrity_error_and_nothing_is_loaded(
    detector, weights, tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / f"{weights}.pt"
    content = bytearray(path.read_bytes())
    content[len(content) // 2] ^= 0xFF
    path.write_bytes(bytes(content))
    loads: list[str] = []
    monkeypatch.setattr(ultralytics_detector, "YOLO", lambda *args, **kwargs: loads.append("loaded"))

    with pytest.raises(ModelIntegrityError):
        await detector.prepare(_settings(weights))

    assert loads == []


@pytest.mark.req("REQ-VIS-005")
async def test_a_missing_weights_file_is_a_model_integrity_error(detector) -> None:
    with pytest.raises(ModelIntegrityError):
        await detector.prepare(_settings("0" * 64))


@pytest.mark.req("REQ-VIS-006")
@pytest.mark.skipif(torch.cuda.is_available(), reason="this host has a GPU, so the request would be satisfied")
async def test_cuda_on_a_host_without_gpu_is_refused_with_no_fallback(detector, weights) -> None:
    with pytest.raises(DeviceUnavailableError):
        await detector.prepare(_settings(weights, device="cuda"))


@pytest.mark.req("REQ-VIS-017")
async def test_prepare_and_detect_work_with_the_network_blocked(detector, weights) -> None:
    with pytest.raises(RuntimeError, match="network access"):
        socket.socket().connect(("203.0.113.1", 80))  # the guard is active in this module
    settings = _settings(weights)

    await detector.prepare(settings)
    found = await detector.detect(_page(), settings)

    assert isinstance(found, tuple)


@pytest.mark.req("REQ-VIS-008")
async def test_seed_and_inference_of_one_call_never_interleave_with_another(
    tmp_path, weights, monkeypatch: pytest.MonkeyPatch
) -> None:
    detector = UltralyticsDetector(FolderStore(tmp_path), GpuTurn())
    settings = _settings(weights)
    await detector.prepare(settings)
    events: list[str] = []
    real_seed = ultralytics_detector._apply_determinism

    def seed_spy(seed: int) -> None:
        events.append("seed")
        real_seed(seed)

    def predict(self, **kwargs: object) -> list[types.SimpleNamespace]:
        events.append("predict-start")
        time.sleep(0.05)
        events.append("predict-end")
        return [_canned_result([])]

    monkeypatch.setattr(ultralytics_detector, "_apply_determinism", seed_spy)
    monkeypatch.setattr(YOLO, "predict", predict)

    await asyncio.gather(detector.detect(_page(1), settings), detector.detect(_page(2), settings))

    assert events == ["seed", "predict-start", "predict-end"] * 2


@pytest.mark.req("REQ-VIS-008")
async def test_two_sequential_calls_with_equal_input_give_equal_detections(detector, weights) -> None:
    settings = _settings(weights, confidence_threshold=0.0001)
    await detector.prepare(settings)

    first = await detector.detect(_page(), settings)
    second = await detector.detect(_page(), settings)

    assert first == second
    assert first, "the equality must be proven on real detections, not on an empty result"


@pytest.mark.req("REQ-VIS-013")
async def test_the_logs_of_a_full_run_hold_no_box_values_and_no_bytes(
    detector, weights, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(weights)
    monkeypatch.setattr(
        YOLO, "predict", lambda self, **kwargs: [_canned_result([((11.25, 22.5, 33.75, 44.5), 0.9, 3)])]
    )

    with capture_logs() as logs:
        await detector.prepare(settings)
        await detector.detect(_page(), settings)

    text = repr(logs)
    assert logs, "a full run is expected to log something"
    assert not any(value in text for value in ("11.25", "22.5", "33.75", "44.5", "bytearray", "b'\\x"))
    assert not any(isinstance(value, bytes | tuple) for entry in logs for value in entry.values())
