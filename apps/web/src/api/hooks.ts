/** TanStack Query hooks backed strictly by apiClient. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useOptionalTenantId } from "../features/auth/AuthProvider";
import { apiClient } from "./client";
import type {
  AutoOutreachToggleRequest,
  AvailabilityModeRequest,
  BeneficiaryRequest,
  CreateSubscriptionRequest,
  EmergencyEscalationRequest,
  GigServiceFeeRequest,
  GoogleLoginRequest,
  InstitutionPricingMode,
  PartnerAttributionRequest,
  RegisterPractitionerRequest,
  SendOtpRequest,
  StartVisitRequest,
  SupportTicketRequest,
  UploadBiowasteRequest,
  VerifyOtpRequest,
  VerifyPractitionerRequest,
} from "./generated";

export const queryKeys = {
  health: ["health"] as const,
  careOps: (tenantId: string | null) => ["reporting", "care-ops", tenantId ?? "none"] as const,
  financials: (tenantId: string | null = null) =>
    ["reporting", "financials", tenantId ?? "none"] as const,
  sevaPlans: ["seva", "plans"] as const,
  sevaCatalog: ["seva", "catalog"] as const,
  escalations: (tenantId: string | null = null) =>
    ["seva", "escalations", tenantId ?? "none"] as const,
  slaBreaches: (tenantId: string | null = null) =>
    ["seva", "sla-breaches", tenantId ?? "none"] as const,
  gigLedger: (tenantId: string | null = null) =>
    ["billing", "gig-ledger", tenantId ?? "none"] as const,
  partnerLedger: (tenantId: string | null = null) =>
    ["billing", "partner-ledger", tenantId ?? "none"] as const,
  homeAudits: (tenantId: string | null = null) =>
    ["seva", "home-audits", tenantId ?? "none"] as const,
  retrofits: (tenantId: string | null = null) =>
    ["seva", "retrofits", tenantId ?? "none"] as const,
  careerExceptions: (tenantId: string | null = null) =>
    ["seva", "career", "exceptions", tenantId ?? "none"] as const,
  privacyConsents: (tenantId: string | null = null) =>
    ["privacy", "consents", tenantId ?? "none"] as const,
  autoOutreachConfig: ["core", "auto-outreach-config"] as const,
};

export function useHealth() {
  return useQuery({ queryKey: queryKeys.health, queryFn: () => apiClient.getHealth(), staleTime: 30_000, retry: 1 });
}

export function useCareOpsSummary(tenantId: string | null = null, enabled = true) {
  return useQuery({
    queryKey: queryKeys.careOps(tenantId),
    queryFn: () => apiClient.getCareOpsSummary(),
    enabled,
    staleTime: 15_000,
    retry: false,
  });
}

export function useFinancialSummary(enabled = true) {
  const tenantId = useOptionalTenantId();
  return useQuery({
    queryKey: queryKeys.financials(tenantId),
    queryFn: () => apiClient.getFinancialSummary(),
    enabled,
    staleTime: 30_000,
    retry: false,
  });
}

export function useSevaPlans() {
  return useQuery({ queryKey: queryKeys.sevaPlans, queryFn: () => apiClient.getSevaPlans(), staleTime: 60_000, retry: false });
}

export function useSevaCatalog() {
  return useQuery({ queryKey: queryKeys.sevaCatalog, queryFn: () => apiClient.getSevaCatalog(), staleTime: 60_000, retry: false });
}

export function useEmergencyEscalations() {
  const tenantId = useOptionalTenantId();
  return useQuery({
    queryKey: queryKeys.escalations(tenantId),
    queryFn: () => apiClient.listEmergencyEscalations(),
    staleTime: 10_000,
    retry: false,
  });
}

export function useSlaBreaches() {
  const tenantId = useOptionalTenantId();
  return useQuery({
    queryKey: queryKeys.slaBreaches(tenantId),
    queryFn: () => apiClient.listSlaBreaches(),
    staleTime: 15_000,
    retry: false,
  });
}

export function useTriggerEmergencyEscalation() {
  const qc = useQueryClient();
  const tenantId = useOptionalTenantId();
  return useMutation({
    mutationFn: (body: EmergencyEscalationRequest) => apiClient.triggerEmergencyEscalation(body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.escalations(tenantId) });
      void qc.invalidateQueries({ queryKey: queryKeys.slaBreaches(tenantId) });
    },
  });
}

export function useGigLedgerEntries(limit = 50, offset = 0) {
  const tenantId = useOptionalTenantId();
  return useQuery({
    queryKey: [...queryKeys.gigLedger(tenantId), limit, offset] as const,
    queryFn: () => apiClient.listGigServiceFees(limit, offset),
    staleTime: 15_000,
    retry: false,
  });
}

export function useRecordGigServiceFee() {
  const qc = useQueryClient();
  const tenantId = useOptionalTenantId();
  return useMutation({
    mutationFn: (body: GigServiceFeeRequest) => apiClient.recordGigServiceFee(body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.gigLedger(tenantId) });
      void qc.invalidateQueries({ queryKey: queryKeys.financials(tenantId) });
    },
  });
}

export function usePartnerAttributions(limit = 50, offset = 0) {
  const tenantId = useOptionalTenantId();
  return useQuery({
    queryKey: [...queryKeys.partnerLedger(tenantId), limit, offset] as const,
    queryFn: () => apiClient.listPartnerAttributions(limit, offset),
    staleTime: 15_000,
    retry: false,
  });
}

export function useBulkReleaseCleanPartnerPayouts() {
  const qc = useQueryClient();
  const tenantId = useOptionalTenantId();
  return useMutation({
    mutationFn: () => apiClient.bulkReleaseCleanPartnerPayouts(),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.partnerLedger(tenantId) });
      void qc.invalidateQueries({ queryKey: queryKeys.financials(tenantId) });
    },
  });
}

export function useRecordPartnerAttribution() {
  const qc = useQueryClient();
  const tenantId = useOptionalTenantId();
  return useMutation({
    mutationFn: (body: PartnerAttributionRequest) => apiClient.recordPartnerAttribution(body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.partnerLedger(tenantId) });
      void qc.invalidateQueries({ queryKey: queryKeys.financials(tenantId) });
    },
  });
}

export function useEvaluatePartnerRetention() {
  const qc = useQueryClient();
  const tenantId = useOptionalTenantId();
  return useMutation({
    mutationFn: (vars: { attributionId: string; active: boolean; paidRetentionDays?: number }) =>
      apiClient.evaluatePartnerRetention(vars.attributionId, vars.active, vars.paidRetentionDays),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.partnerLedger(tenantId) });
      void qc.invalidateQueries({ queryKey: queryKeys.financials(tenantId) });
    },
  });
}

export function useCoreTenants(limit = 50, offset = 0) {
  return useQuery({
    queryKey: ["core", "tenants", limit, offset] as const,
    queryFn: () => apiClient.listCoreTenants(limit, offset),
    staleTime: 30_000,
    retry: false,
  });
}

export function useRequestOtp() {
  return useMutation({ mutationFn: (body: SendOtpRequest) => apiClient.requestOtp(body) });
}

export function useVerifyOtp() {
  return useMutation({ mutationFn: (body: VerifyOtpRequest) => apiClient.verifyOtp(body) });
}

export function useGoogleLogin() {
  return useMutation({ mutationFn: (body: GoogleLoginRequest) => apiClient.googleLogin(body) });
}

export function useTenantTrialOverride() {
  return useMutation({
    mutationFn: (vars: { tenantId: string; trialDaysOverride: number | null }) =>
      apiClient.setTenantTrialOverride(vars.tenantId, vars.trialDaysOverride),
  });
}

export function useAutoOutreachConfig() {
  return useQuery({ queryKey: queryKeys.autoOutreachConfig, queryFn: () => apiClient.getAutoOutreachConfig(), staleTime: 30_000, retry: false });
}

export function useToggleAutoOutreach() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: AutoOutreachToggleRequest) => apiClient.toggleAutoOutreach(body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.autoOutreachConfig });
    },
  });
}

export function usePricingMode(tenantId: string | null) {
  return useQuery({
    queryKey: ["core", "pricing-mode", tenantId ?? "none"] as const,
    queryFn: () => apiClient.getPricingMode(tenantId ?? ""),
    enabled: Boolean(tenantId),
    staleTime: 30_000,
    retry: false,
  });
}

export function useSetPricingMode() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (vars: { tenantId: string; pricingMode: InstitutionPricingMode }) =>
      apiClient.setPricingMode(vars.tenantId, vars.pricingMode),
    onSuccess: (_data, vars) => {
      void qc.invalidateQueries({ queryKey: ["core", "pricing-mode", vars.tenantId] });
    },
  });
}

export function useBeneficiaries(tenantId: string | null) {
  return useQuery({
    queryKey: ["core", "beneficiaries", tenantId ?? "none"] as const,
    queryFn: () => apiClient.listBeneficiaries(tenantId ?? ""),
    enabled: Boolean(tenantId),
    staleTime: 15_000,
    retry: false,
  });
}

export function useAddBeneficiary() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (vars: { tenantId: string; body: BeneficiaryRequest }) =>
      apiClient.addBeneficiary(vars.tenantId, vars.body),
    onSuccess: (_data, vars) => {
      void qc.invalidateQueries({ queryKey: ["core", "beneficiaries", vars.tenantId] });
    },
  });
}

export function useBulkImportBeneficiaries() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (vars: { tenantId: string; csvText: string }) =>
      apiClient.bulkImportBeneficiaries(vars.tenantId, vars.csvText),
    onSuccess: (_data, vars) => {
      void qc.invalidateQueries({ queryKey: ["core", "beneficiaries", vars.tenantId] });
    },
  });
}

export function useDeleteBeneficiary() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (vars: { tenantId: string; beneficiaryId: string }) =>
      apiClient.deleteBeneficiary(vars.tenantId, vars.beneficiaryId),
    onSuccess: (_data, vars) => {
      void qc.invalidateQueries({ queryKey: ["core", "beneficiaries", vars.tenantId] });
    },
  });
}

export function useOrgGroupRollup(groupId: string | null) {
  return useQuery({
    queryKey: ["core", "org-group-rollup", groupId ?? "none"] as const,
    queryFn: () => apiClient.getOrgGroupRollup(groupId ?? ""),
    enabled: Boolean(groupId && groupId.trim().length >= 32),
    staleTime: 30_000,
    retry: false,
  });
}

export function useCreateSupportTicket() {
  return useMutation({ mutationFn: (body: SupportTicketRequest) => apiClient.createSupportTicket(body) });
}

export function useRegisterSevaPractitioner() {
  return useMutation({ mutationFn: (body: RegisterPractitionerRequest) => apiClient.registerSevaPractitioner(body) });
}

export function useVerifySevaPractitioner() {
  return useMutation({
    mutationFn: (vars: { practitionerId: string; body: VerifyPractitionerRequest }) =>
      apiClient.verifySevaPractitioner(vars.practitionerId, vars.body),
  });
}

export function useActivateSevaPractitioner() {
  return useMutation({ mutationFn: (practitionerId: string) => apiClient.activateSevaPractitioner(practitionerId) });
}

export function useSetSevaAvailability() {
  return useMutation({
    mutationFn: (vars: { practitionerId: string; body: AvailabilityModeRequest }) =>
      apiClient.setSevaAvailability(vars.practitionerId, vars.body),
  });
}

export function useHomeAudits(limit = 50, offset = 0) {
  const tenantId = useOptionalTenantId();
  return useQuery({
    queryKey: [...queryKeys.homeAudits(tenantId), limit, offset] as const,
    queryFn: () => apiClient.listHomeAudits(limit, offset),
    staleTime: 15_000,
    retry: false,
  });
}

export function usePublicNriReport(token: string) {
  return useQuery({
    queryKey: ["public", "nri-report", token] as const,
    queryFn: () => apiClient.getPublicNriReport(token),
    enabled: Boolean(token),
    staleTime: 60_000,
    retry: false,
  });
}

export function useDispatchRetrofit() {
  const qc = useQueryClient();
  const tenantId = useOptionalTenantId();
  return useMutation({
    mutationFn: (vars: { orderId: string; partnerVendorName: string }) =>
      apiClient.dispatchRetrofit(vars.orderId, vars.partnerVendorName),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.retrofits(tenantId) });
    },
  });
}

export function useUploadRetrofitProofPhoto() {
  const qc = useQueryClient();
  const tenantId = useOptionalTenantId();
  return useMutation({
    mutationFn: (vars: {
      orderId: string;
      proofKind: "BEFORE" | "AFTER" | "ANCHOR_BOLT_LOAD_TEST";
      caption: string;
      file: File;
    }) => apiClient.uploadRetrofitProofPhoto(vars.orderId, vars.proofKind, vars.caption, vars.file),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.retrofits(tenantId) });
    },
  });
}

export function useCompleteRetrofit() {
  const qc = useQueryClient();
  const tenantId = useOptionalTenantId();
  return useMutation({
    mutationFn: (orderId: string) => apiClient.completeRetrofit(orderId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.retrofits(tenantId) });
    },
  });
}

export function useCareerExceptions() {
  const tenantId = useOptionalTenantId();
  return useQuery({
    queryKey: queryKeys.careerExceptions(tenantId),
    queryFn: () => apiClient.listCareerExceptions(),
    staleTime: 15_000,
    retry: false,
  });
}

export function useAddPractitionerCertification() {
  const qc = useQueryClient();
  const tenantId = useOptionalTenantId();
  return useMutation({
    mutationFn: (vars: {
      practitionerId: string;
      training_partner_id: string;
      module_code: string;
      certificate_number: string;
      expires_in_days?: number;
    }) =>
      apiClient.addPractitionerCertification(vars.practitionerId, {
        training_partner_id: vars.training_partner_id,
        module_code: vars.module_code,
        certificate_number: vars.certificate_number,
        expires_in_days: vars.expires_in_days,
      }),
    onSuccess: (_data, vars) => {
      void qc.invalidateQueries({ queryKey: queryKeys.careerExceptions(tenantId) });
      void qc.invalidateQueries({
        queryKey: ["seva", "career", "practitioner", vars.practitionerId],
      });
    },
  });
}

export function useForfeitPractitionerOffPlatform() {
  const qc = useQueryClient();
  const tenantId = useOptionalTenantId();
  return useMutation({
    mutationFn: (vars: { practitionerId: string; incidentRef: string }) =>
      apiClient.forfeitPractitionerOffPlatform(vars.practitionerId, vars.incidentRef),
    onSuccess: (_data, vars) => {
      void qc.invalidateQueries({ queryKey: queryKeys.careerExceptions(tenantId) });
      void qc.invalidateQueries({
        queryKey: ["seva", "career", "practitioner", vars.practitionerId],
      });
    },
  });
}

export function useSevaPractitioners(limit = 50, offset = 0) {
  return useQuery({
    queryKey: ["seva", "practitioners", limit, offset] as const,
    queryFn: () => apiClient.listSevaPractitioners(limit, offset),
    staleTime: 15_000,
    retry: false,
  });
}

export function useBulkVerifyCleanPractitioners() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiClient.bulkVerifyCleanPractitioners(),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["seva", "practitioners"] });
    },
  });
}

export function useSevaVisits(limit = 50, offset = 0) {
  return useQuery({
    queryKey: ["seva", "visits", limit, offset] as const,
    queryFn: () => apiClient.listSevaVisits(limit, offset),
    staleTime: 15_000,
    retry: false,
  });
}

export function useSevaSubscriptions(limit = 50, offset = 0) {
  return useQuery({
    queryKey: ["seva", "subscriptions", limit, offset] as const,
    queryFn: () => apiClient.listSevaSubscriptions(limit, offset),
    staleTime: 15_000,
    retry: false,
  });
}

export function useUpdateSevaSubscriptionStatus() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (vars: {
      subscriptionId: string;
      status: "active" | "paused" | "cancelled";
      reason?: string;
    }) => apiClient.updateSevaSubscriptionStatus(vars.subscriptionId, vars.status, vars.reason),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["seva", "subscriptions"] });
    },
  });
}

export function usePrivacyDataRequests() {
  return useQuery({
    queryKey: ["privacy", "data-requests"] as const,
    queryFn: () => apiClient.listDataRequests(),
    staleTime: 15_000,
    retry: false,
  });
}

export function usePrivacyConsents() {
  const tenantId = useOptionalTenantId();
  return useQuery({
    queryKey: queryKeys.privacyConsents(tenantId),
    queryFn: () => apiClient.listConsents(),
    staleTime: 15_000,
    retry: false,
  });
}

export function useCreatePrivacyDataRequest() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { kind: "access" | "correction" | "deletion"; reason: string }) =>
      apiClient.createDataRequest(body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["privacy", "data-requests"] });
    },
  });
}

export function useRevokePrivacyConsent() {
  const qc = useQueryClient();
  const tenantId = useOptionalTenantId();
  return useMutation({
    mutationFn: (purpose: string) => apiClient.revokeConsent(purpose),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["privacy", "data-requests"] });
      void qc.invalidateQueries({ queryKey: queryKeys.privacyConsents(tenantId) });
    },
  });
}

export function useRetrofits() {
  const tenantId = useOptionalTenantId();
  return useQuery({
    queryKey: queryKeys.retrofits(tenantId),
    queryFn: () => apiClient.listRetrofits(),
    staleTime: 15_000,
    retry: false,
  });
}

export function useCreateRetrofit() {
  const qc = useQueryClient();
  const tenantId = useOptionalTenantId();
  return useMutation({
    mutationFn: (vars: { auditId: string; packCode: "BATHROOM_FALL_PROOF" | "WHOLE_HOME_MOBILITY_NIGHT" | "CUSTOM_OT_RETROFIT" }) =>
      apiClient.createRetrofit(vars.auditId, vars.packCode),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.retrofits(tenantId) });
    },
  });
}

export function useApproveRetrofit() {
  const qc = useQueryClient();
  const tenantId = useOptionalTenantId();
  return useMutation({
    mutationFn: (vars: { orderId: string; paymentRef: string }) =>
      apiClient.approveRetrofit(vars.orderId, vars.paymentRef),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.retrofits(tenantId) });
    },
  });
}

export function useIssueHomeAuditShareToken() {
  return useMutation({
    mutationFn: (auditId: string) => apiClient.issueHomeAuditShareToken(auditId),
  });
}

export function useApplyAuditRetainerCredit() {
  const qc = useQueryClient();
  const tenantId = useOptionalTenantId();
  return useMutation({
    mutationFn: (vars: {
      auditId: string;
      subscriptionId: string;
      planTier?: "essential" | "gold" | "platinum";
      isCouple?: boolean;
    }) =>
      apiClient.applyAuditRetainerCredit(
        vars.auditId,
        vars.subscriptionId,
        vars.planTier ?? "gold",
        vars.isCouple ?? false
      ),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.homeAudits(tenantId) });
    },
  });
}

export function useTrainingPartners() {
  return useQuery({
    queryKey: ["seva", "career", "partners"] as const,
    queryFn: () => apiClient.listTrainingPartners(),
    staleTime: 30_000,
    retry: false,
  });
}

export function usePractitionerCareer(practitionerId: string | null) {
  return useQuery({
    queryKey: ["seva", "career", "practitioner", practitionerId ?? "none"] as const,
    queryFn: () => apiClient.getPractitionerCareer(practitionerId ?? ""),
    enabled: Boolean(practitionerId && practitionerId.trim().length >= 32),
    staleTime: 15_000,
    retry: false,
  });
}

export function useRedeemUpskillingCredits() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (vars: {
      practitionerId: string;
      training_partner_id: string;
      amount_paise: number;
      enrollment_ref: string;
    }) =>
      apiClient.redeemUpskillingCredits(vars.practitionerId, {
        training_partner_id: vars.training_partner_id,
        amount_paise: vars.amount_paise,
        enrollment_ref: vars.enrollment_ref,
      }),
    onSuccess: (_data, vars) => {
      void qc.invalidateQueries({
        queryKey: ["seva", "career", "practitioner", vars.practitionerId],
      });
    },
  });
}

export function useCreateSevaSubscription() {
  return useMutation({ mutationFn: (body: CreateSubscriptionRequest) => apiClient.createSevaSubscription(body) });
}

export function useStartSevaVisit() {
  return useMutation({
    mutationFn: (vars: { visitId: string; body: StartVisitRequest }) =>
      apiClient.startSevaVisit(vars.visitId, vars.body),
  });
}

export function useUploadSevaBiowaste() {
  return useMutation({
    mutationFn: (vars: { visitId: string; body: UploadBiowasteRequest }) =>
      apiClient.uploadSevaBiowaste(vars.visitId, vars.body),
  });
}

export function useCompleteSevaVisit() {
  return useMutation({ mutationFn: (visitId: string) => apiClient.completeSevaVisit(visitId) });
}
