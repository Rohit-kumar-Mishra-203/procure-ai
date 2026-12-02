from sqlalchemy import select

from procure_ai.db import SessionLocal
from procure_ai.models.db_models import Feedback

with SessionLocal() as db:
    rows = db.scalars(select(Feedback).order_by(Feedback.created_at.desc()).limit(50)).all()
    for r in rows:
        print(f"{r.created_at:%Y-%m-%d %H:%M} | {r.kind:14} | {r.item_name} | {r.supplier_link[:80]}")
    print(f"\n{len(rows)} reports shown")