import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { App } from "../App";
import { apiClient, ApiError, setAccessToken } from "../api/client";
import type { AuthSession } from "../features/auth/AuthProvider";

const ADMIN_SESSION: AuthSession = {
  refreshToken: "ref_admin",
  userId: "00000000-0000-0000-0000-000000000001",
  tenantId: "00000000-0000-0000-0000-000000000010",
  roles: ["master_admin", "platform_finance", "hospital_group_admin", "institution_admin", "care_coordinator"],
  operatorId: null,
};

function renderApp(initialRoute: string, session: AuthSession | null = ADMIN_SESSION) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[initialRoute]}>
        <App initialSession={session} />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("ShravnCare Web Branch, Error & RBAC Coverage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    setAccessToken(null);
    vi.spyOn(apiClient, "getHealth").mockResolvedValue({
      status: "ok",
      version: "2.0.0",
      platform: "shravan_care",
      ws_connections: 1,
    });
  });

  it("enforces unauthenticated redirect and role-restricted alert in App.tsx + logout in ConsoleLayout", async () => {
    // 1. Unauthenticated -> /login
    const unauth = renderApp("/care", null);
    expect(screen.getByText(/Sign in to ShravnCare/i)).toBeInTheDocument();
    unauth.unmount();

    // 2. Role restricted on /master-admin for care_coordinator
    const limited: AuthSession = {
      ...ADMIN_SESSION,
      roles: ["care_coordinator"],
    };
    const logoutSpy = vi.spyOn(apiClient, "logout").mockResolvedValue(undefined);
    const restr = renderApp("/master-admin", limited);
    expect(screen.getByText(/Access restricted/i)).toBeInTheDocument();

    // Sign out button
    fireEvent.click(screen.getByRole("button", { name: /Sign out/i }));
    await waitFor(() => expect(logoutSpy).toHaveBeenCalled());
    restr.unmount();
  });

  it("covers LoginPage validation, Google sign-in callback, and Change Number", async () => {
    vi.stubEnv("VITE_GOOGLE_CLIENT_ID", "test-client-id.apps.googleusercontent.com");
    const googleSpy = vi.spyOn(apiClient, "googleLogin").mockResolvedValue({
      access_token: "ga",
      refresh_token: "gr",
      token_type: "bearer",
      user_id: "u1",
      tenant_id: "t1",
      roles: ["master_admin"],
      email: "admin@shravncare.in",
    });
    vi.spyOn(apiClient, "getSevaCatalog").mockResolvedValue({
      total: 0,
      live_v1_count: 0,
      partner_escalated_count: 0,
      items: [],
    });
    vi.spyOn(apiClient, "getSevaPlans").mockResolvedValue({ total: 0, plans: [] });
    vi.spyOn(apiClient, "listEmergencyEscalations").mockResolvedValue({ items: [] });
    vi.spyOn(apiClient, "listSlaBreaches").mockResolvedValue({ items: [] });

    let capturedCb: ((resp: { credential?: string }) => void) | null = null;
    (window as unknown as { google?: unknown }).google = {
      accounts: {
        id: {
          initialize: (cfg: { callback: (resp: { credential?: string }) => void }) => {
            capturedCb = cfg.callback;
          },
          prompt: () => {
            capturedCb?.({ credential: "google-id-token-123" });
          },
        },
      },
    };

    const view = renderApp("/login", null);
    // Invalid phone validation
    fireEvent.change(screen.getByLabelText(/Mobile number/i), { target: { value: "bad" } });
    fireEvent.click(screen.getByRole("button", { name: /Send OTP/i }));
    expect(screen.getByRole("alert")).toBeInTheDocument();

    // Language toggle on LoginPage
    fireEvent.click(screen.getByRole("button", { name: /हिन्दी/i }));
    fireEvent.click(screen.getByRole("button", { name: /English/i }));

    // Google OAuth happy path
    fireEvent.click(screen.getByRole("button", { name: /Continue with Google/i }));
    await waitFor(() => expect(googleSpy).toHaveBeenCalled());
    view.unmount();
    vi.unstubAllEnvs();
  });

  it("covers InstitutionConsolePage pricing mode, add beneficiary, CSV export, and org group rollup", async () => {
    vi.spyOn(apiClient, "getCareOpsSummary").mockResolvedValue({
      active_practitioners: 5,
      total_households: 10,
      active_subscriptions: 8,
      total_visits: 20,
      completed_visits: 18,
      emergency_escalations: 1,
      sla_breaches: 0,
    });
    vi.spyOn(apiClient, "getPricingMode").mockResolvedValue({
      tenant_id: ADMIN_SESSION.tenantId!,
      pricing_mode: "govt_mandated_all",
    });
    vi.spyOn(apiClient, "setPricingMode").mockResolvedValue({
      tenant_id: ADMIN_SESSION.tenantId!,
      pricing_mode: "free_all",
    });
    vi.spyOn(apiClient, "listBeneficiaries").mockResolvedValue({
      tenant_id: ADMIN_SESSION.tenantId!,
      total: 0,
      items: [],
    });
    vi.spyOn(apiClient, "addBeneficiary").mockResolvedValue({
      id: "b-new",
      tenant_id: ADMIN_SESSION.tenantId!,
      phone: "+919876543210",
      member_id: "M9",
      label: "Senior",
      active: true,
      valid_until: null,
    });
    vi.spyOn(apiClient, "downloadStatementCsv").mockResolvedValue("a,b\n1,2");
    vi.spyOn(apiClient, "getOrgGroupRollup").mockResolvedValue({
      org_group_id: "00000000-0000-0000-0000-000000000099",
      org_group_name: "Tricity Group",
      branch_count: 3,
      total_bookings: 40,
      completed_bookings: 38,
      sla_compliance_pct: 95,
      active_sanitization_holds: 0,
      seva_enrollments: 24,
    });
    URL.createObjectURL = vi.fn(() => "blob:test");
    URL.revokeObjectURL = vi.fn();

    const view = renderApp("/institution");
    await waitFor(() => expect(screen.getByText(/Home-Care Operations Summary/i)).toBeInTheDocument());

    // Export CSV
    fireEvent.click(screen.getByRole("button", { name: /Export Ledger CSV/i }));

    // Save Pricing Mode
    fireEvent.change(screen.getByLabelText(/Institutional pricing mode/i), {
      target: { value: "free_all" },
    });
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: /Save Policy/i }));
    await waitFor(() => expect(screen.getByText(/updated to free_all/i)).toBeInTheDocument());

    // Add Beneficiary
    fireEvent.change(screen.getByLabelText(/Beneficiary phone/i), { target: { value: "+919876543210" } });
    fireEvent.change(screen.getByLabelText(/Member ID/i), { target: { value: "M9" } });
    fireEvent.change(screen.getByLabelText(/^Label$/i), { target: { value: "Senior" } });
    fireEvent.click(screen.getByRole("button", { name: /Add Beneficiary/i }));
    await waitFor(() => expect(screen.getByText(/Sponsored beneficiary added/i)).toBeInTheDocument());

    // Org Group Rollup
    fireEvent.change(screen.getByPlaceholderText(/Enter your Hospital Group ID/i), {
      target: { value: "00000000-0000-0000-0000-000000000099" },
    });
    await waitFor(() => expect(screen.getByText(/95%/i)).toBeInTheDocument());
    view.unmount();
  });

  it("covers MasterAdminPage outreach toggle & LedgersPage partner attribution + error handling", async () => {
    vi.spyOn(apiClient, "getFinancialSummary").mockRejectedValueOnce(new ApiError(500, "Server busy"));
    vi.spyOn(apiClient, "getAutoOutreachConfig").mockResolvedValue({ auto_outreach_enabled: false });
    vi.spyOn(apiClient, "toggleAutoOutreach").mockResolvedValue({ auto_outreach_enabled: true });

    const ma = renderApp("/master-admin");
    await waitFor(() => expect(screen.getByText(/Unable to load financial summary/i)).toBeInTheDocument());

    // Invalid org ID validation
    fireEvent.change(screen.getByLabelText(/Organization ID/i), { target: { value: "not-a-uuid" } });
    fireEvent.click(screen.getByRole("button", { name: /Save audited trial override/i }));
    expect(screen.getByText(/Select a valid organization/i)).toBeInTheDocument();

    // Toggle Automated Outreach
    fireEvent.change(screen.getByLabelText(/Audit note/i), {
      target: { value: "DLT and WhatsApp templates verified" },
    });
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: /Enable automated outreach/i }));
    await waitFor(() => expect(screen.getByText(/is now ENABLED/i)).toBeInTheDocument());
    ma.unmount();

    // LedgersPage Partner Attribution form + error banner
    vi.spyOn(apiClient, "listGigServiceFees").mockResolvedValue({ items: [] });
    vi.spyOn(apiClient, "listPartnerAttributions").mockResolvedValue({ items: [] });
    vi.spyOn(apiClient, "recordPartnerAttribution").mockResolvedValue({
      id: "attr-9",
      channel: "hospital_discharge_desk",
      partner_org_name: "Fortis Mohali",
      partner_gstin: "03AABCF1234F1Z5",
      household_id: "00000000-0000-0000-0000-000000000201",
      month1_collected_paise: 499900,
      payout_eligible: true,
      payout_paise: 49990,
      payout_display: "₹499.90",
      paid_retention_days: 0,
      status: "pending_day7_retention",
      created_at: new Date().toISOString(),
    });
    vi.spyOn(apiClient, "recordGigServiceFee").mockRejectedValueOnce(
      new ApiError(403, "NMC violation: doctor commission forbidden")
    );

    const lg = renderApp("/ledgers");
    await waitFor(() => expect(screen.getByText(/NMC-Compliant Dual Ledgers/i)).toBeInTheDocument());

    fireEvent.change(screen.getByPlaceholderText(/Max Mohali Discharge Desk/i), {
      target: { value: "Fortis Mohali" },
    });
    fireEvent.change(screen.getByPlaceholderText(/03AABCM1234F1Z5/i), {
      target: { value: "03AABCF1234F1Z5" },
    });
    fireEvent.change(screen.getByPlaceholderText(/Household reference/i), {
      target: { value: "00000000-0000-0000-0000-000000000201" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Save Attribution/i }));
    await waitFor(() => expect(screen.getByText(/held until Day-7 retention/i)).toBeInTheDocument());

    // Error banner on Gig Fee
    fireEvent.change(screen.getByPlaceholderText(/Clinician profile ID/i), {
      target: { value: "00000000-0000-0000-0000-000000000101" },
    });
    fireEvent.change(screen.getByPlaceholderText(/VISIT-2026-0091/i), { target: { value: "REF-1" } });
    fireEvent.click(screen.getByRole("button", { name: /Save Service Fee/i }));
    await waitFor(() => expect(screen.getByText(/NMC violation/i)).toBeInTheDocument());
    lg.unmount();
  });

  it("covers ConsoleLayout PWA install prompt, Help validation/close, and LoginPage Change Number + DPDP guard", async () => {
    vi.spyOn(apiClient, "getSevaCatalog").mockResolvedValue({
      total: 0,
      live_v1_count: 0,
      partner_escalated_count: 0,
      items: [],
    });
    vi.spyOn(apiClient, "getSevaPlans").mockResolvedValue({ total: 0, plans: [] });
    vi.spyOn(apiClient, "listEmergencyEscalations").mockResolvedValue({ items: [] });
    vi.spyOn(apiClient, "listSlaBreaches").mockResolvedValue({ items: [] });

    const view = renderApp("/care");
    const promptSpy = vi.fn().mockResolvedValue(undefined);
    const installEv = new Event("beforeinstallprompt") as Event & {
      prompt: () => Promise<void>;
      userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
    };
    installEv.prompt = promptSpy;
    installEv.userChoice = Promise.resolve({ outcome: "accepted" });
    window.dispatchEvent(installEv);

    await waitFor(() => expect(screen.getByRole("button", { name: /Install App/i })).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: /Install App/i }));
    await waitFor(() => expect(promptSpy).toHaveBeenCalled());

    // Help modal short message validation & Close
    fireEvent.click(screen.getByRole("button", { name: /Help/i }));
    fireEvent.change(screen.getByLabelText(/Issue description/i), { target: { value: "hi" } });
    fireEvent.click(screen.getByRole("button", { name: /Submit/i }));
    expect(screen.getByText(/min 5 characters/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Close/i }));
    view.unmount();

    // LoginPage Change Number & DPDP consent guard
    vi.spyOn(apiClient, "requestOtp").mockResolvedValue({ request_id: "r99", expires_in_seconds: 300 });
    const login = renderApp("/login", null);
    fireEvent.change(screen.getByLabelText(/Mobile number/i), { target: { value: "+919876543210" } });
    fireEvent.click(screen.getByRole("button", { name: /Send OTP/i }));
    await waitFor(() => expect(screen.getByLabelText(/6-digit OTP/i)).toBeInTheDocument());

    expect((screen.getByRole("checkbox") as HTMLInputElement).checked).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: /Verify and sign in/i }));
    expect(screen.getByText(/DPDP operational consent is required/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Change number/i }));
    expect(screen.getByLabelText(/Mobile number/i)).toBeInTheDocument();
    login.unmount();
  });

  it("covers error-retry and mutation-error paths across Institution, MasterAdmin, and ConsoleLayout", async () => {
    vi.spyOn(apiClient, "getCareOpsSummary").mockRejectedValue(new ApiError(503, "Unavailable"));
    vi.spyOn(apiClient, "getPricingMode").mockResolvedValue({
      tenant_id: ADMIN_SESSION.tenantId!,
      pricing_mode: "govt_mandated_all",
    });
    vi.spyOn(apiClient, "listBeneficiaries").mockResolvedValue({
      tenant_id: ADMIN_SESSION.tenantId!,
      total: 0,
      items: [],
    });
    vi.spyOn(apiClient, "bulkImportBeneficiaries").mockRejectedValue(new ApiError(400, "Bad CSV"));
    vi.spyOn(apiClient, "createSupportTicket").mockRejectedValue(new ApiError(500, "Ticket failed"));

    const inst = renderApp("/institution");
    await waitFor(() => expect(screen.getByText(/Unable to load care summary/i)).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: /Retry request/i }));
    fireEvent.click(screen.getByRole("button", { name: /Import CSV Beneficiaries/i }));
    await waitFor(() => expect(screen.getByText(/Bad CSV/i)).toBeInTheDocument());

    // ConsoleLayout Help error & category change
    fireEvent.click(screen.getByRole("button", { name: /Help/i }));
    fireEvent.change(screen.getByLabelText(/Issue category/i), { target: { value: "billing" } });
    fireEvent.change(screen.getByLabelText(/Issue description/i), { target: { value: "Invoice error" } });
    fireEvent.click(screen.getByRole("button", { name: /Submit/i }));
    await waitFor(() => expect(screen.getByText(/Ticket failed/i)).toBeInTheDocument());
    inst.unmount();

    // MasterAdmin Retry + trial override error + outreach error
    vi.spyOn(apiClient, "getFinancialSummary").mockRejectedValue(new ApiError(500, "Down"));
    vi.spyOn(apiClient, "getAutoOutreachConfig").mockResolvedValue({ auto_outreach_enabled: false });
    vi.spyOn(apiClient, "setTenantTrialOverride").mockRejectedValue(new ApiError(403, "Forbidden"));
    vi.spyOn(apiClient, "toggleAutoOutreach").mockRejectedValue(new ApiError(422, "Invalid note"));

    const ma = renderApp("/master-admin");
    await waitFor(() => expect(screen.getByText(/Unable to load financial summary/i)).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: /Retry request/i }));
    fireEvent.change(screen.getByLabelText(/Organization ID/i), {
      target: { value: "00000000-0000-0000-0000-000000000010" },
    });
    fireEvent.change(screen.getByLabelText(/Custom trial days/i), { target: { value: "30" } });
    fireEvent.click(screen.getByRole("button", { name: /Save audited trial override/i }));
    const confirmRegion = screen.getByRole("region", { name: "Action confirmation" });
    fireEvent.click(confirmRegion.querySelector("input[type='checkbox']")!);
    fireEvent.click(screen.getByRole("button", { name: /Confirm Trial Override/i }));
    await waitFor(() => expect(screen.getByText(/Forbidden/i)).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText(/Audit note/i), { target: { value: "Approved templates" } });
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: /Enable automated outreach/i }));
    await waitFor(() => expect(screen.getByText(/Invalid note/i)).toBeInTheDocument());
    ma.unmount();
  });
});
