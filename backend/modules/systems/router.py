"""API systemów, usług i endpointów."""

from typing import Any

from fastapi import APIRouter, Depends, Request, Response

from app.brokers import restart_brokers
from app.core.db import get_session
from modules.identity import current_user
from modules.systems import access as acc
from modules.systems import contract
from modules.systems import endpoints as eps
from modules.systems import service as svc

router = APIRouter(prefix="/api", tags=["systems"])


@router.get("/brokers")
async def get_brokers(request: Request, user=Depends(current_user)) -> dict[str, Any]:
    """Adresy wbudowanych serwerów freerest (bootstrap tematów, AMQP URL) i publiczne API — dane do wklejenia
    w klienta testowanej aplikacji. Globalne: wspólne dla wszystkich tematów i kolejek (także tych bez systemu)."""
    return {
        **acc.brokers(),
        "api_base": acc.public_base(str(request.base_url).rstrip("/")),
    }


@router.post("/brokers/restart")
async def post_brokers_restart(request: Request, user=Depends(current_user)) -> dict[str, Any]:
    """Restart wbudowanych serwerów (np. po „port zajęty”) — zwraca nowy status jak `GET /brokers`."""
    await restart_brokers()
    return await get_brokers(request, user)


@router.get("/systems")
async def list_systems(session=Depends(get_session), user=Depends(current_user)):
    summary = await acc.systems_summary(session)
    return [{**s.public(), "summary": summary.get(s.slug)} for s in await svc.list_systems(session)]


@router.post("/systems")
async def create_system(
    body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    system = await svc.create_system(
        session,
        user.id,
        body.get("name", ""),
        body.get("description", ""),
        folder=str(body.get("folder", "")),
    )
    return system.public()


@router.get("/systems/{system_ref}/access")
async def get_system_access(
    request: Request, system_ref: str, session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    """Kontrakt systemu: co wystawia freerest (REST, SOAP, tematy, kolejki) z pełnymi adresami."""
    return {
        **await acc.system_access(session, system_ref),
        "api_base": acc.public_base(str(request.base_url).rstrip("/")),
    }


@router.get("/systems/{system_ref}/openapi.json")
async def get_system_openapi(
    request: Request, system_ref: str, session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    """Usługi REST systemu jako OpenAPI 3.0 (do importu w testowanej aplikacji)."""
    base = acc.public_base(str(request.base_url).rstrip("/"))
    return await contract.openapi_document(session, system_ref, base)


@router.get("/systems/{system_ref}/services/{service_slug}/wsdl")
async def get_service_wsdl(
    request: Request,
    system_ref: str,
    service_slug: str,
    session=Depends(get_session),
    user=Depends(current_user),
) -> Response:
    """Usługa SOAP systemu jako WSDL 1.1 (document/literal)."""
    base = acc.public_base(str(request.base_url).rstrip("/"))
    text = await contract.wsdl_document(session, system_ref, service_slug, base)
    return Response(text, media_type="text/xml; charset=utf-8")


@router.post("/systems/{system_slug}/objects")
async def attach_object(
    system_slug: str,
    body: dict[str, Any],
    session=Depends(get_session),
    user=Depends(current_user),
) -> dict[str, Any]:
    return await svc.attach_object(
        session,
        system_slug,
        str(body.get("key", "")),
        dead_letter=bool(body.get("dead_letter", True)),
    )


@router.delete("/systems/{system_slug}/objects/{object_key}")
async def detach_object(
    system_slug: str, object_key: str, session=Depends(get_session), user=Depends(current_user)
):
    await svc.detach_object(session, system_slug, object_key)
    return {"ok": True}


@router.get("/systems/{system_ref}")
async def get_system(
    system_ref: str, session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    return (await svc.get_system(session, system_ref)).public()


@router.put("/systems/{system_id}")
async def update_system(
    system_id: str, body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    return (await svc.update_system(session, system_id, body)).public()


@router.delete("/systems/{system_id}")
async def delete_system(system_id: str, session=Depends(get_session), user=Depends(current_user)):
    await svc.delete_system(session, system_id)
    return {"ok": True}


@router.get("/systems/{system_slug}/services")
async def list_services(system_slug: str, session=Depends(get_session), user=Depends(current_user)):
    system = await svc.get_system_by_slug(session, system_slug)
    return [s.public() for s in await svc.list_services(session, system.id)]


@router.post("/systems/{system_slug}/services")
async def create_service(
    system_slug: str, body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    return (await svc.create_service(session, user.id, system_slug, body)).public()


@router.put("/services/{service_id}")
async def update_service(
    service_id: str, body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    return (await svc.update_service(session, service_id, body)).public()


@router.delete("/services/{service_id}")
async def delete_service(service_id: str, session=Depends(get_session), user=Depends(current_user)):
    await svc.delete_service(session, service_id)
    return {"ok": True}


@router.get("/services/{service_id}/endpoints")
async def list_endpoints(service_id: str, session=Depends(get_session), user=Depends(current_user)):
    return [e.public() for e in await eps.list_endpoints(session, service_id)]


@router.post("/services/{service_id}/endpoints")
async def create_endpoint(
    service_id: str, body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    return (await eps.create_endpoint(session, user.id, service_id, body)).public()


@router.get("/endpoints/{endpoint_id}")
async def get_endpoint(endpoint_id: str, session=Depends(get_session), user=Depends(current_user)):
    return (await eps.get_endpoint(session, endpoint_id)).public()


@router.put("/endpoints/{endpoint_id}")
async def update_endpoint(
    endpoint_id: str, body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    return (await eps.update_endpoint(session, endpoint_id, body)).public()


@router.delete("/endpoints/{endpoint_id}")
async def delete_endpoint(
    endpoint_id: str, session=Depends(get_session), user=Depends(current_user)
):
    await eps.delete_endpoint(session, endpoint_id)
    return {"ok": True}


@router.put("/services/{service_id}/fault")
async def set_service_fault(
    service_id: str, body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    """W5: tryb awarii usługi (także wygenerowanej): ok|unavailable|timeout|reset|slow|error."""
    return (await eps.set_service_fault(session, service_id, body)).public()


@router.put("/endpoints/{endpoint_id}/fault")
async def set_endpoint_fault(
    endpoint_id: str, body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    """W5: tryb awarii pojedynczego endpointu; `{"mode": "ok"}` przywraca działanie."""
    return (await eps.set_endpoint_fault(session, endpoint_id, body)).public()
