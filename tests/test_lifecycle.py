from system_monitor.lifecycle import (
    DashboardLifecycle,
    HEARTBEAT_TIMEOUT,
    DISCONNECT_GRACE_PERIOD,
    STARTUP_GRACE_PERIOD,
)


def test_initial_state():
    lifecycle = DashboardLifecycle(started_at=0.0)

    assert lifecycle.clients == {}
    assert lifecycle.empty_since is None
    assert lifecycle.has_connected is False


def test_startup_grace_period():
    lifecycle = DashboardLifecycle(started_at=0.0)

    assert lifecycle.should_shutdown(0.0) is False
    assert lifecycle.should_shutdown(
        STARTUP_GRACE_PERIOD - 1
    ) is False


def test_shutdown_when_no_dashboard_opens():
    lifecycle = DashboardLifecycle(started_at=0.0)

    assert lifecycle.should_shutdown(
        STARTUP_GRACE_PERIOD
    ) is True


def test_heartbeat_registers_client():
    lifecycle = DashboardLifecycle(started_at=0.0)

    lifecycle.heartbeat("tab-1", 1.0)

    assert lifecycle.clients == {"tab-1": 1.0}
    assert lifecycle.has_connected is True
    assert lifecycle.empty_since is None


def test_heartbeat_updates_existing_client():
    lifecycle = DashboardLifecycle(started_at=0.0)

    lifecycle.heartbeat("tab-1", 1.0)
    lifecycle.heartbeat("tab-1", 6.0)

    assert lifecycle.clients == {"tab-1": 6.0}


def test_active_client_prevents_shutdown():
    lifecycle = DashboardLifecycle(started_at=0.0)

    lifecycle.heartbeat("tab-1", 50.0)

    assert lifecycle.should_shutdown(100.0) is False


def test_multiple_clients():
    lifecycle = DashboardLifecycle(started_at=0.0)

    lifecycle.heartbeat("tab-1", 1.0)
    lifecycle.heartbeat("tab-2", 2.0)

    assert len(lifecycle.clients) == 2


def test_disconnect_unknown_client():
    lifecycle = DashboardLifecycle(started_at=0.0)

    lifecycle.disconnect("unknown", 1.0)

    assert lifecycle.clients == {}
    assert lifecycle.empty_since is None


def test_disconnect_one_of_multiple_clients():
    lifecycle = DashboardLifecycle(started_at=0.0)

    lifecycle.heartbeat("tab-1", 1.0)
    lifecycle.heartbeat("tab-2", 2.0)

    lifecycle.disconnect("tab-1", 3.0)

    assert lifecycle.clients == {"tab-2": 2.0}
    assert lifecycle.empty_since is None
    assert lifecycle.should_shutdown(10.0) is False


def test_disconnect_last_client():
    lifecycle = DashboardLifecycle(started_at=0.0)

    lifecycle.heartbeat("tab-1", 1.0)
    lifecycle.disconnect("tab-1", 2.0)

    assert lifecycle.clients == {}
    assert lifecycle.empty_since == 2.0


def test_disconnect_grace_period():
    lifecycle = DashboardLifecycle(started_at=0.0)

    lifecycle.heartbeat("tab-1", 1.0)
    lifecycle.disconnect("tab-1", 2.0)

    assert lifecycle.should_shutdown(
        2.0 + DISCONNECT_GRACE_PERIOD - 1
    ) is False


def test_shutdown_after_disconnect_grace_period():
    lifecycle = DashboardLifecycle(started_at=0.0)

    lifecycle.heartbeat("tab-1", 1.0)
    lifecycle.disconnect("tab-1", 2.0)

    assert lifecycle.should_shutdown(
        2.0 + DISCONNECT_GRACE_PERIOD
    ) is True


def test_refresh_prevents_shutdown():
    lifecycle = DashboardLifecycle(started_at=0.0)

    lifecycle.heartbeat("old-tab", 1.0)
    lifecycle.disconnect("old-tab", 2.0)
    lifecycle.heartbeat("new-tab", 3.0)

    assert lifecycle.empty_since is None
    assert lifecycle.should_shutdown(10.0) is False


def test_reconnecting_client_prevents_shutdown():
    lifecycle = DashboardLifecycle(started_at=0.0)

    lifecycle.heartbeat("tab-1", 1.0)
    lifecycle.disconnect("tab-1", 2.0)
    lifecycle.heartbeat("tab-1", 3.0)

    assert lifecycle.clients == {"tab-1": 3.0}
    assert lifecycle.empty_since is None
    assert lifecycle.should_shutdown(10.0) is False


def test_client_does_not_expire_early():
    lifecycle = DashboardLifecycle(started_at=0.0)

    lifecycle.heartbeat("tab-1", 1.0)

    assert lifecycle.should_shutdown(
        1.0 + HEARTBEAT_TIMEOUT - 1
    ) is False

    assert "tab-1" in lifecycle.clients


def test_expired_client_is_removed():
    lifecycle = DashboardLifecycle(started_at=0.0)

    lifecycle.heartbeat("tab-1", 1.0)

    expiry = 1.0 + HEARTBEAT_TIMEOUT

    assert lifecycle.should_shutdown(expiry) is False
    assert lifecycle.clients == {}
    assert lifecycle.empty_since == expiry


def test_shutdown_after_heartbeat_timeout():
    lifecycle = DashboardLifecycle(started_at=0.0)

    lifecycle.heartbeat("tab-1", 1.0)

    expiry = 1.0 + HEARTBEAT_TIMEOUT

    assert lifecycle.should_shutdown(expiry) is False

    assert lifecycle.should_shutdown(
        expiry + DISCONNECT_GRACE_PERIOD
    ) is True


def test_expired_client_does_not_affect_active_client():
    lifecycle = DashboardLifecycle(started_at=0.0)

    lifecycle.heartbeat("expired-tab", 1.0)
    lifecycle.heartbeat("active-tab", 50.0)

    assert lifecycle.should_shutdown(
        1.0 + HEARTBEAT_TIMEOUT
    ) is False

    assert lifecycle.clients == {"active-tab": 50.0}
    assert lifecycle.empty_since is None


def test_all_clients_expire():
    lifecycle = DashboardLifecycle(started_at=0.0)

    lifecycle.heartbeat("tab-1", 1.0)
    lifecycle.heartbeat("tab-2", 2.0)

    expiry = 2.0 + HEARTBEAT_TIMEOUT

    assert lifecycle.should_shutdown(expiry) is False
    assert lifecycle.clients == {}

    assert lifecycle.should_shutdown(
        expiry + DISCONNECT_GRACE_PERIOD
    ) is True


def test_heartbeat_during_timeout_grace_period():
    lifecycle = DashboardLifecycle(started_at=0.0)

    lifecycle.heartbeat("tab-1", 1.0)

    expiry = 1.0 + HEARTBEAT_TIMEOUT

    lifecycle.should_shutdown(expiry)
    lifecycle.heartbeat("tab-1", expiry + 1)

    assert lifecycle.empty_since is None

    assert lifecycle.should_shutdown(
        expiry + DISCONNECT_GRACE_PERIOD
    ) is False