# ducklake-mcp

A minimal MCP server backed by [DuckLake](https://ducklake.select/) (DuckDB's
lakehouse format): a SQLite catalog + Parquet data files on local disk, with
DuckDB as the query engine.

## Run it

```sh
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python seed.py     # creates catalog.sqlite + data/, a 100k-row synthetic `orders` table
python server.py   # starts the MCP server over stdio
```

Point any MCP client (Claude Code, Claude Desktop, etc.) at `python server.py`
in this directory.

## Tools

- `list_tables` / `describe_table` — schema discovery.
- `query_data` — read-only SQL (`SELECT`/`WITH` only), capped at 200 rows.
  Prefer aggregates over raw row dumps on large tables.
- `export_query` — for results too big to return inline: runs the query and
  writes the full result to Parquet under `data/exports/`, returning the file
  path instead of the rows.

## Why DuckLake

MCP tool responses have to fit in a model's context, but the data behind them
doesn't. DuckDB is embeddable (no separate database server), and DuckLake
adds a real catalog on top — ACID multi-writer transactions, time travel,
schema evolution — while data stays as plain Parquet on cheap storage. Swap
`DATA_PATH`/the `ATTACH` string for S3/R2 and a Postgres catalog to go from
this local sketch to something production-shaped.
