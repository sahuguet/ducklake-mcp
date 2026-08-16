# ducklake-mcp

A minimal MCP server backed by [DuckLake](https://ducklake.select/) (DuckDB's
lakehouse format): a SQLite catalog + Parquet data files on local disk, with
DuckDB as the query engine. Two variants, same four tools, different
topology:

- **`server.py`** — embeds DuckDB in-process and attaches the DuckLake
  catalog directly. Simplest option; this one process holds the catalog
  and object-store credentials.
- **`server_quack.py`** — a thin client over DuckDB's new
  [Quack protocol](https://duckdb.org/quack/) (beta as of DuckDB 1.5.x).
  It never sees catalog/object-store credentials at all — those live only
  on `quack_server.py`, one central DuckDB process that other processes
  (this MCP server, other MCP server replicas, anything else) connect to
  over the network instead of each embedding their own DuckLake attach.

## Run it — embedded (`server.py`)

```sh
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python seed.py     # creates catalog.sqlite + data/, a 100k-row synthetic `orders` table
python server.py   # starts the MCP server over stdio
```

## Run it — Quack client/server (`server_quack.py`)

```sh
python seed.py                                    # once, same as above
QUACK_TOKEN=dev-quack-token python quack_server.py # terminal 1: central DuckDB process
QUACK_TOKEN=dev-quack-token python server_quack.py # terminal 2: MCP server, thin Quack client
```

`quack_server.py` is the only process that touches `catalog.sqlite`/`data/`
directly; `server_quack.py` only needs `QUACK_TOKEN` and `QUACK_URI`
(defaults to `quack:127.0.0.1:9999`) to reach it. Point an MCP client at
whichever `server*.py` you're running, from this directory.

## Tools (same in both variants)

- `list_tables` / `describe_table` — schema discovery.
- `query_data` — read-only SQL (`SELECT`/`WITH` only), capped at 200 rows.
  Prefer aggregates over raw row dumps on large tables.
- `export_query` — for results too big to return inline: runs the query and
  writes the full result to Parquet under `data/exports/` (on whichever
  process owns the DuckLake attach), returning the file path instead of
  the rows.

## Why DuckLake

MCP tool responses have to fit in a model's context, but the data behind them
doesn't. DuckDB is embeddable (no separate database server), and DuckLake
adds a real catalog on top — ACID multi-writer transactions, time travel,
schema evolution — while data stays as plain Parquet on cheap storage. Swap
`DATA_PATH`/the `ATTACH` string for S3/R2 and a Postgres catalog to go from
this local sketch to something production-shaped.

## Why Quack, and when it's worth the extra process

`server.py`'s embedded approach means every MCP server process needs its own
DuckLake catalog and object-store credentials — fine for one process, awkward
once you're running several (multiple MCP server replicas, or other services
that also need the data). `quack_server.py` centralizes the DuckLake attach
in one place and serves it over DuckDB's own RPC protocol (HTTP/2, one round
trip per query, DuckDB's native serialization rather than Arrow), so
`server_quack.py` — and any other Quack client — only needs a token scoped to
reaching that one process, never the underlying storage credentials. It also
gives correct concurrent multi-writer access if several clients write at
once, which plain embedded DuckDB files don't support.

**Caveat:** Quack is beta (DuckDB 1.5.x), expected to stabilize at DuckDB
v2.0. Breaking protocol changes are possible before then — verified working
here against DuckDB 1.5.5, but treat this as a working prototype, not
something to lean on in production yet.
