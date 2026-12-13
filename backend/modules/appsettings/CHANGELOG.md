# CHANGELOG — appsettings

## 0.1.0
- Nowy moduł: ustawienia aplikacji w bazie (`app_settings`), dziś jedno: host publiczny.
- API: `GET /api/settings`, `PUT /api/settings`; zmiana hosta przy działających brokerach restartuje je.
- `app/core/config.py`: nadpisanie hosta (`set_public_host`, `public_host`), `advertised_host()` bierze je jako pierwsze.