"""„O programie”: wersja, historia zmian i licencja dla ekranu Ustawień i menu."""

from typing import Any

from fastapi import APIRouter

from app.version import VERSION, entries

router = APIRouter(prefix="/api/about", tags=["about"])


@router.get("")
async def about() -> dict[str, Any]:
    return {
        "name": "freerest",
        "version": VERSION,
        "history": [{k: e[k] for k in ("version", "date", "pl", "en")} for e in entries()[:20]],
        "provider": "Calibrum",
        "license": "Apache-2.0",
        "repository": "https://github.com/XCalibrum/freerest",
    }
