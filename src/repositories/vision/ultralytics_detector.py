"""The YOLO detector (Ultralytics, AGPL-3.0). Weights load only after their SHA-256 matched the pinned one."""

import asyncio
import hashlib
import random
from pathlib import Path
from typing import Any

import anyio
import numpy as np
import torch
from ultralytics.models import YOLO

from src.core.logging import get_logger
from src.domains.flows.ports import ModelStore
from src.domains.vision.errors import DetectionError, DeviceUnavailableError, ModelIntegrityError
from src.domains.vision.models import DetectorSettings, RawDetection, RenderedPage, VisionClass
from src.infrastructure.gpu import CUDA, GpuTurn

BLOCK_BYTES = 1024 * 1024
_VISION_NAMES = frozenset(vision_class.value for vision_class in VisionClass)
_log = get_logger("vision")


def _sha256_of_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(BLOCK_BYTES):
            digest.update(block)
    return digest.hexdigest()


def _apply_determinism(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)  # the global seed on purpose: libraries read it
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False


class UltralyticsDetector:
    """Implements `Detector`. Loading and every inference run inside the process-wide PyTorch turn."""

    def __init__(self, store: ModelStore, gpu_turn: GpuTurn) -> None:
        self._store = store
        self._gpu_turn = gpu_turn
        self._models: dict[tuple[str, str], YOLO] = {}
        self._inference_lock = asyncio.Lock()

    async def prepare(self, settings: DetectorSettings) -> None:
        async with self._gpu_turn.torch_section(settings.device):
            await anyio.to_thread.run_sync(self._prepare, settings)

    def _prepare(self, settings: DetectorSettings) -> None:
        try:
            path = self._store.path_of(settings.weights_sha256)
        except FileNotFoundError as exc:
            raise ModelIntegrityError("the weights file is missing") from exc
        # The store's cache is not trusted: the bytes about to be unpickled are hashed here.
        if _sha256_of_file(path) != settings.weights_sha256:
            raise ModelIntegrityError("the weights file does not match its SHA-256")
        if settings.device == CUDA and not torch.cuda.is_available():
            raise DeviceUnavailableError("cuda was requested and this host has no usable GPU")
        _apply_determinism(settings.seed)
        key = (settings.weights_sha256, settings.device)
        if key not in self._models:
            self._models[key] = YOLO(str(path), task="detect")
        _log.info("detector_prepared", model=settings.model_name, device=settings.device)

    async def detect(self, page: RenderedPage, settings: DetectorSettings) -> tuple[RawDetection, ...]:
        model = self._models.get((settings.weights_sha256, settings.device))
        if model is None:
            raise DetectionError("the detector was not prepared for these weights and device")
        async with self._inference_lock, self._gpu_turn.torch_section(settings.device):
            try:
                return await anyio.to_thread.run_sync(self._infer, model, page, settings)
            except Exception as exc:  # noqa: BLE001  # boundary of an untyped library: any failure is a DetectionError
                raise DetectionError("the detector failed on a page") from exc

    def _infer(self, model: YOLO, page: RenderedPage, settings: DetectorSettings) -> tuple[RawDetection, ...]:
        _apply_determinism(settings.seed)  # inside the turn: seed and inference are atomic
        rgb = np.frombuffer(page.rgb, dtype=np.uint8).reshape(page.height, page.width, 3)
        bgr = np.ascontiguousarray(rgb[:, :, ::-1])  # Ultralytics reads a NumPy array as OpenCV does: BGR
        results: Any = model.predict(  # the Ultralytics result types are too wide to narrow
            source=bgr,
            imgsz=settings.image_size,
            conf=settings.confidence_threshold,
            iou=settings.iou_threshold,
            device=settings.device,
            half=False,
            verbose=False,
        )
        boxes = results[0].boxes  # the one image given
        names = model.names
        found: list[RawDetection] = []
        for xyxy, confidence, index in zip(boxes.xyxy.tolist(), boxes.conf.tolist(), boxes.cls.tolist(), strict=True):
            name = str(names[int(index)])
            if name not in _VISION_NAMES:
                _log.warning("unknown_class_dropped", class_name=name)
                continue
            x1, y1, x2, y2 = (float(value) for value in xyxy)
            found.append(RawDetection(name, (x1, y1, x2, y2), float(confidence)))
        return tuple(found)
