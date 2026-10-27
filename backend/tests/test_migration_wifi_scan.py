"""Migration 0006 adds a column to a populated `networks` table, so it runs
against existing rows: they must come out as ordinary LANs."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from app.core.config import get_settings

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
def migrate(tmp_path, monkeypatch):
    database = tmp_path / "migrate.db"
    monkeypatch.setenv("WIFI_DATABASE_URL", f"sqlite+aiosqlite:///{database.as_posix()}")
    get_settings.cache_clear()
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))

    def run(direction: str, revision: str) -> None:
        getattr(command, direction)(config, revision)

    yield database, run
    get_settings.cache_clear()


def _columns(database: Path, table: str) -> list[str]:
    with sqlite3.connect(database) as db:
        return [row[1] for row in db.execute(f"PRAGMA table_info({table})")]


def test_existing_networks_become_lan_and_scan_columns_exist(migrate) -> None:
    database, run = migrate
    run("upgrade", "0005_probe_nodes")
    with sqlite3.connect(database) as db:
        db.execute(
            "INSERT INTO networks (id, name, trusted, first_seen_at, last_seen_at) "
            "VALUES ('n1', 'Doma', 1, '2026-09-01', '2026-09-01')"
        )

    run("upgrade", "head")

    with sqlite3.connect(database) as db:
        assert db.execute("SELECT scope FROM networks").fetchall() == [("lan",)]
    assert "wifi_scan" in _columns(database, "observations")
    assert "wifi_scan" in _columns(database, "calibration_samples")


def test_downgrade_removes_the_columns_and_keeps_networks(migrate) -> None:
    database, run = migrate
    run("upgrade", "head")
    with sqlite3.connect(database) as db:
        db.execute(
            "INSERT INTO networks (id, name, trusted, scope, first_seen_at, last_seen_at) "
            "VALUES ('n1', 'eduroam', 1, 'own_device', '2026-09-01', '2026-09-01')"
        )

    run("downgrade", "0005_probe_nodes")

    assert "scope" not in _columns(database, "networks")
    assert "wifi_scan" not in _columns(database, "observations")
    assert "wifi_scan" not in _columns(database, "calibration_samples")
    with sqlite3.connect(database) as db:
        assert db.execute("SELECT name FROM networks").fetchall() == [("eduroam",)]
