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
  roles: ["master_admin"],
  operatorId: null,
};

function renderRoute(initialRoute: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[initialRoute]}>
        <App initialSession={ADMIN_SESSION} />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Phase 2 Web Consoles: NRI Home Safety Audit, Retrofit & Caregiver Career Ladder", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders NRI Home Readiness Report, hazard cards, share link, retrofit quote/approve, and ₹999 retainer credit", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.includes("/v1/health")) {
        return new Response(JSON.stringify({ status: "ok", version: "0.2.0" }), { status: 200 });
      }
      if (url.includes("/v1/seva/home-audits") && !url.includes("/share-token") && !url.includes("/apply-retainer-credit") && method === "GET") {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
                household_id: "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
                audit_fee_paise: 99900,
                audit_fee_inr: "₹999.00",
                steadi_score: 6,
                steadi_risk_band: "HIGH_FALL_RISK",
                hssat_domain_scores: { BATHROOM: 65, BEDROOM: 100 },
                safety_score: 74,
                red_hazard_count: 1,
                amber_hazard_count: 1,
                green_domain_count: 6,
                retainer_credit_applied: false,
                completed_at: "2026-12-30T10:00:00Z",
                hazards: [
                  {
                    id: "hz-1",
                    domain: "BATHROOM",
                    room_label: "Master Bathroom",
                    severity: "RED",
                    hazard_code: "WET_MARBLE",
                    summary: "Wet marble floor without grab bars",
                    recommended_fix: "Install Grade-304 SS grab bar + anti-skid nano coating",
                    estimated_cost_paise: 650000,
                    estimated_cost_inr: "₹6,500.00",
                    requires_wall_anchor: true,
                  },
                  {
                    id: "hz-2",
                    domain: "HALLWAY_THRESHOLDS",
                    room_label: "Hallway Threshold",
                    severity: "AMBER",
                    hazard_code: "DOOR_SILL",
                    summary: "Raised marble threshold",
                    recommended_fix: "Beveled anti-trip ramp",
                    estimated_cost_paise: 175000,
                    estimated_cost_inr: "₹1,750.00",
                    requires_wall_anchor: false,
                  },
                ],
                photos: [
                  {
                    id: "ph-1",
                    domain: "BATHROOM",
                    label: "Master shower floor",
                    storage_key: "private/tenants/t/home-audits/a/ph-1.jpg",
                    content_type: "image/jpeg",
                    byte_size: 2048,
                  },
                ],
              },
              {
                id: "cccccccc-cccc-cccc-cccc-cccccccccccc",
                household_id: "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
                audit_fee_paise: 99900,
                audit_fee_inr: "₹999.00",
                steadi_score: 1,
                steadi_risk_band: "LOW_FALL_RISK",
                hssat_domain_scores: { BATHROOM: 100 },
                safety_score: 96,
                red_hazard_count: 0,
                amber_hazard_count: 0,
                green_domain_count: 8,
                retainer_credit_applied: true,
                completed_at: "2026-12-28T10:00:00Z",
                hazards: [
                  {
                    id: "hz-3",
                    domain: "LIVING_ROOM",
                    room_label: "Living Room",
                    severity: "GREEN",
                    hazard_code: "CLEAR_PATH",
                    summary: "Clear walkway",
                    recommended_fix: "Maintain lighting",
                    estimated_cost_paise: 0,
                    estimated_cost_inr: "₹0.00",
                    requires_wall_anchor: false,
                  },
                ],
                photos: [],
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/v1/seva/retrofits") && method === "GET") {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "dddddddd-dddd-dddd-dddd-dddddddddddd",
                audit_id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
                pack_code: "BATHROOM_FALL_PROOF",
                status: "QUOTED",
                contains_wall_mounted_rails: true,
                subtotal_paise: 1199900,
                subtotal_inr: "₹11,999.00",
                gst_paise: 215982,
                gst_inr: "₹2,159.82",
                total_paise: 1415882,
                total_inr: "₹14,158.82",
                partner_vendor_name: "Tricity OT Crew",
                payment_ref: null,
                line_items: [],
                proof_photos: [
                  {
                    id: "pf-1",
                    proof_kind: "ANCHOR_BOLT_LOAD_TEST",
                    caption: "120kg pull test verified",
                    content_type: "image/jpeg",
                  },
                ],
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/v1/seva/retrofits") && method === "POST") {
        return new Response(
          JSON.stringify({
            id: "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee",
            audit_id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
            pack_code: "BATHROOM_FALL_PROOF",
            status: "QUOTED",
            contains_wall_mounted_rails: true,
            subtotal_paise: 1199900,
            subtotal_inr: "₹11,999.00",
            gst_paise: 215982,
            gst_inr: "₹2,159.82",
            total_paise: 1415882,
            total_inr: "₹14,158.82",
            partner_vendor_name: null,
            payment_ref: null,
            line_items: [],
            proof_photos: [],
          }),
          { status: 201 }
        );
      }
      if (url.includes("/approve") && method === "POST") {
        return new Response(
          JSON.stringify({
            id: "dddddddd-dddd-dddd-dddd-dddddddddddd",
            status: "APPROVED_PAID",
          }),
          { status: 200 }
        );
      }
      if (url.includes("/share-token") && method === "POST") {
        return new Response(
          JSON.stringify({
            audit_id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
            share_token: "signed_token_payload_1234567890",
            expires_at: "2027-01-06T10:00:00Z",
          }),
          { status: 200 }
        );
      }
      if (url.includes("/v1/seva/subscriptions") && method === "GET") {
        return new Response(
          JSON.stringify({
            total: 1,
            items: [
              {
                id: "sub-bbbb-1",
                household_id: "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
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
      if (url.includes("/apply-retainer-credit") && method === "POST") {
        return new Response(
          JSON.stringify({
            audit_id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
            subscription_id: "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
            credit_paise: 99900,
            credit_inr: "₹999.00",
            net_month1_paise: 230000,
            net_month1_inr: "₹2,300.00",
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({ items: [] }), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);

    renderRoute("/home-audit");

    await waitFor(() => {
      expect(screen.getByText(/NRI Home Readiness Report/i)).toBeInTheDocument();
      expect(screen.getByText("Master Bathroom")).toBeInTheDocument();
      expect(screen.getByText("High Fall Risk")).toBeInTheDocument();
      expect(screen.getByText(/120kg pull test verified/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Share 7-Day NRI Report/i }));
    await waitFor(() => {
      expect(screen.getByText(/Shareable family link ready/i)).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /Copy Shareable Link/i }));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Copied!/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Apply ₹999 Credit to Plan/i }));
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: /Apply ₹999 Credit$/i }));
    await waitFor(() => {
      expect(screen.getByText(/₹999 audit credit applied once/i)).toBeInTheDocument();
    });

    const quoteButtons = screen.getAllByRole("button", { name: /Generate Quote/i });
    fireEvent.click(quoteButtons[0]!);
    await waitFor(() => {
      expect(screen.getByText(/Retrofit quote ready/i)).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText(/Verified payment reference/i), {
      target: { value: "pay_Q8x912345" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Approve & Pay/i }));
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: /Confirm Approval/i }));
    await waitFor(() => {
      expect(screen.getByText(/Retrofit approved and paid/i)).toBeInTheDocument();
    });

    // Switch to second audit (Low Fall Risk, credit already applied)
    fireEvent.click(screen.getByRole("button", { name: /Score 96\/100/i }));
    await waitFor(() => {
      expect(screen.getByText("Low Fall Risk")).toBeInTheDocument();
      expect(screen.getAllByText(/₹999 Credit Applied/i).length).toBeGreaterThanOrEqual(1);
    });
  });

  it("renders Caregiver Career Ladder, expiry alert, SOP badges, and partner credit redemption", async () => {
    const pracId = "99999999-9999-9999-9999-999999999999";
    const partnerId = "88888888-8888-8888-8888-888888888888";
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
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
                partner_name: "Chandigarh HSSC Geriatric Institute",
                accreditation_body: "HSSC",
                accreditation_code: "HSSC-CHD-2026",
                city: "Chandigarh",
                active: true,
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes(`/v1/seva/career/practitioners/${pracId}/credits/redeem`) && method === "POST") {
        return new Response(
          JSON.stringify({
            practitioner_id: pracId,
            current_tier: "TIER_2_GERIATRIC_SPECIALIST",
            pay_multiplier_bp: 11500,
            verified_visits_count: 28,
            dispatch_paused_cert_expiry: true,
            off_platform_forfeited: false,
            active_modules: ["WOUND_CARE", "DEMENTIA_CARE"],
            expired_modules: ["VITALS_RPM"],
            next_tier: "TIER_3_SKILLED_RN",
            visits_needed_for_next_tier: 22,
            missing_modules_for_next_tier: ["RN_CLINICAL_LEAD"],
            upskilling_credit_balance_paise: 10000,
            upskilling_credit_balance_inr: "₹100.00",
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
            verified_visits_count: 28,
            dispatch_paused_cert_expiry: true,
            off_platform_forfeited: false,
            active_modules: ["WOUND_CARE", "DEMENTIA_CARE"],
            expired_modules: ["VITALS_RPM"],
            next_tier: "TIER_3_SKILLED_RN",
            visits_needed_for_next_tier: 22,
            missing_modules_for_next_tier: ["RN_CLINICAL_LEAD"],
            upskilling_credit_balance_paise: 15000,
            upskilling_credit_balance_inr: "₹150.00",
            certifications: [],
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({ items: [] }), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);

    renderRoute("/career");

    await waitFor(() => {
      expect(screen.getByText(/4-Tier Caregiver Career Ladder/i)).toBeInTheDocument();
      expect(screen.getByText(/Chandigarh HSSC Geriatric Institute/i)).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText(/Look up caregiver profile ID/i), {
      target: { value: pracId },
    });

    await waitFor(() => {
      expect(screen.getByText(/Certificate expiry alert/i)).toBeInTheDocument();
      expect(screen.getAllByText("Wound Care").length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText("₹150.00")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText(/Accredited training partner/i), {
      target: { value: partnerId },
    });
    fireEvent.change(screen.getByLabelText(/Enrollment reference/i), {
      target: { value: "HSSC-RENEW-2026" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Redeem Credits/i }));
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: /Confirm Redemption/i }));

    await waitFor(() => {
      expect(screen.getByText(/Credits redeemed toward accredited partner certification/i)).toBeInTheDocument();
    });
  });
});
