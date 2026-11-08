import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

# Inside Docker this comes from docker-compose; locally we fall back to the exposed port 5433
DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://tracker:tracker@localhost:5433/tracker"
)
SCHEMA_FILE = Path(__file__).parent / "schema.sql"


def connect():
    # dict_row: rows come back as dicts, handy for templates and JSON export
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def init_schema():
    # Safe to run on every start: every statement uses IF NOT EXISTS
    with connect() as conn:
        conn.execute(SCHEMA_FILE.read_text())
    # leaving the "with" block commits the transaction
