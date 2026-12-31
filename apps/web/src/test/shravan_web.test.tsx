import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { App } from "../App";
import {
  apiClient,
  ApiError,
  getAccessToken,
  getLastRequestId,
  setAccessToken,
  setUnauthorizedHandler,
} from "../api/client";
import { connectRealtime } from "../api/realtime";
import { ErrorBoundary } from "../components/ErrorBoundary";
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

describe("ShravnCare Web Console (Platinum-95 Suite)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    setAccessToken(null);
    setUnauthorizedHandler(null);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("apiClient handles headers, 401 unauthorized, 204 no-content, errors, and CSV download", async () => {
    setAccessToken("tok_123");
    expect(getAccessToken()).toBe("tok_123");

    const onUnauth = vi.fn();
    setUnauthorizedHandler(onUnauth);

    const fetchMock = vi.spyOn(globalThis, "fetch");
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ status: "ok", version: "2.0.0", platform: "shravan_care", ws_connections: 1 }), {
        status: 200,
        headers: { "Content-Type": "application/json", "X-Request-ID": "req-abc-1" },
      })
    );
    const h = await apiClient.getHealth();
    expect(h.platform).toBe("shravan_care");
    expect(getLastRequestId()).toBe("req-abc-1");

    // 204 No Content
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await apiClient.logout("ref_tok");

    // 400 error JSON detail
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "Invalid payload" }), { status: 400 })
    );
    await expect(apiClient.getCareOpsSummary()).rejects.toThrow(ApiError);

    // 500 non-JSON error
    fetchMock.mockResolvedValueOnce(new Response("boom", { status: 500 }));
    await expect(apiClient.getFinancialSummary()).rejects.toThrow("Request failed (500)");

    // 401 clears token and triggers callback
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 401 }));
    await expect(apiClient.getSevaCatalog()).rejects.toThrow("Session expired");
    expect(onUnauth).toHaveBeenCalledTimes(1);
    expect(getAccessToken()).toBeNull();

    // CSV download ok & error
    setAccessToken("tok_csv");
    fetchMock.mockResolvedValueOnce(new Response("col1,col2\n1,2", { status: 200 }));
    expect(await apiClient.downloadStatementCsv("t1")).toContain("col1,col2");
    fetchMock.mockResolvedValueOnce(new Response("err", { status: 403 }));
    await expect(apiClient.downloadStatementCsv("t1")).rejects.toThrow("CSV export failed (403)");
  });

  it("apiClient exercises all ShravnCare endpoint wrappers", async () => {
    setAccessToken("tok_all");
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      new Response(JSON.stringify({ id: "1", items: [], plans: [], status: "ok" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );

    await apiClient.requestOtp({ phone_e164: "+919876543210" });
    await apiClient.verifyOtp({ phone_e164: "+919876543210", request_id: "r1", otp: "123456" });
    await apiClient.googleLogin({ id_token: "tok", surface: "console", dpdp_consent_accepted: true });
    await apiClient.getSevaPlans();
    await apiClient.registerSevaPractitioner({
      user_id: "u1",
      skill_level: "l2_gnm_bsc",
      council_reg_number: "REG1",
      years_experience: 4,
      employment_type: "private_hospital",
      govt_employee_ban_attested: true,
      indemnity_policy_active: true,
      allergy_kit_issued: true,
      night_rapid_response_eligible: false,
    });
    await apiClient.verifySevaPractitioner("p1", {
      police_stage: "stage2_character_cert_verified",
      indemnity_policy_active: true,
      allergy_kit_issued: true,
      night_rapid_response_eligible: false,
    });
    await apiClient.activateSevaPractitioner("p1");
    await apiClient.setSevaAvailability("p1", { mode: "scheduled_care" });
    await apiClient.createSevaSubscription({
      household_id: "h1",
      tier: "gold",
      is_couple: false,
      billing_cycle: "monthly",
    });
    await apiClient.startSevaVisit("v1", { patient_otp: "4821" });
    await apiClient.uploadSevaBiowaste("v1", { biowaste_photo_key: "seal.jpg" });
    await apiClient.completeSevaVisit("v1");
    await apiClient.triggerEmergencyEscalation({
      patient_name: "Test",
      pickup_address: "Addr",
      pickup_lat: 30.7,
      pickup_lng: 76.7,
      destination_hospital: "PGIMER",
      acuity_level: "high_acuity_als",
      clinical_summary: "SpO2 88%",
    });
    await apiClient.listEmergencyEscalations();
    await apiClient.listSlaBreaches();
    await apiClient.recordGigServiceFee({
      practitioner_id: "p1",
      practitioner_role: "rn",
      work_type: "nursing_visit",
      clinical_artifact_id: "ART-1",
      clinical_artifact_type: "visit_record",
      gross_fee_paise: 150000,
    });
    await apiClient.listGigServiceFees();
    await apiClient.recordPartnerAttribution({
      channel: "hospital_discharge_desk",
      partner_org_name: "Max",
      partner_gstin: "03AABCM1234F1Z5",
      household_id: "h1",
      month1_collected_paise: 499900,
    });
    await apiClient.evaluatePartnerRetention("a1", true, 7);
    await apiClient.listPartnerAttributions();
    await apiClient.setTenantTrialOverride("t1", 14);
    await apiClient.getPricingMode("t1");
    await apiClient.setPricingMode("t1", "free_all");
    await apiClient.listBeneficiaries("t1");
    await apiClient.addBeneficiary("t1", { phone: "+919876543210", member_id: "M1", label: "Staff" });
    await apiClient.bulkImportBeneficiaries("t1", "phone\n9876543210");
    await apiClient.deleteBeneficiary("t1", "b1");
    await apiClient.getAutoOutreachConfig();
    await apiClient.toggleAutoOutreach({ enabled: true, audit_note: "Approved templates" });
    await apiClient.getOrgGroupRollup("g1");
    await apiClient.createSupportTicket({
      category: "clinical",
      message: "Help needed",
      route_path: "/care",
      app_version: "2.0.0",
      client_request_id: null,
    });

    expect(fetchMock.mock.calls.length).toBeGreaterThanOrEqual(30);
  });

  it("realtime WebSocket connects with first-frame auth and handles 4401", () => {
    const sent: string[] = [];
    const wsRef: {
      current: {
        onopen: (() => void) | null;
        onmessage: ((ev: { data: string }) => void) | null;
        onclose: ((ev: { code: number }) => void) | null;
        close: () => void;
      } | null;
    } = { current: null };

    class FakeWS {
      onopen: (() => void) | null = null;
      onmessage: ((ev: { data: string }) => void) | null = null;
      onclose: ((ev: { code: number }) => void) | null = null;
      onerror: (() => void) | null = null;
      readyState = 1;
      constructor() {
        wsRef.current = this;
      }
      send(data: string) {
        sent.push(data);
      }
      close() {
        this.readyState = 3;
      }
    }
    vi.stubGlobal("WebSocket", FakeWS);
    setAccessToken("jwt_live");

    const states: string[] = [];
    const onUnauth = vi.fn();
    const onMsg = vi.fn();

    const disconnect = connectRealtime({
      channels: ["tenant:t1:care"],
      onStateChange: (s) => states.push(s),
      onUnauthorized: onUnauth,
      onMessage: onMsg,
    });

    wsRef.current?.onopen?.();
    expect(sent[0]).toContain('"type":"auth"');
    wsRef.current?.onmessage?.({ data: JSON.stringify({ type: "connected", as_of: new Date().toISOString() }) });
    wsRef.current?.onmessage?.({ data: JSON.stringify({ type: "care.updated" }) });
    expect(onMsg).toHaveBeenCalled();

    wsRef.current?.onclose?.({ code: 4401 });
    expect(onUnauth).toHaveBeenCalled();
    disconnect();
  });

  it("renders LoginPage OTP flow, Google error handling, and ErrorBoundary fallback", async () => {
    vi.spyOn(apiClient, "requestOtp").mockResolvedValue({ request_id: "req-1", expires_in_seconds: 300 });
    vi.spyOn(apiClient, "verifyOtp").mockResolvedValue({
      access_token: "a",
      refresh_token: "r",
      token_type: "bearer",
      user_id: "u1",
      tenant_id: "t1",
      roles: ["master_admin"],
    });
    vi.spyOn(apiClient, "getHealth").mockResolvedValue({
      status: "ok",
      version: "2.0.0",
      platform: "shravan_care",
      ws_connections: 1,
    });
    vi.spyOn(apiClient, "getSevaCatalog").mockResolvedValue({
      total: 6,
      live_v1_count: 4,
      partner_escalated_count: 2,
      items: [],
    });
    vi.spyOn(apiClient, "getSevaPlans").mockResolvedValue({ total: 0, plans: [] });
    vi.spyOn(apiClient, "listEmergencyEscalations").mockResolvedValue({ items: [] });
    vi.spyOn(apiClient, "listSlaBreaches").mockResolvedValue({ items: [] });

    renderApp("/login", null);
    expect(screen.getByText(/Sign in to ShravnCare/i)).toBeInTheDocument();

    // Google not configured message
    fireEvent.click(screen.getByRole("button", { name: /Continue with Google/i }));
    expect(screen.getByRole("alert")).toBeInTheDocument();

    // Request OTP & Verify
    fireEvent.change(screen.getByLabelText(/Mobile number/i), { target: { value: "+919876543210" } });
    fireEvent.click(screen.getByRole("button", { name: /Send OTP/i }));
    await waitFor(() => expect(screen.getByLabelText(/6-digit OTP/i)).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText(/6-digit OTP/i), { target: { value: "123456" } });
    const dpdpBox = screen.getByRole("checkbox") as HTMLInputElement;
    expect(dpdpBox.checked).toBe(false);
    fireEvent.click(dpdpBox);
    fireEvent.click(screen.getByRole("button", { name: /Verify and sign in/i }));
    await waitFor(() => expect(screen.getByText(/ShravnCare Clinical Operations/i)).toBeInTheDocument());

    // ErrorBoundary catches render crash
    const Boom = () => {
      throw new Error("Test crash");
    };
    const errSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    render(
      <ErrorBoundary>
        <Boom />
      </ErrorBoundary>
    );
    expect(screen.getByText(/Operations Console Error/i)).toBeInTheDocument();
    errSpy.mockRestore();
  });

  it("renders SevaConsolePage across all 3 tabs (Catalog, Emergency Escalation, Clinician Onboarding)", async () => {
    vi.spyOn(apiClient, "getHealth").mockResolvedValue({
      status: "ok",
      version: "2.0.0",
      platform: "shravan_care",
      ws_connections: 1,
    });
    vi.spyOn(apiClient, "getSevaCatalog").mockResolvedValue({
      total: 2,
      live_v1_count: 1,
      partner_escalated_count: 1,
      items: [
        {
          code: "skilled_nursing",
          title_en: "Skilled Nursing",
          title_hi: "कुशल होम नर्सिंग",
          scope_summary: "IV and wound care",
          availability: "live_v1",
          bookable_self_serve: true,
          min_skill_level: "l2_gnm_bsc",
          base_price_paise: 79900,
          base_price_display: "₹799",
          requires_rx: false,
          generates_biowaste: true,
        },
        {
          code: "step_down_icu",
          title_en: "Step-Down ICU-at-Home",
          title_hi: "स्टेप-डाउन ICU",
          scope_summary: "Hospital partner only",
          availability: "partner_escalated_phase2",
          bookable_self_serve: false,
          min_skill_level: "l3_icu_er",
          base_price_paise: null,
          base_price_display: "Clinical Inquiry",
          requires_rx: true,
          generates_biowaste: true,
        },
      ],
    });
    vi.spyOn(apiClient, "getSevaPlans").mockResolvedValue({
      total: 1,
      plans: [
        {
          tier: "platinum",
          name_en: "Platinum",
          name_hi: "प्लैटिनम",
          featured: false,
          single_monthly_paise: 499900,
          single_monthly_display: "₹4,999",
          couple_monthly_paise: 829900,
          couple_monthly_display: "₹8,299",
          monthly_visits: 8,
          monthly_lab_credits: 2,
          monthly_ecg_credits: 2,
          monthly_mbbs_reviews: 2,
          quarterly_discount_bp: 500,
          annual_discount_bp: 1000,
          visit1_credit_window_hours: 48,
        },
      ],
    });
    vi.spyOn(apiClient, "listEmergencyEscalations").mockResolvedValue({
      items: [
        {
          id: "esc-1",
          routing_mode: "after_hours_automated_dispatch",
          status: "failover_dispatched_secondary",
          primary_vendor_code: "vendor_a_primary",
          assigned_vendor_code: "vendor_b_secondary",
          partner_dispatch_ref: "REF-B",
          channel_used: "whatsapp_fallback",
          reported_eta_minutes: 11,
          live_tracking_url: "https://track.partner-b.in/live/1",
          failover_triggered: true,
          sla_breach_reason: "confirmation_timeout_exceeded_180s",
          family_notified: true,
          created_at: new Date().toISOString(),
        },
      ],
    });
    vi.spyOn(apiClient, "listSlaBreaches").mockResolvedValue({
      items: [
        {
          id: "b-1",
          escalation_id: "esc-1",
          vendor_code: "vendor_a_primary",
          breach_reason: "confirmation_timeout_exceeded_180s",
          elapsed_seconds: 210,
          reported_eta_minutes: 10,
          occurred_at: new Date().toISOString(),
        },
      ],
    });
    vi.spyOn(apiClient, "createSevaSubscription").mockResolvedValue({
      id: "sub-1",
      tier: "gold",
      billing_cycle: "monthly",
      billed_amount_paise: 329900,
      billed_amount_display: "₹3,299",
    });
    vi.spyOn(apiClient, "startSevaVisit").mockResolvedValue({ id: "v1", status: "in_progress" });
    vi.spyOn(apiClient, "uploadSevaBiowaste").mockResolvedValue({ id: "v1", biowaste_photo_key: "seal.jpg" });
    vi.spyOn(apiClient, "completeSevaVisit").mockResolvedValue({
      id: "v1",
      status: "completed",
      payout_eligible: true,
      payout_paise: 120000,
    });
    vi.spyOn(apiClient, "triggerEmergencyEscalation").mockResolvedValue({
      id: "esc-2",
      routing_mode: "daytime_clinical_desk",
      status: "dispatched_primary",
      primary_vendor_code: "vendor_a_primary",
      assigned_vendor_code: "vendor_a_primary",
      partner_dispatch_ref: "REF-A",
      channel_used: "rest_webhook",
      reported_eta_minutes: 9,
      live_tracking_url: "https://track.partner-a.in/live/2",
      failover_triggered: false,
      sla_breach_reason: null,
      family_notified: true,
      created_at: new Date().toISOString(),
    });
    vi.spyOn(apiClient, "registerSevaPractitioner").mockResolvedValue({
      id: "prac-1",
      skill_level: "l2_gnm_bsc",
      police_stage: "stage1_self_decl",
      active: false,
    });
    vi.spyOn(apiClient, "verifySevaPractitioner").mockResolvedValue({
      id: "prac-1",
      police_stage: "stage2_character_cert_verified",
      indemnity_policy_active: true,
    });
    vi.spyOn(apiClient, "activateSevaPractitioner").mockResolvedValue({ id: "prac-1", active: true });
    vi.spyOn(apiClient, "setSevaAvailability").mockResolvedValue({
      id: "prac-1",
      availability_mode: "scheduled_care",
    });

    renderApp("/care");
    await waitFor(() => expect(screen.getByText(/Skilled Nursing/i)).toBeInTheDocument());
    expect(screen.getByText(/Step-Down ICU-at-Home/i)).toBeInTheDocument();

    // Enroll household & execute visit controls
    fireEvent.change(screen.getByPlaceholderText(/Family account reference/i), {
      target: { value: "00000000-0000-0000-0000-000000000201" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Enroll Family/i }));
    await waitFor(() => expect(screen.getByRole("status")).toBeInTheDocument());

    fireEvent.change(screen.getByPlaceholderText(/Enter Visit ID/i), { target: { value: "v1" } });
    fireEvent.change(screen.getByPlaceholderText(/4821/i), { target: { value: "4821" } });
    fireEvent.change(screen.getByPlaceholderText(/seal-photo-2026.jpg/i), { target: { value: "seal.jpg" } });
    fireEvent.click(screen.getByRole("button", { name: /Start Visit/i }));
    fireEvent.click(screen.getByRole("button", { name: /Log Bio-Waste Seal/i }));
    fireEvent.click(screen.getByRole("button", { name: /Complete Visit/i }));

    // Tab 2: Emergency Escalation
    fireEvent.click(screen.getByRole("tab", { name: /Emergency Escalation/i }));
    await waitFor(() => expect(screen.getByText(/Failover to Secondary/i)).toBeInTheDocument());
    expect(screen.getByText(/Open Live Partner Tracking/i)).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText(/Smt. Kamla Sharma/i), { target: { value: "Smt. Kamla" } });
    fireEvent.change(screen.getByPlaceholderText(/Enter full street address and landmark/i), { target: { value: "Sector 15" } });
    fireEvent.change(screen.getByPlaceholderText(/e.g. 28.6139/i), { target: { value: "28.6139" } });
    fireEvent.change(screen.getByPlaceholderText(/e.g. 77.2090/i), { target: { value: "77.2090" } });
    fireEvent.change(screen.getByPlaceholderText(/Nearest tertiary emergency hospital/i), { target: { value: "AIIMS ER" } });
    fireEvent.change(screen.getByPlaceholderText(/SpO2 88%/i), { target: { value: "SpO2 88%" } });
    fireEvent.click(screen.getByRole("button", { name: /Dispatch Partner/i }));
    await waitFor(() => expect(screen.getByText(/assigned to partner vendor_a_primary/i)).toBeInTheDocument());

    // Tab 3: Clinician Onboarding
    fireEvent.click(screen.getByRole("tab", { name: /Clinician Onboarding/i }));
    fireEvent.change(screen.getByPlaceholderText(/Staff account ID/i), {
      target: { value: "00000000-0000-0000-0000-000000000101" },
    });
    fireEvent.change(screen.getByPlaceholderText(/PNRC-2026-4410/i), { target: { value: "PNRC-101" } });
    fireEvent.click(screen.getByRole("button", { name: /Register Clinician/i }));
    await waitFor(() => expect(screen.getByText(/Registered clinician prac-1/i)).toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: /Save Verification/i }));
    fireEvent.click(screen.getByRole("button", { name: /Activate Clinician/i }));
    fireEvent.click(screen.getByRole("button", { name: /Update Availability/i }));
  });

  it("renders LedgersPage, InstitutionConsolePage, MasterAdminPage, and Help/Support modal", async () => {
    vi.spyOn(apiClient, "getHealth").mockResolvedValue({
      status: "ok",
      version: "2.0.0",
      platform: "shravan_care",
      ws_connections: 1,
    });
    vi.spyOn(apiClient, "listGigServiceFees").mockResolvedValue({ items: [] });
    vi.spyOn(apiClient, "listPartnerAttributions").mockResolvedValue({
      items: [
        {
          id: "attr-1",
          channel: "hospital_discharge_desk",
          partner_org_name: "Max Mohali",
          partner_gstin: "03AABCM1234F1Z5",
          household_id: "h1",
          month1_collected_paise: 499900,
          payout_eligible: true,
          payout_paise: 49990,
          payout_display: "₹499.90",
          paid_retention_days: 3,
          status: "pending_day7_retention",
          created_at: new Date().toISOString(),
        },
      ],
    });
    vi.spyOn(apiClient, "recordGigServiceFee").mockResolvedValue({
      id: "g1",
      practitioner_id: "p1",
      practitioner_role: "rn",
      work_type: "nursing_visit",
      clinical_artifact_id: "VISIT-1",
      gross_fee_paise: 150000,
      gross_fee_display: "₹1,500",
      tds_sec_194j_bp: 1000,
      tds_paise: 15000,
      gst_paise: 0,
      net_payable_paise: 135000,
      net_payable_display: "₹1,350",
      t0_payout_eligible: true,
      recorded_at: new Date().toISOString(),
    });
    vi.spyOn(apiClient, "recordPartnerAttribution").mockResolvedValue({
      id: "attr-2",
      channel: "doctor_clinical_order",
      partner_org_name: "Dr. Verma",
      partner_gstin: null,
      household_id: "h1",
      month1_collected_paise: 499900,
      payout_eligible: false,
      payout_paise: 0,
      payout_display: "₹0",
      paid_retention_days: 0,
      status: "analytics_only_no_payout",
      created_at: new Date().toISOString(),
    });
    vi.spyOn(apiClient, "evaluatePartnerRetention").mockResolvedValue({
      id: "attr-1",
      channel: "hospital_discharge_desk",
      partner_org_name: "Max Mohali",
      partner_gstin: "03AABCM1234F1Z5",
      household_id: "h1",
      month1_collected_paise: 499900,
      payout_eligible: true,
      payout_paise: 49990,
      payout_display: "₹499.90",
      paid_retention_days: 7,
      status: "eligible_for_payout",
      created_at: new Date().toISOString(),
    });
    vi.spyOn(apiClient, "createSupportTicket").mockResolvedValue({
      id: "tkt-1",
      status: "open",
      request_id: "req-9",
    });

    const { unmount } = renderApp("/ledgers");
    await waitFor(() => expect(screen.getByText(/Max Mohali/i)).toBeInTheDocument());

    // Submit Gig Fee & Verify Day-7
    fireEvent.change(screen.getByPlaceholderText(/Clinician profile ID/i), {
      target: { value: "00000000-0000-0000-0000-000000000101" },
    });
    fireEvent.change(screen.getByPlaceholderText(/VISIT-2026-0091/i), { target: { value: "VISIT-1" } });
    fireEvent.click(screen.getByRole("button", { name: /Save Service Fee/i }));
    await waitFor(() => expect(screen.getByText(/Recorded clinical service fee/i)).toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: /Verify Day-7/i }));
    const confirmRegion = screen.getByRole("region", { name: "Action confirmation" });
    fireEvent.click(confirmRegion.querySelector("input[type='checkbox']")!);
    fireEvent.click(screen.getByRole("button", { name: /Release Payout/i }));
    await waitFor(() => expect(screen.getByText(/Day-7 retention verified/i)).toBeInTheDocument());

    // Open Help modal and submit ticket + toggle Hindi
    fireEvent.click(screen.getByRole("button", { name: /Help/i }));
    fireEvent.change(screen.getByLabelText(/Issue description/i), { target: { value: "Need billing help" } });
    fireEvent.click(screen.getByRole("button", { name: /Submit/i }));
    await waitFor(() => expect(screen.getByText(/Issue reported/i)).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: /हिन्दी/i }));
    unmount();

    // Institution page
    vi.spyOn(apiClient, "getCareOpsSummary").mockResolvedValue({
      active_practitioners: 12,
      total_households: 34,
      active_subscriptions: 28,
      total_visits: 120,
      completed_visits: 115,
      emergency_escalations: 2,
      sla_breaches: 0,
    });
    vi.spyOn(apiClient, "getPricingMode").mockResolvedValue({
      tenant_id: ADMIN_SESSION.tenantId!,
      pricing_mode: "govt_mandated_all",
    });
    vi.spyOn(apiClient, "listBeneficiaries").mockResolvedValue({
      tenant_id: ADMIN_SESSION.tenantId!,
      total: 1,
      items: [
        {
          id: "ben-1",
          tenant_id: ADMIN_SESSION.tenantId!,
          phone: "+919876500001",
          member_id: "E1",
          label: "Staff",
          active: true,
          valid_until: null,
        },
      ],
    });
    vi.spyOn(apiClient, "setPricingMode").mockResolvedValue({
      tenant_id: ADMIN_SESSION.tenantId!,
      pricing_mode: "free_all",
    });
    vi.spyOn(apiClient, "addBeneficiary").mockResolvedValue({
      id: "ben-2",
      tenant_id: ADMIN_SESSION.tenantId!,
      phone: "+919876500002",
      member_id: null,
      label: "Senior",
      active: true,
      valid_until: null,
    });
    vi.spyOn(apiClient, "bulkImportBeneficiaries").mockResolvedValue({
      imported_count: 1,
      skipped_count: 0,
      errors: [],
    });
    vi.spyOn(apiClient, "deleteBeneficiary").mockResolvedValue({
      id: "ben-1",
      tenant_id: ADMIN_SESSION.tenantId!,
      phone: "+919876500001",
      member_id: "E1",
      label: "Staff",
      active: false,
      valid_until: null,
    });

    const inst = renderApp("/institution");
    await waitFor(() => expect(screen.getByText(/Home-Care Operations Summary/i)).toBeInTheDocument());
    await waitFor(() => expect(screen.getByRole("button", { name: /Remove/i })).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: /Remove/i }));
    fireEvent.click(screen.getByRole("button", { name: /Import CSV Beneficiaries/i }));
    inst.unmount();

    // Master Admin page
    vi.spyOn(apiClient, "getFinancialSummary").mockResolvedValue({
      gig_fee_entries_count: 5,
      gig_gross_paise: 500000,
      gig_gross_display: "₹5,000",
      gig_net_payable_paise: 450000,
      gig_net_payable_display: "₹4,500",
      b2b_eligible_payout_paise: 50000,
      b2b_eligible_payout_display: "₹500",
      b2b_pending_retention_count: 2,
      doctor_analytics_only_count: 3,
      ledger_net_balance_paise: 0,
    });
    vi.spyOn(apiClient, "getAutoOutreachConfig").mockResolvedValue({ auto_outreach_enabled: false });
    vi.spyOn(apiClient, "setTenantTrialOverride").mockResolvedValue({
      tenant_id: "00000000-0000-0000-0000-000000000010",
      trial_days_override: 14,
    });
    vi.spyOn(apiClient, "toggleAutoOutreach").mockResolvedValue({ auto_outreach_enabled: true });

    renderApp("/master-admin");
    await waitFor(() => expect(screen.getByText(/Dual-Ledger Financial Standing/i)).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText(/Organization ID/i), {
      target: { value: "00000000-0000-0000-0000-000000000010" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Save audited trial override/i }));
    const maConfirm = screen.getByRole("region", { name: "Action confirmation" });
    fireEvent.click(maConfirm.querySelector("input[type='checkbox']")!);
    fireEvent.click(screen.getByRole("button", { name: /Confirm Trial Override/i }));
    await waitFor(() => expect(screen.getByText(/Custom trial period/i)).toBeInTheDocument());
  });
});
