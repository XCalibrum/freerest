# Wystawianie freeresta przez Cloudflare / Exposing freerest with Cloudflare

Dokument opisuje dwa sposoby wystawienia lokalnie uruchomionego freeresta przez **Cloudflare Tunnel** (`cloudflared`):

This document describes two ways to expose a locally running freerest through **Cloudflare Tunnel** (`cloudflared`):

1. **Quick Tunnel** — bez konta i domeny, losowy adres `*.trycloudflare.com`. / No account, no domain; a random `*.trycloudflare.com` address.
2. **Named Tunnel + własna domena** — stały adres, np. `freerest.example.com`. / A stable address, e.g. `freerest.example.com`.

Cloudflare Tunnel łączy serwer z siecią Cloudflare **tylko połączeniami wychodzącymi** (`cloudflared` łączy się na zewnątrz, port 7844) — nie trzeba otwierać portów przychodzących ani mieć publicznego IP. Darmowy plan Cloudflare wystarcza do wystawiania aplikacji HTTP/HTTPS (WebSocket i SSE działają przez named tunnel).

Cloudflare Tunnel connects your server to Cloudflare over **outbound-only connections** (`cloudflared` dials out on port 7844) — no inbound ports and no public IP required. A free Cloudflare plan is enough to publish HTTP/HTTPS apps (WebSocket and SSE work through a named tunnel).

Porty freeresta / freerest ports:

| Co / What | Port | Przez tunnel? / Via tunnel? |
|---|---|---|
| API (REST `/mock`, SOAP `/soap`, `/api`, `/connect`, `/mcp`) | 8300 | tak / yes (HTTP) |
| UI (Vite, proxy `/api`, `/mock`, `/soap` → 8300) | 5190 | tak / yes (HTTP) |
| Kafka (wbudowany broker / embedded broker) | 9092 | **nie** — surowe TCP / **no** — raw TCP |
| RabbitMQ / AMQP | 5672 | **nie** — surowe TCP / **no** — raw TCP |

