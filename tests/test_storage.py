import sqlite3
from contextlib import closing
from datetime import datetime, timedelta

import pytest

from system_monitor import storage


def test_init_storage_creates_database(temp_db):
    assert temp_db.exists()
    assert temp_db.is_file()


def test_init_storage_creates_table_and_index(temp_db):
    with closing(sqlite3.connect(temp_db)) as connection:
        objects = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type IN ('table', 'index')
            """
        ).fetchall()

    names = {row[0] for row in objects}

    assert "metrics" in names
    assert "idx_metrics_timestamp" in names


def test_init_storage_preserves_existing_data(
    temp_db, make_metrics
):
    metrics = make_metrics()

    storage.save_metrics(metrics)
    storage.init_storage()

    assert storage.get_recent_metrics() == [metrics]


def test_save_and_retrieve_metrics(temp_db, make_metrics):
    metrics = make_metrics()

    storage.save_metrics(metrics)

    result = storage.get_recent_metrics()

    assert len(result) == 1
    assert result[0] == metrics


def test_save_metrics_with_missing_hardware_data(
    temp_db, make_metrics
):
    metrics = make_metrics(
        cpu_temperature=None,
        gpu_usage=None,
        gpu_temperature=None,
        gpu_memory_used=None,
        gpu_memory_total=None,
    )

    storage.save_metrics(metrics)

    result = storage.get_recent_metrics()

    assert result == [metrics]


def test_recent_metrics_are_in_chronological_order(
    temp_db, make_metrics
):
    now = datetime.now()

    oldest = make_metrics(
        timestamp=now - timedelta(minutes=3)
    )
    middle = make_metrics(
        timestamp=now - timedelta(minutes=2)
    )
    newest = make_metrics(timestamp=now)

    # Deliberately insert records out of order.
    storage.save_metrics(newest)
    storage.save_metrics(oldest)
    storage.save_metrics(middle)

    result = storage.get_recent_metrics()

    assert result == [oldest, middle, newest]


def test_recent_metrics_respects_limit(temp_db, make_metrics):
    now = datetime.now()

    records = [
        make_metrics(
            timestamp=now - timedelta(minutes=5 - i),
            cpu=float(i),
        )
        for i in range(5)
    ]

    for metrics in records:
        storage.save_metrics(metrics)

    result = storage.get_recent_metrics(limit=2)

    assert len(result) == 2
    assert result == records[-2:]


def test_recent_metrics_empty_database(temp_db):
    assert storage.get_recent_metrics() == []


def test_metrics_since_filters_old_records(
    temp_db, make_metrics
):
    now = datetime.now()

    old = make_metrics(
        timestamp=now - timedelta(minutes=10)
    )
    recent = make_metrics(
        timestamp=now - timedelta(minutes=2)
    )
    newest = make_metrics(timestamp=now)

    storage.save_metrics(old)
    storage.save_metrics(newest)
    storage.save_metrics(recent)

    result = storage.get_metrics_since(minutes=5)

    assert result == [recent, newest]


def test_metrics_since_empty_database(temp_db):
    assert storage.get_metrics_since() == []


def test_history_summary_calculates_averages(
    temp_db, make_metrics
):
    storage.save_metrics(
        make_metrics(
            cpu=20.0,
            cpu_temperature=40.0,
            memory=50.0,
            disk=60.0,
        )
    )

    storage.save_metrics(
        make_metrics(
            cpu=60.0,
            cpu_temperature=60.0,
            memory=70.0,
            disk=80.0,
        )
    )

    result = storage.get_history_summary()

    assert result == pytest.approx({
        "avg_cpu": 40.0,
        "avg_cpu_temperature": 50.0,
        "avg_memory": 60.0,
        "avg_disk": 70.0,
    })


def test_history_summary_empty_database(temp_db):
    assert storage.get_history_summary() == {
        "avg_cpu": 0.0,
        "avg_cpu_temperature": 0.0,
        "avg_memory": 0.0,
        "avg_disk": 0.0,
    }


def test_history_summary_ignores_missing_temperatures(
    temp_db, make_metrics
):
    storage.save_metrics(
        make_metrics(cpu_temperature=None)
    )

    storage.save_metrics(
        make_metrics(cpu_temperature=60.0)
    )

    result = storage.get_history_summary()

    assert result["avg_cpu_temperature"] == 60.0


def test_history_summary_all_temperatures_missing(
    temp_db, make_metrics
):
    storage.save_metrics(
        make_metrics(cpu_temperature=None)
    )

    result = storage.get_history_summary()

    assert result["avg_cpu_temperature"] == 0.0


def test_trim_history_removes_expired_records(
    temp_db, make_metrics
):
    now = datetime.now()

    expired = make_metrics(
        timestamp=now - timedelta(hours=25)
    )
    retained = make_metrics(
        timestamp=now - timedelta(hours=2)
    )

    storage.save_metrics(expired)
    storage.save_metrics(retained)

    storage.trim_history(hours=24)

    result = storage.get_recent_metrics()

    assert result == [retained]


def test_trim_history_empty_database(temp_db):
    storage.trim_history()

    assert storage.get_recent_metrics() == []
