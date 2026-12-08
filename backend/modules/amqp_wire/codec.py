"""Kodek AMQP 0-9-1: ramki, typy pól (z wariantem tablic RabbitMQ), metody i nagłówek treści.

Ramka: typ u8 (1 metoda, 2 nagłówek, 3 treść, 8 heartbeat), kanał u16, rozmiar u32, dane, 0xCE.
Metoda: klasa u16, metoda u16, argumenty; kolejne pola `bit` pakowane są w oktety od najmłodszego bitu.
"""

import struct
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from modules.amqp_wire.spec import BY_NAME, METHODS, PROPERTIES

FRAME_METHOD, FRAME_HEADER, FRAME_BODY, FRAME_HEARTBEAT = 1, 2, 3, 8
FRAME_END = 0xCE
PROTOCOL_HEADER = b"AMQP\x00\x00\x09\x01"


class Buf:
    def __init__(self, data: bytes) -> None:
        self.data, self.pos = data, 0

    def take(self, n: int) -> bytes:
        if self.pos + n > len(self.data):
            raise ValueError("ramka AMQP krótsza niż deklarowana")
        out = self.data[self.pos : self.pos + n]
        self.pos += n
        return out

    def fmt(self, f: str) -> Any:
        return struct.unpack(f, self.take(struct.calcsize(f)))[0]


def _read_field_value(b: Buf) -> Any:
    kind = b.take(1)
    readers = {
        b"t": lambda: b.fmt(">B") != 0,
        b"b": lambda: b.fmt(">b"),
        b"B": lambda: b.fmt(">B"),
        b"s": lambda: b.fmt(">h"),
        b"u": lambda: b.fmt(">H"),
        b"I": lambda: b.fmt(">i"),
        b"i": lambda: b.fmt(">I"),
        b"l": lambda: b.fmt(">q"),
        b"L": lambda: b.fmt(">Q"),
        b"f": lambda: b.fmt(">f"),
        b"d": lambda: b.fmt(">d"),
        b"S": lambda: b.take(b.fmt(">I")).decode("utf-8", "replace"),
        b"x": lambda: b.take(b.fmt(">I")),
        b"T": lambda: datetime.fromtimestamp(b.fmt(">Q"), UTC).isoformat(),
        b"F": lambda: read_table(b),
        b"V": lambda: None,
    }
    if kind == b"D":
        scale = b.fmt(">B")
        return float(Decimal(b.fmt(">i")).scaleb(-scale))
    if kind == b"A":
        inner = Buf(b.take(b.fmt(">I")))
        out = []
        while inner.pos < len(inner.data):
            out.append(_read_field_value(inner))
        return out
    if kind not in readers:
        raise ValueError(f"nieznany typ pola tablicy {kind!r}")
    return readers[kind]()


def read_table(b: Buf) -> dict[str, Any]:
    inner = Buf(b.take(b.fmt(">I")))
    out = {}
    while inner.pos < len(inner.data):
        key = inner.take(inner.fmt(">B")).decode("utf-8", "replace")
        out[key] = _read_field_value(inner)
    return out


def _field_value(value: Any) -> bytes:
    if value is None:
        return b"V"
    if isinstance(value, bool):
        return b"t" + struct.pack(">B", value)
    if isinstance(value, int):
        return (
            b"I" + struct.pack(">i", value)
            if -(2**31) <= value < 2**31
            else b"l" + struct.pack(">q", value)
        )
    if isinstance(value, float):
        return b"d" + struct.pack(">d", value)
    if isinstance(value, dict):
        return b"F" + write_table(value)
    if isinstance(value, list | tuple):
        inner = b"".join(_field_value(v) for v in value)
        return b"A" + struct.pack(">I", len(inner)) + inner
    if isinstance(value, bytes):
        return b"x" + struct.pack(">I", len(value)) + value
    raw = str(value).encode("utf-8")
    return b"S" + struct.pack(">I", len(raw)) + raw


