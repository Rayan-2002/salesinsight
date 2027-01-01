import sqlite3

from contextlib import closing
from pathlib import Path

import pytest

from database import connection as db


# ==========================================
# TEST CONFIGURATION
# ==========================================

SCHEMA_PATH = (
    Path(__file__).resolve().parents[1]
    / "database"
    / "schema.sql"
)

INSERT_CUSTOMER = """
    INSERT INTO customers (
        first_name,
        last_name,
        email,
        city,
        country
    )
    VALUES (?, ?, ?, ?, ?)
"""

CUSTOMER = (
    "Alex",
    "Martin",
    "alex@example.com",
    "Paris",
    "France"
)

COUNT_CUSTOMERS = """
    SELECT COUNT(*) AS total
    FROM customers
"""

OPENERS = [
    db.get_connection,
    db.get_write_connection
]


# ==========================================
# FIXTURE - TEMPORARY DATABASE
# ==========================================

@pytest.fixture(autouse=True)
def test_db(tmp_path, monkeypatch):
    """Create an isolated database for each test."""

    # Create a temporary database path
    path = tmp_path / "test.db"

    # Temporarily replace the original database path
    monkeypatch.setattr(db, "DB_PATH", path)

    # Initialize the temporary database with our schema
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript(
            SCHEMA_PATH.read_text(encoding="utf-8")
        )


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def customer_count():
    """Retrieve the number of committed customers."""

    with db.get_connection() as conn:
        return conn.execute(
            COUNT_CUSTOMERS
        ).fetchone()["total"]


# ==========================================
# TEST 1 - READ CONNECTION
# ==========================================

def test_read_customers():
    """Verify that the database is accessible and empty."""

    assert customer_count() == 0


# ==========================================
# TEST 2 - FOREIGN KEY ENFORCEMENT
# ==========================================

@pytest.mark.parametrize("open_db", OPENERS)
def test_foreign_keys_enabled(open_db):
    """Verify foreign key enforcement for both connections."""

    with open_db() as conn:

        result = conn.execute(
            "PRAGMA foreign_keys"
        ).fetchone()[0]

        assert result == 1


# ==========================================
# TEST 3 - TRANSACTION INITIALIZATION
# ==========================================

def test_transaction_started():
    """Verify that a write transaction is active."""

    with db.get_write_connection() as conn:

        assert conn.in_transaction


# ==========================================
# TEST 4 - READ-ONLY PROTECTION
# ==========================================

def test_read_only_rejects_insert():
    """Verify that read-only connections reject writes."""

    with db.get_connection() as conn:

        with pytest.raises(
            sqlite3.OperationalError,
            match="readonly"
        ):
            conn.execute(INSERT_CUSTOMER, CUSTOMER)

    # Verify that no customer was inserted
    assert customer_count() == 0


# ==========================================
# TEST 5 - SUCCESSFUL COMMIT
# ==========================================

def test_commit():
    """Verify that successful transactions are committed."""

    with db.get_write_connection() as conn:

        conn.execute(INSERT_CUSTOMER, CUSTOMER)

    # Verify persistence through a new connection
    assert customer_count() == 1


# ==========================================
# TEST 6 - TRANSACTION ROLLBACK
# ==========================================

def test_rollback_on_duplicate_email():
    """Verify rollback when a unique constraint is violated."""

    with pytest.raises(
        sqlite3.IntegrityError,
        match=r"UNIQUE constraint failed: customers\.email"
    ):

        with db.get_write_connection() as conn:

            # First insertion succeeds
            conn.execute(INSERT_CUSTOMER, CUSTOMER)

            # Verify the first insertion within the transaction
            result = conn.execute(
                COUNT_CUSTOMERS
            ).fetchone()[0]

            assert result == 1

            # Second insertion violates email uniqueness
            conn.execute(INSERT_CUSTOMER, CUSTOMER)

    # Verify that the entire transaction was rolled back
    assert customer_count() == 0


# ==========================================
# TEST 7 - AUTOMATIC CONNECTION CLOSURE
# ==========================================

@pytest.mark.parametrize("open_db", OPENERS)
def test_connection_closed(open_db):
    """Verify that connections close after context exit."""

    with open_db() as conn:

        result = conn.execute("SELECT 1").fetchone()[0]

        assert result == 1

    # Attempt to reuse the closed connection
    with pytest.raises(
        sqlite3.ProgrammingError,
        match="closed"
    ):
        conn.execute("SELECT 1")


# ==========================================
# TEST 8 - MISSING DATABASE
# ==========================================

@pytest.mark.parametrize("open_db", OPENERS)
def test_missing_database(open_db, tmp_path, monkeypatch):
    """Verify that missing databases are never created."""

    # Define a nonexistent database path
    missing = tmp_path / "missing.db"

    # Replace the database path
    monkeypatch.setattr(db, "DB_PATH", missing)

    # Both read-only and read-write modes must fail
    with pytest.raises(
        sqlite3.OperationalError,
        match="unable to open database file"
    ):

        with open_db():
            pytest.fail("The connection opened a missing database")

    # Verify that SQLite did not create a new database
    assert not missing.exists()