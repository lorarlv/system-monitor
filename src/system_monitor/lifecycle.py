from dataclasses import dataclass, field

HEARTBEAT_TIMEOUT = 60.0
DISCONNECT_GRACE_PERIOD = 5.0
STARTUP_GRACE_PERIOD = 60.0


@dataclass
class DashboardLifecycle:
    started_at: float

    clients: dict[str, float] = field(
        default_factory=dict
    )

    empty_since: float | None = None

    has_connected: bool = False

    def heartbeat(
        self,
        client_id: str,
        now: float,
    ) -> None:
        self.clients[client_id] = now
        self.has_connected = True
        self.empty_since = None

    def disconnect(
        self,
        client_id: str,
        now: float,
    ) -> None:
        if client_id not in self.clients:
            return

        self.clients.pop(client_id)

        if not self.clients:
            self.empty_since = now

    def should_shutdown(
        self,
        now: float,
    ) -> bool:
        expired_clients = [
            client_id
            for client_id, last_seen in self.clients.items()
            if now - last_seen >= HEARTBEAT_TIMEOUT
        ]

        for client_id in expired_clients:
            self.clients.pop(client_id)

        if self.clients:
            self.empty_since = None
            return False

        if not self.has_connected:
            return (
                now - self.started_at
                >= STARTUP_GRACE_PERIOD
            )

        if self.empty_since is None:
            self.empty_since = now

        return (
            now - self.empty_since
            >= DISCONNECT_GRACE_PERIOD
        )