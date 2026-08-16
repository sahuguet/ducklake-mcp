"""Minimal MCP server backed by a DuckLake catalog.

Run `python seed.py` once first to create catalog.sqlite / data/.
Then: `python server.py` (stdio transport) or wire it into a client's MCP config.
"""
from pathlib import Path

from mcp.server import MCPServer
import duckdb

CATALOG_PATH = "catalog.sqlite"
DATA_PATH = "data/"
MAX_ROWS = 200

mcp = MCPServer("ducklake-data")

_con: duckdb.DuckDBPyConnection | None = None


def get_con() -> duckdb.DuckDBPyConnection:
    global _con
    if _con is None:
        _con = duckdb.connect()
        _con.execute("INSTALL ducklake")
        _con.execute("INSTALL sqlite")
        _con.execute(f"ATTACH 'ducklake:sqlite:{CATALOG_PATH}' AS lake (DATA_PATH '{DATA_PATH}')")
        _con.execute("USE lake")
    return _con


def require_read_only(sql: str) -> None:
    if not sql.strip().lower().startswith(("select", "with")):
        raise ValueError("Only SELECT/WITH queries are allowed")


def quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


@mcp.tool()
def list_tables() -> list[str]:
    """List tables available in the DuckLake catalog."""
    con = get_con()
    return [row[0] for row in con.execute("SHOW TABLES").fetchall()]


@mcp.tool()
def describe_table(table: str) -> list[dict]:
    """Return column name/type/nullability for one table."""
    con = get_con()
    rows = con.execute(f"DESCRIBE {quote_ident(table)}").fetchall()
    cols = [d[0] for d in con.description]
    return [dict(zip(cols, row)) for row in rows]


@mcp.tool()
def query_data(sql: str) -> dict:
    """Run a read-only SQL SELECT against the lake.

    Results are capped at MAX_ROWS rows -- prefer aggregates
    (COUNT/GROUP BY/etc.) over raw row dumps on large tables. For a
    full result set, use export_query instead.
    """
    require_read_only(sql)
    con = get_con()
    capped = f"SELECT * FROM ({sql}) AS _q LIMIT {MAX_ROWS + 1}"
    rows = con.execute(capped).fetchall()
    cols = [d[0] for d in con.description]
    truncated = len(rows) > MAX_ROWS
    rows = rows[:MAX_ROWS]
    return {
        "columns": cols,
        "rows": [dict(zip(cols, row)) for row in rows],
        "truncated": truncated,
    }


@mcp.tool()
def export_query(sql: str, filename: str) -> str:
    """Run a query and write the FULL result to Parquet under data/exports/.

    Use this instead of query_data when the result won't fit in a
    tool response -- returns a file path rather than inlining rows.
    """
    require_read_only(sql)
    con = get_con()
    export_dir = Path(DATA_PATH) / "exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    out_path = str(export_dir / f"{filename}.parquet")
    con.execute(f"COPY ({sql}) TO '{out_path}' (FORMAT PARQUET)")
    return out_path


if __name__ == "__main__":
    mcp.run()
