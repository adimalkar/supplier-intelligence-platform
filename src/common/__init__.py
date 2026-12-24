"""Common shared libraries — DB, Kafka, config."""

from typing import Any

__all__ = ["settings"]


def __getattr__(name: str) -> Any:
    if name == "settings":
        from src.common.config import settings

        return settings
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
