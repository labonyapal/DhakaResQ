"""FastAPI application entry point.

    uvicorn app.main:app --reload --port 8000      (OpenAPI docs at /docs)
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import adversarial, allocation, inventory, routing, scenarios
from app.config import settings
from app.database.init_db import init_db
from app.routing.graph import get_graph

logging.basicConfig(level=settings.log_level,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    get_graph()  # load the OSM network once at startup
    init_db()
    yield


app = FastAPI(
    title="Dhaka Emergency Response Coordination – CSP Simulator",
    description=("Academic simulation / decision-support prototype. NOT a live dispatch "
                 "service; all incidents, unit counts and road conditions are SIMULATED. "
                 "Road network © OpenStreetMap contributors (ODbL). Assignment 2 (CSP "
                 "allocation) is the default; Assignment 3 (adversarial routing: Minimax, "
                 "Alpha-Beta, MCTS) is an optional mode under /api/a3."),
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False,
                   allow_methods=["*"], allow_headers=["*"])

for r in (scenarios.router, inventory.router, routing.router, allocation.router):
    app.include_router(r, prefix="/api")

# Assignment 3 (optional mode): separate router under /api/a3. Nothing of it is loaded at
# startup - its graphs and table are created on first use - so Assignment 2 is unaffected.
app.include_router(adversarial.router, prefix="/api")


@app.get("/api/health", tags=["meta"])
def health():
    g = get_graph()
    return {"status": "ok", "graph_vertices": g.n_nodes, "graph_edges": g.n_edges,
            "simulated": True}
