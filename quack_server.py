"""Central DuckDB process: holds the real DuckLake attach, serves it to
Quack clients over the network. Run `python seed.py` once first.

The only process that needs DuckLake catalog / object-store credentials.
MCP server processes (see server_quack.py) never see them -- they just
connect as thin Quack clients.
"""
import os
import time
from pathlib import Path

import duckdb

CATALOG_PATH = "catalog.sqlite"
DATA_PATH = "data/"
BIND = os.environ.get("QUACK_BIND", "127.0.0.1:9999")
TOKEN = os.environ.get("QUACK_TOKEN", "dev-quack-token")

con = duckdb.connect()
con.execute("INSTALL ducklake")
con.execute("INSTALL sqlite")
con.execute("INSTALL quack")
con.execute("LOAD quack")
con.execute(f"ATTACH 'ducklake:sqlite:{CATALOG_PATH}' AS lake (DATA_PATH '{DATA_PATH}')")
con.execute("USE lake")
Path(DATA_PATH, "exports").mkdir(parents=True, exist_ok=True)

result = con.execute(
    f"""
    SELECT * FROM quack_serve(
        'quack:{BIND}',
        disable_ssl := true,
        allow_other_hostname := true,
        token := '{TOKEN}'
    )
    """
).fetchall()
print(f"quack server listening: {result}")
print("Ctrl-C to stop")

try:
    while True:
        time.sleep(3600)
except KeyboardInterrupt:
    pass
