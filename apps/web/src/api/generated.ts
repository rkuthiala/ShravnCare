/** Typed DTOs aligned 1:1 with apps/api/openapi.json (ShravnCare v2). */

export type SevaSkillLevel = "l1_dmlt_emt" | "l2_gnm_bsc" | "l3_icu_er" | "l4_mbbs";
export type SevaPoliceStage =
  | "pending"
  | "stage1_self_decl"
  | "stage1_digital_verified"
  | "stage2_pending"
  | "stage2_character_cert_verified"
  | "stage2_verified"
  | "suspended"
  | "rejected";
export type SevaAvailabilityMode =
  | "offline"
  | "scheduled_only"
  | "scheduled_care"
  | "rapid_response_standby"
  | "both";
export type ShravanTier = "essential" | "gold" | "platinum";
export type ShravanCycle = "monthly" | "quarterly" | "annual";
export type InstitutionPricingMode =
  | "govt_mandated_all"
  | "free_all"
  | "subcommunity_free_public_paid";
export type ServiceAvailabilityStatus = "live_v1" | "partner_escalated_phase2";
export type RoutingMode = "daytime_clinical_desk" | "after_hours_automated_dispatch";
export type EscalationStatus =
  | "dispatched_primary"
  | "failover_dispatched_secondary"
  | "manual_voice_fallback"
  | "completed";
export type GigPractitionerRole = "doctor" | "rn" | "physiotherapist" | "phlebotomist";
export type GigWorkType =
  | "clinical_consultation"
  | "nursing_visit"
  | "physiotherapy_session"
  | "diagnostics_collection"
  | "protocol_advisory";
export type AttributionChannel =
  | "hospital_discharge_desk"
  | "doctor_clinical_order"
  | "transport_partner_agency";
export type PartnerPayoutStatus =
  | "analytics_only_no_payout"
  | "pending_day7_retention"
  | "eligible_for_payout"
  | "voided_early_churn"
  | "settled";

export interface SendOtpRequest {
  phone_e164: string;
}

export interface VerifyOtpRequest {
  phone_e164: string;
  request_id: string;
  otp: string;
  dpdp_consent_accepted?: boolean;
  policy_version?: string;
}

export interface GoogleLoginRequest {
  id_token: string;
  surface?: "console" | "customer";
  dpdp_consent_accepted?: boolean;
}

export interface GoogleLoginResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  user_id: string;
  tenant_id: string | null;
  roles: string[];
  email: string;
}

export interface HealthResponse {
  status: string;
  version: string;
  platform: string;
  ws_connections: number;
}

export interface CareOpsSummaryResponse {
  active_practitioners: number;
  total_households: number;
  active_subscriptions: number;
  total_visits: number;
  completed_visits: number;
  emergency_escalations: number;
  sla_breaches: number;
}

export interface FinancialSummaryResponse {
  gig_fee_entries_count: number;
  gig_gross_paise: number;
  gig_gross_display: string;
  gig_net_payable_paise: number;
  gig_net_payable_display: string;
  b2b_eligible_payout_paise: number;
  b2b_eligible_payout_display: string;
  b2b_pending_retention_count: number;
  doctor_analytics_only_count: number;
  ledger_net_balance_paise: number;
}

export interface PillarCatalogItem {
  code: string;
  title_en: string;
  title_hi: string;
  scope_summary: string;
  availability: ServiceAvailabilityStatus;
  bookable_self_serve: boolean;
  min_skill_level: SevaSkillLevel;
  base_price_paise: number | null;
  base_price_display: string;
  requires_rx: boolean;
  generates_biowaste: boolean;
}

export interface SevaCatalogResponse {
  total: number;
  live_v1_count: number;
  partner_escalated_count: number;
  items: PillarCatalogItem[];
}

export interface SevaPlanCatalogItem {
  tier: ShravanTier;
  name_en: string;
  name_hi: string;
  featured: boolean;
  single_monthly_paise: number;
  single_monthly_display: string;
  couple_monthly_paise: number;
  couple_monthly_display: string;
  monthly_visits: number;
  monthly_lab_credits: number;
  monthly_ecg_credits: number;
  monthly_mbbs_reviews: number;
  quarterly_discount_bp: number;
  annual_discount_bp: number;
  visit1_credit_window_hours: number;
}

export interface SevaPlansCatalogResponse {
  total: number;
  plans: SevaPlanCatalogItem[];
}

export interface RegisterPractitionerRequest {
  user_id: string;
  skill_level: SevaSkillLevel;
  council_reg_number: string;
  years_experience: number;
  employment_type: string;
  govt_employee_ban_attested: boolean;
  indemnity_policy_active: boolean;
  allergy_kit_issued: boolean;
  night_rapid_response_eligible: boolean;
}

