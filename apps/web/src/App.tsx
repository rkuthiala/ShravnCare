import { Navigate, Route, Routes } from "react-router-dom";
import { ConsoleLayout } from "./components/ConsoleLayout";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { AuthProvider, useAuth, type AuthSession } from "./features/auth/AuthProvider";
import { ROUTE_ROLES } from "./features/auth/roles";
import { LoginPage } from "./features/auth/LoginPage";
import { CareerLadderPage } from "./features/career/CareerLadderPage";
import { HomeAuditRetrofitPage } from "./features/home-audit/HomeAuditRetrofitPage";
import { InstitutionConsolePage } from "./features/institution/InstitutionConsolePage";
import { LedgersPage } from "./features/ledgers/LedgersPage";
import { MasterAdminPage } from "./features/master-admin/MasterAdminPage";
import { PrivacyCenterPage } from "./features/privacy/PrivacyCenterPage";
import { PublicReportPage } from "./features/public-report/PublicReportPage";
import { SevaConsolePage } from "./features/seva/SevaConsolePage";
import { I18nProvider } from "./i18n/I18nProvider";

function ProtectedRoute({
  children,
  allowedRoles,
}: {
  children: JSX.Element;
  allowedRoles: readonly string[];
}) {
  const { isAuthenticated, hasAnyRole } = useAuth();
  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }
  if (!hasAnyRole(allowedRoles)) {
    return (
      <ConsoleLayout>
        <section className="panel p-6 max-w-lg" role="alert">
          <h1 className="text-lg font-semibold text-ink mb-2">Access restricted</h1>
          <p className="text-sm text-ink-muted">
            Your assigned role does not have permission to view this operations view.
          </p>
        </section>
      </ConsoleLayout>
    );
  }
  return <ConsoleLayout>{children}</ConsoleLayout>;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/report/:token" element={<PublicReportPage />} />
      <Route
        path="/privacy-center"
        element={
          <ProtectedRoute allowedRoles={ROUTE_ROLES.privacy}>
            <PrivacyCenterPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/care"
        element={
          <ProtectedRoute allowedRoles={ROUTE_ROLES.care}>
            <SevaConsolePage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/home-audit"
        element={
          <ProtectedRoute allowedRoles={ROUTE_ROLES.homeAudit}>
            <HomeAuditRetrofitPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/career"
        element={
          <ProtectedRoute allowedRoles={ROUTE_ROLES.career}>
            <CareerLadderPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/ledgers"
        element={
          <ProtectedRoute allowedRoles={ROUTE_ROLES.ledgers}>
            <LedgersPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/institution"
        element={
          <ProtectedRoute allowedRoles={ROUTE_ROLES.institution}>
            <InstitutionConsolePage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/master-admin"
        element={
          <ProtectedRoute allowedRoles={ROUTE_ROLES.masterAdmin}>
            <MasterAdminPage />
          </ProtectedRoute>
        }
      />
      <Route path="*" element={<Navigate to="/care" replace />} />
    </Routes>
  );
}

export function App({ initialSession = null }: { initialSession?: AuthSession | null }) {
  return (
    <ErrorBoundary>
      <I18nProvider>
        <AuthProvider initialSession={initialSession}>
          <AppRoutes />
        </AuthProvider>
      </I18nProvider>
    </ErrorBoundary>
  );
}