def write_table(table: dict[str, Any]) -> bytes:
    inner = b"".join(
        struct.pack(">B", len(k.encode())) + k.encode() + _field_value(v) for k, v in table.items()
    )
    return struct.pack(">I", len(inner)) + inner


def _read(b: Buf, kind: str) -> Any:
    if kind == "octet":
        return b.fmt(">B")
    if kind == "short":
        return b.fmt(">H")
    if kind == "long":
        return b.fmt(">I")
    if kind in ("longlong", "timestamp"):
        return b.fmt(">Q")
    if kind == "shortstr":
        return b.take(b.fmt(">B")).decode("utf-8", "replace")
    if kind == "longstr":
        return b.take(b.fmt(">I"))
    if kind == "table":
        return read_table(b)
    raise ValueError(kind)


def _write(kind: str, value: Any) -> bytes:
    if kind == "octet":
        return struct.pack(">B", value or 0)
    if kind == "short":
        return struct.pack(">H", value or 0)
    if kind == "long":
        return struct.pack(">I", value or 0)
    if kind in ("longlong", "timestamp"):
        return struct.pack(">Q", value or 0)
    if kind == "shortstr":
        raw = str(value or "").encode("utf-8")[:255]
        return struct.pack(">B", len(raw)) + raw
    if kind == "longstr":
        raw = value if isinstance(value, bytes) else str(value or "").encode("utf-8")
        return struct.pack(">I", len(raw)) + raw
    if kind == "table":
        return write_table(value or {})
    raise ValueError(kind)


def decode_method(payload: bytes) -> tuple[str, dict[str, Any]]:
    b = Buf(payload)
    ids = (b.fmt(">H"), b.fmt(">H"))
    if ids not in METHODS:
        raise ValueError(f"nieobsługiwana metoda AMQP {ids}")
    name, args = METHODS[ids]
    out: dict[str, Any] = {}
    bits, bit_pos = 0, 8
    for field, kind in args:
        if kind == "bit":
            if bit_pos > 7:
                bits, bit_pos = b.fmt(">B"), 0
            out[field] = bool(bits & (1 << bit_pos))
            bit_pos += 1
            continue
        bit_pos = 8
        out[field] = _read(b, kind)
    return name, out


def encode_method(name: str, **values: Any) -> bytes:
    (class_id, method_id), args = BY_NAME[name]
    out = bytearray(struct.pack(">HH", class_id, method_id))
    bits, bit_pos = 0, -1
    for field, kind in args:
        if kind == "bit":
            if bit_pos < 0:
                bits, bit_pos = 0, 0
            bits |= (1 << bit_pos) if values.get(field) else 0
            bit_pos += 1
            continue
        if bit_pos >= 0:
            out.append(bits)
            bit_pos = -1
        out += _write(kind, values.get(field))
    if bit_pos >= 0:
        out.append(bits)
    return bytes(out)


def decode_header(payload: bytes) -> tuple[int, dict[str, Any]]:
    """Nagłówek treści: (rozmiar treści, właściwości)."""
    b = Buf(payload)
    b.take(4)  # klasa + waga
    size = b.fmt(">Q")
    flags = b.fmt(">H")
    props = {}
    for i, (name, kind) in enumerate(PROPERTIES):
        if flags & (1 << (15 - i)):
            props[name] = _read(b, kind)
    return size, props


def encode_header(size: int, props: dict[str, Any]) -> bytes:
    flags, body = 0, bytearray()
    for i, (name, kind) in enumerate(PROPERTIES):
        if props.get(name) not in (None, ""):
            flags |= 1 << (15 - i)
            body += _write(kind, props[name])
    return struct.pack(">HHQH", 60, 0, size, flags) + bytes(body)


def frame(kind: int, channel: int, payload: bytes) -> bytes:
    return struct.pack(">BHI", kind, channel, len(payload)) + payload + bytes([FRAME_END])
