import json
import os
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

from src.cv_module.model_registry import ModelRegistry

pytestmark = pytest.mark.unit


def _create_model_file(path: Path, content: bytes = b"weights") -> str:
    path.write_bytes(content)
    return str(path)


def test_save_and_load_model(tmp_path: Path) -> None:
    registry_dir = tmp_path / "registry"
    model_file = _create_model_file(tmp_path / "source.pt", b"model-bytes")

    registry = ModelRegistry(str(registry_dir))
    saved_path = registry.save_model(
        model_path=model_file,
        version="v1.0.0",
        accuracy=np.float32(0.875),
        dataset_version="synthetic_v1",
    )

    assert Path(saved_path).read_bytes() == b"model-bytes"
    assert Path(saved_path).resolve().parent.parent == registry_dir.resolve()

    loaded = registry.load_model("v1.0.0")
    assert loaded is not None
    assert loaded["version"] == "v1.0.0"
    assert isinstance(loaded["accuracy"], float)
    assert loaded["accuracy"] == pytest.approx(0.875)
    assert loaded["dataset_version"] == "synthetic_v1"
    assert loaded["model_path"] == saved_path

    training_dt = datetime.fromisoformat(loaded["training_date"])
    assert training_dt.tzinfo == UTC
    assert registry.load_model("does-not-exist") is None


def test_save_model_same_file_does_not_raise(tmp_path: Path) -> None:
    registry = ModelRegistry(str(tmp_path / "registry"))
    model_file = _create_model_file(tmp_path / "source.pt", b"weights-v1")

    saved_path = registry.save_model(model_file, "v1.0", 0.5, "ds_v1")
    reregistered_path = registry.save_model(saved_path, "v1.0", 0.9, "ds_v2")

    assert reregistered_path == saved_path
    assert Path(saved_path).read_bytes() == b"weights-v1"
    loaded = registry.load_model("v1.0")
    assert loaded is not None
    assert loaded["accuracy"] == 0.9
    assert loaded["dataset_version"] == "ds_v2"


@pytest.mark.parametrize(
    "bad_version",
    [
        "",
        "   ",
        ".",
        "..",
        ".hidden",
        "../escape",
        "nested/version",
        r"nested\version",
        str(Path("/tmp/evil")),
        "v1 0",
        "v1\x00evil",
    ],
)
def test_save_model_rejects_invalid_and_traversal_versions(
    tmp_path: Path, bad_version: str
) -> None:
    registry_dir = tmp_path / "registry"
    registry = ModelRegistry(str(registry_dir))
    model_file = _create_model_file(tmp_path / "source.pt")

    with pytest.raises(ValueError, match="Invalid model version"):
        registry.save_model(model_file, bad_version, 0.8, "ds_v1")

    assert json.loads((registry_dir / "metadata.json").read_text(encoding="utf-8")) == {}
    assert not (tmp_path / "escape").exists()
    assert list(registry_dir.iterdir()) == [registry_dir / "metadata.json"]


def test_save_model_rejects_symlink_targets(tmp_path: Path) -> None:
    registry_dir = tmp_path / "registry"
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    outside_file = _create_model_file(tmp_path / "outside_best.pt", b"keep-me")
    model_file = _create_model_file(tmp_path / "source.pt", b"new-bytes")

    registry = ModelRegistry(str(registry_dir))

    os.symlink(outside_dir, registry_dir / "v1.0")
    with pytest.raises(ValueError, match="symlink"):
        registry.save_model(model_file, "v1.0", 0.8, "ds_v1")
    assert not (outside_dir / "best.pt").exists()

    version_dir = registry_dir / "v2.0"
    version_dir.mkdir()
    os.symlink(outside_file, version_dir / "best.pt")
    with pytest.raises(ValueError, match="symlink"):
        registry.save_model(model_file, "v2.0", 0.8, "ds_v1")
    assert Path(outside_file).read_bytes() == b"keep-me"


def test_save_model_validates_model_path_and_accuracy(tmp_path: Path) -> None:
    registry_dir = tmp_path / "registry"
    registry = ModelRegistry(str(registry_dir))

    with pytest.raises(FileNotFoundError):
        registry.save_model(str(tmp_path / "missing.pt"), "v1.0", 0.8, "ds_v1")

    model_dir = tmp_path / "a_dir"
    model_dir.mkdir()
    with pytest.raises(ValueError, match="not a file"):
        registry.save_model(str(model_dir), "v1.0", 0.8, "ds_v1")

    model_file = _create_model_file(tmp_path / "source.pt")
    for bad_accuracy in (float("nan"), float("inf"), float("-inf"), -0.1, True, False):
        with pytest.raises(ValueError, match="accuracy"):
            registry.save_model(model_file, "v1.0", bad_accuracy, "ds_v1")

    assert not (registry_dir / "v1.0").exists()


def test_get_latest_model_empty_and_mixed_timezones(tmp_path: Path) -> None:
    registry_dir = tmp_path / "registry"
    registry = ModelRegistry(str(registry_dir))
    assert registry.get_latest_model() is None

    metadata = {
        "legacy_naive": {
            "version": "legacy_naive",
            "accuracy": 0.7,
            "training_date": "2026-01-01T00:00:00",
            "dataset_version": "ds_v1",
            "model_path": "a",
        },
        "offset_plus_two": {
            "version": "offset_plus_two",
            "accuracy": 0.9,
            # Equivalent to 2025-12-31T23:00:00Z (earlier than legacy_naive despite larger string)
            "training_date": "2026-01-01T01:00:00+02:00",
            "dataset_version": "ds_v1",
            "model_path": "b",
        },
        "latest_utc": {
            "version": "latest_utc",
            "accuracy": 0.85,
            "training_date": "2026-01-01T00:00:01Z",
            "dataset_version": "ds_v2",
            "model_path": "c",
        },
    }
    (registry_dir / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")

    latest = registry.get_latest_model()
    assert latest is not None
    assert latest["version"] == "latest_utc"


def test_save_metadata_is_atomic_and_validates_root_type(tmp_path: Path) -> None:
    registry_dir = tmp_path / "registry"
    registry = ModelRegistry(str(registry_dir))
    model_file = _create_model_file(tmp_path / "source.pt")
    registry.save_model(model_file, "v1.0", 0.8, "ds_v1")
    original_metadata = (registry_dir / "metadata.json").read_text(encoding="utf-8")

    with (
        patch("src.cv_module.model_registry.json.dump", side_effect=RuntimeError("disk full")),
        pytest.raises(RuntimeError, match="disk full"),
    ):
        registry._save_metadata({"v2.0": {"version": "v2.0"}})

    assert (registry_dir / "metadata.json").read_text(encoding="utf-8") == original_metadata
    assert list(registry_dir.glob("*.tmp")) == []

    (registry_dir / "metadata.json").write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="JSON object"):
        registry.load_model("v1.0")
