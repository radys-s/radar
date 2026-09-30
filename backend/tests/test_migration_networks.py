"""Migration 0004 rewrites `zones` and touches every observation, so it is
exercised against a database that already holds data - the situation the real
upgrade happens in - rather than an empty one."""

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


def _seed_pre_networks(database: Path) -> None:
    with sqlite3.connect(database) as db:
        db.execute("INSERT INTO sources VALUES ('s1', 'src', 'Src', 'router', '2026-08-01')")
        db.execute("INSERT INTO devices VALUES ('d1', 'aa:bb:cc:dd:ee:01', NULL, '2026-08-01', '2026-08-02')")
        db.execute("INSERT INTO snapshot_batches VALUES ('b1', 's1', 'k1', '2026-08-01', '2026-08-01')")
        db.execute("INSERT INTO snapshot_batches VALUES ('b2', 's1', 'k2', '2026-08-02', '2026-08-02')")
        for batch, at in (("b1", "2026-08-01"), ("b2", "2026-08-02")):
            db.execute(
                "INSERT INTO observations (id, snapshot_batch_id, source_id, device_id, captured_at) "
                "VALUES (?, ?, 's1', 'd1', ?)",
                (f"o-{batch}", batch, at),
            )
        db.execute("INSERT INTO zones VALUES ('z1', 'Pracovna', 0, 0, 0.5, 1, '2026-08-01')")


def _rows(database: Path, sql: str) -> list[tuple]:
    with sqlite3.connect(database) as db:
        return db.execute(sql).fetchall()


def test_existing_data_moves_to_one_legacy_network(migrate) -> None:
    database, run = migrate
    run("upgrade", "0003_probe_metrics")
    _seed_pre_networks(database)

    run("upgrade", "head")

    networks = _rows(database, "SELECT id, gateway_mac, trusted, name FROM networks")
    assert len(networks) == 1
    legacy_id, gateway, trusted, _name = networks[0]
    assert gateway is None, "the gateway is unknown until the user binds it"
    assert trusted == 1

    assert _rows(database, "SELECT DISTINCT network_id FROM observations") == [(legacy_id,)]
    assert _rows(database, "SELECT COUNT(*) FROM observations") == [(2,)]
    assert _rows(database, "SELECT name, network_id FROM zones") == [("Pracovna", legacy_id)]


def test_fresh_database_gets_no_invented_network(migrate) -> None:
    database, run = migrate
    run("upgrade", "head")
    assert _rows(database, "SELECT COUNT(*) FROM networks") == [(0,)]


def test_zone_names_are_unique_per_network_not_globally(migrate) -> None:
    database, run = migrate
    run("upgrade", "head")
    with sqlite3.connect(database) as db:
        for network in ("n1", "n2"):
            db.execute(
                "INSERT INTO networks (id, name, trusted, first_seen_at, last_seen_at) "
                "VALUES (?, ?, 1, '2026-09-01', '2026-09-01')",
                (network, network),
            )
        db.execute("INSERT INTO zones VALUES ('z1', 'n1', 'Kuchyně', 0, 0, 0.5, 1, '2026-09-01')")
        db.execute("INSERT INTO zones VALUES ('z2', 'n2', 'Kuchyně', 0, 0, 0.5, 1, '2026-09-01')")
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO zones VALUES ('z3', 'n1', 'Kuchyně', 0, 0, 0.5, 1, '2026-09-01')")


def test_downgrade_and_upgrade_again_keeps_the_data(migrate) -> None:
    database, run = migrate
    run("upgrade", "0003_probe_metrics")
    _seed_pre_networks(database)
    run("upgrade", "head")

    run("downgrade", "0003_probe_metrics")
    assert _rows(database, "SELECT COUNT(*) FROM observations") == [(2,)]
    assert _rows(database, "SELECT name FROM zones") == [("Pracovna",)]
    columns = [row[1] for row in _rows(database, "PRAGMA table_info(observations)")]
    assert "network_id" not in columns

    run("upgrade", "head")
    assert _rows(database, "SELECT COUNT(*) FROM observations WHERE network_id IS NOT NULL") == [(2,)]


def test_downgrade_refuses_when_it_would_lose_a_zone(migrate) -> None:
    database, run = migrate
    run("upgrade", "head")
    with sqlite3.connect(database) as db:
        for network in ("n1", "n2"):
            db.execute(
                "INSERT INTO networks (id, name, trusted, first_seen_at, last_seen_at) "
                "VALUES (?, ?, 1, '2026-09-01', '2026-09-01')",
                (network, network),
            )
            db.execute(
                "INSERT INTO zones VALUES (?, ?, 'Kuchyně', 0, 0, 0.5, 1, '2026-09-01')",
                (f"z-{network}", network),
            )
    with pytest.raises(RuntimeError, match="more than one network"):
        run("downgrade", "0003_probe_metrics")
