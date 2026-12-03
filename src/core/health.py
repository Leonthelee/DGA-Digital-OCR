from collections.abc import Awaitable, Callable

# A readiness check pings one critical dependency and raises if it is not usable.
ReadinessCheck = Callable[[], Awaitable[None]]
