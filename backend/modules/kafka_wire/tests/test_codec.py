"""Kodek bez sieci i bazy: CRC-32C, varinty, RecordBatch, wersje flexible, mapowanie wartości."""

import gzip
import struct

import pytest

from app.core.payloads import from_payload, to_payload
from modules.kafka_wire.codec import Reader, read_struct, uvarint, varint, write_struct
from modules.kafka_wire.records import (
    CorruptBatch,
    Record,
    UnsupportedCompression,
    crc32c,
    decode_batches,
    encode_batch,
)
from modules.kafka_wire.schemas import METADATA


def test_crc32c_wektor_wzorcowy() -> None:
    assert crc32c(b"123456789") == 0xE3069283


@pytest.mark.parametrize("n", [0, 1, -1, 63, -64, 300, -300, 2**40, -(2**40)])
def test_varint_w_obie_strony(n: int) -> None:
    assert Reader(varint(n)).varint() == n


def test_uvarint_wielobajtowy() -> None:
    assert uvarint(300) == b"\xac\x02"
    assert Reader(b"\xac\x02").uvarint() == 300


def test_partia_rekordow_w_obie_strony_z_luka_offsetow() -> None:
    recs = [
        Record(b"k", b'{"a":1}', [("h", b"v"), ("pusty", None)], 1_000, 5),
        Record(None, None, [], 1_005, 8),  # tombstone, luka po kompakcji
    ]
    out = decode_batches(encode_batch(recs))
    assert [(r.key, r.value, r.offset, r.timestamp) for r in out] == [
        (b"k", b'{"a":1}', 5, 1_000),
        (None, None, 8, 1_005),
    ]
    assert out[0].headers == [("h", b"v"), ("pusty", None)]


def _with_attrs(batch: bytes, attrs: int, body: bytes) -> bytes:
    """Przepisuje atrybuty i treść partii, przelicza długość i CRC."""
    head = bytearray(batch[:61])
    struct.pack_into(">h", head, 21, attrs)
    after = bytes(head[21:]) + body
    return struct.pack(">qiibI", 0, 9 + len(after), 0, 2, crc32c(after)) + after


def test_gzip_i_nieobslugiwana_kompresja_i_zle_crc() -> None:
    batch = encode_batch([Record(b"k", b"x", [], 0, 0)])
    body = batch[61:]
    assert decode_batches(_with_attrs(batch, 1, gzip.compress(body)))[0].value == b"x"
    with pytest.raises(UnsupportedCompression):
        decode_batches(_with_attrs(batch, 3, body))
    broken = bytearray(batch)
    broken[-1] ^= 0xFF
    with pytest.raises(CorruptBatch):
        decode_batches(bytes(broken))


@pytest.mark.parametrize("version", [1, 8, 9, 12])
def test_metadata_odpowiedz_w_obie_strony(version: int) -> None:
    flexible = version >= METADATA.flexible_from
    data = {
        "brokers": [{"node_id": 0, "host": "h", "port": 9092, "rack": None}],
        "cluster_id": "freerest",
        "controller_id": 0,
        "topics": [
            {
                "error_code": 0,
                "name": "t",
                "partitions": [{"partition_index": 0, "replica_nodes": [0], "isr_nodes": [0]}],
            }
        ],
    }
    raw = write_struct(METADATA.response, data, version, flexible)
    back = read_struct(Reader(raw), METADATA.response, version, flexible)
    assert back["brokers"][0]["host"] == "h" and back["topics"][0]["name"] == "t"
    assert back["topics"][0]["partitions"][0]["isr_nodes"] == [0]


@pytest.mark.parametrize(
    ("raw", "payload"),
    [
        (b'{"a": 1}', {"a": 1}),
        (b"tekst", {"$text": "tekst"}),
        (bytes([0, 255]), {"$base64": "AP8="}),
        (None, None),
        (b"42", 42),
    ],
)
def test_wartosc_rekordu_i_payload(raw: bytes | None, payload: object) -> None:
    assert to_payload(raw) == payload
    if raw is not None and raw != b'{"a": 1}':
        assert from_payload(payload) == raw
