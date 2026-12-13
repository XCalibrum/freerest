import { Route, Routes, Navigate } from "react-router-dom";
import { BrokersCard } from "./modules/channels";
import { AppShell, SettingsPage } from "./modules/shell";
import { ObjectDetailPage, ObjectFormPage, ObjectRecordsPage, ObjectsListPage } from "./modules/objects";
import { SystemsListPage, SystemDetailPage } from "./modules/systems";
import { ServiceDetailPage } from "./modules/systems/service-page";
import { EndpointEditor } from "./modules/systems/endpoint-editor";
import { EventDetailPage, TopicsListPage } from "./modules/events";
import { QueueDetailPage, QueuesListPage } from "./modules/queues";
import { PackagesListPage, PackageDetailPage } from "./modules/packages";
import { OpenApiImportPage } from "./modules/openapi";
import { ConnectorPage, ConnectorsListPage, OperationPage, RoutePage } from "./modules/connectors";
import { CredentialsPage } from "./modules/credentials";
import { MapperPage } from "./modules/mapper";
import { LivePage } from "./modules/live";
import { McpServersList } from "./modules/mcp";
import { AgentPage, AgentSettingsCard } from "./modules/agent";

export default function App() {
  return (
    <AppShell>
      <Routes>
        <Route path="/" element={<Navigate to="/systemy" replace />} />
        <Route path="/systemy" element={<SystemsListPage />} />
        <Route path="/systemy/:sysSlug" element={<SystemDetailPage />} />
        <Route path="/systemy/:sysSlug/uslugi/:svcSlug" element={<ServiceDetailPage />} />
        <Route path="/systemy/:sysSlug/uslugi/:svcSlug/endpointy/:epId" element={<EndpointEditor />} />
        <Route path="/obiekty" element={<ObjectsListPage />} />
        <Route path="/obiekty/nowy" element={<ObjectFormPage />} />
        <Route path="/obiekty/:key/edytuj" element={<ObjectFormPage />} />
        <Route path="/obiekty/:key" element={<ObjectDetailPage />} />
        <Route path="/obiekty/:key/rekordy" element={<ObjectRecordsPage />} />
        <Route path="/systemy/:sysSlug/obiekty/:key/rekordy" element={<ObjectRecordsPage />} />
        <Route path="/systemy/:sysSlug/obiekty/:key" element={<ObjectDetailPage />} />
        <Route path="/systemy/:sysSlug/eventy/:topicSlug" element={<EventDetailPage />} />
        <Route path="/systemy/:sysSlug/kolejki/:queueSlug" element={<QueueDetailPage />} />
        <Route path="/tematy" element={<TopicsListPage />} />
        <Route path="/tematy/:topicSlug" element={<EventDetailPage />} />
        <Route path="/kolejki" element={<QueuesListPage />} />
        <Route path="/kolejki/:queueSlug" element={<QueueDetailPage />} />
        <Route path="/na-zywo" element={<LivePage />} />
        <Route path="/paczki" element={<PackagesListPage />} />
        <Route path="/paczki/:slug" element={<PackageDetailPage />} />
        <Route path="/lacznik" element={<ConnectorsListPage />} />
        <Route path="/lacznik/poswiadczenia" element={<CredentialsPage />} />
        <Route path="/lacznik/:slug" element={<ConnectorPage />} />
        <Route path="/lacznik/:slug/operacja/:opId" element={<OperationPage />} />
        <Route path="/lacznik/:slug/polaczenie/:opId" element={<RoutePage />} />
        <Route path="/lacznik/:slug/polaczenie/:opId/mapowanie/blad/:ruleIdx" element={<MapperPage />} />
        <Route path="/lacznik/:slug/polaczenie/:opId/mapowanie/:side" element={<MapperPage />} />
        <Route path="/import" element={<OpenApiImportPage />} />
        <Route path="/agent/:id?" element={<AgentPage />} />
        <Route
          path="/ustawienia"
          element={
            <SettingsPage
              extra={
                <div className="grid gap-4">
                  <BrokersCard extra={<McpServersList />} />
                  <AgentSettingsCard />
                </div>
              }
            />
          }
        />
      </Routes>
    </AppShell>
  );
}


