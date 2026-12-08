"""Połączenie AMQP 0-9-1: handshake (PLAIN/AMQPLAIN), tune, heartbeaty, kanały, publikacja
(metoda + nagłówek + treść), konsumenci z prefetch, ack/nack/reject, potwierdzenia wydawcy."""

import asyncio
import contextlib
import logging
import struct
import time
from typing import Any

from app.core.brokerlog import note
from app.core.errors import DomainError
from modules.amqp_wire import ops, trace
from modules.amqp_wire.codec import (
    FRAME_BODY,
    FRAME_HEADER,
    FRAME_HEARTBEAT,
    FRAME_METHOD,
    PROTOCOL_HEADER,
    Buf,
    decode_header,
    decode_method,
    encode_header,
    encode_method,
    frame,
    read_table,
)
from modules.amqp_wire.delivery import Channel, Delivery

log = logging.getLogger("freerest.amqp")
FRAME_MAX, HEARTBEAT = 131072, 60


class ConnectionError_(Exception):
    def __init__(self, code: int, text: str) -> None:
        super().__init__(text)
        self.code, self.text = code, text


class AmqpConnection(Delivery):
    def __init__(
        self, server: Any, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self.server, self.reader, self.writer = server, reader, writer
        peer = writer.get_extra_info("peername") or ("?", 0)
        self.peer = str(peer[0])
        self.name = "klient"
        self.channels: dict[int, Channel] = {}
        self.exclusive: set[str] = set()
        self.heartbeat = 0
        self.last_recv = time.monotonic()
        self._lock = asyncio.Lock()
        self._tasks: list[asyncio.Task] = []
        self.connected = False

    @property
    def source(self) -> str:
        return f"amqp:{self.name}@{self.peer}"

    async def send(self, *frames: bytes) -> None:
        async with self._lock:
            self.writer.write(b"".join(frames))
            await self.writer.drain()

    async def method(self, channel: int, name: str, **values: Any) -> None:
        await self.send(frame(FRAME_METHOD, channel, encode_method(name, **values)))

    async def _read_frame(self) -> tuple[int, int, bytes]:
        kind, channel, size = struct.unpack(">BHI", await self.reader.readexactly(7))
        payload = await self.reader.readexactly(size)
        if (await self.reader.readexactly(1))[0] != 0xCE:
            raise ConnectionError_(501, "FRAME_ERROR - brak znacznika końca ramki")
        self.last_recv = time.monotonic()
        return kind, channel, payload

    async def _expect(self, name: str) -> dict[str, Any]:
        while True:
            kind, _, payload = await self._read_frame()
            if kind == FRAME_METHOD:
                got, args = decode_method(payload)
                if got != name:
                    raise ConnectionError_(
                        503, f"COMMAND_INVALID - oczekiwano {name}, a jest {got}"
                    )
                return args

    # --- cykl życia ---------------------------------------------------------------------
    async def run(self) -> None:
        try:
            header = await self.reader.readexactly(8)
            if header != PROTOCOL_HEADER:
                self.writer.write(PROTOCOL_HEADER)  # jak Rabbit: podaj obsługiwaną wersję i zamknij
                return
            if not await self._handshake():
                return
            self._tasks.append(asyncio.create_task(self._deliver_loop()))
            if self.heartbeat:
                self._tasks.append(asyncio.create_task(self._heartbeat_loop()))
            await self._frames()
        except ConnectionError_ as exc:
            note(
                log,
                logging.WARNING,
                f"Błąd połączenia: {exc.text} ({exc.code})",
                client=self.source,
            )
            with contextlib.suppress(Exception):
                await self.method(0, "connection.close", reply_code=exc.code, reply_text=exc.text)
        except (asyncio.IncompleteReadError, ConnectionResetError, OSError):
            pass
        except Exception:
            log.exception("AMQP: błąd połączenia %s", self.peer)
        finally:
            await self._cleanup()

    async def _handshake(self) -> bool:
        await self.method(
            0,
            "connection.start",
            version_major=0,
            version_minor=9,
            server_properties={
                "product": "freerest",
                "version": "3.13.0",
                "platform": "freerest",
                "capabilities": {
                    "publisher_confirms": True,
                    "basic.nack": True,
                    "consumer_cancel_notify": True,
                    "per_consumer_qos": True,
                    "authentication_failure_close": True,
                    "exchange_exchange_bindings": False,
                    "connection.blocked": False,
                },
            },
            mechanisms=b"PLAIN AMQPLAIN",
            locales=b"en_US",
        )
        ok = await self._expect("connection.start_ok")
        self.name = str(
            (ok.get("client_properties") or {}).get("connection_name")
            or (ok.get("client_properties") or {}).get("product")
            or "klient"
        )
        user, password = _credentials(ok["mechanism"], ok["response"])
        if (user, password) != (self.server.user, self.server.password):
            note(
                log,
                logging.WARNING,
                f"Odmowa logowania użytkownika „{user}” ({ok['mechanism']})",
                client=self.source,
            )
            await self.method(
                0,
                "connection.close",
                reply_code=403,
                reply_text=f"ACCESS_REFUSED - Login was refused using authentication mechanism {ok['mechanism']}",
            )
            return False
        await self.method(
            0, "connection.tune", channel_max=2047, frame_max=FRAME_MAX, heartbeat=HEARTBEAT
        )
        tune = await self._expect("connection.tune_ok")
        self.heartbeat = tune["heartbeat"]
        vhost = (await self._expect("connection.open")).get("virtual_host", "/")
        await self.method(0, "connection.open_ok")
        note(
            log,
            logging.INFO,
            f"Połączono: {self.name} (użytkownik {user}, vhost {vhost}, heartbeat {self.heartbeat} s)",
            client=self.source,
        )
        self.connected = True
        return True

    async def _heartbeat_loop(self) -> None:
        while True:
            await asyncio.sleep(max(self.heartbeat / 2, 1))
            await self.send(frame(FRAME_HEARTBEAT, 0, b""))
            if time.monotonic() - self.last_recv > self.heartbeat * 2:
                note(
                    log,
                    logging.WARNING,
                    "Brak heartbeatu klienta — zamykam połączenie",
                    client=self.source,
                )
                self.writer.close()  # klient przestał odpowiadać
                return

    async def _cleanup(self) -> None:
        unacked = sum(len(ch.unacked) for ch in self.channels.values())
        for task in self._tasks:
            task.cancel()
        # poczekaj, aż pętle naprawdę się skończą — przerwane w pół zapytania trzymałyby połączenie z bazą
        await asyncio.gather(*self._tasks, return_exceptions=True)
        for ch in list(self.channels.values()):
            await self._release(ch)
        for name in self.exclusive:
            with contextlib.suppress(Exception):
                await ops.delete_queue_named(name)
        self.server.connections.discard(self)
        if self.connected:
            extra = f", {unacked} niepotwierdzonych wróciło do kolejek" if unacked else ""
            note(log, logging.INFO, f"Rozłączono {self.name}{extra}", client=self.source)
        with contextlib.suppress(Exception):
            self.writer.close()

    async def _release(self, ch: Channel) -> None:
        """Zamknięcie kanału: niepotwierdzone wracają do kolejki, auto-delete bez konsumentów znika."""
        for queue, mid, _ in ch.unacked.values():
            await ops.settle(queue, mid, "requeue")
        ch.unacked.clear()
        for c in list(ch.consumers.values()):
            await self._drop_consumer(ch, c.tag)
        self.channels.pop(ch.number, None)

    async def _drop_consumer(self, ch: Channel, tag: str) -> None:
        c = ch.consumers.pop(tag, None)
        if c is None:
            return
        self.server.consumer_count[c.queue] = max(0, self.server.consumer_count.get(c.queue, 1) - 1)
        if c.queue in self.server.auto_delete and not self.server.consumer_count[c.queue]:
            self.server.auto_delete.discard(c.queue)
            with contextlib.suppress(Exception):
                await ops.delete_queue_named(c.queue)

    # --- ramki --------------------------------------------------------------------------
    async def _frames(self) -> None:
        from modules.amqp_wire.methods import handle_method

        while True:
            kind, number, payload = await self._read_frame()
            if kind == FRAME_HEARTBEAT:
                continue
            if number == 0:
                if kind == FRAME_METHOD and decode_method(payload)[0] == "connection.close":
                    await self.method(0, "connection.close_ok")
                    return
                continue
            ch = self.channels.get(number)
            if kind == FRAME_METHOD:
                name, args = decode_method(payload)
                if ch is None and name != "channel.open":
                    raise ConnectionError_(504, f"CHANNEL_ERROR - kanał {number} nie jest otwarty")
                if (
                    ch is not None
                    and ch.closing
                    and name not in ("channel.close", "channel.close_ok")
                ):
                    continue
                target = trace.channel_of(ch, name, args)
                try:
                    await handle_method(self, number, ch, name, args)
                except ops.ChannelError as exc:
                    trace.channel_error(self.source, number, name, exc.code, exc.text, target)
                    await self.close_channel(number, exc.code, exc.text)
                else:
                    trace.method(self.source, number, name, args, target)
            elif ch is not None and ch.pending is not None:
                await self._content(ch, kind, payload)

    async def _content(self, ch: Channel, kind: int, payload: bytes) -> None:
        p = ch.pending
        assert p is not None
        if kind == FRAME_HEADER:
            p["size"], p["props"] = decode_header(payload)
            p["body"] = b""
        elif kind == FRAME_BODY:
            p["body"] += payload
        if "size" in p and len(p["body"]) >= p["size"]:
            ch.pending = None
            try:
                await self._publish(ch, p)
            except ops.ChannelError as exc:
                await self.close_channel(ch.number, exc.code, exc.text)

    async def _publish(self, ch: Channel, p: dict[str, Any]) -> None:
        ch.publish_seq += 1
        try:
            routed = await ops.publish(
                p["exchange"], p["routing_key"], p["props"], p["body"], self.source
            )
            ok = True
        except DomainError as exc:  # kolejka niedostępna (awaria) itp.
            note(
                log,
                logging.WARNING,
                f"Publikacja odrzucona: {exc.message}",
                client=self.source,
                channel=p["routing_key"],
                exchange=p["exchange"],
            )
            routed, ok = [], False
        if not routed and ok:
            note(
                log,
                logging.WARNING if p["mandatory"] else logging.INFO,
                f"Brak trasy: exchange „{p['exchange'] or '(domyślny)'}”, klucz „{p['routing_key']}”"
                + (" — basic.return" if p["mandatory"] else " — komunikat porzucony"),
                client=self.source,
                channel=p["exchange"],
            )
        if not routed and p["mandatory"] and ok:
            await self.send(
                frame(
                    FRAME_METHOD,
                    ch.number,
                    encode_method(
                        "basic.return",
                        reply_code=ops.NO_ROUTE,
                        reply_text="NO_ROUTE",
                        exchange=p["exchange"],
                        routing_key=p["routing_key"],
                    ),
                ),
                frame(FRAME_HEADER, ch.number, encode_header(len(p["body"]), p["props"])),
                *([frame(FRAME_BODY, ch.number, p["body"])] if p["body"] else []),
            )
        if ch.confirm:
            await self.method(
                ch.number, "basic.ack" if ok else "basic.nack", delivery_tag=ch.publish_seq
            )
        self.server.wake()

    async def close_channel(self, number: int, code: int, text: str) -> None:
        ch = self.channels.get(number)
        if ch is not None:
            ch.closing = True
        await self.method(number, "channel.close", reply_code=code, reply_text=text[:255])


def _credentials(mechanism: str, response: bytes) -> tuple[str, str]:
    if mechanism == "PLAIN":
        parts = response.split(b"\x00")
        if len(parts) == 3:
            return parts[1].decode(), parts[2].decode()
    if mechanism == "AMQPLAIN":
        table = read_table(Buf(struct.pack(">I", len(response)) + response))
        return str(table.get("LOGIN", "")), str(table.get("PASSWORD", ""))
    return "", ""
