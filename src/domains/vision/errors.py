"""Error catalog of the vision domain (specs/design/vision/errors.md). Codes are permanent: never change one."""

from src.core.errors import NotFoundError, UnavailableError

ERROR_PREFIX = "VIS"


class AnnotationsNotFoundError(NotFoundError):
    """The job does not exist, belongs to someone else, or the job id is not a UUID (VIS-404-001)."""

    def __init__(self) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-404-001",
            title="Annotations not found",
            detail="The job does not exist or does not belong to you.",
        )


class AnnotationRegistryUnavailableError(UnavailableError):
    """The annotation registry is unavailable (VIS-503-001)."""

    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-503-001",
            title="Service unavailable",
            detail="The annotation registry is not available. Try again later.",
            retry_after_seconds=retry_after_seconds,
        )


# Not HTTP errors: the node maps each one to the reason of a failed annotation.
class ModelIntegrityError(Exception):
    """The weights file is missing or its SHA-256 differs from the contract's."""


class DeviceUnavailableError(Exception):
    """The contract asks for a device the host cannot provide."""


class DetectionError(Exception):
    """The detector failed on a page."""
