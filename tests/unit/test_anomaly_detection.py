import pytest

from src.pipeline.transforms.anomaly import (
    detect_cusum_anomaly,
    detect_ewma_anomaly,
    detect_iqr_anomaly,
    detect_modified_z_score_anomaly,
    detect_z_score_anomaly,
)

pytestmark = pytest.mark.unit


def test_detect_z_score_anomaly() -> None:
    data = [10.0] * 50
    data.append(10.1)  # inject small noise
    # mean ~10, very small std_dev

    assert detect_z_score_anomaly(100.0, data, threshold=3.0) is True
    assert detect_z_score_anomaly(10.0, data, threshold=3.0) is False


def test_detect_z_score_anomaly_edge_cases() -> None:
    assert detect_z_score_anomaly(10.0, []) is False
    assert detect_z_score_anomaly(10.0, [10.0]) is False
    assert detect_z_score_anomaly(100.0, [10.0, 10.0, 10.0]) is False
    with pytest.raises(ValueError, match="threshold"):
        detect_z_score_anomaly(10.0, [10.0, 11.0], threshold=-1.0)


def test_detect_iqr_anomaly() -> None:
    data = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0]

    # 25th percentile ~ 3, 75th percentile ~ 8, IQR ~ 5
    # bounds: 3 - 1.5*5 = -4.5, 8 + 1.5*5 = 15.5

    assert detect_iqr_anomaly(20.0, data, multiplier=1.5) is True
    assert detect_iqr_anomaly(5.0, data, multiplier=1.5) is False


def test_detect_iqr_anomaly_edge_cases() -> None:
    assert detect_iqr_anomaly(100.0, [1.0, 2.0, 3.0]) is False
    with pytest.raises(ValueError, match="multiplier"):
        detect_iqr_anomaly(5.0, [1.0, 2.0, 3.0, 4.0], multiplier=-0.5)


def test_detect_cusum_anomaly() -> None:
    data_normal = [10.0, 10.1, 9.9, 10.0, 10.0]
    assert detect_cusum_anomaly(data_normal, target=10.0, threshold=5.0) is False

    data_anomaly = [10.0, 10.1, 15.0, 16.0, 15.0]
    assert detect_cusum_anomaly(data_anomaly, target=10.0, threshold=5.0) is True


def test_detect_cusum_anomaly_negative_shift_and_validation() -> None:
    data_drop = [10.0, 9.9, 5.0, 4.0, 5.0]
    assert detect_cusum_anomaly(data_drop, target=10.0, threshold=5.0) is True
    assert detect_cusum_anomaly([], target=10.0, threshold=5.0) is False

    with pytest.raises(ValueError, match="threshold"):
        detect_cusum_anomaly([10.0], target=10.0, threshold=-1.0)
    with pytest.raises(ValueError, match="drift"):
        detect_cusum_anomaly([10.0], target=10.0, threshold=1.0, drift=-0.1)


def test_detect_modified_z_score_anomaly_robust_to_outlier_masking() -> None:
    # Extreme outlier in baseline inflates std_dev so standard Z-score misses 25.0,
    # whereas MAD-based modified Z-score still detects it.
    baseline_with_outlier = [10.0, 10.2, 9.8, 10.1, 9.9, 10.0, 10.3, 9.7, 500.0]
    assert detect_z_score_anomaly(25.0, baseline_with_outlier, threshold=3.0) is False
    assert detect_modified_z_score_anomaly(25.0, baseline_with_outlier, threshold=3.5) is True
    assert detect_modified_z_score_anomaly(10.1, baseline_with_outlier, threshold=3.5) is False


def test_detect_modified_z_score_anomaly_even_and_edge_cases() -> None:
    even_data = [10.0, 10.5, 9.5, 10.2, 9.8, 10.1]
    assert detect_modified_z_score_anomaly(10.0, even_data) is False
    assert detect_modified_z_score_anomaly(20.0, even_data) is True

    assert detect_modified_z_score_anomaly(10.0, [10.0]) is False
    assert detect_modified_z_score_anomaly(100.0, [10.0, 10.0, 10.0, 10.0]) is False

    with pytest.raises(ValueError, match="threshold"):
        detect_modified_z_score_anomaly(10.0, even_data, threshold=-1.0)


def test_detect_ewma_anomaly_stationary_noise_no_false_positives() -> None:
    # Normal oscillation within +/- 1.55 std_dev must not trigger EWMA drift alerts
    stationary = [10.0, 10.2, 9.8, 10.1, 9.9, 10.3, 9.7, 10.0, 10.2, 9.8]
    assert detect_ewma_anomaly(stationary, alpha=0.3, num_std=3.0) == []

    # Noise on the initial sample (i=0) must not trigger false positive at index 0
    first_point_noise = [10.3, 9.7, 10.0, 10.1, 9.9, 10.0, 10.2, 9.8, 10.0, 10.0]
    assert detect_ewma_anomaly(first_point_noise, alpha=0.3, num_std=3.0) == []


def test_detect_ewma_anomaly_detects_upward_and_downward_drift() -> None:
    upward_drift = [10.0] * 20 + [11.0] * 5
    downward_drift = [10.0] * 20 + [9.0] * 5

    up_indices = detect_ewma_anomaly(upward_drift, alpha=0.3, num_std=3.0)
    down_indices = detect_ewma_anomaly(downward_drift, alpha=0.3, num_std=3.0)

    assert up_indices == [23, 24]
    assert down_indices == [23, 24]


def test_detect_ewma_anomaly_edge_cases_and_validation() -> None:
    assert detect_ewma_anomaly([10.0, 11.0]) == []
    assert detect_ewma_anomaly([10.0, 10.0, 10.0, 10.0]) == []
    # alpha=1.0 degenerates to a Shewhart chart (ewma == x) without ZeroDivisionError
    assert detect_ewma_anomaly([10.0, 10.1, 9.9, 10.0], alpha=1.0, num_std=3.0) == []

    for bad_alpha in (0.0, -0.1, 1.5, 2.0):
        with pytest.raises(ValueError, match="alpha"):
            detect_ewma_anomaly([10.0, 10.1, 9.9], alpha=bad_alpha)

    for bad_std in (0.0, -1.0):
        with pytest.raises(ValueError, match="num_std"):
            detect_ewma_anomaly([10.0, 10.1, 9.9], num_std=bad_std)
