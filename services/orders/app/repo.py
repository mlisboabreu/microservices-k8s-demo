"""Where orders are stored. PostgresOrderRepo is the real one; InMemoryOrderRepo is used by unit tests."""
import threading
import time
from datetime import datetime, timezone
from typing import Protocol

import psycopg
from psycopg.rows import dict_row

from app.models import Order


class OrderRepo(Protocol):
    def add(self, product_id: int, product_name: str, unit_price_cents: int, quantity: int) -> Order: ...
    def get(self, order_id: int) -> Order | None: ...
    def list(self) -> list[Order]: ...
    def ping(self) -> None: ...


class InMemoryOrderRepo:
    def __init__(self) -> None:
        self._orders: list[Order] = []

    def add(self, product_id, product_name, unit_price_cents, quantity):
        order = Order(
            id=len(self._orders) + 1, product_id=product_id, product_name=product_name,
            unit_price_cents=unit_price_cents, quantity=quantity,
            total_cents=unit_price_cents * quantity, created_at=datetime.now(timezone.utc),
        )
        self._orders.append(order)
        return order

    def get(self, order_id):
        return next((o for o in self._orders if o.id == order_id), None)

    def list(self):
        return list(reversed(self._orders))

    def ping(self):
        return None


SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    id               SERIAL PRIMARY KEY,
    product_id       INTEGER NOT NULL,
    product_name     TEXT NOT NULL,
    unit_price_cents INTEGER NOT NULL,
    quantity         INTEGER NOT NULL CHECK (quantity > 0),
    total_cents      INTEGER NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


class PostgresOrderRepo:
    """One short connection per call: simple, and fine for a demo (a pool would be the next step)."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self.schema_ready = False

    def _connect(self):
        return psycopg.connect(self._dsn, row_factory=dict_row, connect_timeout=3)

    def init_schema(self, attempts: int | None = 30, delay: float = 2.0) -> None:
        """Creates the table, retrying while PostgreSQL is starting. attempts=None retries forever."""
        attempt = 0
        while True:
            try:
                with self._connect() as conn:
                    # Several replicas start at the same time: without this lock two of them can run
                    # CREATE TABLE IF NOT EXISTS together and one fails with a duplicate-key error.
                    conn.execute("SELECT pg_advisory_xact_lock(727001)")
                    conn.execute(SCHEMA)
                self.schema_ready = True
                return
            except psycopg.Error:
                attempt += 1
                if attempts is not None and attempt >= attempts:
                    raise
                time.sleep(delay)

    def init_schema_in_background(self) -> None:
        """The web server starts at once; /ready stays 503 until the schema exists."""
        threading.Thread(target=self.init_schema, kwargs={"attempts": None}, daemon=True).start()

    def add(self, product_id, product_name, unit_price_cents, quantity):
        with self._connect() as conn:
            row = conn.execute(
                """INSERT INTO orders (product_id, product_name, unit_price_cents, quantity, total_cents)
                   VALUES (%s, %s, %s, %s, %s) RETURNING *""",
                (product_id, product_name, unit_price_cents, quantity, unit_price_cents * quantity),
            ).fetchone()
        return Order(**row)

    def get(self, order_id):
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM orders WHERE id = %s", (order_id,)).fetchone()
        return Order(**row) if row else None

    def list(self):
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 100").fetchall()
        return [Order(**r) for r in rows]

    def ping(self):
        with self._connect() as conn:
            conn.execute("SELECT 1")
        if not self.schema_ready:
            raise RuntimeError("schema not created yet")
