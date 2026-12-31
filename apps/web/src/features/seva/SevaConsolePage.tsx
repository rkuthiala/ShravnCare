import { useState, type FormEvent } from "react";
import {
  useActivateSevaPractitioner,
  useBulkVerifyCleanPractitioners,
  useCompleteSevaVisit,
  useCreateSevaSubscription,
  useEmergencyEscalations,
  useRegisterSevaPractitioner,
  useSevaCatalog,
  useSevaPlans,
  useSevaPractitioners,
  useSevaVisits,
  useSetSevaAvailability,
  useSlaBreaches,
  useStartSevaVisit,
  useTriggerEmergencyEscalation,
  useUploadSevaBiowaste,
  useVerifySevaPractitioner,
} from "../../api/hooks";
import type {
  SevaAvailabilityMode,
  SevaPoliceStage,
  SevaSkillLevel,
  ShravanCycle,
  ShravanTier,
} from "../../api/generated";
import { ConfirmActionBar, QueuePagination } from "../../components/ConfirmActionBar";
import { useI18n } from "../../i18n/I18nProvider";

type CareTab = "catalog" | "emergency" | "practitioners";
const PAGE_SIZE = 20;

export function SevaConsolePage() {
  const { t, locale } = useI18n();
  const isHi = locale === "hi";
  const [activeTab, setActiveTab] = useState<CareTab>("catalog");

  const [pracOffset, setPracOffset] = useState(0);
  const [visitOffset, setVisitOffset] = useState(0);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Subscription & Visit controls
  const [householdId, setHouseholdId] = useState("");
  const [subTier, setSubTier] = useState<ShravanTier>("gold");
  const [subCouple, setSubCouple] = useState(false);
  const [subCycle, setSubCycle] = useState<ShravanCycle>("monthly");
  const [visitId, setVisitId] = useState("");
  const [patientOtp, setPatientOtp] = useState("");
  const [biowasteKey, setBiowasteKey] = useState("");

  // Emergency Escalation form (zero hardcoded coordinates)
  const [escPatientName, setEscPatientName] = useState("");
  const [escPickupAddr, setEscPickupAddr] = useState("");
  const [escPickupLat, setEscPickupLat] = useState("");
  const [escPickupLng, setEscPickupLng] = useState("");
  const [escHospital, setEscHospital] = useState("");
  const [escSummary, setEscSummary] = useState("");
  const [escFamilyPhone, setEscFamilyPhone] = useState("+91");

  // Clinician Onboarding form
  const [userId, setUserId] = useState("");
  const [skillLevel, setSkillLevel] = useState<SevaSkillLevel>("l2_gnm_bsc");
  const [councilReg, setCouncilReg] = useState("");
  const [yearsExp, setYearsExp] = useState("4");
  const [employmentType, setEmploymentType] = useState("private_hospital");
  const [govtBanAttested, setGovtBanAttested] = useState(true);
  const [indemnityActive, setIndemnityActive] = useState(true);
  const [allergyKitIssued, setAllergyKitIssued] = useState(true);
  const [targetPracId, setTargetPracId] = useState("");
  const [policeStage, setPoliceStage] = useState<SevaPoliceStage>("stage1_digital_verified");
  const [availabilityMode, setAvailabilityMode] = useState<SevaAvailabilityMode>("scheduled_care");
  const [confirmBulkVerify, setConfirmBulkVerify] = useState(false);
  const [confirmSuspend, setConfirmSuspend] = useState(false);

  const catalog = useSevaCatalog();
  const plansQuery = useSevaPlans();
  const pracsQuery = useSevaPractitioners(PAGE_SIZE, pracOffset);
  const visitsQuery = useSevaVisits(PAGE_SIZE, visitOffset);
  const escalationsQ = useEmergencyEscalations();
  const slaBreachesQ = useSlaBreaches();
  const triggerEscalation = useTriggerEmergencyEscalation();
  const registerPrac = useRegisterSevaPractitioner();
  const verifyPrac = useVerifySevaPractitioner();
  const bulkVerifyPracs = useBulkVerifyCleanPractitioners();
  const activatePrac = useActivateSevaPractitioner();
  const setAvailability = useSetSevaAvailability();
  const createSub = useCreateSevaSubscription();
  const startVisit = useStartSevaVisit();
  const uploadBiowaste = useUploadSevaBiowaste();
  const completeVisit = useCompleteSevaVisit();

  const pracItems = pracsQuery.data?.items ?? [];
  const cleanPracCount = pracItems.filter((p) => p.clean_ready).length;
  const visitItems = visitsQuery.data?.items ?? [];

  // Prioritize active/failover escalations above resolved ones
  const sortedEscalations = [...(escalationsQ.data?.items ?? [])].sort((a, b) => {
    const aActive = a.failover_triggered || a.status !== "completed" ? 0 : 1;
    const bActive = b.failover_triggered || b.status !== "completed" ? 0 : 1;
    return aActive - bActive;
  });

  function clearFeedback() {
    setStatusMessage(null);
    setErrorMessage(null);
  }

  function handleLocatePickup() {
    if (!navigator.geolocation) {
      setErrorMessage("Location services are unavailable in this browser. Enter coordinates manually.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setEscPickupLat(pos.coords.latitude.toFixed(5));
        setEscPickupLng(pos.coords.longitude.toFixed(5));
        setStatusMessage("Pickup coordinates captured from device GPS.");
      },
      () => {
        setErrorMessage("Could not read GPS location. Enter pickup coordinates manually.");
      }
    );
  }

  async function handleCreateSubscription(e: FormEvent) {
    e.preventDefault();
    clearFeedback();
    try {
      const res = await createSub.mutateAsync({
        household_id: householdId.trim(),
        tier: subTier,
        is_couple: subCouple,
        billing_cycle: subCycle,
      });
      setStatusMessage(
        `Family care plan ${res.id} (${res.tier}, ${res.billing_cycle}) confirmed at ${res.billed_amount_display}.`
      );
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Plan enrollment failed.");
    }
  }

  async function handleStartVisit() {
    clearFeedback();
    if (!visitId.trim() || patientOtp.trim().length !== 4) {
      setErrorMessage("Select a visit and enter the 4-digit patient OTP.");
      return;
    }
    try {
      const res = await startVisit.mutateAsync({
        visitId: visitId.trim(),
        body: { patient_otp: patientOtp.trim() },
      });
      setStatusMessage(`Visit ${res.id} started (${res.status}).`);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to start visit.");
    }
  }

  async function handleUploadBiowaste() {
    clearFeedback();
    if (!visitId.trim() || !biowasteKey.trim()) {
      setErrorMessage("Select a visit and enter the sealed bio-waste photo reference.");
      return;
    }
    try {
      const res = await uploadBiowaste.mutateAsync({
        visitId: visitId.trim(),
        body: { biowaste_photo_key: biowasteKey.trim() },
      });
      setStatusMessage(`Bio-waste seal photo saved for visit ${res.id}.`);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Bio-waste photo upload failed.");
    }
  }

  async function handleCompleteVisit() {
    clearFeedback();
    if (!visitId.trim()) {
      setErrorMessage("Select a visit first.");
      return;
    }
    try {
      const res = await completeVisit.mutateAsync(visitId.trim());
      setStatusMessage(
        `Visit ${res.id} completed. Clinician payout ready: ${res.payout_eligible ? "Yes" : "Pending"}.`
      );
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to complete visit.");
    }
  }

  async function handleTriggerEscalation(e: FormEvent) {
    e.preventDefault();
    clearFeedback();
    const lat = Number(escPickupLat);
    const lng = Number(escPickupLng);
    if (!Number.isFinite(lat) || !Number.isFinite(lng) || !escPickupLat.trim() || !escPickupLng.trim()) {
      setErrorMessage("Capture device GPS or enter valid pickup latitude and longitude.");
      return;
    }
    try {
      const res = await triggerEscalation.mutateAsync({
        visit_id: visitId.trim() || null,
        household_id: householdId.trim() || null,
        patient_name: escPatientName.trim(),
        pickup_address: escPickupAddr.trim(),
        pickup_lat: lat,
        pickup_lng: lng,
        destination_hospital: escHospital.trim(),
        acuity_level: "high_acuity_als",
        clinical_summary: escSummary.trim(),
        family_whatsapp_e164: escFamilyPhone.trim().length >= 10 ? escFamilyPhone.trim() : null,
      });
      setStatusMessage(
        `Emergency escalation ${res.id} assigned to partner ${res.assigned_vendor_code ?? "108/112 Fallback"} (${res.routing_mode}).`
      );
      setEscPatientName("");
      setEscPickupAddr("");
      setEscSummary("");
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Emergency escalation failed.");
    }
  }

  async function handleRegisterPractitioner(e: FormEvent) {
    e.preventDefault();
    clearFeedback();
    try {
      const res = await registerPrac.mutateAsync({
        user_id: userId.trim(),
        skill_level: skillLevel,
        council_reg_number: councilReg.trim(),
        years_experience: Number(yearsExp) || 0,
        employment_type: employmentType,
        govt_employee_ban_attested: govtBanAttested,
        indemnity_policy_active: indemnityActive,
        allergy_kit_issued: allergyKitIssued,
        night_rapid_response_eligible: false,
      });
      setTargetPracId(res.id);
      setStatusMessage(`Registered clinician ${res.id} with verification stage ${res.police_stage}.`);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Clinician registration failed.");
    }
  }

  async function executeVerifyPractitioner() {
    clearFeedback();
    if (!targetPracId.trim()) {
      setErrorMessage("Select a clinician from the pending queue first.");
      return;
    }
    try {
      const res = await verifyPrac.mutateAsync({
        practitionerId: targetPracId.trim(),
        body: {
          police_stage: policeStage,
          indemnity_policy_active: indemnityActive,
          allergy_kit_issued: allergyKitIssued,
          night_rapid_response_eligible: false,
        },
      });
      setConfirmSuspend(false);
      setStatusMessage(`Updated verification for ${res.id}: ${res.police_stage}.`);
    } catch (err) {
      setConfirmSuspend(false);
      setErrorMessage(err instanceof Error ? err.message : "Verification update failed.");
    }
  }

  function handleVerifyPractitionerClick() {
    if (policeStage === "suspended") {
      setConfirmSuspend(true);
      return;
    }
    void executeVerifyPractitioner();
  }

  async function handleBulkVerifyClean() {
    clearFeedback();
    try {
      const res = await bulkVerifyPracs.mutateAsync();
      setConfirmBulkVerify(false);
      setStatusMessage(
        `Approved and activated ${res.verified_count} clean clinicians (${res.skipped_count} flagged profiles left for individual review).`
      );
    } catch (err) {
      setConfirmBulkVerify(false);
      setErrorMessage(err instanceof Error ? err.message : "Bulk verification failed.");
    }
  }

  async function handleActivatePractitioner() {
    clearFeedback();
    if (!targetPracId.trim()) {
      setErrorMessage("Select a clinician first.");
      return;
    }
    try {
      const res = await activatePrac.mutateAsync(targetPracId.trim());
      setStatusMessage(`Clinician ${res.id} status: ${res.active ? "Active" : "Inactive"}.`);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Activation failed.");
    }
  }

  async function handleUpdateAvailability() {
    clearFeedback();
    if (!targetPracId.trim()) {
      setErrorMessage("Select a clinician first.");
      return;
    }
    try {
      const res = await setAvailability.mutateAsync({
        practitionerId: targetPracId.trim(),
        body: { mode: availabilityMode },
      });
      setStatusMessage(`Availability updated for ${res.id}: ${res.availability_mode}.`);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Availability update failed.");
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-ink">{t("careHeading")}</h1>
          <p className="text-sm text-ink-muted">{t("carePrivateAttestation")}</p>
        </div>
        <div role="tablist" aria-label="Clinical care views" className="flex flex-wrap gap-2">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "catalog"}
            className={`btn min-h-[44px] whitespace-nowrap ${activeTab === "catalog" ? "btn-tab-active" : ""}`}
            onClick={() => setActiveTab("catalog")}
          >
            {t("careTabCatalog")}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "emergency"}
            className={`btn min-h-[44px] whitespace-nowrap ${activeTab === "emergency" ? "btn-tab-active" : ""}`}
            onClick={() => setActiveTab("emergency")}
          >
            {t("careTabEmergency")}
            {(slaBreachesQ.data?.items.length ?? 0) > 0 && (
              <span className="ml-1.5 badge badge-warn tabular">
                {slaBreachesQ.data?.items.length}
              </span>
            )}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "practitioners"}
            className={`btn min-h-[44px] whitespace-nowrap ${activeTab === "practitioners" ? "btn-tab-active" : ""}`}
            onClick={() => setActiveTab("practitioners")}
          >
            {t("careTabPractitioners")}
            {cleanPracCount > 0 && (
              <span className="ml-1.5 badge badge-ok tabular">{cleanPracCount}</span>
            )}
          </button>
        </div>
      </div>

      {statusMessage && (
        <div role="status" className="panel p-3 border-l-4 border-primary text-sm text-ink">
          {statusMessage}
        </div>
      )}
      {errorMessage && (
        <div role="alert" className="panel p-3 border-l-4 border-warn text-sm text-ink">
          {errorMessage}
        </div>
      )}

      {activeTab === "catalog" && (
        <div className="space-y-4">
          <section className="panel p-4 space-y-3" aria-label="6-pillar clinical service catalog">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-ink">
                {isHi
                  ? "6-स्तंभ क्लिनिकल सेवा कैटलॉग (4 लाइव + 2 पार्टनर-एस्केलेटेड)"
                  : "6-Pillar Clinical Catalog (4 Live Services + 2 Partner-Escalated)"}
              </h2>
              <span className="badge badge-ok">
                {catalog.data
                  ? `${catalog.data.live_v1_count} Live / ${catalog.data.partner_escalated_count} Partner-Escalated`
                  : "6 Clinical Pillars"}
              </span>
            </div>
            {(catalog.data?.items ?? []).length === 0 ? (
              <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-ink-muted py-2">
                <span>Clinical catalog is loading or awaiting connection.</span>
                <button
                  type="button"
                  className="btn min-h-[44px] text-xs"
                  onClick={() => void catalog.refetch()}
                >
                  {t("retryAction")}
                </button>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                {(catalog.data?.items ?? []).map((item) => (
                  <div
                    key={item.code}
                    className="border border-hairline rounded-md p-3 bg-surface-1 flex flex-col justify-between gap-2"
                  >
                    <div>
                      <div className="flex items-start justify-between gap-2">
                        <span className="font-semibold text-sm text-ink">
                          {isHi ? item.title_hi : item.title_en}
                        </span>
                        <span
                          className={`badge shrink-0 ${
                            item.bookable_self_serve ? "badge-ok" : "badge-warn"
                          }`}
                        >
                          {item.bookable_self_serve ? "Live V1" : "Partner Inquiry"}
                        </span>
                      </div>
                      <p className="text-xs text-ink-muted mt-1">{item.scope_summary}</p>
                    </div>
                    <div className="flex items-center justify-between text-xs pt-2 border-t border-hairline">
                      <span className="font-medium text-ink tabular">{item.base_price_display}</span>
                      <span className="text-ink-muted">
                        {item.generates_biowaste
                          ? "Bio-waste seal required"
                          : "Standard clinical visit"}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="panel p-4 space-y-3" aria-label="ShravnCare retainer plans">
            <h2 className="text-base font-semibold text-ink">
              {isHi ? "मासिक वरिष्ठ देखभाल प्लान" : "Monthly Senior & NRI Family Plans"}
            </h2>
            {(plansQuery.data?.plans ?? []).length === 0 ? (
              <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-ink-muted py-2">
                <span>Monthly care plans are loading or awaiting connection.</span>
                <button
                  type="button"
                  className="btn min-h-[44px] text-xs"
                  onClick={() => void plansQuery.refetch()}
                >
                  {t("retryAction")}
                </button>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                {(plansQuery.data?.plans ?? []).map((plan) => (
                  <div
                    key={plan.tier}
                    className="border border-hairline rounded-md p-3 bg-surface-1 space-y-1"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-ink">
                        {isHi ? plan.name_hi : plan.name_en}
                      </span>
                      <span className="badge tabular">{plan.single_monthly_display}/mo</span>
                    </div>
                    <div className="text-xs text-ink-muted tabular">
                      Couple: {plan.couple_monthly_display}/mo
                    </div>
                    <div className="text-xs font-medium text-primary tabular">
                      {plan.monthly_visits} nurse visits/mo
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <form onSubmit={handleCreateSubscription} className="panel p-4 space-y-3">
              <h2 className="text-base font-semibold text-ink">Enroll Household in Care Plan</h2>
              <label className="text-sm block">
                <span className="block text-ink-muted mb-1">Family Account ID</span>
                <input
                  className="field-input min-h-[44px]"
                  value={householdId}
                  onChange={(e) => setHouseholdId(e.target.value)}
                  placeholder="Family account reference"
                  required
                />
              </label>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <label className="text-sm block">
                  <span className="block text-ink-muted mb-1">Plan Tier</span>
                  <select
                    className="field-input min-h-[44px]"
                    value={subTier}
                    onChange={(e) => setSubTier(e.target.value as ShravanTier)}
                  >
                    <option value="essential">Essential</option>
                    <option value="gold">Gold</option>
                    <option value="platinum">Platinum</option>
                  </select>
                </label>
                <label className="text-sm block">
                  <span className="block text-ink-muted mb-1">Billing Cycle</span>
                  <select
                    className="field-input min-h-[44px]"
                    value={subCycle}
                    onChange={(e) => setSubCycle(e.target.value as ShravanCycle)}
                  >
                    <option value="monthly">Monthly</option>
                    <option value="quarterly">Quarterly (-5%)</option>
                    <option value="annual">Annual (-10%)</option>
                  </select>
                </label>
              </div>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={subCouple}
                  onChange={(e) => setSubCouple(e.target.checked)}
                />
                <span>Couple coverage (both parents at same home)</span>
              </label>
              <button
                type="submit"
                className="btn min-h-[44px]"
                disabled={createSub.isPending}
              >
                Enroll Family
              </button>
            </form>

            <section className="panel p-4 space-y-3" aria-label="Home visit workflow controls">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-base font-semibold text-ink">
                  Active Visit Queue &amp; Bio-Waste Gate
                </h2>
                <span className="badge tabular">Total: {visitsQuery.data?.total ?? 0}</span>
              </div>
              {visitItems.length === 0 ? (
                <p className="text-xs text-ink-muted">No active visits in queue right now.</p>
              ) : (
                <div className="space-y-1.5 max-h-40 overflow-y-auto">
                  {visitItems.map((v) => (
                    <button
                      key={v.id}
                      type="button"
                      onClick={() => setVisitId(v.id)}
                      className={`w-full text-left rounded border px-3 py-2 text-xs flex items-center justify-between gap-2 ${
                        visitId === v.id
                          ? "border-primary bg-sage-soft text-primary"
                          : "border-hairline bg-surface-1 text-ink"
                      }`}
                    >
                      <span>
                        {v.service_code} · {v.status}
                      </span>
                      <span className="badge">
                        {v.biowaste_photo_uploaded ? "Seal OK" : "Seal Pending"}
                      </span>
                    </button>
                  ))}
                  <QueuePagination
                    total={visitsQuery.data?.total ?? 0}
                    limit={PAGE_SIZE}
                    offset={visitOffset}
                    onPageChange={setVisitOffset}
                  />
                </div>
              )}
              <label className="text-sm block">
                <span className="block text-ink-muted mb-1">Selected Visit ID</span>
                <input
                  className="field-input min-h-[44px]"
                  value={visitId}
                  onChange={(e) => setVisitId(e.target.value)}
                  placeholder="Enter Visit ID"
                />
              </label>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <label className="text-sm block">
                  <span className="block text-ink-muted mb-1">4-Digit Patient OTP</span>
                  <input
                    className="field-input min-h-[44px] tabular"
                    value={patientOtp}
                    onChange={(e) => setPatientOtp(e.target.value)}
                    placeholder="4821"
                    maxLength={4}
                  />
                </label>
                <label className="text-sm block">
                  <span className="block text-ink-muted mb-1">Bio-Waste Seal Reference</span>
                  <input
                    className="field-input min-h-[44px]"
                    value={biowasteKey}
                    onChange={(e) => setBiowasteKey(e.target.value)}
                    placeholder="seal-photo-2026.jpg"
                  />
                </label>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  className="btn min-h-[44px]"
                  onClick={() => void handleStartVisit()}
                >
                  Start Visit (OTP)
                </button>
                <button
                  type="button"
                  className="btn min-h-[44px]"
                  onClick={() => void handleUploadBiowaste()}
                >
                  Log Bio-Waste Seal
                </button>
                <button
                  type="button"
                  className="btn btn-primary min-h-[44px]"
                  onClick={() => void handleCompleteVisit()}
                >
                  Complete Visit
                </button>
              </div>
            </section>
          </div>
        </div>
      )}

      {activeTab === "emergency" && (
        <div className="space-y-4">
          <section
            className="panel p-4 space-y-2 border-l-4 border-primary"
            aria-label="Emergency escalation routing policy"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-ink">
                Calm Family &amp; Clinical Emergency Escalation
              </h2>
              <span className="badge badge-ok">Dual-Vendor Auto-Failover Active</span>
            </div>
            <p className="text-sm text-ink-muted">
              Daytime (07:00 to 19:00 IST) routes through our Clinical Desk with live partner
              dispatch. After hours (19:00 to 07:00 IST) triggers automated dual-vendor dispatch,
              switching from Primary to Secondary partner automatically if unconfirmed after 3
              minutes or ETA exceeds 15 minutes.
            </p>
          </section>

          {(slaBreachesQ.data?.items.length ?? 0) > 0 && (
            <section
              className="panel p-4 border-l-4 border-warn space-y-2"
              aria-label="Active SLA breach alerts"
            >
              <h3 className="text-sm font-semibold text-ink">
                Priority SLA Breach Alerts ({slaBreachesQ.data?.items.length})
              </h3>
              {(slaBreachesQ.data?.items ?? []).map((b) => (
                <div key={b.id} className="text-xs text-ink tabular">
                  <strong>{b.vendor_code}</strong>: {b.breach_reason} ({b.elapsed_seconds}s)
                </div>
              ))}
            </section>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <form onSubmit={handleTriggerEscalation} className="panel p-4 space-y-3">
              <h2 className="text-base font-semibold text-ink">
                Trigger Partner Emergency Escalation
              </h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <label className="text-sm block">
                  <span className="block text-ink-muted mb-1">Patient Full Name</span>
                  <input
                    className="field-input min-h-[44px]"
                    value={escPatientName}
                    onChange={(e) => setEscPatientName(e.target.value)}
                    placeholder="Smt. Kamla Sharma"
                    required
                  />
                </label>
                <label className="text-sm block">
                  <span className="block text-ink-muted mb-1">Family WhatsApp (+91)</span>
                  <input
                    className="field-input min-h-[44px] tabular"
                    value={escFamilyPhone}
                    onChange={(e) => setEscFamilyPhone(e.target.value)}
                    placeholder="+919876543210"
                  />
                </label>
              </div>
              <label className="text-sm block">
                <span className="block text-ink-muted mb-1">Home Pickup Address</span>
                <input
                  className="field-input min-h-[44px]"
                  value={escPickupAddr}
                  onChange={(e) => setEscPickupAddr(e.target.value)}
                  placeholder="Enter full street address and landmark"
                  required
                />
              </label>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 items-end">
                <label className="text-sm block">
                  <span className="block text-ink-muted mb-1">Pickup Latitude</span>
                  <input
                    className="field-input min-h-[44px] tabular"
                    value={escPickupLat}
                    onChange={(e) => setEscPickupLat(e.target.value)}
                    placeholder="e.g. 28.6139"
                    required
                  />
                </label>
                <label className="text-sm block">
                  <span className="block text-ink-muted mb-1">Pickup Longitude</span>
                  <input
                    className="field-input min-h-[44px] tabular"
                    value={escPickupLng}
                    onChange={(e) => setEscPickupLng(e.target.value)}
                    placeholder="e.g. 77.2090"
                    required
                  />
                </label>
                <button
                  type="button"
                  className="btn min-h-[44px] text-xs whitespace-nowrap"
                  onClick={handleLocatePickup}
                >
                  Use Device GPS
                </button>
              </div>
              <label className="text-sm block">
                <span className="block text-ink-muted mb-1">Destination Hospital ER</span>
                <input
                  className="field-input min-h-[44px]"
                  value={escHospital}
                  onChange={(e) => setEscHospital(e.target.value)}
                  placeholder="Nearest tertiary emergency hospital"
                  required
                />
              </label>
              <label className="text-sm block">
                <span className="block text-ink-muted mb-1">Clinical Handover Summary</span>
                <textarea
                  rows={2}
                  className="field-input"
                  value={escSummary}
                  onChange={(e) => setEscSummary(e.target.value)}
                  placeholder="SpO2 88%, BP 170/100, oxygen support requested"
                  required
                />
              </label>
              <button
                type="submit"
                className="btn btn-primary min-h-[44px] whitespace-nowrap"
                disabled={triggerEscalation.isPending}
              >
                Dispatch Partner
              </button>
            </form>

            <section className="panel p-4 space-y-3" aria-label="Active emergency escalations">
              <h2 className="text-base font-semibold text-ink">
                Live Escalations &amp; Partner Tracking ({sortedEscalations.length})
              </h2>
              {sortedEscalations.length === 0 ? (
                <p className="text-sm text-ink-muted">No active emergency escalations right now.</p>
              ) : (
                <div className="space-y-2">
                  {sortedEscalations.map((esc) => (
                    <div
                      key={esc.id}
                      className="border border-hairline rounded p-3 bg-surface-1 text-sm space-y-1"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-ink">
                          {esc.assigned_vendor_code ?? "108/112 Fallback"}
                        </span>
                        <span
                          className={`badge ${esc.failover_triggered ? "badge-warn" : "badge-ok"}`}
                        >
                          {esc.failover_triggered ? "Failover to Secondary" : esc.status}
                        </span>
                      </div>
                      <div className="text-xs text-ink-muted">
                        Mode: {esc.routing_mode} | ETA: {esc.reported_eta_minutes ?? "--"} min |
                        Family notified: {esc.family_notified ? "Yes" : "No"}
                      </div>
                      {esc.live_tracking_url && (
                        <a
                          href={esc.live_tracking_url}
                          target="_blank"
                          rel="noreferrer"
                          className="text-xs font-medium text-primary underline"
                        >
                          Open Live Partner Tracking
                        </a>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        </div>
      )}

      {activeTab === "practitioners" && (
        <div className="space-y-4">
          <section className="panel p-4 space-y-3" aria-label="Pending clinician onboarding queue">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-ink">
                  Clinician Verification Queue ({pracsQuery.data?.total ?? pracItems.length})
                </h2>
                <p className="text-xs text-ink-muted">{t("careBnssNotice")}</p>
              </div>
              {cleanPracCount > 0 && !confirmBulkVerify && (
                <button
                  type="button"
                  className="btn btn-primary min-h-[44px] text-xs whitespace-nowrap"
                  onClick={() => setConfirmBulkVerify(true)}
                >
                  Approve All Clean ({cleanPracCount})
                </button>
              )}
            </div>

            {confirmBulkVerify && (
              <ConfirmActionBar
                prompt={`Verify (Stage 1) and activate ${cleanPracCount} clean non-government-attested clinicians with active indemnity and allergy kits? Flagged profiles remain in queue.`}
                confirmLabel={`Approve All Clean (${cleanPracCount})`}
                busy={bulkVerifyPracs.isPending}
                onConfirm={handleBulkVerifyClean}
                onCancel={() => setConfirmBulkVerify(false)}
              />
            )}

            {pracItems.length === 0 ? (
              <p className="text-xs text-ink-muted">No clinicians in queue yet.</p>
            ) : (
              <div className="space-y-2">
                {pracItems.map((p) => (
                  <div
                    key={p.id}
                    className={`rounded border p-3 text-xs flex flex-wrap items-center justify-between gap-2 ${
                      targetPracId === p.id
                        ? "border-primary bg-sage-soft"
                        : "border-hairline bg-surface-1"
                    }`}
                  >
                    <div className="space-y-0.5">
                      <p className="font-semibold text-ink">
                        {p.council_reg_number} · {p.skill_level}
                      </p>
                      <p className="text-ink-muted">
                        Police: {p.police_stage.replace(/_/g, " ")} | Visits:{" "}
                        {p.completed_visits_count} | {p.active ? "Active" : "Pending"}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      {p.clean_ready && <span className="badge badge-ok">Clean Ready</span>}
                      <button
                        type="button"
                        className="btn min-h-[44px] text-xs"
                        onClick={() => setTargetPracId(p.id)}
                      >
                        Select
                      </button>
                    </div>
                  </div>
                ))}
                <QueuePagination
                  total={pracsQuery.data?.total ?? 0}
                  limit={PAGE_SIZE}
                  offset={pracOffset}
                  onPageChange={setPracOffset}
                />
              </div>
            )}
          </section>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <form onSubmit={handleRegisterPractitioner} className="panel p-4 space-y-3">
              <h2 className="text-base font-semibold text-ink">Register L1-L4 Clinician</h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <label className="text-sm block">
                  <span className="block text-ink-muted mb-1">Staff User ID</span>
                  <input
                    className="field-input min-h-[44px]"
                    value={userId}
                    onChange={(e) => setUserId(e.target.value)}
                    placeholder="Staff account ID"
                    required
                  />
                </label>
                <label className="text-sm block">
                  <span className="block text-ink-muted mb-1">Skill Tier</span>
                  <select
                    className="field-input min-h-[44px]"
                    value={skillLevel}
                    onChange={(e) => setSkillLevel(e.target.value as SevaSkillLevel)}
                  >
                    <option value="l1_dmlt_emt">L1 DMLT / Phlebotomist</option>
                    <option value="l2_gnm_bsc">L2 GNM / B.Sc Nurse</option>
                    <option value="l3_icu_er">L3 ICU / ER Nurse</option>
                    <option value="l4_mbbs">L4 MBBS Physician</option>
                  </select>
                </label>
                <label className="text-sm block">
                  <span className="block text-ink-muted mb-1">Council Reg No.</span>
                  <input
                    className="field-input min-h-[44px]"
                    value={councilReg}
                    onChange={(e) => setCouncilReg(e.target.value)}
                    placeholder="PNRC-2026-4410"
                    required
                  />
                </label>
                <label className="text-sm block">
                  <span className="block text-ink-muted mb-1">Years Experience</span>
                  <input
                    type="number"
                    min={0}
                    max={60}
                    className="field-input min-h-[44px] tabular"
                    value={yearsExp}
                    onChange={(e) => setYearsExp(e.target.value)}
                    required
                  />
                </label>
              </div>
              <label className="text-sm block">
                <span className="block text-ink-muted mb-1">Employment Type</span>
                <select
                  className="field-input min-h-[44px]"
                  value={employmentType}
                  onChange={(e) => setEmploymentType(e.target.value)}
                >
                  <option value="private_hospital">Private Hospital Staff</option>
                  <option value="freelance_verified">Verified Independent Clinician</option>
                </select>
              </label>
              <div className="space-y-1.5 text-sm">
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={govtBanAttested}
                    onChange={(e) => setGovtBanAttested(e.target.checked)}
                  />
                  <span>Non-government employment attested</span>
                </label>
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={indemnityActive}
                    onChange={(e) => setIndemnityActive(e.target.checked)}
                  />
                  <span>Professional indemnity active</span>
                </label>
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={allergyKitIssued}
                    onChange={(e) => setAllergyKitIssued(e.target.checked)}
                  />
                  <span>Allergy response kit issued</span>
                </label>
              </div>
              <button
                type="submit"
                className="btn btn-primary min-h-[44px]"
                disabled={registerPrac.isPending}
              >
                Register Clinician
              </button>
            </form>

            <section
              className="panel p-4 space-y-3"
              aria-label="Verification and activation controls"
            >
              <h2 className="text-base font-semibold text-ink">
                Individual Verification, Suspension &amp; Availability
              </h2>
              <label className="text-sm block">
                <span className="block text-ink-muted mb-1">Selected Clinician ID</span>
                <input
                  className="field-input min-h-[44px]"
                  value={targetPracId}
                  onChange={(e) => setTargetPracId(e.target.value)}
                  placeholder="Select from queue above"
                />
              </label>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <label className="text-sm block">
                  <span className="block text-ink-muted mb-1">Police Verification Stage</span>
                  <select
                    className="field-input min-h-[44px]"
                    value={policeStage}
                    onChange={(e) => setPoliceStage(e.target.value as SevaPoliceStage)}
                  >
                    <option value="stage1_digital_verified">Stage 1 Digital Verified</option>
                    <option value="stage2_character_cert_verified">
                      Stage 2 Character Cert Verified
                    </option>
                    <option value="suspended">Suspended</option>
                  </select>
                </label>
                <label className="text-sm block">
                  <span className="block text-ink-muted mb-1">Availability Mode</span>
                  <select
                    className="field-input min-h-[44px]"
                    value={availabilityMode}
                    onChange={(e) => setAvailabilityMode(e.target.value as SevaAvailabilityMode)}
                  >
                    <option value="scheduled_care">Scheduled Care</option>
                    <option value="offline">Offline</option>
                  </select>
                </label>
              </div>
              {confirmSuspend && (
                <ConfirmActionBar
                  prompt="Suspend this clinician from active care dispatch immediately?"
                  confirmLabel="Confirm Suspension"
                  busy={verifyPrac.isPending}
                  onConfirm={executeVerifyPractitioner}
                  onCancel={() => setConfirmSuspend(false)}
                />
              )}
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  className="btn min-h-[44px]"
                  onClick={handleVerifyPractitionerClick}
                >
                  Save Verification
                </button>
                <button
                  type="button"
                  className="btn btn-primary min-h-[44px]"
                  onClick={() => void handleActivatePractitioner()}
                >
                  Activate Clinician
                </button>
                <button
                  type="button"
                  className="btn min-h-[44px]"
                  onClick={() => void handleUpdateAvailability()}
                >
                  Update Availability
                </button>
              </div>
            </section>
          </div>
        </div>
      )}
    </div>
  );
}
