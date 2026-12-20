import json
import math
import os
import re
import shutil
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, SupportsFloat

_VERSION_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def _parse_training_date(value: str) -> datetime:
    """Parse an ISO-8601 timestamp, normalizing naive values to UTC."""
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


class ModelRegistry:
    def __init__(self, registry_dir: str = "models/registry"):
        self.registry_dir = registry_dir
        os.makedirs(self.registry_dir, exist_ok=True)
        self.metadata_file = os.path.join(self.registry_dir, "metadata.json")
        if not os.path.exists(self.metadata_file):
            self._save_metadata({})

    def _load_metadata(self) -> dict[str, Any]:
        with open(self.metadata_file, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError(f"Registry metadata must be a JSON object: {self.metadata_file}")
        return data

    def _save_metadata(self, metadata: dict[str, Any]) -> None:
        tmp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.registry_dir,
                suffix=".tmp",
                delete=False,
            ) as tmp_file:
                tmp_path = tmp_file.name
                json.dump(metadata, tmp_file, indent=4, allow_nan=False)
            os.replace(tmp_path, self.metadata_file)
            tmp_path = None
        finally:
            if tmp_path is not None and os.path.exists(tmp_path):
                os.unlink(tmp_path)

    def _resolve_version_dir(self, version: str) -> str:
        """Validate version identifier and ensure target directory stays inside registry_dir."""
        if not version or not _VERSION_PATTERN.fullmatch(version):
            raise ValueError(
                f"Invalid model version {version!r}: must start with an alphanumeric character "
                "and contain only letters, digits, '.', '_', or '-'"
            )
        registry_root = Path(self.registry_dir).resolve()
        candidate = Path(self.registry_dir) / version
        if candidate.is_symlink():
            raise ValueError(f"Model version directory must not be a symlink: {version!r}")
        resolved = candidate.resolve()
        if resolved.parent != registry_root:
            raise ValueError(f"Model version escapes registry directory: {version!r}")
        return os.path.join(self.registry_dir, version)

    def save_model(
        self, model_path: str, version: str, accuracy: SupportsFloat, dataset_version: str
    ) -> str:
        """
        Saves a model to the registry with metadata.
        Returns the new path of the saved model.
        """
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"Model file not found at {model_path}")
        if not os.path.isfile(model_path):
            raise ValueError(f"Model path is not a file: {model_path}")

        if isinstance(accuracy, bool):
            raise ValueError("accuracy must be finite and non-negative")
        accuracy_value = float(accuracy)
        if not math.isfinite(accuracy_value) or accuracy_value < 0.0:
            raise ValueError("accuracy must be finite and non-negative")

        version_dir = self._resolve_version_dir(version)
        new_model_path = os.path.join(version_dir, "best.pt")
        if os.path.islink(new_model_path):
            raise ValueError(f"Model artifact path must not be a symlink: {new_model_path!r}")

        os.makedirs(version_dir, exist_ok=True)
        if not (os.path.exists(new_model_path) and os.path.samefile(model_path, new_model_path)):
            shutil.copy2(model_path, new_model_path)

        metadata = self._load_metadata()
        metadata[version] = {
            "version": version,
            "accuracy": accuracy_value,
            "training_date": datetime.now(UTC).isoformat(),
            "dataset_version": dataset_version,
            "model_path": new_model_path,
        }
        self._save_metadata(metadata)

        return new_model_path

    def load_model(self, version: str) -> dict[str, Any] | None:
        """
        Loads model metadata for a specific version.
        """
        metadata = self._load_metadata()
        entry = metadata.get(version)
        return entry if isinstance(entry, dict) else None

    def get_latest_model(self) -> dict[str, Any] | None:
        """
        Returns metadata for the most recently trained model based on training_date.
        """
        metadata = self._load_metadata()
        if not metadata:
            return None

        latest: dict[str, Any] = max(
            metadata.values(),
            key=lambda x: _parse_training_date(x["training_date"]),
        )
        return latest
