"""Pliki rozmowy: bezpieczne nazwy, zapis załączników i odczyt tekstu."""

import re
from pathlib import Path

from app.core.errors import DomainError

MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_FILES = 50
IMAGE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}
_RESERVED = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", re.IGNORECASE)


def safe_name(raw: str) -> str:
    """Sama nazwa pliku: bez ścieżki, znaków specjalnych i nazw zastrzeżonych w Windows."""
    name = re.split(r"[\\/]", raw)[-1]
    name = re.sub(r"[^\w.\- ()]", "_", name).strip(" .")
    if len(name) > 120:
        stem, dot, ext = name.rpartition(".")
        name = f"{stem[: 119 - len(ext)]}.{ext}" if dot and len(ext) <= 10 else name[:120]
    if not name:
        name = "plik"
    return f"_{name}" if _RESERVED.match(name) else name


def save(directory: Path, raw_name: str, data: bytes) -> str:
    """Zapisuje załącznik pod wolną nazwą i ją zwraca."""
    directory.mkdir(parents=True, exist_ok=True)
    if len(list(directory.iterdir())) >= MAX_FILES:
        raise DomainError("agent.too_many_files", f"Rozmowa może mieć najwyżej {MAX_FILES} plików.")
    name = safe_name(raw_name)
    stem, dot, ext = name.rpartition(".")
    candidate, n = name, 1
    while (directory / candidate).exists():
        n += 1
        candidate = f"{stem}-{n}.{ext}" if dot else f"{name}-{n}"
    (directory / candidate).write_bytes(data)
    return candidate


def locate(directory: Path, name: str) -> Path:
    """Załącznik po nazwie. Tylko pliki z katalogu rozmowy."""
    path = directory / safe_name(name)
    if not path.is_file():
        raise DomainError("agent.no_file", f"Nie ma załącznika „{name}”.", 404)
    return path


def read_text(directory: Path, name: str) -> str:
    data = locate(directory, name).read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    if b"\x00" in data[:4096] or data.startswith(b"%PDF"):
        raise DomainError(
            "agent.binary_file",
            f"„{name}” nie jest plikiem tekstowym. Poproś o wersję CSV, JSON albo TXT.",
        )
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1250", "replace")
