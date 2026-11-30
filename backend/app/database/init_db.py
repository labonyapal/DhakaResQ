"""Create the schema and seed resource bases (idempotent).

    python -m app.database.init_db
"""

from __future__ import annotations

import json
import logging

from sqlalchemy import select

from app.config import settings
from app.database import session as dbs
from app.models import entities  # noqa: F401  (register tables)
from app.models.entities import ResourceBase
from app.routing.graph import get_graph

log = logging.getLogger(__name__)


def init_db() -> None:
    dbs.Base.metadata.create_all(bind=dbs.engine)
    with dbs.SessionLocal() as db:
        if db.scalar(select(ResourceBase.id).limit(1)) is not None:
            return
        g = get_graph()
        with open(settings.data_dir / "seed_data" / "bases.json", encoding="utf-8") as fh:
            bases = json.load(fh)["bases"]
        for b in bases:
            db.add(ResourceBase(id=b["id"], kind=b["kind"], name=b["name"], lat=b["lat"],
                                lon=b["lon"], node_id=g.nearest_node(b["lat"], b["lon"]),
                                source=b["source"], osm_ref=b.get("osm_ref")))
        db.commit()
        log.info("Seeded %d resource bases", len(bases))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    init_db()
    print("Database initialised:", dbs.engine.url.render_as_string(hide_password=True))
