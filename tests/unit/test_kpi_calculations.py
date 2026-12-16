import pytest

from src.pipeline.transforms.kpi import (
    calculate_cpk,
    calculate_oee,
    calculate_yield_trend,
    detect_yield_shift,
)

pytestmark = pytest.mark.unit


def test_calculate_oee() -> None:
    result = calculate_oee(0.9, 0.95, 0.99)
    assert abs(result - 0.84645) < 0.001

    with pytest.raises(ValueError, match="availability"):
        calculate_oee(-0.1, 0.95, 0.99)
    with pytest.raises(ValueError, match="performance"):
        calculate_oee(0.9, float("nan"), 0.99)
    with pytest.raises(ValueError, match="quality"):
        calculate_oee(0.9, 0.95, float("inf"))


def test_calculate_cpk() -> None:
    data = [10.0, 10.2, 9.8, 10.1, 9.9, 10.0]
    # mean = 10.0, var = approx 0.02
    # std_dev = approx 0.1414
    result = calculate_cpk(data, 10.5, 9.5)
    # cpk = (10.5 - 10.0) / (3 * 0.1414) = 0.5 / 0.4242 = 1.17
    assert result > 0.0


def test_calculate_cpk_edge_cases_and_validation() -> None:
    assert calculate_cpk([], 10.5, 9.5) == 0.0
    assert calculate_cpk([10.0], 10.5, 9.5) == 0.0
    assert calculate_cpk([10.0, 10.0, 10.0], 10.5, 9.5) == 0.0

    with pytest.raises(ValueError, match="usl must be greater than or equal to lsl"):
        calculate_cpk([10.0, 10.1], usl=9.0, lsl=10.0)
    with pytest.raises(ValueError, match="finite"):
        calculate_cpk([10.0, 10.1], usl=float("nan"), lsl=9.0)
    with pytest.raises(ValueError, match="data"):
        calculate_cpk([10.0, float("inf")], usl=10.5, lsl=9.5)


def test_calculate_yield_trend() -> None:
    yields = [0.90, 0.92, 0.94, 0.96, 0.98]
    slope = calculate_yield_trend(yields)
    assert abs(slope - 0.02) < 0.001

    assert calculate_yield_trend([]) == 0.0
    assert calculate_yield_trend([0.95]) == 0.0
    with pytest.raises(ValueError, match="yields"):
        calculate_yield_trend([0.95, float("nan")])


def test_detect_yield_shift() -> None:
    yields = [0.95, 0.94, 0.95, 0.96, 0.95, 0.80, 0.81, 0.82, 0.80, 0.79]
    shift = detect_yield_shift(yields, window_size=5, threshold=0.1)
    assert shift is True

    yields_stable = [0.95, 0.94, 0.95, 0.96, 0.95, 0.94, 0.95, 0.96, 0.95, 0.94]
    shift_stable = detect_yield_shift(yields_stable, window_size=5, threshold=0.1)
    assert shift_stable is False


def test_detect_yield_shift_edge_cases_and_validation() -> None:
    assert detect_yield_shift([0.95, 0.80], window_size=5, threshold=0.05) is False

    for bad_window in (0, -1, -5, True):
        with pytest.raises(ValueError, match="window_size"):
            detect_yield_shift([0.95, 0.94, 0.93], window_size=bad_window)

    for bad_threshold in (-0.01, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="threshold"):
            detect_yield_shift([0.95, 0.94, 0.93, 0.92], window_size=2, threshold=bad_threshold)

    with pytest.raises(ValueError, match="yields"):
        detect_yield_shift([0.95, 0.94, float("nan"), 0.80], window_size=2, threshold=0.05)
