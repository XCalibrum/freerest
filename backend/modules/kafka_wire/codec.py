"""Kodek protokołu Kafki: typy proste, varinty i opis struktur polami z zakresem wersji.

Struktura to lista pól `(nazwa, typ, od_wersji, do_wersji|None)`. Typy: `i8 i16 i32 i64 bool uuid`,
`str` / `nstr` (napis / napis nullable), `bytes` / `nbytes`, `("arr", typ|struktura)` / `("narr", …)`.
Wersje „flexible” (KIP-482) kodują napisy, bajty i tablice zwięźle (unsigned varint długość+1)
i po każdej strukturze dopisują sekcję tagged fields — tu zawsze pustą, przy odczycie pomijaną.
"""

import struct
import uuid
from typing import Any

Field = tuple[str, Any, int, int | None]
Schema = list[Field]


class Reader:
    def __init__(self, data: bytes, pos: int = 0) -> None:
        self.data = data
        self.pos = pos

    def take(self, n: int) -> bytes:
        if n < 0 or self.pos + n > len(self.data):
            raise ValueError("ramka krótsza niż deklarowana długość")
        out = self.data[self.pos : self.pos + n]
        self.pos += n
        return out

    def fmt(self, f: str) -> Any:
        size = struct.calcsize(f)
        return struct.unpack(f, self.take(size))[0]

    def uvarint(self) -> int:
        shift = result = 0
        while True:
            b = self.take(1)[0]
            result |= (b & 0x7F) << shift
            if not b & 0x80:
                return result
            shift += 7
            if shift > 63:
                raise ValueError("za długi varint")

    def varint(self) -> int:
        """Varint ze znakiem (zigzag) — pola rekordów w RecordBatch."""
        v = self.uvarint()
        return (v >> 1) ^ -(v & 1)

    def skip_tags(self) -> None:
        for _ in range(self.uvarint()):
            self.uvarint()
            self.take(self.uvarint())


def uvarint(value: int) -> bytes:
    out = bytearray()
    while True:
        b = value & 0x7F
        value >>= 7
        if value:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def varint(value: int) -> bytes:
    return uvarint((value << 1) ^ (value >> 63))


_FMT = {"i8": ">b", "i16": ">h", "i32": ">i", "i64": ">q", "bool": ">?"}
_DEFAULT: dict[str, Any] = {"i8": 0, "i16": 0, "i32": 0, "i64": 0, "bool": False, "str": ""}


def _active(field: Field, version: int) -> bool:
    _, _, lo, hi = field
    return version >= lo and (hi is None or version <= hi)


def _read_len(r: Reader, flexible: bool, wide: bool) -> int:
    """Długość napisu/bajtów/tablicy; -1 oznacza null."""
    if flexible:
        return r.uvarint() - 1
    return r.fmt(">i" if wide else ">h")


def read_value(r: Reader, kind: Any, version: int, flexible: bool) -> Any:
    if isinstance(kind, list):
        return read_struct(r, kind, version, flexible)
    if isinstance(kind, tuple):
        n = _read_len(r, flexible, wide=True)
        if n < 0:
            return None
        return [read_value(r, kind[1], version, flexible) for _ in range(n)]
    if kind in _FMT:
        return r.fmt(_FMT[kind])
    if kind == "uuid":
        return uuid.UUID(bytes=r.take(16))
    if kind in ("str", "nstr"):
        n = _read_len(r, flexible, wide=False)
        return None if n < 0 else r.take(n).decode("utf-8")
    if kind in ("bytes", "nbytes"):
        n = _read_len(r, flexible, wide=True)
        return None if n < 0 else r.take(n)
    raise ValueError(f"nieznany typ pola {kind}")


def read_struct(r: Reader, schema: Schema, version: int, flexible: bool) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for field in schema:
        if _active(field, version):
            out[field[0]] = read_value(r, field[1], version, flexible)
    if flexible:
        r.skip_tags()
    return out


def _write_len(n: int, flexible: bool, wide: bool) -> bytes:
    if flexible:
        return uvarint(n + 1)
    return struct.pack(">i" if wide else ">h", n)


def write_value(kind: Any, value: Any, version: int, flexible: bool) -> bytes:
    if isinstance(kind, list):
        return write_struct(kind, value or {}, version, flexible)
    if isinstance(kind, tuple):
        if value is None:
            if kind[0] == "narr":
                return _write_len(-1, flexible, wide=True)
            value = []
        items = b"".join(write_value(kind[1], v, version, flexible) for v in value)
        return _write_len(len(value), flexible, wide=True) + items
    if kind in _FMT:
        return struct.pack(_FMT[kind], value if value is not None else _DEFAULT[kind])
    if kind == "uuid":
        return (value or uuid.UUID(int=0)).bytes
    if kind in ("str", "nstr"):
        if value is None:
            if kind == "nstr":
                return _write_len(-1, flexible, wide=False)
            value = ""
        raw = str(value).encode("utf-8")
        return _write_len(len(raw), flexible, wide=False) + raw
    if kind in ("bytes", "nbytes"):
        if value is None:
            return _write_len(-1 if kind == "nbytes" else 0, flexible, wide=True)
        return _write_len(len(value), flexible, wide=True) + bytes(value)
    raise ValueError(f"nieznany typ pola {kind}")


def write_struct(schema: Schema, data: dict[str, Any], version: int, flexible: bool) -> bytes:
    out = bytearray()
    for field in schema:
        if _active(field, version):
            out += write_value(field[1], data.get(field[0]), version, flexible)
    if flexible:
        out += uvarint(0)
    return bytes(out)