**Ważne ograniczenie / Important limitation:** Cloudflare Tunnel (publiczne hostname'y) transferyje tylko HTTP/HTTPS — **nie wystawi surowego TCP**, więc Kafka (9092) i AMQP (5672) nie przejdą przez tunnel do zewnętrznych klientów. Dla nich potrzebne jest wystawienie portów wprost (przesunięcie portów na VPS/bramie, VPN) albo użycie HTTP API kanałów freeresta (`/api/topics/.../publish`, `/api/queues/.../messages`), które działa przez tunnel.

Cloudflare Tunnel (public hostnames) proxies HTTP/HTTPS only — it **cannot expose raw TCP**, so Kafka (9092) and AMQP (5672) will not reach external clients through a tunnel. For those, publish the ports directly (port forwarding on a VPS/gateway, VPN) or use freerest's channel HTTP API (`/api/topics/.../publish`, `/api/queues/.../messages`), which does work through a tunnel.

---

## Polska

### Instalacja `cloudflared`

Pobierz najnowszą wersję ze strony [Cloudflare Tunnel downloads](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/downloads/) (Windows: `cloudflared-stable-windows-amd64`) albo przez menedżera pakietów:

```powershell
winget install --id Cloudflare.cloudflared
# lub / or:
choco install cloudflared
```

Sprawdź: `cloudflared --version`.

### Wariant A: Quick Tunnel — bez konta, bez domeny

Najszybszy sposób wystawienia lokalnego freeresta. Nie wymaga konta Cloudflare.

```powershell
# Terminal 1 — API (8300):
cloudflared tunnel --url http://localhost:8300

# Terminal 2 — UI (5190):
cloudflared tunnel --url http://localhost:5190
```

Każda komenda wypisuje losowy adres, np. `https://seasonal-deck-organisms-sf.trycloudflare.com`. Otwórz adres UI w przeglądarce — proxy Vite'a przekieruje `/api`, `/mock`, `/soap` na API, więc UI działa w całości. Zewnętrzne aplikacje testowe powinny wołać **adres API** (drugi tunel), nie UI.

Ograniczenia Quick Tunele (za [dokumentacją Cloudflare](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/get-started/create-local-tunnel/)):

- Adres **zmienia się przy każdym restarcie** procesu.
- Brak gwarancji dostępności — to narzędzie do testów i developmentu, nie na produkcję.
- Maks. ok. 200 równoczesnych żądań; nadwyżka dostaje `429`.
- **Brak wsparcia SSE** — widok „Na żywo” (EventSource) nie działa przez Quick Tunnel; działa przez named tunnel.
- Możesz ograniczyć dostęp e-mailem (jednorazowy PIN): `cloudflared tunnel --url http://localhost:8300 --allowed-mail ty@example.com` (wymaga `cloudflared` ≥ 2026.9.2).

### Wariant B: Named Tunnel + własna domena

Wymaga konta Cloudflare i domeny dodanej do Cloudflare (nameservery domeny wskazują na Cloudflare — [full setup](https://developers.cloudflare.com/dns/zone-setups/full-setup/setup/)).

**Krok 1. Autentykacja**

```powershell
cloudflared tunnel login
```

Otwiera przeglądarkę; po zalogowaniu i wyborze domeny powstaje `%USERPROFILE%\.cloudflared\cert.pem`.

**Krok 2. Utwórz tunel**

```powershell
cloudflared tunnel create freerest
```

Powstaje plik poświadczeń `%USERPROFILE%\.cloudflared\<TUNNEL_UUID>.json`. Zapamiętaj UUID (albo nazwę `freerest`).

**Krok 3. Plik konfiguracyjny**

Utwórz `%USERPROFILE%\.cloudflared\config.yml`:

```yaml
tunnel: <TUNNEL_UUID>
credentials-file: C:\Users\<twoj-user>\.cloudflared\<TUNNEL_UUID>.json

ingress:
  - hostname: freerest.example.com        # UI
    service: http://localhost:5190
  - hostname: freerest-api.example.com    # API (mocki REST/SOAP dla aplikacji testowanej)
    service: http://localhost:8300
  - service: http_status:404               # reguła domyślna (obowiązkowa, ostatnia)
```

Dwa hostname'y na jednym tunelu: UI i API osobno. Zewnętrzne aplikacje testowe dostają adres API (`freerest-api.example.com`) — wtedy kontrakty systemów (adresy REST/SOAP/Kafka) są poprawne dla wywołujących z zewnątrz. Używaj **pojedynczych poddomen** (`freerest-api.example.com` jest OK; `a.b.example.com` wymaga płatnego Advanced Certificate).

**Krok 4. Routing DNS**

```powershell
cloudflared tunnel route dns freerest freerest.example.com
cloudflared tunnel route dns freerest freerest-api.example.com
```

Cloudflare sam tworzy rekordy CNAME `<hostname>` → `<TUNNEL_UUID>.cfargotunnel.com` (proxied).

**Krok 5. Uruchomienie**

Na start (w terminalu, na żywo):

```powershell
cloudflared tunnel run freerest
# lub / or:
cloudflared tunnel --config C:\Users\<user>\.cloudflared\config.yml run freerest
```

Jako usługa Windows (CMD admina):

```powershell
cd C:\Cloudflared\bin   # katalog z cloudflared.exe
cloudflared.exe service install
```

Usługa działa jako SYSTEM i szuka konfiguracji w profilu systemowym — zgodnie z [dokumentacją](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/get-started/) skopiuj `cert.pem` i `<UUID>.json` do `C:\Windows\System32\config\systemprofile\.cloudflared\` i popraw w rejestrze (`HKLM\SYSTEM\CurrentControlSet\Services\Cloudflared`, `ImagePath`) ścieżkę na `cloudflared.exe --config=...\config.yml tunnel run`. Zarządzanie: `sc start cloudflared`, `sc stop cloudflared`.

**Krok 6. Weryfikacja**

```powershell
cloudflared tunnel info freerest          # status tunea i połączeń
curl.exe https://freerest-api.example.com/api/systems
```

Otwórz `https://freerest.example.com` — UI ładuje się z certyfikatem Cloudflare (HTTPS wszędzie).

**Wskazówka: `FREEREST_PUBLIC_HOST`**

`public_base()` buduje adresy kontraktów jako `scheme://FREEREST_PUBLIC_HOST:8300`. Za tunnellem **zostaw `FREEREST_PUBLIC_HOST` puste** — wtedy adresy w kontraktach systemów wyjdą z nagłówka `Host` (czyli publiczny hostname tunea) i będą poprawne dla wywołujących z zewnątrz. Ustawiaj je tylko przy wystawianiu portu 8300 wprost do sieci (LAN/VPS), gdy chcesz wymusić inną nazwę/IP.

**Uwaga o MCP:** serwery MCP (`/mcp/system/...`, `/mcp/connector/...`) działają przez tunnel jak zwykły HTTP. Przeglądarka z obcego Origin jest odrzucana (403 `mcp.origin_denied`) — to celowe zachowanie freerestu, niezwiązane z tunnellem. Klienci MCP poza przeglądarką (bez nagłówka Origin) działają.

---

## English

### Installing `cloudflared`

Download the latest release from the [Cloudflare Tunnel downloads page](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/downloads/) (Windows: `cloudflared-stable-windows-amd64`), or use a package manager:

```powershell
winget install --id Cloudflare.cloudflared
# or:
choco install cloudflared
```

Check: `cloudflared --version`.

### Variant A: Quick Tunnel — no account, no domain

The fastest way to expose a local freerest; no Cloudflare account required.

```powershell
# Terminal 1 — API (8300):
cloudflared tunnel --url http://localhost:8300

# Terminal 2 — UI (5190):
cloudflared tunnel --url http://localhost:5190
```

Each command prints a random address such as `https://seasonal-deck-organisms-sf.trycloudflare.com`. Open the UI address in a browser — the Vite proxy forwards `/api`, `/mock`, `/soap` to the API, so the UI works end to end. External test applications should call the **API address** (the second tunnel), not the UI one.

Limitations (per Cloudflare docs):

- The address **changes on every restart**.
- No uptime guarantee — a testing/development aid, not for production.
- ~200 in-flight requests maximum; extras get `429`.
- **No SSE support** — the "Live" view (EventSource) won't stream through a Quick Tunnel; it works through a named tunnel.
- You can gate access by email (one-time PIN): `cloudflared tunnel --url http://localhost:8300 --allowed-mail you@example.com` (requires `cloudflared` ≥ 2026.9.2).

### Variant B: Named Tunnel + custom domain

Requires a Cloudflare account and a domain added to Cloudflare with its nameservers pointed at Cloudflare ([full setup](https://developers.cloudflare.com/dns/zone-setups/full-setup/setup/)).

**Step 1. Authenticate**

```powershell
cloudflared tunnel login
```

Opens a browser; after signing in and selecting your domain, `%USERPROFILE%\.cloudflared\cert.pem` is created.

**Step 2. Create a tunnel**

```powershell
cloudflared tunnel create freerest
```

This creates the credentials file `%USERPROFILE%\.cloudflared\<TUNNEL_UUID>.json`. Remember the UUID (or the name `freerest`).

**Step 3. Configuration file**

Create `%USERPROFILE%\.cloudflared\config.yml`:

```yaml
tunnel: <TUNNEL_UUID>
credentials-file: C:\Users\<you>\.cloudflared\<TUNNEL_UUID>.json

ingress:
  - hostname: freerest.example.com        # UI
    service: http://localhost:5190
  - hostname: freerest-api.example.com    # API (REST/SOAP mocks for the app under test)
    service: http://localhost:8300
  - service: http_status:404               # catch-all rule (required, last)
```

Two hostnames on one tunnel: UI and API separately. External test applications get the API address (`freerest-api.example.com`) so system contracts (REST/SOAP/Kafka addresses) are correct for callers from outside. Use **single-level subdomains** (`freerest-api.example.com` is fine; `a.b.example.com` requires a paid Advanced Certificate).

**Step 4. DNS routing**

```powershell
cloudflared tunnel route dns freerest freerest.example.com
cloudflared tunnel route dns freerest freerest-api.example.com
```

Cloudflare automatically creates CNAME records `<hostname>` → `<TUNNEL_UUID>.cfargotunnel.com` (proxied).

**Step 5. Run**

First run (foreground, in a terminal):

```powershell
cloudflared tunnel run freerest
# or:
cloudflared tunnel --config C:\Users\<you>\.cloudflared\config.yml run freerest
```

As a Windows service (admin CMD):

```powershell
cd C:\Cloudflared\bin   # directory holding cloudflared.exe
cloudflared.exe service install
```

The service runs as SYSTEM and looks for configuration under the system profile — per Cloudflare docs, copy `cert.pem` and `<UUID>.json` to `C:\Windows\System32\config\systemprofile\.cloudflared\` and adjust the registry entry (`HKLM\SYSTEM\CurrentControlSet\Services\Cloudflared`, `ImagePath`) to `cloudflared.exe --config=...\config.yml tunnel run`. Manage with `sc start cloudflared` / `sc stop cloudflared`.

**Step 6. Verify**

```powershell
cloudflared tunnel info freerest          # tunnel status and connections
curl.exe https://freerest-api.example.com/api/systems
```

Open `https://freerest.example.com` — the UI loads with Cloudflare's certificate (HTTPS everywhere).

**Tip: `FREEREST_PUBLIC_HOST`**

`public_base()` builds contract addresses as `scheme://FREEREST_PUBLIC_HOST:8300`. Behind a tunnel, **leave `FREEREST_PUBLIC_HOST` empty** — contract addresses then derive from the `Host` header (the tunnel's public hostname) and are correct for external callers. Only set it when publishing port 8300 directly to a network (LAN/VPS) and you need to force a specific name/IP.

**Note on MCP:** MCP servers (`/mcp/system/...`, `/mcp/connector/...`) work through the tunnel like any HTTP route. Browsers from a foreign Origin are rejected (403 `mcp.origin_denied`) — intentional freerest behavior, unrelated to the tunnel. Non-browser MCP clients (no Origin header) work.

### Kafka and RabbitMQ behind Cloudflare

The embedded brokers speak raw TCP (Kafka protocol on 9092, AMQP 0-9-1 on 5672) and **cannot be proxied by Cloudflare Tunnel public hostnames** (HTTP/HTTPS only). Options:

- Publish ports 9092/5672 directly (port forward on a VPS/gateway, or a VPN such as Cloudflare Zero Trust WARP private-network routes if you need authenticated access).
- Use freerest's channel **HTTP API** instead, which travels through the tunnel fine: publish with `POST /api/topics/{slug}/publish`, consume with `GET /api/topics/{slug}/consume?group=...`, queues with `POST /api/queues/{slug}/messages` and `POST /api/queues/{slug}/consume`.