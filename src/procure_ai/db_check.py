from sqlalchemy import text

from procure_ai.config import settings
from procure_ai.db import engine

# print host only, never the password
host = settings.database_url.split("@")[-1]
print(f"Connecting to: {host}")

try:
    with engine.connect() as conn:
        print("Connected. Postgres says:", conn.execute(text("select version()")).scalar())
except Exception as e:  # noqa: BLE001 - a diagnostic script reports any failure
    print("FAILED:", e)