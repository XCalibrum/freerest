"""Konfiguracja aplikacji (zmienne FREEREST_*)."""

import json
import os
import secrets
import socket
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

MIN_KEY_LENGTH = 32
KEY_FILE = "secret.key"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FREEREST_", env_file=".env", extra="ignore")

    app_name: str = "freerest"
    db_url: str = "sqlite+aiosqlite:///./var/freerest.db"
    api_port: int = 8300
    # na czym słucha API (0.0.0.0 = wszystkie interfejsy, żeby mocki mógł wołać każdy w sieci)
    bind_host: str = "0.0.0.0"  # noqa: S104 — celowo: mocki mają być osiągalne z sieci
    # pod jaką nazwą/IP inni widzą freerest; pusta = nazwa tego komputera
    public_host: str = ""
    # wbudowany broker Kafki (natywny protokół); 0 = wyłączony
    kafka_port: int = 9092
    # wbudowany broker RabbitMQ (AMQP 0-9-1, vhost „/”); 0 = wyłączony
    amqp_port: int = 5672
    amqp_user: str = "guest"
    amqp_password: str = "guest"  # noqa: S105 — domyślny login mocka, jak w RabbitMQ
    # katalog danych lokalnych (plik klucza szyfrowania)
    data_dir: str = "./var"
    # klucz szyfrowania sekretów (AES-GCM, D33); brak = plik ``<data_dir>/secret.key`` tworzony
    # automatycznie przy pierwszym użyciu
    secret_key: SecretStr | None = None
    # poprzednie klucze (tylko odczyt) na czas rotacji: FREEREST_SECRET_KEY_PREVIOUS="klucz1,klucz2"
    secret_key_previous: Annotated[list[SecretStr], NoDecode] = []
    # ruch wychodzący łączników (SSRF, D34): freerest to narzędzie testowe, więc loopback
    # i sieć prywatna są dozwolone, metadane chmury (link-local) zawsze zablokowane
    outbound_allow_private: bool = True
    outbound_allow_loopback: bool = True
    outbound_deny_nets: Annotated[list[str], NoDecode] = []
    outbound_allow_hosts: Annotated[list[str], NoDecode] = []
    # programy silników agenta. Tylko zmienne środowiskowe, nie UI: API nie ma logowania,
    # więc ścieżka do uruchomienia nie może przyjść z sieci. Puste = wykrywane automatycznie
    agent_claude_path: str = ""
    agent_openhands_python: str = ""

    @field_validator("outbound_deny_nets", "outbound_allow_hosts", mode="before")
    @classmethod
    def _split_list(cls, v: object) -> object:
        if isinstance(v, str):
            text = v.strip()
            if text.startswith("["):
                return json.loads(text)
            return [o.strip() for o in text.split(",") if o.strip()]
        return v

    @field_validator("secret_key")
    @classmethod
    def _key_long_enough(cls, v: SecretStr | None) -> SecretStr | None:
        if v is not None and len(v.get_secret_value()) < MIN_KEY_LENGTH:
            raise ValueError(f"FREEREST_SECRET_KEY musi mieć co najmniej {MIN_KEY_LENGTH} znaki")
        return v

    @field_validator("secret_key_previous", mode="before")
    @classmethod
    def _split_previous(cls, v: object) -> object:
        if isinstance(v, str):
            return [k.strip() for k in v.split(",") if k.strip()]
        return v

    def previous_secret_keys(self) -> list[str]:
        return [k.get_secret_value() for k in self.secret_key_previous]

    def resolved_secret_key(self) -> str:
        """Klucz z konfiguracji albo z pliku klucza (tworzonego raz, przy pierwszym użyciu)."""
        if self.secret_key is not None:
            return self.secret_key.get_secret_value()
        path = Path(self.data_dir) / KEY_FILE
        if path.is_file():
            key = path.read_text(encoding="utf-8").strip()
            if len(key) >= MIN_KEY_LENGTH:
                return key
            raise RuntimeError(f"Plik klucza {path} jest uszkodzony (za krótki klucz).")
        path.parent.mkdir(parents=True, exist_ok=True)
        key = secrets.token_urlsafe(48)
        # tylko właściciel może czytać (na Windows uprawnienia dziedziczy katalog użytkownika)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(key)
        return key


@lru_cache
def get_settings() -> Settings:
    return Settings()


_public_host_override = ""


def set_public_host(value: str) -> None:
    """Ustawia nadpisanie hosta publicznego: wartość ustawienia `appsettings` z bazy danych."""
    global _public_host_override
    _public_host_override = value.strip()


def public_host() -> str:
    """Skuteczny host publiczny: ustawienie z bazy danych ma pierwszy wybór przed `FREEREST_PUBLIC_HOST`."""
    return _public_host_override or get_settings().public_host


def advertised_host() -> str:
    """Nazwa/IP freerest dla innych maszyn: host publiczny (ustawienie z UI, potem zmienna), inaczej nazwa komputera."""
    return public_host() or socket.gethostname()
