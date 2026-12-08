"""RecordBatch v2 (magic 2): odczyt partii od producenta i zapis partii dla konsumenta.

Układ: baseOffset i64, batchLength i32, partitionLeaderEpoch i32, magic i8, crc u32 (CRC-32C od pola
attributes do końca), attributes i16, lastOffsetDelta i32, baseTimestamp i64, maxTimestamp i64,
producerId i64, producerEpoch i16, baseSequence i32, liczba rekordów i32, rekordy (varinty ze znakiem).
Kompresja: none i gzip; snappy/lz4/zstd zgłaszamy jako nieobsługiwane.
"""

import gzip
import struct
from dataclasses import dataclass, field

from modules.kafka_wire.codec import Reader, varint

_HEAD = struct.Struct(">qiibIhiqqqhii")
CODECS = {0: "none", 1: "gzip", 2: "snappy", 3: "lz4", 4: "zstd"}


def _crc_table() -> list[int]:
    table = []
    for i in range(256):
        crc = i
        for _ in range(8):
            crc = (crc >> 1) ^ 0x82F63B78 if crc & 1 else crc >> 1
        table.append(crc)
    return table


_TABLE = _crc_table()


def crc32c(data: bytes) -> int:
    crc = 0xFFFFFFFF
    for b in data:
        crc = _TABLE[(crc ^ b) & 0xFF] ^ (crc >> 8)
    return crc ^ 0xFFFFFFFF


class UnsupportedCompression(Exception):
    def __init__(self, codec: str) -> None:
        super().__init__(f"kompresja {codec} nie jest obsługiwana (użyj none albo gzip)")
        self.codec = codec


class CorruptBatch(Exception):
    pass


@dataclass
class Record:
    key: bytes | None
    value: bytes | None
    headers: list[tuple[str, bytes | None]] = field(default_factory=list)
    timestamp: int = 0
    offset: int = 0


def _read_records(r: Reader, count: int, base_offset: int, base_ts: int) -> list[Record]:
    out = []
    for _ in range(count):
        length = r.varint()
        end = r.pos + length
        r.take(1)  # atrybuty rekordu (nieużywane)
        ts_delta = r.varint()
        off_delta = r.varint()
        klen = r.varint()
        key = r.take(klen) if klen >= 0 else None
        vlen = r.varint()
        value = r.take(vlen) if vlen >= 0 else None
        headers = []
        for _ in range(r.varint()):
            hk = r.take(r.varint()).decode("utf-8", "replace")
            hlen = r.varint()
            headers.append((hk, r.take(hlen) if hlen >= 0 else None))
        r.pos = end
        out.append(Record(key, value, headers, base_ts + ts_delta, base_offset + off_delta))
    return out


def decode_batches(data: bytes) -> list[Record]:
    """Wszystkie rekordy z (być może kilku) partii; sprawdza CRC i magic."""
    r = Reader(data)
    out: list[Record] = []
    while len(data) - r.pos >= _HEAD.size:
        start = r.pos
        (base_offset, length, _epoch, magic, crc, attrs, _last, base_ts, *_rest, count) = (
            _HEAD.unpack(r.take(_HEAD.size))
        )
        end = start + 12 + length
        if magic != 2:
            raise CorruptBatch(f"obsługiwany jest tylko format rekordów v2 (magic 2), nie {magic}")
        if end > len(data):
            break  # niepełna partia na końcu — jak broker, ignorujemy
        if crc32c(data[start + 21 : end]) != crc:
            raise CorruptBatch("niezgodna suma CRC-32C partii")
        body = data[r.pos : end]
        codec = CODECS.get(attrs & 0x07, "?")
        if codec == "gzip":
            body = gzip.decompress(body)
        elif codec != "none":
            raise UnsupportedCompression(codec)
        if not attrs & 0x20:  # partie kontrolne (transakcje) pomijamy
            out += _read_records(Reader(body), count, base_offset, base_ts)
        r.pos = end
    return out


def _bytes(value: bytes | None) -> bytes:
    return varint(-1) if value is None else varint(len(value)) + value


def encode_batch(records: list[Record]) -> bytes:
    """Jedna nieskompresowana partia z rekordami (offsety mogą mieć luki po retencji/kompakcji)."""
    if not records:
        return b""
    base_offset, base_ts = records[0].offset, records[0].timestamp
    body = bytearray()
    for rec in records:
        inner = (
            b"\x00"
            + varint(rec.timestamp - base_ts)
            + varint(rec.offset - base_offset)
            + _bytes(rec.key)
            + _bytes(rec.value)
            + varint(len(rec.headers))
            + b"".join(_bytes(k.encode()) + _bytes(v) for k, v in rec.headers)
        )
        body += varint(len(inner)) + inner
    after_crc = (
        struct.pack(
            ">hiqqqhii",
            0,
            records[-1].offset - base_offset,
            base_ts,
            max(r.timestamp for r in records),
            -1,
            -1,
            -1,
            len(records),
        )
        + body
    )
    length = 4 + 1 + 4 + len(after_crc)  # leaderEpoch + magic + crc + reszta
    return struct.pack(">qiibI", base_offset, length, 0, 2, crc32c(after_crc)) + after_crc