export interface VerifyPractitionerRequest {
  police_stage: SevaPoliceStage;
  indemnity_policy_active: boolean;
  allergy_kit_issued: boolean;
  night_rapid_response_eligible: boolean;
}

export interface AvailabilityModeRequest {
  mode: SevaAvailabilityMode;
}

export interface CreateSubscriptionRequest {
  household_id: string;
  tier: ShravanTier;
  is_couple: boolean;
  billing_cycle: ShravanCycle;
}

export interface StartVisitRequest {
  patient_otp: string;
}

export interface UploadBiowasteRequest {
  biowaste_photo_key: string;
}

export interface EmergencyEscalationRequest {
  visit_id?: string | null;
  household_id?: string | null;
  patient_name: string;
  pickup_address: string;
  pickup_lat: number;
  pickup_lng: number;
  destination_hospital: string;
  acuity_level: string;
  clinical_summary: string;
  family_whatsapp_e164?: string | null;
  primary_vendor_code?: string;
  secondary_vendor_code?: string;
}

export interface EmergencyEscalationResponse {
  id: string;
  routing_mode: RoutingMode;
  status: EscalationStatus;
  primary_vendor_code: string;
  assigned_vendor_code: string;
  partner_dispatch_ref: string | null;
  channel_used: string | null;
  reported_eta_minutes: number | null;
  live_tracking_url: string | null;
  failover_triggered: boolean;
  sla_breach_reason: string | null;
  family_notified: boolean;
  created_at: string;
}

export interface SlaBreachAuditResponse {
  id: string;
  escalation_id: string;
  vendor_code: string;
  breach_reason: string;
  elapsed_seconds: number;
  reported_eta_minutes: number | null;
  occurred_at: string;
}

export interface GigServiceFeeRequest {
  practitioner_id: string;
  practitioner_role: GigPractitionerRole;
  work_type: GigWorkType;
  clinical_artifact_id: string;
  clinical_artifact_type: string;
  gross_fee_paise: number;
  biowaste_required?: boolean;
  biowaste_proof_verified?: boolean;
  practitioner_gstin?: string | null;
  gst_bp?: number;
}

export interface GigServiceFeeResponse {
  id: string;
  practitioner_id: string;
  practitioner_role: GigPractitionerRole;
  work_type: GigWorkType;
  clinical_artifact_id: string;
  gross_fee_paise: number;
  gross_fee_display: string;
  tds_sec_194j_bp: number;
  tds_paise: number;
  gst_paise: number;
  net_payable_paise: number;
  net_payable_display: string;
  t0_payout_eligible: boolean;
  recorded_at: string;
}

export interface PartnerAttributionRequest {
  channel: AttributionChannel;
  partner_org_name: string;
  partner_gstin?: string | null;
  household_id: string;
  month1_collected_paise: number;
}

export interface PartnerAttributionResponse {
  id: string;
  channel: AttributionChannel;
  partner_org_name: string;
  partner_gstin: string | null;
  household_id: string;
  month1_collected_paise: number;
  payout_eligible: boolean;
  payout_paise: number;
  payout_display: string;
  paid_retention_days: number;
  status: PartnerPayoutStatus;
  created_at: string;
}

export interface PricingModeResponse {
  tenant_id: string;
  pricing_mode: InstitutionPricingMode;
}

export interface BeneficiaryRequest {
  phone: string;
  member_id: string | null;
  label: string | null;
}

export interface BeneficiaryResponse {
  id: string;
  tenant_id: string;
  phone: string;
  member_id: string | null;
  label: string | null;
  active: boolean;
  valid_until: string | null;
}

export interface BeneficiaryListResponse {
  tenant_id: string;
  total: number;
  items: BeneficiaryResponse[];
}

export interface BulkBeneficiaryCsvResponse {
  imported_count: number;
  skipped_count: number;
  errors: string[];
}

export interface OrgGroupRollupResponse {
  org_group_id: string;
  org_group_name: string;
  branch_count: number;
  total_bookings: number;
  completed_bookings: number;
  sla_compliance_pct: number;
  active_sanitization_holds: number;
  seva_enrollments: number;
}

export interface AutoOutreachConfigResponse {
  auto_outreach_enabled: boolean;
}

export interface AutoOutreachToggleRequest {
  enabled: boolean;
  audit_note: string;
}

export interface SupportTicketRequest {
  category: "bug" | "billing" | "clinical" | "emergency_escalation" | "privacy" | "other";
  message: string;
  route_path: string;
  app_version: string;
  client_request_id: string | null;
}

export interface SupportTicketResponse {
  id: string;
  status: string;
  request_id: string | null;
}
