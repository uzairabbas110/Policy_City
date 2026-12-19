"""FastAPI entry point (Member 4).

Run from the PROJECT ROOT:

    uvicorn backend.main:app --reload --port 8000
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend import config
from backend.api_routes import router
from backend.simulation import CitySimulation, SimulationError

logger = logging.getLogger("policy_city")


def create_app(dataset_path: Optional[Path] = None, results_dir: Optional[Path] = None) -> FastAPI:
    simulation = CitySimulation(dataset_path or config.DATASET_PATH)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            simulation.load()
        except SimulationError as exc:
            # The server still starts; /api/health explains what is missing.
            logger.warning("Dataset not loaded at startup: %s", exc)
        yield

    app = FastAPI(title=config.API_TITLE, version=config.API_VERSION, lifespan=lifespan)
    app.state.simulation = simulation
    app.state.results_dir = Path(results_dir or config.RESULTS_DIR)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.CORS_ORIGINS,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(SimulationError)
    async def simulation_error_handler(_: Request, exc: SimulationError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        # FastAPI's default handler echoes the offending input back.  A JSON body such as
        # {"new_fare": NaN} then crashes the server while it serialises the error (HTTP 500
        # instead of 422), so only loc / msg / type are returned.
        errors = [
            {"loc": list(e.get("loc", [])), "msg": str(e.get("msg", "")), "type": str(e.get("type", ""))}
            for e in exc.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": errors})

    @app.get("/", include_in_schema=False)
    def root() -> dict[str, str]:
        return {"name": config.API_TITLE, "version": config.API_VERSION, "docs": "/docs", "health": "/api/health"}

    app.include_router(router)
    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=False)
