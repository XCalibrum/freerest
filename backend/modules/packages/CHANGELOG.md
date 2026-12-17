# CHANGELOG — packages

## 0.14.0
- Import przyjmuje mapę `rename_channels` (stara nazwa → nowa): tematy, kolejki, exchange, bindingi, argumenty `x-dead-letter-*` i odwołania w endpointach (`publish.topic/queue`) oraz łącznikach dostają nowe nazwy; DLQ `{q}.dlq` i DLX `{q}.dlx` idą za kolejką. Zajęta nowa nazwa → 409 `packages.channel_taken`, dwie te same → 400 `packages.channel_duplicate`, zanim cokolwiek się zmieni. Kopia systemu obok oryginału nie przepina już jego kanałów.
- Seedy `aml` i `kyc` zgodne z konfiguracją używaną przez ABPM: AML przyjmuje `clientId` (odmowa dla `DEMO-SANCTION-001`, rewizja dla sufiksu `9`, bez limitu co 5. żądanie i bez numerów podobnych do PESEL), decyzja KYC ma w kontrakcie `verificationId`, `status` i `documentNumber`.

## 0.13.1
- Teksty widoczne dla użytkownika bez nazw produktów: zamiast nich „tematy” i „kolejki”, zamiast „broker” — „serwer”.

## 0.13.0
- Eksport i import zachowują `mcp_excluded` systemu i łącznika.

## 0.12.0
- Eksport i import zachowują `mcp_enabled` systemu i łącznika (D41). Paczka bez tego pola zakłada wyłączone.

## 0.11.0
- Paczka `integrator-demo` w modelu łącznika v2: jeden łącznik `crm` (usługa `klient`: utworzenie i pobranie klienta → bank), błędy mapowane na błędy B.

## 0.10.0
- Obiekt w paczce niesie `publish_expand` (eksport i import); `reverse_name` jedzie w polach bez zmian.

## 0.9.0
- Klucz `connectors` (R20, przez port `ConnectorPackager` podpinany w `wiring.py`, bez zależności packages → connectors): eksport bez sekretów (poświadczenie jako `{name, kind}`), import dopasowuje poświadczenie po nazwie,
  brak poświadczenia = łącznik wyłączony i ostrzeżenie „Uzupełnij poświadczenie” w `warnings`. Łącznik o tym samym kluczu jest podmieniany.
- Paczka bez systemu (sam eksport łączników) zakłada tylko łączniki. `GET /api/packages/connectors/{ref}/export` (pojedynczy łącznik).
- Seed `integrator-demo`: system CRM (A), łączniki `crm-klient` i `crm-klient-pobierz` do paczki `klienty` z mappingiem
  Salesforce → bank i regułami błędów 404/409/503, poświadczenie bearer „Bank API (demo)” do utworzenia po imporcie.

## 0.8.0
- Eksport usług zawiera `fault_body` i `error_template`.

## 0.7.0
- Paczki „Próba E2E” do integracji z ABPM (folder „Próba E2E”): `e2e-sklep` (REST, webhook JSON, potwierdzenie zgłoszenia), `e2e-biuro` (SOAP, wysyłka koperty SOAP), `e2e-mobile` (temat Kafki `e2e-zgloszenia`), `e2e-callcenter` (kolejka RabbitMQ `e2e-zgloszenia-cc`). Wspólny obiekt `e2e-zgloszenie` i ten sam kształt ładunku (`zrodlo`, `korelacja`, `dane`).

## 0.6.0
- W7: paczka niesie konfigurację tematów (config), exchange, kolejki z typem/argumentami/stanem i bindingi; tematy DLT/retry odtwarza konfiguracja; tryb awarii usługi (fault_mode, fault_delay).

## 0.5.0
- Eksport paczki dołącza obiekty, do których odwołują się zachowania endpointów (`behavior.object`), z polami i folderami; import je odtwarza.
- Paczka trzyma pełny opis awarii usługi (także `auth_fault_status/code/message`) i folder systemu; dawniej eksport gubił katalogi i szczegóły błędu autoryzacji.

## 0.3.0
- Plomba instalacji: tabela `package_installs`, lista paczek zwraca `installed` i `installed_at`, podgląd paczki też pokazuje stan.

## 0.2.0
- Paczka obsługuje kolejki (`queues`) i zwraca je w eksporcie razem z tematami.

## 0.1.0
- Format paczki, instalacja idempotentna, galeria seedów, eksport systemu.

