import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppLayout } from "../layouts/AppLayout";
import { CaseDetailsPage } from "../pages/CaseDetailsPage";
import { CreateInvestigationPage } from "../pages/CreateInvestigationPage";
import { DashboardPage } from "../pages/DashboardPage";
import { DatasetEvaluationPage } from "../pages/DatasetEvaluationPage";
import { EntityExplorerPage } from "../pages/EntityExplorerPage";
import { EventTimelinePage } from "../pages/EventTimelinePage";
import { EvidenceCorrelationsPage } from "../pages/EvidenceCorrelationsPage";
import { EvidenceManagementPage } from "../pages/EvidenceManagementPage";
import { InvestigationsPage } from "../pages/InvestigationsPage";
import { RelationshipGraphPage } from "../pages/RelationshipGraphPage";
import { ReportsPage } from "../pages/ReportsPage";
import { SettingsPage } from "../pages/SettingsPage";
import { SuspiciousFindingsPage } from "../pages/SuspiciousFindingsPage";
import { CaseProvider } from "./CaseContext";
import { NotificationProvider } from "./NotificationContext";

export function App() {
  return (
    <NotificationProvider>
      <CaseProvider>
        <BrowserRouter>
          <Routes>
            <Route element={<AppLayout />}>
              <Route path="/" element={<DashboardPage />} />
              <Route path="/investigations" element={<InvestigationsPage />} />
              <Route path="/investigations/new" element={<CreateInvestigationPage />} />
              <Route path="/cases/:caseId" element={<CaseDetailsPage />} />
              <Route path="/evidence" element={<EvidenceManagementPage />} />
              <Route path="/entities" element={<EntityExplorerPage />} />
              <Route path="/correlations" element={<EvidenceCorrelationsPage />} />
              <Route path="/timeline" element={<EventTimelinePage />} />
              <Route path="/findings" element={<SuspiciousFindingsPage />} />
              <Route path="/graph" element={<RelationshipGraphPage />} />
              <Route path="/reports" element={<ReportsPage />} />
              <Route path="/research" element={<DatasetEvaluationPage />} />
              <Route path="/settings" element={<SettingsPage />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </CaseProvider>
    </NotificationProvider>
  );
}

export default App;
