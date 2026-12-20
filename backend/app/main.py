"""Punkt wejścia FastAPI."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

import app.models
from app.about import router as about_router
from app.brokers import start_brokers_in_background, stop_brokers
from app.core.db import holder
from app.core.errors import register_error_handlers
from app.version import VERSION
from app.wiring import configure_wiring
from modules.agent import mount as mount_agent
from modules.agent import recover as recover_agent
from modules.agent import shutdown as stop_agent
from modules.agent.router import router as agent_router
from modules.appsettings.router import router as appsettings_router
from modules.appsettings.service import load_stored as load_app_settings
from modules.audit.router import router as audit_router
from modules.connectors import close_clients, start_safer, stop_safer
from modules.connectors.router import router as connectors_router
from modules.connectors.router_inbound import router as connect_router
from modules.credentials.router import router as credentials_router
from modules.events.router import router as events_router
from modules.folders.router import router as folders_router
from modules.generators.router import router as generators_router
from modules.livelog.router import router as live_router
from modules.mapping.router import router as mapping_router
from modules.mcp_server import mount as mount_mcp
from modules.mcp_server.router import router as mcp_router
from modules.objects.router import router as objects_router
from modules.openapi.router import router as openapi_router
from modules.packages.router import router as packages_router
from modules.queues.router import exchanges as exchanges_router
from modules.queues.router import router as queues_router
from modules.runtime.router import router as runtime_router
from modules.systems.router import router as systems_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    await holder.init_db()
    await load_app_settings()  # host publiczny z bazy, zanim brokery ogłoszą adresy
    await recover_agent()  # odpowiedzi przerwane poprzednim zatrzymaniem
    start_brokers_in_background()  # Kafka i AMQP; port 0 w ustawieniach = wyłączony
    start_safer()  # ponowienia komunikatów odłożonych przez łączniki
    yield
    await stop_safer()
    await stop_agent()
    await close_clients()
    await stop_brokers()


def create_app() -> FastAPI:
    configure_wiring()
    app = FastAPI(title="freerest", version=VERSION, lifespan=lifespan)
    register_error_handlers(app)

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(about_router)
    app.include_router(agent_router)
    app.include_router(appsettings_router)
    app.include_router(audit_router)
    app.include_router(folders_router)
    app.include_router(credentials_router)
    app.include_router(connectors_router)
    app.include_router(objects_router)
    app.include_router(systems_router)
    app.include_router(events_router)
    app.include_router(queues_router)
    app.include_router(exchanges_router)
    app.include_router(generators_router)
    app.include_router(live_router)
    app.include_router(openapi_router)
    app.include_router(mapping_router)
    app.include_router(packages_router)
    app.include_router(runtime_router)
    app.include_router(connect_router)
    app.include_router(mcp_router)
    mount_agent(app)
    mount_mcp(app)
    return app


app = create_app()
