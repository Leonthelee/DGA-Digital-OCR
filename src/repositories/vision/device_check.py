"""What the host offers to the detector, to log it at startup (REQ-VIS-006)."""

import torch


def describe_devices() -> dict[str, object]:
    available = bool(torch.cuda.is_available())
    return {"cuda_available": available, "device_name": torch.cuda.get_device_name(0) if available else None}
