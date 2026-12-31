import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { App } from "../App";
import type { AuthSession } from "../features/auth/AuthProvider";

const ADMIN_SESSION: AuthSession = {
  refreshToken: "test-refresh",
  userId: "11111111-1111-1111-1111-111111111111",
  tenantId: "22222222-2222-2222-2222-222222222222",
  roles: ["master_admin", "platform_finance", "care_coordinator"],
  operatorId: null,
};

function renderRoute(initialRoute: string, session: AuthSession | null = ADMIN_SESSION) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[initialRoute]}>
        <App initialSession={session} />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Pass B: HITL Anti-Overload Consoles, Public /report/:token & Self-Service Billing/DPDP", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders unauthenticated /report/:token with Safety Score, hazards, presigned gallery, and print button", async () => {
    const printSpy = vi.spyOn(window, "print").mockImplementation(() => {});
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/v1/seva/home-audits/report/tok-live-7d")) {
        return new Response(
          JSON.stringify({
            token_expires_at: "2027-01-06T10:00:00Z",
            report: {
              id: "audit-1",
              household_id: "hh-1",
              audit_fee_paise: 99900,
              audit_fee_inr: "₹999",
              steadi_score: 6,
              steadi_risk_band: "HIGH_FALL_RISK",
              hssat_domain_scores: { BATHROOM: 60 },
              safety_score: 76,
              red_hazard_count: 1,
              amber_hazard_count: 0,
              green_domain_count: 7,
              retainer_credit_applied: false,
              completed_at: "2026-12-30T10:00:00Z",
              hazards: [
                {
                  id: "hz-1",
                  domain: "BATHROOM",
                  room_label: "Master Bathroom",
                  severity: "RED",
                  hazard_code: "WET_FLOOR",
                  summary: "Wet marble without grab bars",
                  recommended_fix: "Install Grade-304 SS bar",
                  estimated_cost_paise: 450000,
                  estimated_cost_inr: "₹4,500",
                  requires_wall_anchor: true,
                },
              ],
              photos: [
                {
                  id: "ph-1",
                  domain: "BATHROOM",
                  label: "Wet tile entry",
                  storage_key: "private/a.jpg",
                  content_type: "image/jpeg",
                  byte_size: 1200,
                  presigned_url: "https://storage.shravncare.in/a.jpg",
                },
              ],
            },
            retrofits: [
              {
                id: "ret-1",
                audit_id: "audit-1",
                pack_code: "BATHROOM_FALL_PROOF",
                status: "COMPLETED_VERIFIED",
                contains_wall_mounted_rails: true,
                subtotal_paise: 1000000,
                subtotal_inr: "₹10,000",
                gst_paise: 180000,
                gst_inr: "₹1,800",
                total_paise: 1180000,
                total_inr: "₹11,800",
                partner_vendor_name: "Shravan Crew",
                payment_ref: "pay_verified123",
                line_items: [],
                proof_photos: [
                  {
                    id: "pf-1",
                    proof_kind: "ANCHOR_BOLT_LOAD_TEST",
                    caption: "120kg pull test verified",
                    content_type: "image/jpeg",
                    presigned_url: "https://storage.shravncare.in/load.jpg",
                  },
                ],
              },
            ],
          }),
          { status: 200 }
        );
      }
      return new Response("{}", { status: 404 });
    });

    renderRoute("/report/tok-live-7d", null);

    await waitFor(() => {
      expect(screen.getByText("Master Bathroom")).toBeInTheDocument();
    });
    expect(screen.getByAltText("Wet tile entry")).toBeInTheDocument();
    expect(screen.getByAltText("120kg pull test verified")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Print / Save PDF" }));
    expect(printSpy).toHaveBeenCalledTimes(1);
  });

  it("supports self-service subscription pause, DPDP data export request, and WhatsApp consent revocation on /privacy-center", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.includes("/v1/health")) {
        return new Response(JSON.stringify({ status: "ok", version: "0.2.0" }), { status: 200 });
      }
      if (url.includes("/v1/seva/subscriptions") && method === "GET") {
        return new Response(
          JSON.stringify({
            total: 1,
            items: [
              {
                id: "sub-1",
                household_id: "hh-1",
                tier: "gold",
                is_couple: false,
                billing_cycle: "monthly",
                billed_amount_paise: 329900,
                billed_amount_display: "₹3,299",
                remaining_visits: 4,
                status: "active",
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/v1/seva/subscriptions/sub-1/status") && method === "PATCH") {
        return new Response(
          JSON.stringify({ id: "sub-1", status: "paused", tier: "gold", billing_cycle: "monthly" }),
          { status: 200 }
        );
      }
      if (url.includes("/v1/privacy/data-requests") && method === "GET") {
        return new Response(JSON.stringify({ items: [] }), { status: 200 });
      }
      if (url.includes("/v1/privacy/consents") && method === "GET") {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "cr-1",
                purpose: "core_transport_and_care",
                action: "granted",
                policy_version: "2026-01",
                recorded_at: "2026-12-30T10:00:00Z",
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/v1/privacy/data-requests") && method === "POST") {
        const parsed = JSON.parse(String(init?.body ?? "{}")) as { kind?: string; reason?: string };
        expect(parsed.kind).toBe("access");
        expect(typeof parsed.reason).toBe("string");
        expect((parsed.reason ?? "").length).toBeGreaterThanOrEqual(3);
        return new Response(
          JSON.stringify({
            id: "dr-101",
            kind: "access",
            status: "open",
            reason: parsed.reason,
            created_at: "2026-12-30T10:00:00Z",
          }),
          { status: 201 }
        );
      }
      if (url.includes("/v1/privacy/consents/revoke") && method === "POST") {
        return new Response(JSON.stringify({ status: "revoked", purpose: "whatsapp_reports" }), {
          status: 200,
        });
      }
      return new Response(JSON.stringify({ items: [] }), { status: 200 });
    });

    renderRoute("/privacy-center");

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Pause Plan" })).toBeInTheDocument();
    });

    // Pause plan via ConfirmActionBar
    fireEvent.click(screen.getByRole("button", { name: "Pause Plan" }));
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: "Confirm paused" }));
    await waitFor(() => {
      expect(screen.getByText(/Subscription updated to paused/i)).toBeInTheDocument();
    });

    // Verify recorded DPDP consent receipt is visible
    expect(screen.getByText(/2026-01/i)).toBeInTheDocument();

    // Submit DPDP data access request
    fireEvent.click(screen.getByRole("button", { name: "Submit DPDP Request" }));
    await waitFor(() => {
      expect(screen.getByText(/DPDP access request logged/i)).toBeInTheDocument();
    });

    // Revoke WhatsApp consent via ConfirmActionBar
    fireEvent.click(screen.getByRole("button", { name: "Revoke WhatsApp Consent" }));
    const checkboxes = screen.getAllByRole("checkbox");
    fireEvent.click(checkboxes[checkboxes.length - 1]!);
    fireEvent.click(screen.getByRole("button", { name: "Revoke WhatsApp Consent" }));
    await waitFor(() => {
      expect(screen.getByText(/Optional WhatsApp vitals summary consent revoked/i)).toBeInTheDocument();
    });
  });

  it("supports 1-click Approve All Clean on LedgersPage with INR inputs and biowasteVerified default false", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.includes("/v1/health")) {
        return new Response(JSON.stringify({ status: "ok", version: "0.2.0" }), { status: 200 });
      }
      if (url.includes("/v1/billing/partner-ledger/attributions") && method === "GET") {
        return new Response(
          JSON.stringify({
            total: 2,
            items: [
              {
                id: "att-1",
                channel: "hospital_discharge_desk",
                partner_org_name: "PGI Discharge Desk",
                partner_gstin: "04BBBBB1111B1Z2",
                household_id: "hh-1",
                month1_collected_paise: 329900,
                payout_eligible: true,
                payout_paise: 23093,
                payout_display: "₹230.93",
                paid_retention_days: 9,
                day7_ready: true,
                status: "pending_day7_retention",
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/v1/billing/partner-ledger/bulk-release-clean") && method === "POST") {
        return new Response(
          JSON.stringify({
            released_count: 1,
            skipped_count: 0,
            released_ids: ["att-1"],
            skipped_ids: [],
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({ total: 0, items: [] }), { status: 200 });
    });

    renderRoute("/ledgers");

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Approve All Clean (1)" })).toBeInTheDocument();
    });
    // Biowaste checkbox must default to false (unchecked)
    const bioCheck = screen.getByRole("checkbox", { name: /Bio-waste sealing proof verified/i }) as HTMLInputElement;
    expect(bioCheck.checked).toBe(false);

    // 1-click Approve All Clean via ConfirmActionBar
    fireEvent.click(screen.getByRole("button", { name: "Approve All Clean (1)" }));
    const confirmBoxes = screen.getAllByRole("checkbox");
    fireEvent.click(confirmBoxes[confirmBoxes.length - 1]!);
    fireEvent.click(screen.getByRole("button", { name: "Confirm Bulk Release (1)" }));
    await waitFor(() => {
      expect(screen.getByText(/Released 1 Day-7 verified payouts/i)).toBeInTheDocument();
    });
  });

  it("supports 1-click Approve All Clean clinician queue on SevaConsolePage and CareerLadder exceptions queue", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.includes("/v1/health")) {
        return new Response(JSON.stringify({ status: "ok", version: "0.2.0" }), { status: 200 });
      }
      if (url.includes("/v1/seva/practitioners/bulk-verify-clean") && method === "POST") {
        return new Response(
          JSON.stringify({ verified_count: 1, skipped_count: 0, verified_ids: ["p-1"], skipped_ids: [] }),
          { status: 200 }
        );
      }
      if (url.includes("/v1/seva/practitioners") && method === "GET") {
        return new Response(
          JSON.stringify({
            total: 1,
            items: [
              {
                id: "p-1",
                user_id: "u-1",
                skill_level: "l2_gnm_bsc",
                council_reg_number: "PNRC-991",
                police_stage: "unverified",
                active: false,
                availability_mode: "offline",
                govt_employee_ban_attested: true,
                indemnity_policy_active: true,
                allergy_kit_issued: true,
                completed_visits_count: 0,
                clean_ready: true,
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/v1/seva/career/exceptions")) {
        return new Response(
          JSON.stringify({
            total: 1,
            items: [
              {
                practitioner_id: "11111111-1111-1111-1111-111111111199",
                current_tier: "TIER_2_GERIATRIC_SPECIALIST",
                dispatch_paused_cert_expiry: true,
                expired_modules: ["WOUND_CARE"],
                expiring_soon_modules: [],
                forfeited_count: 0,
                upskilling_credit_balance_inr: "₹500",
              },
            ],
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({ total: 0, items: [], plans: [] }), { status: 200 });
    });

    renderRoute("/care");
    fireEvent.click(screen.getByRole("tab", { name: /Clinician Onboarding/i }));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Approve All Clean (1)" })).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: "Approve All Clean (1)" }));
    const confirmRegion = screen.getByRole("region", { name: "Action confirmation" });
    fireEvent.click(confirmRegion.querySelector("input[type='checkbox']")!);
    fireEvent.click(confirmRegion.querySelector("button.btn-primary")!);
    await waitFor(() => {
      expect(screen.getByText(/Approved and activated 1 clean clinicians/i)).toBeInTheDocument();
    });
  });

  it("exercises Retrofit dispatch -> proof photo upload -> completeRetrofit and QueuePagination", async () => {
    let currentStatus: "APPROVED_PAID" | "PARTNER_DISPATCHED" | "COMPLETED_VERIFIED" = "APPROVED_PAID";
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.includes("/v1/health")) {
        return new Response(JSON.stringify({ status: "ok", version: "0.2.0" }), { status: 200 });
      }
      if (url.includes("/v1/seva/home-audits") && method === "GET") {
        return new Response(
          JSON.stringify({
            total: 25,
            items: [
              {
                id: "audit-9",
                household_id: "hh-9",
                audit_fee_paise: 99900,
                audit_fee_inr: "₹999",
                steadi_score: 5,
                steadi_risk_band: "HIGH_FALL_RISK",
                hssat_domain_scores: { BATHROOM: 60 },
                safety_score: 70,
                red_hazard_count: 1,
                amber_hazard_count: 0,
                green_domain_count: 7,
                retainer_credit_applied: false,
                completed_at: "2026-12-30T10:00:00Z",
                hazards: [],
                photos: [
                  {
                    id: "ph-9",
                    domain: "BATHROOM",
                    label: "Wet floor",
                    storage_key: "private/x.jpg",
                    content_type: "image/jpeg",
                    byte_size: 100,
                    presigned_url: "https://storage.shravncare.in/x.jpg",
                  },
                ],
              },
              {
                id: "audit-10",
                household_id: "hh-10",
                audit_fee_paise: 99900,
                audit_fee_inr: "₹999",
                steadi_score: 1,
                steadi_risk_band: "LOW_FALL_RISK",
                hssat_domain_scores: {},
                safety_score: 95,
                red_hazard_count: 0,
                amber_hazard_count: 0,
                green_domain_count: 8,
                retainer_credit_applied: true,
                completed_at: "2026-12-30T10:00:00Z",
                hazards: [],
                photos: [],
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/v1/seva/retrofits/ret-9/dispatch") && method === "POST") {
        currentStatus = "PARTNER_DISPATCHED";
        return new Response(
          JSON.stringify({
            id: "ret-9",
            audit_id: "audit-9",
            pack_code: "BATHROOM_FALL_PROOF",
            status: "PARTNER_DISPATCHED",
            contains_wall_mounted_rails: true,
            subtotal_paise: 1000000,
            subtotal_inr: "₹10,000",
            gst_paise: 180000,
            gst_inr: "₹1,800",
            total_paise: 1180000,
            total_inr: "₹11,800",
            partner_vendor_name: "Shravan Certified Crew",
            payment_ref: "pay_123",
            line_items: [],
            proof_photos: [],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/v1/seva/retrofits/ret-9/proof-photos") && method === "POST") {
        return new Response(
          JSON.stringify({
            id: "ret-9",
            audit_id: "audit-9",
            pack_code: "BATHROOM_FALL_PROOF",
            status: "PARTNER_DISPATCHED",
            contains_wall_mounted_rails: true,
            subtotal_paise: 1000000,
            subtotal_inr: "₹10,000",
            gst_paise: 180000,
            gst_inr: "₹1,800",
            total_paise: 1180000,
            total_inr: "₹11,800",
            partner_vendor_name: "Shravan Certified Crew",
            payment_ref: "pay_123",
            line_items: [],
            proof_photos: [
              {
                id: "pf-9",
                proof_kind: "ANCHOR_BOLT_LOAD_TEST",
                caption: "Pull test ok",
                content_type: "image/jpeg",
                presigned_url: "https://storage.shravncare.in/pf9.jpg",
              },
            ],
          }),
          { status: 201 }
        );
      }
      if (url.includes("/v1/seva/retrofits/ret-9/complete") && method === "POST") {
        currentStatus = "COMPLETED_VERIFIED";
        return new Response(
          JSON.stringify({
            id: "ret-9",
            audit_id: "audit-9",
            pack_code: "BATHROOM_FALL_PROOF",
            status: "COMPLETED_VERIFIED",
            contains_wall_mounted_rails: true,
            subtotal_paise: 1000000,
            subtotal_inr: "₹10,000",
            gst_paise: 180000,
            gst_inr: "₹1,800",
            total_paise: 1180000,
            total_inr: "₹11,800",
            partner_vendor_name: "Shravan Certified Crew",
            payment_ref: "pay_123",
            line_items: [],
            proof_photos: [],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/v1/seva/retrofits") && method === "GET") {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "ret-9",
                audit_id: "audit-9",
                pack_code: "BATHROOM_FALL_PROOF",
                status: currentStatus,
                contains_wall_mounted_rails: true,
                subtotal_paise: 1000000,
                subtotal_inr: "₹10,000",
                gst_paise: 180000,
                gst_inr: "₹1,800",
                total_paise: 1180000,
                total_inr: "₹11,800",
                partner_vendor_name: currentStatus === "APPROVED_PAID" ? null : "Shravan Certified Crew",
                payment_ref: "pay_123",
                line_items: [],
                proof_photos: [],
              },
            ],
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({ total: 0, items: [] }), { status: 200 });
    });

    renderRoute("/home-audit");
    await waitFor(() => expect(screen.getByRole("button", { name: "Dispatch Crew" })).toBeInTheDocument());

    // Pagination Next / Previous
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => expect(screen.getByText(/Page 2 \/ 2/i)).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Previous" }));

    // Dispatch crew -> upload proof photo -> complete retrofit
    fireEvent.click(screen.getByRole("button", { name: "Dispatch Crew" }));
    await waitFor(() => expect(screen.getByText(/Partner crew dispatched/i)).toBeInTheDocument());

    await waitFor(() => expect(screen.getByLabelText("Upload proof image")).toBeInTheDocument());
    const file = new File([new Uint8Array([1, 2, 3])], "load-test.jpg", { type: "image/jpeg" });
    fireEvent.change(screen.getByLabelText("Upload proof image"), { target: { files: [file] } });
    await waitFor(() => expect(screen.getByText(/uploaded and stored securely/i)).toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: /Complete Retrofit/i }));
    await waitFor(() => expect(screen.getByText(/Retrofit installation verified/i)).toBeInTheDocument());
  });

  it("exercises CareerLadderPage exceptions inspect, cert renewal, and off-platform forfeiture + MasterAdmin org dropdown + Institution beneficiary removal confirm", async () => {
    const pracId = "11111111-1111-1111-1111-111111111199";
    const partnerId = "22222222-2222-2222-2222-222222222299";
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.includes("/v1/health")) {
        return new Response(JSON.stringify({ status: "ok", version: "0.2.0" }), { status: 200 });
      }
      if (url.includes("/v1/seva/career/partners")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: partnerId,
                partner_name: "HSSC Academy",
                accreditation_body: "HSSC",
                accreditation_code: "H1",
                city: "Chandigarh",
                active: true,
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/v1/seva/career/exceptions")) {
        return new Response(
          JSON.stringify({
            total: 1,
            items: [
              {
                practitioner_id: pracId,
                current_tier: "TIER_2_GERIATRIC_SPECIALIST",
                dispatch_paused_cert_expiry: true,
                expired_modules: ["WOUND_CARE"],
                expiring_soon_modules: [],
                forfeited_count: 0,
                upskilling_credit_balance_inr: "₹200",
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes(`/v1/seva/career/practitioners/${pracId}/certifications`) && method === "POST") {
        return new Response(
          JSON.stringify({
            practitioner_id: pracId,
            current_tier: "TIER_2_GERIATRIC_SPECIALIST",
            pay_multiplier_bp: 11500,
            verified_visits_count: 25,
            dispatch_paused_cert_expiry: false,
            off_platform_forfeited: false,
            active_modules: ["WOUND_CARE"],
            expired_modules: [],
            next_tier: "TIER_3_SKILLED_RN",
            visits_needed_for_next_tier: 25,
            missing_modules_for_next_tier: [],
            upskilling_credit_balance_paise: 20000,
            upskilling_credit_balance_inr: "₹200",
            certifications: [],
          }),
          { status: 201 }
        );
      }
      if (url.includes(`/v1/seva/career/practitioners/${pracId}/forfeit`) && method === "POST") {
        return new Response(
          JSON.stringify({
            practitioner_id: pracId,
            current_tier: "TIER_1_AIDE",
            pay_multiplier_bp: 10000,
            verified_visits_count: 25,
            dispatch_paused_cert_expiry: false,
            off_platform_forfeited: true,
            active_modules: [],
            expired_modules: [],
            next_tier: null,
            visits_needed_for_next_tier: 0,
            missing_modules_for_next_tier: [],
            upskilling_credit_balance_paise: 0,
            upskilling_credit_balance_inr: "₹0",
            certifications: [],
          }),
          { status: 200 }
        );
      }
      if (url.includes(`/v1/seva/career/practitioners/${pracId}`)) {
        return new Response(
          JSON.stringify({
            practitioner_id: pracId,
            current_tier: "TIER_2_GERIATRIC_SPECIALIST",
            pay_multiplier_bp: 11500,
            verified_visits_count: 25,
            dispatch_paused_cert_expiry: true,
            off_platform_forfeited: false,
            active_modules: ["WOUND_CARE"],
            expired_modules: ["WOUND_CARE"],
            next_tier: "TIER_3_SKILLED_RN",
            visits_needed_for_next_tier: 25,
            missing_modules_for_next_tier: [],
            upskilling_credit_balance_paise: 20000,
            upskilling_credit_balance_inr: "₹200",
            certifications: [],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/v1/core/tenants") && method === "GET") {
        return new Response(
          JSON.stringify({
            total: 1,
            items: [
              {
                id: "00000000-0000-0000-0000-000000000010",
                name: "ShravnCare Pilot",
                kind: "hospital",
                status: "active",
                region_code: "tricity",
                trial_days_override: null,
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/v1/reporting/statements/") && url.includes("export.csv")) {
        return new Response("date,amount\n2026-12-30,3299", { status: 200 });
      }
      return new Response(JSON.stringify({ total: 0, items: [] }), { status: 200 });
    });

    const cView = renderRoute("/career");
    await waitFor(() => expect(screen.getByRole("button", { name: "Inspect Profile" })).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Inspect Profile" }));

    await waitFor(() => expect(screen.getByLabelText("Training partner for certification")).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText("Training partner for certification"), { target: { value: partnerId } });
    fireEvent.change(screen.getByLabelText("Certificate number"), { target: { value: "HSSC-2026-55" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Certificate" }));
    await waitFor(() => expect(screen.getByText(/Verified certification recorded/i)).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText("Incident reference"), { target: { value: "INC-99" } });
    fireEvent.click(screen.getByRole("button", { name: "Record Forfeiture" }));
    const fRegion = screen.getByRole("region", { name: "Action confirmation" });
    fireEvent.click(fRegion.querySelector("input[type='checkbox']")!);
    fireEvent.click(screen.getByRole("button", { name: "Confirm Forfeiture" }));
    await waitFor(() => expect(screen.getByText(/Off-platform bypass forfeiture recorded/i)).toBeInTheDocument());
    cView.unmount();

    // MasterAdmin org dropdown
    const mView = renderRoute("/master-admin");
    await waitFor(() => expect(screen.getByLabelText("Select Organization")).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText("Select Organization"), {
      target: { value: "00000000-0000-0000-0000-000000000010" },
    });
    mView.unmount();

    // Ledgers B2B GST CSV download
    const origCreate = URL.createObjectURL;
    const origRevoke = URL.revokeObjectURL;
    URL.createObjectURL = vi.fn(() => "blob:gst-test");
    URL.revokeObjectURL = vi.fn();
    const lView = renderRoute("/ledgers");
    await waitFor(() => expect(screen.getByRole("button", { name: /Download B2B GST Statement/i })).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: /Download B2B GST Statement/i }));
    await waitFor(() => expect(screen.getByText(/B2B Hospital GST statement downloaded/i)).toBeInTheDocument());
    lView.unmount();

    // PrivacyCenterPage GST receipt download
    const pView = renderRoute("/privacy-center");
    await waitFor(() => expect(screen.getByRole("button", { name: /Download GST Receipt/i })).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: /Download GST Receipt/i }));
    await waitFor(() => expect(screen.getByText(/GST billing receipt statement downloaded/i)).toBeInTheDocument());
    pView.unmount();
    URL.createObjectURL = origCreate;
    URL.revokeObjectURL = origRevoke;
  });

  it("exercises SevaConsolePage GPS/visit queue/suspend guard, Institution beneficiary removal confirm, and PrivacyCenter error/resume paths", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.includes("/v1/health")) {
        return new Response(JSON.stringify({ status: "ok", version: "0.2.0" }), { status: 200 });
      }
      if (url.includes("/v1/seva/visits") && method === "GET") {
        return new Response(
          JSON.stringify({
            total: 1,
            items: [
              {
                id: "visit-q-1",
                household_id: "hh-1",
                service_code: "P1_SKILLED_NURSING",
                status: "scheduled",
                assigned_practitioner_id: "p-1",
                biowaste_photo_uploaded: false,
                payout_eligible: false,
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/v1/seva/practitioners") && method === "GET") {
        return new Response(
          JSON.stringify({
            total: 1,
            items: [
              {
                id: "p-1",
                user_id: "u-1",
                skill_level: "l2_gnm_bsc",
                council_reg_number: "PNRC-100",
                police_stage: "stage1_digital_verified",
                active: true,
                availability_mode: "scheduled_care",
                govt_employee_ban_attested: true,
                indemnity_policy_active: true,
                allergy_kit_issued: true,
                completed_visits_count: 2,
                clean_ready: false,
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/v1/seva/practitioners/p-1/verify") && method === "PATCH") {
        return new Response(
          JSON.stringify({ id: "p-1", police_stage: "suspended", indemnity_policy_active: true }),
          { status: 200 }
        );
      }
      if (url.includes("/v1/core/tenants/") && url.includes("/beneficiaries") && method === "GET") {
        return new Response(
          JSON.stringify({
            tenant_id: ADMIN_SESSION.tenantId,
            total: 1,
            items: [
              {
                id: "ben-del-1",
                tenant_id: ADMIN_SESSION.tenantId,
                phone: "+919876511111",
                member_id: "M1",
                label: "Senior",
                active: true,
                valid_until: null,
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/beneficiaries/ben-del-1") && method === "DELETE") {
        return new Response(JSON.stringify({ id: "ben-del-1" }), { status: 200 });
      }
      if (url.includes("/v1/seva/subscriptions") && method === "GET") {
        return new Response(
          JSON.stringify({
            total: 1,
            items: [
              {
                id: "sub-p-1",
                household_id: "hh-1",
                tier: "gold",
                is_couple: false,
                billing_cycle: "monthly",
                billed_amount_paise: 329900,
                billed_amount_display: "₹3,299",
                remaining_visits: 4,
                status: "paused",
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/v1/seva/subscriptions/sub-p-1/status") && method === "PATCH") {
        return new Response(JSON.stringify({ detail: "Cannot resume" }), { status: 422 });
      }
      if (url.includes("/v1/privacy/data-requests") && method === "POST") {
        return new Response(JSON.stringify({ detail: "Rate limited" }), { status: 429 });
      }
      if (url.includes("/v1/privacy/consents/revoke") && method === "POST") {
        return new Response(JSON.stringify({ detail: "Revoke failed" }), { status: 500 });
      }
      if (url.includes("/v1/billing/partner-ledger/bulk-release-clean") && method === "POST") {
        return new Response(JSON.stringify({ detail: "Bulk failed" }), { status: 500 });
      }
      return new Response(JSON.stringify({ total: 0, items: [], plans: [] }), { status: 200 });
    });

    // 1. SevaConsolePage: select visit from queue, validation alerts, GPS button, and clinician suspend confirmation
    const origGeo = navigator.geolocation;
    Object.defineProperty(navigator, "geolocation", {
      configurable: true,
      value: {
        getCurrentPosition: (ok: (p: { coords: { latitude: number; longitude: number } }) => void) =>
          ok({ coords: { latitude: 30.74, longitude: 76.78 } }),
      },
    });
    const sView = renderRoute("/care");
    await waitFor(() => expect(screen.getByText(/P1_SKILLED_NURSING/i)).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: /Start Visit/i }));
    fireEvent.click(screen.getByRole("button", { name: /Log Bio-Waste Seal/i }));
    fireEvent.click(screen.getByRole("button", { name: /Complete Visit/i }));
    fireEvent.click(screen.getByText(/P1_SKILLED_NURSING/i));

    fireEvent.click(screen.getByRole("tab", { name: /Emergency Escalation/i }));
    fireEvent.click(screen.getByRole("button", { name: "Use Device GPS" }));
    await waitFor(() => expect(screen.getByText(/Pickup coordinates captured/i)).toBeInTheDocument());

    fireEvent.click(screen.getByRole("tab", { name: /Clinician Onboarding/i }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Select" })).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Select" }));
    fireEvent.change(screen.getByLabelText(/Police Verification Stage/i), {
      target: { value: "suspended" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Verification" }));
    const suspConfirm = screen.getByRole("region", { name: "Action confirmation" });
    fireEvent.click(suspConfirm.querySelector("input[type='checkbox']")!);
    fireEvent.click(screen.getByRole("button", { name: "Confirm Suspension" }));
    await waitFor(() => expect(screen.getByText(/Updated verification for p-1: suspended/i)).toBeInTheDocument());
    sView.unmount();
    Object.defineProperty(navigator, "geolocation", { configurable: true, value: origGeo });

    // 2. InstitutionConsolePage: beneficiary removal confirmation
    const iView = renderRoute("/institution");
    await waitFor(() => expect(screen.getByRole("button", { name: "Remove" })).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Remove" }));
    const delConfirm = screen.getByRole("region", { name: "Action confirmation" });
    fireEvent.click(delConfirm.querySelector("input[type='checkbox']")!);
    fireEvent.click(screen.getByRole("button", { name: "Confirm Removal" }));
    await waitFor(() => expect(screen.getByText(/Removed beneficiary \+919876511111/i)).toBeInTheDocument());
    iView.unmount();

    // 3. PrivacyCenterPage: Resume plan error + DPDP error + Revoke error
    const pView = renderRoute("/privacy-center");
    await waitFor(() => expect(screen.getByRole("button", { name: "Resume Plan" })).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Resume Plan" }));
    const resConfirm = screen.getByRole("region", { name: "Action confirmation" });
    fireEvent.click(resConfirm.querySelector("input[type='checkbox']")!);
    fireEvent.click(screen.getByRole("button", { name: "Confirm active" }));
    await waitFor(() => expect(screen.getByText(/Cannot resume/i)).toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: "Submit DPDP Request" }));
    await waitFor(() => expect(screen.getByText(/Rate limited/i)).toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: "Revoke WhatsApp Consent" }));
    const revConfirm = screen.getByRole("region", { name: "Action confirmation" });
    fireEvent.click(revConfirm.querySelector("input[type='checkbox']")!);
    fireEvent.click(screen.getByRole("button", { name: "Revoke WhatsApp Consent" }));
    await waitFor(() => expect(screen.getByText(/Revoke failed/i)).toBeInTheDocument());
    pView.unmount();
  });
});
