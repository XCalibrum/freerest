"""Partycjonowanie jak w domyślnym partycjonerze Kafki: murmur2(klucz) & 0x7fffffff % N.

Dzięki temu klucz trafia do tej samej partycji co na prawdziwym brokerze z tą samą liczbą partycji.
"""


def murmur2(data: bytes) -> int:
    """Port `org.apache.kafka.common.utils.Utils.murmur2` (seed 0x9747b28c), wynik jako int32."""
    length = len(data)
    seed = 0x9747B28C
    m = 0x5BD1E995
    r = 24
    h = (seed ^ length) & 0xFFFFFFFF
    length4 = length // 4
    for i in range(length4):
        i4 = i * 4
        k = data[i4] | (data[i4 + 1] << 8) | (data[i4 + 2] << 16) | (data[i4 + 3] << 24)
        k = (k * m) & 0xFFFFFFFF
        k ^= k >> r
        k = (k * m) & 0xFFFFFFFF
        h = (h * m) & 0xFFFFFFFF
        h ^= k
    rest = length % 4
    tail = length4 * 4
    if rest == 3:
        h ^= data[tail + 2] << 16
    if rest >= 2:
        h ^= data[tail + 1] << 8
    if rest >= 1:
        h ^= data[tail]
        h = (h * m) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * m) & 0xFFFFFFFF
    h ^= h >> 15
    return h - (1 << 32) if h & 0x80000000 else h


def partition_for(key: str | None, partitions: int, counter: int) -> int:
    """Partycja rekordu: po kluczu (murmur2) albo round-robin dla rekordów bez klucza."""
    if partitions <= 1:
        return 0
    if key is None:
        return counter % partitions
    return (murmur2(key.encode("utf-8")) & 0x7FFFFFFF) % partitions
