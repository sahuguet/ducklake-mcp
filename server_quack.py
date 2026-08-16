"""MCP server as a thin Quack *client* -- talks to quack_server.py over the
network instead of embedding the DuckLake catalog directly. This process
never sees DuckLake catalog or object-store credentials, only QUACK_TOKEN,
which is scoped to reaching quack_server.py and nothing else.

Run `python quack_server.py` first (which itself needs `python seed.py` to
have been run once), then run this against it.
"""
import os

from mcp.server import MCPServer
import duckdb

QUACK_URI = os.environ.get("QUACK_URI", "quack:127.0.0.1:9999")
QUACK_TOKEN = os.environ.get("QUACK_TOKEN", "dev-quack-token")
LAKE_CATALOG = "lake"  # the ATTACH alias quack_server.py used server-side
MAX_ROWS = 200

mcp = MCPServer("ducklake-data-quack")

_con: duckdb.DuckDBPyConnection | None = None


def get_con() -> duckdb.DuckDBPyConnection:
    global _con
    if _con is None:
        _con = duckdb.connect()
        _con.execute("INSTALL quack")
        _con.execute("LOAD quack")
    return _con


def require_read_only(sql: str) -> None:
    if not sql.strip().lower().startswith(("select", "with")):
        raise ValueError("Only SELECT/WITH queries are allowed")


def run_remote(sql: str) -> tuple[list[tuple], list[str]]:
    """Run one statement on quack_server.py; each call is a fresh remote
    session, so every call re-selects the lake catalog first."""
    con = get_con()
    full_sql = f"USE {LAKE_CATALOG}; {sql}"
    result = con.execute(
        "SELECT * FROM quack_query(?, ?, token := ?, disable_ssl := true)",
        [QUACK_URI, full_sql, QUACK_TOKEN],
    )
    rows = result.fetchall()
    cols = [d[0] for d in result.description]
    return rows, cols


@mcp.tool()
def list_tables() -> list[str]:
    """List tables available in the DuckLake catalog."""
    rows, _ = run_remote(f"SHOW TABLES FROM {LAKE_CATALOG}")
    return [row[0] for row in rows]


@mcp.tool()
def describe_table(table: str) -> list[dict]:
    """Return column name/type/nullability for one table."""
    rows, cols = run_remote(f"DESCRIBE {LAKE_CATALOG}.{table}")
    return [dict(zip(cols, row)) for row in rows]


@mcp.tool()
def query_data(sql: str) -> dict:
    """Run a read-only SQL SELECT against the lake, via the quack server.

    Results are capped at MAX_ROWS rows -- prefer aggregates
    (COUNT/GROUP BY/etc.) over raw row dumps on large tables. For a
    full result set, use export_query instead.
    """
    require_read_only(sql)
    capped = f"SELECT * FROM ({sql}) AS _q LIMIT {MAX_ROWS + 1}"
    rows, cols = run_remote(capped)
    truncated = len(rows) > MAX_ROWS
    rows = rows[:MAX_ROWS]
    return {
        "columns": cols,
        "rows": [dict(zip(cols, row)) for row in rows],
        "truncated": truncated,
    }


@mcp.tool()
def export_query(sql: str, filename: str) -> str:
    """Run a query on the quack server and write the FULL result to Parquet
    under its data/exports/ (on the server's disk, not this process's).

    Use this instead of query_data when the result won't fit in a tool
    response -- returns a file path rather than inlining rows.
    """
    require_read_only(sql)
    copy_sql = f"COPY ({sql}) TO 'data/exports/{filename}.parquet' (FORMAT PARQUET)"
    run_remote(copy_sql)
    return f"data/exports/{filename}.parquet (on quack_server.py's host)"


if __name__ == "__main__":
    mcp.run()
