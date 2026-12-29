"""Runs against a REAL PostgreSQL. Skipped when TEST_DATABASE_URL is not set (docker compose / CI set it)."""
import os

import psycopg
import pytest

from app.repo import PostgresOrderRepo

DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(DSN is None, reason="TEST_DATABASE_URL not set")


@pytest.fixture()
def repo():
    r = PostgresOrderRepo(DSN)
    r.init_schema(attempts=15, delay=1)
    with psycopg.connect(DSN) as conn:
        conn.execute("TRUNCATE orders RESTART IDENTITY")
    return r


def test_add_get_and_list(repo):
    first = repo.add(1, "Keyboard", 24900, 2)
    second = repo.add(2, "Hub", 8900, 1)
    assert first.total_cents == 49800
    assert repo.get(first.id).product_name == "Keyboard"
    assert [o.id for o in repo.list()] == [second.id, first.id]
    assert repo.get(999) is None


def test_database_refuses_a_zero_quantity(repo):
    with pytest.raises(psycopg.errors.CheckViolation):
        repo.add(1, "Keyboard", 100, 0)


def test_ping(repo):
    repo.ping()


def test_ready_only_after_the_schema_exists_and_background_init_works():
    fresh = PostgresOrderRepo(DSN)
    with pytest.raises(RuntimeError):
        fresh.ping()  # database reachable, schema not confirmed yet
    fresh.init_schema_in_background()
    import time
    for _ in range(50):
        try:
            fresh.ping()
            break
        except RuntimeError:
            time.sleep(0.1)
    fresh.ping()


def test_many_replicas_creating_the_schema_at_the_same_time(repo):
    import threading

    with psycopg.connect(DSN) as conn:
        conn.execute("DROP TABLE orders")
    errors = []

    def start():
        try:
            PostgresOrderRepo(DSN).init_schema(attempts=1)  # a single attempt: it must not need a retry
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    threads = [threading.Thread(target=start) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert errors == []
