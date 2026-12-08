/** systems: ekrany systemów i usług oraz podgląd, jak się do systemu dostać. */

import { useEffect, useState } from "react";
import { api, apiMessage } from "../../shared/api";
import { registerMessages } from "../../shared/i18n";

registerMessages({
  "sys.add": "Dodaj system",
  "sys.name": "Nazwa systemu",
  "sys.apiName": "Nazwa API",
  "sys.description": "Opis",
  "sys.services": "Usługi",
  "sys.addService": "Dodaj usługę",
  "sys.slug": "Slug",
  "sys.type": "Typ kanału",
  "sys.access": "Jak się dostać",
  "sys.accessHint": "Adres każdej usługi, jej endpointy i klucz dostępu.",
  "sys.channels": "Kanały tego systemu",
  "sys.channelsHint": "Co ten system wypuszcza poza REST-em i co publikuje dany endpoint — zarządzane tutaj, nie obok.",
  "sys.addChannel": "Dodaj kanał",
  "sys.sumTopics": "tematy",
  "sys.sumQueues": "kolejki",
  "sys.sumEmpty": "nic nie wystawia",
  "sys.addRest": "Dodaj usługę REST",
  "sys.addSoap": "Dodaj usługę SOAP",
  "sys.addTopic": "Dodaj temat",
  "sys.addQueue": "Dodaj kolejkę",
  "sys.topicName": "Nazwa tematu",
  "sys.queueName": "Nazwa kolejki",
  "sys.serviceName": "Nazwa usługi",
  "sys.export": "Eksportuj",
  "sys.exportHint": "Plik JSON z definicją systemu (usługi, endpointy, kanały, obiekty). Wczytasz go w Paczkach.",
  "sys.exportName": "Nazwa paczki",
  "sys.exportDescription": "Opis paczki",
  "sys.errorTemplate": "Format odpowiedzi błędu",
  "sys.errorTemplateHint":
    "Szablon każdego błędu REST tej usługi (walidacja, reguły pól, awarie). Bindingi: {{error.status}}, {{error.code}}, {{error.message}}, {{error.issues}}. Puste: {\"error\": {\"code\", \"message\", \"issues\"}}.",
  "sys.channelKind": "Rodzaj kanału",
  "sys.channelName": "Nazwa kanału",
  "sys.noAccess": "System nie ma jeszcze żadnej usługi.",
  "sys.noChannel": "Ten system nie udostępnia tematu ani kolejki.",
  "sys.published": "publikuje",
  "sys.pick": "System",
  "sys.ownerNone": "Bez systemu",
  "sys.noAuth": "bez klucza",
  "sys.delay": "Opóźnienie",
  "sys.delayHint": "Freerest czeka tyle przed odpowiedzią. Liczba to milisekundy: 200, 100-300, 2s, 1-3s.",
  "sys.fault": "Usługa działa niepoprawnie",
  "sys.faultStatus": "Kod degradacji",
  "sys.faultCode": "Kod błędu degradacji",
  "sys.faultMsg": "Komunikat degradacji",
  "sys.authFault": "Autowybór błędu autoryzacji",
  "sys.endpoints": "Endpointy",
  "sys.endpoint": "Endpoint",
  "sys.request": "Żądanie",
  "sys.settings": "Konfiguracja",
  "sys.addEndpoint": "Dodaj endpoint",
  "sys.method": "Metoda",
  "sys.path": "Ścieżka",
  "sys.operation": "Operacja",
  "sys.tester": "Tester",
  "sys.calls": "Wywołania",
  "sys.send": "Wykonaj",
  "sys.deleteSystem": "Usuń system",
  "sys.deleteSystemConfirm":
    "Usunąć system wraz z jego usługami i endpointami. Kanały, które udostępniał, zostaną bez dawcy.",
  "sys.deleteService": "Usuń usługę",
  "sys.deleteEndpoint": "Usuń endpoint",
  "sys.objects": "Obiekty systemu",
  "sys.addObject": "Dodaj obiekt",
  "sys.noObjects": "System nie ma jeszcze żadnych obiektów.",
  "sys.activity": "Kto się łączy",
  "sys.activityHint":
    "Ostatnie wejścia na system: żądania REST/SOAP z adresem klienta i publikacje na jego kanały. Odświeża się samo.",
  "sys.noActivity": "Nikt się jeszcze nie łączył.",
  "sys.activityMore": "Pokaż więcej",
  "sys.refresh": "Odśwież",
  "sys.readonly": "tylko podgląd",
  "sys.object": "Obiekt",
  "sys.bindingHelp":
    "Wartości z żądania wklejasz Placeholderem: {{request.body.pole}}, {{request.path.id}}, {{record.pole}}.",
});

