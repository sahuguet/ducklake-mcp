"""One-off: create a DuckLake catalog + a synthetic table to query."""
import duckdb

con = duckdb.connect()
con.execute("INSTALL ducklake")
con.execute("INSTALL sqlite")
con.execute("ATTACH 'ducklake:sqlite:catalog.sqlite' AS lake (DATA_PATH 'data/')")
con.execute("USE lake")

con.execute("""
    CREATE OR REPLACE TABLE orders AS
    SELECT
        i AS order_id,
        (i % 50) AS customer_id,
        round(random() * 500, 2) AS amount,
        DATE '2025-01-01' + INTERVAL (i % 365) DAY AS order_date
    FROM range(1, 100001) t(i)
""")

count = con.execute("SELECT count(*) FROM orders").fetchone()[0]
print(f"orders table ready: {count} rows in catalog.sqlite / data/")
