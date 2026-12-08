# CHANGELOG — openapi

## 0.5.1
- Teksty widoczne dla użytkownika bez nazw produktów: zamiast nich „tematy” i „kolejki”, zamiast „broker” — „serwer”.

## 0.5.0
- `operation_schemas(definition)`: lista operacji z samodzielnymi schematami (bez `$ref`) ciała żądania, parametrów
  (path/query/header) i odpowiedzi każdego statusu (także 4xx). WSDL: żądanie, odpowiedź i Fault, AsyncAPI: payload kanału.
  Źródło drzew edytora mappingu łączników (R19). `wsdl.shape_schema` zamienia kształt XSD na JSON Schema.

## 0.4.0
- Import OpenAPI 3.2: operacje z nową metodą HTTP `query` (bezpieczne żądanie z ciałem, np. przykład „3.2-query-example” z learn.openapis.org) importują się jako endpoint `QUERY` i mock na nie odpowiada (dodatkowo `runtime` akceptuje metodę `QUERY` w `/mock/**`, a edytor endpointu ma `QUERY` wśród metod).
- Komunikat błędu importu (podgląd/zapis) pokazuje teraz konkretny powód z serwera, nie ogólnik „Definicja jest niepoprawna.”.
- W polu definicji można wkleić **adres URL** (np. `https://…/swagger.json`) — importer pobiera treść i konwertuje ją dalej (podgląd i zapis).

## 0.3.0
- Przećwiczony import formatów: OpenAPI 3.0/3.1, Swagger 2.0, WSDL 1.1 (SOAP 1.1/1.2, ref, extension, rpc), AsyncAPI 2.x/3.0 (Kafka/AMQP). Kontrakt z definicji zachowany (nazwy pól, statusy, lista jako tablica, 204 bez ciała, przykłady odpowiedzi). Naprawione: wywrotka na parametrach ścieżki, ignorowane definitions/in:body, brak object w get/update, brak DELETE, echo żądania jako odpowiedź WSDL.

## 0.2.0
- Import WSDL 1.1 (XML z XSD): `convert_wsdl` mapuje complexType'y na obiekty z polami, operacje portType na endpointy SOAP z parametrami z ciała i szablonem odpowiedzi; `parse_definition` wybiera konwerter po treści (XML czy JSON/YAML).
- Round-trip: eksport paczki z zaimportowanej definicji i ponowny import dają identyczny model (test).

## 0.1.0
- Konwersja OpenAPI/Swagger na paczkę, podgląd i import przez API.