export type SystemDef = {
  id: string;
  slug: string;
  name: string;
  description: string;
  folder: string;
  /** ile czego system wystawia: endpointy REST, operacje SOAP, tematy, kolejki */
  summary?: { rest: number; soap: number; kafka: number; rabbit: number } | null;
};
export type Service = {
  id: string;
  slug: string;
  type: string;
  description: string;
  delay: string;
  fault_enabled: boolean;
  fault_mode?: string;
  fault_delay?: string;
  fault_status: number;
  fault_code: string;
  fault_message: string;
  /** własne ciało odpowiedzi awarii (JSON z bindingami {{error.*}}) */
  fault_body?: string;
  /** wartości per tryb awarii: {tryb: {status, code, message, delay, body}}; puste pole = domyślne trybu */
  fault_presets?: Record<string, { status?: number; code?: string; message?: string; delay?: string; body?: string }>;
  /** szablon każdej odpowiedzi błędu REST tej usługi */
  error_template?: string;
  auth_fault_enabled: boolean;
  auth_fault_status: number;
  auth_fault_code: string;
  auth_fault_message: string;
  managed_object?: string;
  readonly?: boolean;
};
export type Endpoint = {
  id: string;
  service_id: string;
  method: string;
  path: string;
  spec: Record<string, unknown>;
  managed_object?: string;
  readonly?: boolean;
};
export type AccessEndpoint = {
  id: string;
  method: string;
  path: string;
  url: string;
  auth_header: string;
  auth_expected: string;
  publish_topic: string;
  publish_queue: string;
  /** format wysyłki zwrotnej (json albo soap), pusty = brak */
  publish_webhook?: string;
  fault_mode?: string;
  managed_object?: string;
};
export type AccessObject = {
  id: string;
  key: string;
  name: string;
  description: string;
  fields: { key: string; label?: string }[];
};
export type Access = {
  system: SystemDef;
  services: {
    id?: string;
    slug: string;
    type: string;
    description?: string;
    fault_mode?: string;
    base_url: string;
    managed_object?: string;
    readonly?: boolean;
    endpoints: AccessEndpoint[];
  }[];
  topics: ChannelDef[];
  queues: ChannelDef[];
  objects?: AccessObject[];
  exchanges?: { name: string; type: string }[];
  brokers?: { kafka: string; kafka_error?: string; rabbitmq: string; rabbitmq_error?: string };
  api_base?: string;
};
/** Kanał (temat Kafka albo kolejka Rabbit) wraz z systemem, który go udostępnia. */
export type ChannelDef = {
  id: string;
  slug: string;
  name: string;
  system: string;
  channel: string;
  managed_object?: string;
  readonly?: boolean;
  dead_letter_of?: string;
  config?: { state?: string; partitions?: number };
  queue_type?: string;
  exchange?: string;
  routing_key?: string;
};

/** Wpis aktywności systemu: czyjeś żądanie REST/SOAP albo publikacja na kanał. */
export type ActivityItem = {
  at: string;
  kind: string;
  client: string;
  target: string;
  status: number | null;
};

/** Lista systemów — potrzebna tam, gdzie kanał musi wskazać swojego dawcę. */
export function useSystems() {
  const [systems, setSystems] = useState<SystemDef[]>([]);
  const [error, setError] = useState("");
  const reload = () =>
    void api<SystemDef[]>("/api/systems")
      .then((list) => {
        setSystems(list);
        setError("");
      })
      .catch((e: unknown) => {
        setSystems([]);
        setError(apiMessage(e));
      });
  useEffect(reload, []);
  return { systems, reload, error };
}

export { SystemsListPage } from "./list-page";
export { SystemDetailPage } from "./system-page";
