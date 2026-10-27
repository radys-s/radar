"""Migration 0007 adds `devices.merged_into_id`; existing devices stay unmerged."""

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


def test_upgrade_adds_column_and_downgrade_removes_it(migrate) -> None:
    database, run = migrate
    run("upgrade", "0006_wifi_scan")
    assert "merged_into_id" not in _columns(database, "devices")

    run("upgrade", "head")
    assert "merged_into_id" in _columns(database, "devices")

    run("downgrade", "0006_wifi_scan")
    assert "merged_into_id" not in _columns(database, "devices")
