
import pytest

from system_monitor.alerts import (
    AlertState,
    update_alert,
    CPU_THRESHOLD,
    RAM_THRESHOLD,
    DISK_THRESHOLD,
    REQUIRED_SAMPLES,
)


def test_initial_alert_state():
    state = AlertState()

    assert state.consecutive_high == 0
    assert state.active is False


def test_value_below_threshold():
    state = AlertState()

    result = update_alert(50.0, CPU_THRESHOLD, state)

    assert result is False
    assert state.active is False
    assert state.consecutive_high == 0


def test_value_at_threshold():
    state = AlertState()

    result = update_alert(CPU_THRESHOLD, CPU_THRESHOLD, state)

    assert result is False
    assert state.consecutive_high == 1


def test_single_threshold_violation():
    state = AlertState()

    result = update_alert(95.0, CPU_THRESHOLD, state)

    assert result is False
    assert state.active is False
    assert state.consecutive_high == 1


def test_alert_requires_consecutive_violations():
    state = AlertState()

    for _ in range(REQUIRED_SAMPLES - 1):
        result = update_alert(95.0, CPU_THRESHOLD, state)

        assert result is False

    result = update_alert(95.0, CPU_THRESHOLD, state)

    assert result is True
    assert state.active is True
    assert state.consecutive_high == REQUIRED_SAMPLES


def test_alert_remains_active():
    state = AlertState()

    for _ in range(REQUIRED_SAMPLES):
        update_alert(95.0, CPU_THRESHOLD, state)

    result = update_alert(95.0, CPU_THRESHOLD, state)

    assert result is True
    assert state.active is True
    assert state.consecutive_high == REQUIRED_SAMPLES + 1


def test_alert_recovery():
    state = AlertState()

    for _ in range(REQUIRED_SAMPLES):
        update_alert(95.0, CPU_THRESHOLD, state)

    assert state.active is True

    result = update_alert(50.0, CPU_THRESHOLD, state)

    assert result is False
    assert state.active is False
    assert state.consecutive_high == 0


def test_interrupted_violation_sequence():
    state = AlertState()

    for _ in range(REQUIRED_SAMPLES - 1):
        update_alert(95.0, CPU_THRESHOLD, state)

    update_alert(50.0, CPU_THRESHOLD, state)

    assert state.consecutive_high == 0

    result = update_alert(95.0, CPU_THRESHOLD, state)

    assert result is False
    assert state.consecutive_high == 1


def test_alert_can_reactivate_after_recovery():
    state = AlertState()

    for _ in range(REQUIRED_SAMPLES):
        update_alert(95.0, CPU_THRESHOLD, state)

    assert state.active is True

    update_alert(50.0, CPU_THRESHOLD, state)

    assert state.active is False

    for _ in range(REQUIRED_SAMPLES):
        update_alert(95.0, CPU_THRESHOLD, state)

    assert state.active is True


def test_alert_states_are_independent():
    cpu_state = AlertState()
    ram_state = AlertState()

    for _ in range(REQUIRED_SAMPLES):
        update_alert(95.0, CPU_THRESHOLD, cpu_state)
        update_alert(50.0, RAM_THRESHOLD, ram_state)

    assert cpu_state.active is True
    assert ram_state.active is False
    assert ram_state.consecutive_high == 0


@pytest.mark.parametrize(
    "threshold",
    [
        CPU_THRESHOLD,
        RAM_THRESHOLD,
        DISK_THRESHOLD,
    ],
)
def test_alert_activation_for_each_threshold(threshold):
    state = AlertState()

    for _ in range(REQUIRED_SAMPLES):
        result = update_alert(threshold, threshold, state)

    assert result is True
    assert state.active is True
