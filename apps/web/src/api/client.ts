/**
 * Typed HTTP client: the ONLY file allowed to call fetch() in apps/web.
 * Features must import typed functions/hooks from src/api/ exclusively.
 */
import type {
  AutoOutreachConfigResponse,
  AutoOutreachToggleRequest,
  AvailabilityModeRequest,
  BeneficiaryListResponse,
  BeneficiaryRequest,
  BeneficiaryResponse,
  BulkBeneficiaryCsvResponse,
  CareOpsSummaryResponse,
  CreateSubscriptionRequest,
  EmergencyEscalationRequest,
  EmergencyEscalationResponse,
  FinancialSummaryResponse,
  GigServiceFeeRequest,
  GigServiceFeeResponse,
  GoogleLoginRequest,
  GoogleLoginResponse,
  HealthResponse,
  InstitutionPricingMode,
  OrgGroupRollupResponse,
  PartnerAttributionRequest,
  PartnerAttributionResponse,
  PricingModeResponse,
  RegisterPractitionerRequest,
  SendOtpRequest,
  SevaAvailabilityMode,
  SevaCatalogResponse,
  SevaPlansCatalogResponse,
  SevaPoliceStage,
  SevaSkillLevel,
  ShravanCycle,
  ShravanTier,
  SlaBreachAuditResponse,
  StartVisitRequest,
  SupportTicketRequest,
  SupportTicketResponse,
  UploadBiowasteRequest,
  VerifyOtpRequest,
  VerifyPractitionerRequest,
} from "./generated";

const API_BASE =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/+$/, "") ||
  "http://localhost:8000";

let inMemoryAccessToken: string | null = null;
let lastServerRequestId: string | null = null;
let onUnauthorizedCallback: (() => void) | null = null;

export function getLastRequestId(): string | null {
  return lastServerRequestId;
}

export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token;
}

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

export function setUnauthorizedHandler(cb: (() => void) | null): void {
  onUnauthorizedCallback = cb;
}

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

function makeIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `idem-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

async function requestJson<T>(
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE",
  path: string,
  body?: unknown
): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (inMemoryAccessToken) {
    headers["Authorization"] = `Bearer ${inMemoryAccessToken}`;
  }
  if (method !== "GET" && path.startsWith("/v1/") && !path.startsWith("/v1/auth/")) {
    headers["Idempotency-Key"] = makeIdempotencyKey();
  }

  const resp = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    credentials: "include",
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  const rid = resp.headers?.get?.("X-Request-ID") ?? resp.headers?.get?.("x-request-id");
  if (rid) {
    lastServerRequestId = rid;
  }

  if (resp.status === 401) {
    inMemoryAccessToken = null;
    if (onUnauthorizedCallback) {
      onUnauthorizedCallback();
    }
    throw new ApiError(401, "Session expired. Please sign in again.");
  }

  if (!resp.ok) {
    let detail = `Request failed (${resp.status})`;
    try {
      const parsed = (await resp.json()) as { detail?: string; error?: { message?: string } };
      detail = parsed.detail || parsed.error?.message || detail;
    } catch {
      // keep fallback detail
    }
    throw new ApiError(resp.status, detail);
  }

  if (resp.status === 204) {
    return undefined as T;
  }
  return (await resp.json()) as T;
}

export interface OtpVerifyResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  user_id: string;
  tenant_id: string | null;
  roles: string[];
}

export interface SevaPractitionerResponse {
  id: string;
  skill_level: SevaSkillLevel;
  police_stage: SevaPoliceStage;
  active: boolean;
}

export interface SevaVerifyPractitionerResponse {
  id: string;
  police_stage: SevaPoliceStage;
  indemnity_policy_active: boolean;
}

export interface SevaSubscriptionResponse {
  id: string;
  tier: ShravanTier;
  billing_cycle: ShravanCycle;
  billed_amount_paise: number;
  billed_amount_display: string;
  remaining_visits?: number;
}

export const apiClient = {
  getHealth: () => requestJson<HealthResponse>("GET", "/v1/health"),
  requestOtp: (body: SendOtpRequest) =>
    requestJson<{ request_id: string; expires_in_seconds: number }>("POST", "/v1/auth/send-otp", body),
  verifyOtp: (body: VerifyOtpRequest) =>
    requestJson<OtpVerifyResponse>("POST", "/v1/auth/verify-otp", body),
  googleLogin: (body: GoogleLoginRequest) =>
    requestJson<GoogleLoginResponse>("POST", "/v1/auth/google", body),
  logout: (refreshToken: string) =>
    requestJson<void>("POST", "/v1/auth/logout", { refresh_token: refreshToken }),

  getCareOpsSummary: () => requestJson<CareOpsSummaryResponse>("GET", "/v1/reporting/care-ops"),
  getFinancialSummary: () =>
    requestJson<FinancialSummaryResponse>("GET", "/v1/reporting/financials"),
  downloadStatementCsv: async (tenantId: string): Promise<string> => {
    const headers: Record<string, string> = { Accept: "text/csv" };
    if (inMemoryAccessToken) {
      headers["Authorization"] = `Bearer ${inMemoryAccessToken}`;
    }
    const resp = await fetch(
      `${API_BASE}/v1/reporting/statements/${encodeURIComponent(tenantId)}/export.csv`,
      { method: "GET", headers, credentials: "include" }
    );
    if (!resp.ok) {
      throw new ApiError(resp.status, `CSV export failed (${resp.status})`);
    }
    return await resp.text();
  },

  getSevaPlans: () => requestJson<SevaPlansCatalogResponse>("GET", "/v1/seva/plans"),
  getSevaCatalog: () => requestJson<SevaCatalogResponse>("GET", "/v1/seva/catalog"),
  listSevaPractitioners: (limit = 50, offset = 0) =>
    requestJson<{ total: number; items: SevaPractitionerQueueItem[] }>(
      "GET",
      `/v1/seva/practitioners?limit=${limit}&offset=${offset}`
    ),
  bulkVerifyCleanPractitioners: () =>
    requestJson<{ verified_count: number; skipped_count: number; verified_ids: string[]; skipped_ids: string[] }>(
      "POST",
      "/v1/seva/practitioners/bulk-verify-clean"
    ),
  listSevaVisits: (limit = 50, offset = 0) =>
    requestJson<{ total: number; items: SevaVisitQueueItem[] }>(
      "GET",
      `/v1/seva/visits?limit=${limit}&offset=${offset}`
    ),
  listSevaSubscriptions: (limit = 50, offset = 0) =>
    requestJson<{ total: number; items: SevaSubscriptionQueueItem[] }>(
      "GET",
      `/v1/seva/subscriptions?limit=${limit}&offset=${offset}`
    ),
  updateSevaSubscriptionStatus: (
    subscriptionId: string,
    status: "active" | "paused" | "cancelled",
    reason?: string
  ) =>
    requestJson<{ id: string; status: string; tier: string; billing_cycle: string }>(
      "PATCH",
      `/v1/seva/subscriptions/${encodeURIComponent(subscriptionId)}/status`,
      { status, reason: reason || null }
    ),
  registerSevaPractitioner: (body: RegisterPractitionerRequest) =>
    requestJson<SevaPractitionerResponse>("POST", "/v1/seva/practitioners", body),
  verifySevaPractitioner: (practitionerId: string, body: VerifyPractitionerRequest) =>
    requestJson<SevaVerifyPractitionerResponse>(
      "PATCH",
      `/v1/seva/practitioners/${encodeURIComponent(practitionerId)}/verify`,
      body
    ),
  activateSevaPractitioner: (practitionerId: string) =>
    requestJson<{ id: string; active: boolean }>(
      "POST",
      `/v1/seva/practitioners/${encodeURIComponent(practitionerId)}/activate`
    ),
  setSevaAvailability: (practitionerId: string, body: AvailabilityModeRequest) =>
    requestJson<{ id: string; availability_mode: SevaAvailabilityMode }>(
      "PATCH",
      `/v1/seva/practitioners/${encodeURIComponent(practitionerId)}/availability`,
      body
    ),
  createSevaSubscription: (body: CreateSubscriptionRequest) =>
    requestJson<SevaSubscriptionResponse>("POST", "/v1/seva/subscriptions", body),
  startSevaVisit: (visitId: string, body: StartVisitRequest) =>
    requestJson<{ id: string; status: string }>(
      "POST",
      `/v1/seva/visits/${encodeURIComponent(visitId)}/start`,
      body
    ),
  uploadSevaBiowaste: (visitId: string, body: UploadBiowasteRequest) =>
    requestJson<{ id: string; biowaste_photo_key: string | null }>(
      "POST",
      `/v1/seva/visits/${encodeURIComponent(visitId)}/biowaste`,
      body
    ),
  completeSevaVisit: (visitId: string) =>
    requestJson<{ id: string; status: string; payout_eligible: boolean; payout_paise: number }>(
      "POST",
      `/v1/seva/visits/${encodeURIComponent(visitId)}/complete`
    ),

  triggerEmergencyEscalation: (body: EmergencyEscalationRequest) =>
    requestJson<EmergencyEscalationResponse>("POST", "/v1/seva/emergency-escalations", body),
  listEmergencyEscalations: () =>
    requestJson<{ items: EmergencyEscalationResponse[] }>("GET", "/v1/seva/emergency-escalations"),
  listSlaBreaches: () =>
    requestJson<{ items: SlaBreachAuditResponse[] }>("GET", "/v1/seva/sla-breaches"),

  recordGigServiceFee: (body: GigServiceFeeRequest) =>
    requestJson<GigServiceFeeResponse>("POST", "/v1/billing/gig-ledger/entries", body),
  listGigServiceFees: (limit = 50, offset = 0) =>
    requestJson<{ total?: number; items: GigServiceFeeResponse[] }>(
      "GET",
      `/v1/billing/gig-ledger/entries?limit=${limit}&offset=${offset}`
    ),
  recordPartnerAttribution: (body: PartnerAttributionRequest) =>
    requestJson<PartnerAttributionResponse>("POST", "/v1/billing/partner-ledger/attributions", body),
  evaluatePartnerRetention: (
    attributionId: string,
    active: boolean,
    paidRetentionDays?: number
  ) =>
    requestJson<PartnerAttributionResponse>(
      "POST",
      `/v1/billing/partner-ledger/attributions/${encodeURIComponent(attributionId)}/release`,
      paidRetentionDays !== undefined
        ? { paid_retention_days: paidRetentionDays, customer_subscription_active: active }
        : { customer_subscription_active: active }
    ),
  bulkReleaseCleanPartnerPayouts: () =>
    requestJson<{ released_count: number; skipped_count: number; released_ids: string[]; skipped_ids: string[] }>(
      "POST",
      "/v1/billing/partner-ledger/bulk-release-clean"
    ),
  listPartnerAttributions: (limit = 50, offset = 0) =>
    requestJson<{ total?: number; items: PartnerAttributionQueueItem[] }>(
      "GET",
      `/v1/billing/partner-ledger/attributions?limit=${limit}&offset=${offset}`
    ),

  listCoreTenants: (limit = 50, offset = 0) =>
    requestJson<{ total: number; items: CoreTenantItem[] }>(
      "GET",
      `/v1/core/tenants?limit=${limit}&offset=${offset}`
    ),
  setTenantTrialOverride: (tenantId: string, trial_days_override: number | null) =>
    requestJson<{ tenant_id: string; trial_days_override: number | null }>(
      "PATCH",
      `/v1/core/tenants/${encodeURIComponent(tenantId)}/trial-override`,
      { trial_days_override }
    ),
  getPricingMode: (tenantId: string) =>
    requestJson<PricingModeResponse>(
      "GET",
      `/v1/core/tenants/${encodeURIComponent(tenantId)}/pricing-mode`
    ),
  setPricingMode: (tenantId: string, pricing_mode: InstitutionPricingMode) =>
    requestJson<PricingModeResponse>(
      "PATCH",
      `/v1/core/tenants/${encodeURIComponent(tenantId)}/pricing-mode`,
      { pricing_mode }
    ),
  listBeneficiaries: (tenantId: string) =>
    requestJson<BeneficiaryListResponse>(
      "GET",
      `/v1/core/tenants/${encodeURIComponent(tenantId)}/beneficiaries`
    ),
  addBeneficiary: (tenantId: string, body: BeneficiaryRequest) =>
    requestJson<BeneficiaryResponse>(
      "POST",
      `/v1/core/tenants/${encodeURIComponent(tenantId)}/beneficiaries`,
      body
    ),
  bulkImportBeneficiaries: (tenantId: string, csv_text: string) =>
    requestJson<BulkBeneficiaryCsvResponse>(
      "POST",
      `/v1/core/tenants/${encodeURIComponent(tenantId)}/beneficiaries/bulk-csv`,
      { csv_text }
    ),
  deleteBeneficiary: (tenantId: string, beneficiaryId: string) =>
    requestJson<BeneficiaryResponse>(
      "DELETE",
      `/v1/core/tenants/${encodeURIComponent(tenantId)}/beneficiaries/${encodeURIComponent(beneficiaryId)}`
    ),
  getAutoOutreachConfig: () =>
    requestJson<AutoOutreachConfigResponse>("GET", "/v1/core/platform-config/auto-outreach"),
  toggleAutoOutreach: (body: AutoOutreachToggleRequest) =>
    requestJson<AutoOutreachConfigResponse>(
      "PATCH",
      "/v1/core/platform-config/auto-outreach",
      body
    ),
  getOrgGroupRollup: (groupId: string) =>
    requestJson<OrgGroupRollupResponse>(
      "GET",
      `/v1/core/org-groups/${encodeURIComponent(groupId)}/rollup`
    ),
  createSupportTicket: (body: SupportTicketRequest) =>
    requestJson<SupportTicketResponse>("POST", "/v1/support/tickets", body),

  // Phase 2: Senior Home Safety Audit, Turnkey Retrofit & Caregiver Career Ladder
  listHomeAudits: (limit = 50, offset = 0) =>
    requestJson<{ total?: number; items: HomeSafetyAuditResponse[] }>(
      "GET",
      `/v1/seva/home-audits?limit=${limit}&offset=${offset}`
    ),
  getPublicNriReport: (token: string) =>
    requestJson<{
      report: HomeSafetyAuditResponse;
      retrofits: RetrofitOrderResponse[];
      token_expires_at: string;
    }>("GET", `/v1/seva/home-audits/report/${encodeURIComponent(token)}`),
  createHomeAudit: (body: CreateHomeAuditPayload) =>
    requestJson<HomeSafetyAuditResponse>("POST", "/v1/seva/home-audits", body),
  issueHomeAuditShareToken: (auditId: string, ttl_seconds = 604800) =>
    requestJson<{ audit_id: string; share_token: string; expires_at: string }>(
      "POST",
      `/v1/seva/home-audits/${encodeURIComponent(auditId)}/share-token`,
      { ttl_seconds }
    ),
  applyAuditRetainerCredit: (
    auditId: string,
    subscription_id: string,
    plan_tier: ShravanTier = "gold",
    is_couple = false
  ) =>
    requestJson<{
      audit_id: string;
      subscription_id: string;
      credit_paise: number;
      credit_inr: string;
      net_month1_paise: number;
      net_month1_inr: string;
    }>("POST", `/v1/seva/home-audits/${encodeURIComponent(auditId)}/apply-retainer-credit`, {
      subscription_id,
      plan_tier,
      is_couple,
    }),
  listRetrofits: () =>
    requestJson<{ items: RetrofitOrderResponse[] }>("GET", "/v1/seva/retrofits"),
  createRetrofit: (audit_id: string, pack_code: RetrofitPackCode) =>
    requestJson<RetrofitOrderResponse>("POST", "/v1/seva/retrofits", { audit_id, pack_code }),
  approveRetrofit: (orderId: string, payment_ref: string) =>
    requestJson<RetrofitOrderResponse>(
      "POST",
      `/v1/seva/retrofits/${encodeURIComponent(orderId)}/approve`,
      { payment_ref }
    ),
  dispatchRetrofit: (orderId: string, partner_vendor_name: string) =>
    requestJson<RetrofitOrderResponse>(
      "POST",
      `/v1/seva/retrofits/${encodeURIComponent(orderId)}/dispatch`,
      { partner_vendor_name }
    ),
  uploadRetrofitProofPhoto: async (
    orderId: string,
    proofKind: "BEFORE" | "AFTER" | "ANCHOR_BOLT_LOAD_TEST",
    caption: string,
    file: File
  ): Promise<RetrofitOrderResponse> => {
    const headers: Record<string, string> = {
      Accept: "application/json",
      "Idempotency-Key": makeIdempotencyKey(),
    };
    if (inMemoryAccessToken) {
      headers["Authorization"] = `Bearer ${inMemoryAccessToken}`;
    }
    const form = new FormData();
    form.append("proof_kind", proofKind);
    form.append("caption", caption);
    form.append("file", file);
    const resp = await fetch(
      `${API_BASE}/v1/seva/retrofits/${encodeURIComponent(orderId)}/proof-photos`,
      { method: "POST", headers, credentials: "include", body: form }
    );
    if (!resp.ok) {
      throw new ApiError(resp.status, `Proof photo upload failed (${resp.status})`);
    }
    return (await resp.json()) as RetrofitOrderResponse;
  },
  completeRetrofit: (orderId: string) =>
    requestJson<RetrofitOrderResponse>(
      "POST",
      `/v1/seva/retrofits/${encodeURIComponent(orderId)}/complete`
    ),
  listTrainingPartners: () =>
    requestJson<{ items: TrainingPartnerResponse[] }>("GET", "/v1/seva/career/partners"),
  listCareerExceptions: () =>
    requestJson<{ total: number; items: CareerExceptionItem[] }>(
      "GET",
      "/v1/seva/career/exceptions"
    ),
  addPractitionerCertification: (
    practitionerId: string,
    body: {
      training_partner_id: string;
      module_code: string;
      certificate_number: string;
      expires_in_days?: number;
    }
  ) =>
    requestJson<CaregiverCareerResponse>(
      "POST",
      `/v1/seva/career/practitioners/${encodeURIComponent(practitionerId)}/certifications`,
      body
    ),
  forfeitPractitionerOffPlatform: (practitionerId: string, incident_ref: string) =>
    requestJson<CaregiverCareerResponse>(
      "POST",
      `/v1/seva/career/practitioners/${encodeURIComponent(practitionerId)}/forfeit`,
      { incident_ref }
    ),
  getPractitionerCareer: (practitionerId: string) =>
    requestJson<CaregiverCareerResponse>(
      "GET",
      `/v1/seva/career/practitioners/${encodeURIComponent(practitionerId)}`
    ),
  redeemUpskillingCredits: (
    practitionerId: string,
    body: { training_partner_id: string; amount_paise: number; enrollment_ref: string }
  ) =>
    requestJson<CaregiverCareerResponse>(
      "POST",
      `/v1/seva/career/practitioners/${encodeURIComponent(practitionerId)}/credits/redeem`,
      body
    ),

  // DPDP 2025 Self-Service Privacy Center
  listDataRequests: () =>
    requestJson<{ items: PrivacyDataRequestItem[] }>("GET", "/v1/privacy/data-requests"),
  createDataRequest: (body: { kind: "access" | "correction" | "deletion"; reason: string }) =>
    requestJson<PrivacyDataRequestItem>("POST", "/v1/privacy/data-requests", body),
  listConsents: () =>
    requestJson<{ items: PrivacyConsentReceipt[] }>("GET", "/v1/privacy/consents"),
  revokeConsent: (purpose: string) =>
    requestJson<{ status: string; purpose: string; policy_version?: string; revoked_at?: string }>(
      "POST",
      "/v1/privacy/consents/revoke",
      { purpose }
    ),
};

export type RetrofitPackCode =
  | "BATHROOM_FALL_PROOF"
  | "WHOLE_HOME_MOBILITY_NIGHT"
  | "CUSTOM_OT_RETROFIT";

export interface HomeAuditHazardResponse {
  id: string;
  domain: string;
  room_label: string;
  severity: "RED" | "AMBER" | "GREEN";
  hazard_code: string;
  summary: string;
  recommended_fix: string;
  estimated_cost_paise: number;
  estimated_cost_inr: string;
  requires_wall_anchor: boolean;
}

export interface HomeAuditPhotoResponse {
  id: string;
  domain: string;
  label: string;
  storage_key: string;
  content_type: string;
  byte_size: number;
  presigned_url?: string | null;
}

export interface SevaPractitionerQueueItem {
  id: string;
  user_id: string;
  skill_level: SevaSkillLevel;
  council_reg_number: string;
  police_stage: SevaPoliceStage;
  active: boolean;
  availability_mode: SevaAvailabilityMode;
  govt_employee_ban_attested: boolean;
  indemnity_policy_active: boolean;
  allergy_kit_issued: boolean;
  completed_visits_count: number;
  clean_ready: boolean;
}

export interface SevaVisitQueueItem {
  id: string;
  household_id: string;
  service_code: string;
  status: string;
  assigned_practitioner_id: string | null;
  biowaste_photo_uploaded: boolean;
  payout_eligible: boolean;
}

export interface SevaSubscriptionQueueItem {
  id: string;
  household_id: string;
  tier: ShravanTier;
  is_couple: boolean;
  billing_cycle: ShravanCycle;
  billed_amount_paise: number;
  billed_amount_display: string;
  remaining_visits: number;
  status: string;
}

export interface PartnerAttributionQueueItem extends PartnerAttributionResponse {
  day7_ready?: boolean;
}

export interface CoreTenantItem {
  id: string;
  name: string;
  kind: string;
  status: string;
  region_code: string;
  trial_days_override: number | null;
}

export interface CareerExceptionItem {
  practitioner_id: string;
  current_tier: string;
  dispatch_paused_cert_expiry: boolean;
  expired_modules: string[];
  expiring_soon_modules: string[];
  forfeited_count: number;
  upskilling_credit_balance_inr: string;
}

export interface PrivacyDataRequestItem {
  id: string;
  kind: string;
  status: string;
  notes?: string | null;
  created_at: string;
  due_at?: string | null;
}

export interface HomeSafetyAuditResponse {
  id: string;
  household_id: string;
  audit_fee_paise: number;
  audit_fee_inr: string;
  steadi_score: number;
  steadi_risk_band: "LOW_FALL_RISK" | "HIGH_FALL_RISK";
  hssat_domain_scores: Record<string, number>;
  safety_score: number;
  red_hazard_count: number;
  amber_hazard_count: number;
  green_domain_count: number;
  retainer_credit_applied: boolean;
  completed_at: string;
  hazards: HomeAuditHazardResponse[];
  photos: HomeAuditPhotoResponse[];
}

export interface CreateHomeAuditPayload {
  household_id: string;
  steadi_answers: Record<string, boolean>;
  hazards: Array<{
    domain: string;
    room_label: string;
    severity: "RED" | "AMBER" | "GREEN";
    hazard_code: string;
    summary: string;
    recommended_fix: string;
    estimated_cost_paise: number;
    requires_wall_anchor: boolean;
  }>;
}

export interface RetrofitOrderResponse {
  id: string;
  audit_id: string;
  pack_code: RetrofitPackCode;
  status: "QUOTED" | "APPROVED_PAID" | "PARTNER_DISPATCHED" | "COMPLETED_VERIFIED";
  contains_wall_mounted_rails: boolean;
  subtotal_paise: number;
  subtotal_inr: string;
  gst_paise: number;
  gst_inr: string;
  total_paise: number;
  total_inr: string;
  partner_vendor_name: string | null;
  payment_ref: string | null;
  line_items: Array<{
    item_code: string;
    label: string;
    qty: number;
    total_inr: string;
    requires_wall_anchor: boolean;
  }>;
  proof_photos: Array<{
    id: string;
    proof_kind: "BEFORE" | "AFTER" | "ANCHOR_BOLT_LOAD_TEST";
    caption: string;
    content_type: string;
    presigned_url?: string | null;
  }>;
}

export interface TrainingPartnerResponse {
  id: string;
  partner_name: string;
  accreditation_body: string;
  accreditation_code: string;
  city: string;
  active: boolean;
}

export interface PrivacyConsentReceipt {
  id: string;
  purpose: string;
  action: string;
  policy_version: string;
  recorded_at: string;
}

export interface CaregiverCareerResponse {
  practitioner_id: string;
  current_tier: string;
  pay_multiplier_bp: number;
  verified_visits_count: number;
  dispatch_paused_cert_expiry: boolean;
  off_platform_forfeited: boolean;
  active_modules: string[];
  expired_modules: string[];
  next_tier: string | null;
  visits_needed_for_next_tier: number;
  missing_modules_for_next_tier: string[];
  upskilling_credit_balance_paise: number;
  upskilling_credit_balance_inr: string;
  certifications: Array<{
    id: string;
    module_code: string;
    certificate_number: string;
    expires_at: string;
    verified: boolean;
  }>;
}
