"""Teksty: slug dla kluczy obiektów, systemów i usług."""

import re
import unicodedata

_TRANSLITER = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")


_CHANNEL = re.compile(r"^[A-Za-z0-9._-]{1,249}$")


def channel_name(raw: str) -> str:
    """Nazwa tematu/kolejki: poprawna nazwa Kafki/Rabbita (`user.signedup`) zostaje jak jest,
    zapis „ludzki” (spacje, polskie znaki) zamienia się w slug."""
    text = str(raw).strip()
    return text if _CHANNEL.match(text) else slugify(text)


def slugify(label: str) -> str:
    """'Klienci 360' → 'klienci-360'. Zwraca pusty string, gdy brak znaków nadających się."""
    text = unicodedata.normalize("NFKD", str(label).translate(_TRANSLITER))
    text = text.casefold().strip()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text
