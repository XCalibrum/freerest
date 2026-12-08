# CHANGELOG — mapping

## 0.4.0 (2026-12-07)
- `xslt.py`: bezpieczne XSLT 1.0, JSON ↔ XML, maskowanie XML (D40). Nowa zależność `lxml`.

## 0.3.0
- `POST /api/mapping/tree` (`{schema}` → drzewo pól) dla edytora mappingu (F14).

## 0.2.0
- Źródła schematów (`sources`): definicja OpenAPI/WSDL/AsyncAPI (lista operacji, schemat żądania, parametrów i odpowiedzi
  per status), endpoint freerest (ciało z parametrów i referencji, odpowiedź pozytywna i negatywne), obiekt, próbka JSON albo XML (koperta SOAP).
- API `/api/mapping/**`: `GET transforms`, `POST operations`, `POST schema/from-definition`, `GET schema/from-endpoint/{id}`,
  `GET schema/from-object/{key}`, `POST schema/from-sample`, `POST preview` (wynik i problemy na żywo).

## 0.1.0
- Czysty silnik mappingu (D35): ścieżki z `[]`, reguły `source`/`const`/`template` z transformacjami, `foreach` (także zagnieżdżony),
  drzewo schematu z `$ref`/`allOf`/`oneOf`/`items`, `infer_schema`, katalog 14 transformacji, walidacja pokrycia celu.
