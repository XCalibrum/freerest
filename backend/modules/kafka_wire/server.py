"""Serwer protokołu Kafki: ramki (i32 długość), nagłówek żądania v1/v2, odpowiedzi v0/v1, kolejność
odpowiedzi na połączeniu jak w brokerze (jedno żądanie naraz). Uruchamiany w `lifespan` aplikacji."""

import asyncio
import contextlib
import logging
import struct
from typing import Any

from app.core.brokerlog import note
from modules.kafka_wire import handlers, trace
from modules.kafka_wire.codec import Reader, read_struct, uvarint, write_struct
from modules.kafka_wire.coordinator import Coordinator
from modules.kafka_wire.schemas import API_VERSIONS
from modules.kafka_wire.schemas import APIS as BASE_APIS
from modules.kafka_wire.schemas_groups import GROUP_APIS

log = logging.getLogger("freerest.kafka")
UNSUPPORTED_VERSION = 35
MAX_FRAME = 100 * 1024 * 1024
APIS = {**BASE_APIS, **{a.key: a for a in GROUP_APIS}}


def api_versions_body(version: int, error: int = 0) -> bytes:
    data = {
        "error_code": error,
        "api_keys": [
            {"api_key": a.key, "min_version": a.min_version, "max_version": a.max_version}
            for a in APIS.values()
        ],
    }
    return write_struct(API_VERSIONS.response, data, version, version >= API_VERSIONS.flexible_from)


async def respond(frame: bytes, conn: handlers.Conn) -> bytes | None:
    """Jedna ramka żądania → ramka odpowiedzi (bez prefiksu długości) albo None, gdy odpowiedzi nie ma."""
    r = Reader(frame)
    api_key, version, correlation = r.fmt(">h"), r.fmt(">h"), r.fmt(">i")
    n = r.fmt(">h")
    conn.client_id = r.take(n).decode("utf-8", "replace") if n >= 0 else ""
    if not conn.announced:
        conn.announced = True
        note(
            log,
            logging.INFO,
            f"Nowe połączenie: {conn.client_id or 'klient bez client.id'}",
            client=conn.source,
        )
    head = struct.pack(">i", correlation)
    api = APIS.get(api_key)
    if api_key == API_VERSIONS.key:
        if not API_VERSIONS.min_version <= version <= API_VERSIONS.max_version:
            return head + api_versions_body(0, UNSUPPORTED_VERSION)  # klient ponowi z v0
        if version >= API_VERSIONS.flexible_from:
            r.skip_tags()
        read_struct(r, API_VERSIONS.request, version, version >= API_VERSIONS.flexible_from)
        trace.request(api_key, API_VERSIONS.name, version, {}, {}, conn)
        return head + api_versions_body(version)  # nagłówek odpowiedzi ApiVersions zawsze v0
    if api is None or not api.min_version <= version <= api.max_version:
        note(log, logging.WARNING, f"Nieobsługiwane API {api_key} v{version}", client=conn.source)
        raise ConnectionError(f"nieobsługiwane API {api_key} v{version} (klient {conn.client_id})")
    flexible = version >= api.flexible_from
    if flexible:
        r.skip_tags()
    req: dict[str, Any] = read_struct(r, api.request, version, flexible)
    body = await handlers.handle(api_key, req, conn)
    trace.request(api_key, api.name, version, req, body, conn)
    if api_key == 0 and req.get("acks") == 0:
        return None  # producent z acks=0 nie czeka na odpowiedź
    return (
        head
        + (uvarint(0) if flexible else b"")
        + write_struct(api.response, body, version, flexible)
    )


class KafkaWireServer:
    """Broker Kafki freerest; `running` / `start_error` mówią UI, czy i gdzie działa."""

    running: "KafkaWireServer | None" = None
    start_error: str = ""

    def __init__(self, bind_host: str, port: int, advertised_host: str) -> None:
        self.bind_host, self.port, self.advertised_host = bind_host, port, advertised_host
        self._server: asyncio.base_events.Server | None = None
        self.coordinator = Coordinator()
        self._writers: set[asyncio.StreamWriter] = set()
        self.unsubscribe: Any = lambda: None

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._serve, self.bind_host, self.port)
        self.port = self._server.sockets[0].getsockname()[1]
        log.info("Serwer tematów słucha na %s:%s", self.bind_host, self.port)

    async def stop(self) -> None:
        self.coordinator.close()
        for w in list(self._writers):  # wait_closed czeka na wszystkie połączenia
            w.close()
        if self._server:
            self._server.close()
            # bez limitu stary worker przy --reload trzyma port
            with contextlib.suppress(Exception):
                await asyncio.wait_for(self._server.wait_closed(), 2)

    @property
    def bootstrap(self) -> str:
        return f"{self.advertised_host}:{self.port}"

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = writer.get_extra_info("peername") or ("?", 0)
        conn = handlers.Conn("", str(peer[0]), self.advertised_host, self.port, self.coordinator)
        self._writers.add(writer)
        reason = ""
        try:
            while True:
                size = struct.unpack(">i", await reader.readexactly(4))[0]
                if not 0 < size <= MAX_FRAME:
                    raise ConnectionError(f"zła długość ramki {size}")
                out = await respond(await reader.readexactly(size), conn)
                if out is not None:
                    writer.write(struct.pack(">i", len(out)) + out)
                    await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError, OSError) as exc:
            if not isinstance(exc, asyncio.IncompleteReadError):
                reason = str(exc)
        except Exception as exc:
            log.exception("Serwer tematów: błąd obsługi żądania od %s", peer)
            reason = f"błąd serwera: {exc}"
        finally:
            self._writers.discard(writer)
            if reason:
                note(log, logging.WARNING, f"Zamykam połączenie: {reason}", client=conn.source)
            elif conn.announced:
                note(log, logging.INFO, "Klient się rozłączył", client=conn.source)
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()
