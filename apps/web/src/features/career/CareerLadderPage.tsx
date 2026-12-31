import { useState, type FormEvent } from "react";
import {
  useAddPractitionerCertification,
  useCareerExceptions,
  useForfeitPractitionerOffPlatform,
  usePractitionerCareer,
  useRedeemUpskillingCredits,
  useSevaPractitioners,
  useTrainingPartners,
} from "../../api/hooks";
import { ConfirmActionBar } from "../../components/ConfirmActionBar";
import { useI18n } from "../../i18n/I18nProvider";

const TIER_TRACK = [
  { code: "TIER_1_AIDE", label: "Tier 1 Care Aide", multiplier: "1.00x Base" },
  { code: "TIER_2_GERIATRIC_SPECIALIST", label: "Tier 2 Geriatric Specialist", multiplier: "+15% Pay" },
  { code: "TIER_3_SKILLED_RN", label: "Tier 3 Skilled RN", multiplier: "+25% Pay" },
  { code: "TIER_4_LEAD_COORDINATOR", label: "Tier 4 Lead Coordinator", multiplier: "+40% Pay" },
] as const;

const TIER_LABELS: Record<string, string> = {
  TIER_1_AIDE: "Tier 1 Care Aide",
  TIER_2_GERIATRIC_SPECIALIST: "Tier 2 Geriatric Specialist",
  TIER_3_SKILLED_RN: "Tier 3 Skilled RN",
  TIER_4_LEAD_COORDINATOR: "Tier 4 Lead Coordinator",
};

const MODULE_LABELS: Record<string, string> = {
  WOUND_CARE: "Wound Care",
  DEMENTIA_CARE: "Dementia Care",
  CATHETER_RYLES: "Catheter & Ryle's Care",
  VITALS_RPM: "Vitals & Remote Monitoring",
  GERIATRIC_FOUNDATION: "Geriatric Foundation",
  RN_CLINICAL_LEAD: "RN Clinical Lead",
};

const ACCREDITATION_LABELS: Record<string, string> = {
  HSSC: "HSSC Accredited",
  NSDC: "NSDC Accredited",
  INC_STATE_COUNCIL: "INC / State Nursing Council",
  PRIVATE_HOSPITAL_ACADEMY: "Private Hospital Academy",
};

function formatModuleLabel(code: string): string {
  return (
    MODULE_LABELS[code] ??
    code
      .toLowerCase()
      .split("_")
      .map((w) => (w ? w[0]!.toUpperCase() + w.slice(1) : ""))
      .join(" ")
  );
}

export function CareerLadderPage() {
  const { t, locale } = useI18n();
  const isHi = locale === "hi";
  const partnersQuery = useTrainingPartners();
  const exceptionsQuery = useCareerExceptions();
  const pracsQuery = useSevaPractitioners(50, 0);

  const [practitionerId, setPractitionerId] = useState<string>("");
  const [partnerId, setPartnerId] = useState<string>("");
  const [redeemAmountInr, setRedeemAmountInr] = useState<string>("50");
  const [enrollmentRef, setEnrollmentRef] = useState<string>("");
  const [confirmRedeem, setConfirmRedeem] = useState<boolean>(false);

  // Renewal / certification form
  const [certModule, setCertModule] = useState<string>("WOUND_CARE");
  const [certNumber, setCertNumber] = useState<string>("");
  const [certPartnerId, setCertPartnerId] = useState<string>("");

  // Forfeiture form
  const [forfeitRef, setForfeitRef] = useState<string>("");
  const [confirmForfeit, setConfirmForfeit] = useState<boolean>(false);

  const [feedback, setFeedback] = useState<string | null>(null);

  const careerQuery = usePractitionerCareer(practitionerId);
  const redeemMutation = useRedeemUpskillingCredits();
  const addCertMutation = useAddPractitionerCertification();
  const forfeitMutation = useForfeitPractitionerOffPlatform();

  const partners = partnersQuery.data?.items ?? [];
  const exceptions = exceptionsQuery.data?.items ?? [];
  const practitioners = pracsQuery.data?.items ?? [];
  const career = careerQuery.data;
  const activeTierIndex = career
    ? Math.max(0, TIER_TRACK.findIndex((tItem) => tItem.code === career.current_tier))
    : 0;
  const progressPct = Math.round(((activeTierIndex + 1) / TIER_TRACK.length) * 100);

  async function handleConfirmRedeem() {
    if (!career || !partnerId) return;
    setFeedback(null);
    const amountPaise = Math.round(Number(redeemAmountInr) * 100);
    try {
      const updated = await redeemMutation.mutateAsync({
        practitionerId: career.practitioner_id,
        training_partner_id: partnerId,
        amount_paise: amountPaise,
        enrollment_ref: enrollmentRef.trim() || "PARTNER-CERT-ENROLL",
      });
      setEnrollmentRef("");
      setConfirmRedeem(false);
      setFeedback(
        `Credits redeemed toward accredited partner certification. Remaining balance: ${updated.upskilling_credit_balance_inr}.`
      );
    } catch (err) {
      setConfirmRedeem(false);
      setFeedback(err instanceof Error ? err.message : "Unable to redeem upskilling credits.");
    }
  }

  async function handleRenewCertification(e: FormEvent) {
    e.preventDefault();
    if (!career || !certPartnerId || !certNumber.trim()) return;
    setFeedback(null);
    try {
      await addCertMutation.mutateAsync({
        practitionerId: career.practitioner_id,
        training_partner_id: certPartnerId,
        module_code: certModule,
        certificate_number: certNumber.trim(),
        expires_in_days: 365,
      });
      setCertNumber("");
      setFeedback(`Verified certification recorded for ${formatModuleLabel(certModule)}.`);
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Unable to record certification.");
    }
  }

  async function handleConfirmForfeit() {
    if (!career || !forfeitRef.trim()) return;
    setFeedback(null);
    try {
      await forfeitMutation.mutateAsync({
        practitionerId: career.practitioner_id,
        incidentRef: forfeitRef.trim(),
      });
      setForfeitRef("");
      setConfirmForfeit(false);
      setFeedback("Off-platform bypass forfeiture recorded; accrued credits and multipliers reset.");
    } catch (err) {
      setConfirmForfeit(false);
      setFeedback(err instanceof Error ? err.message : "Unable to record forfeiture.");
    }
  }

  return (
    <div className="space-y-6">
      <section className="panel p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold text-ink">{t("careerHeading")}</h1>
            <p className="text-sm text-ink-muted mt-1 max-w-2xl">{t("careerSubtitle")}</p>
          </div>
          <span className={`badge tabular ${exceptions.length > 0 ? "badge-warn" : "badge-ok"}`}>
            {isHi ? "ध्यान आवश्यक" : "Exceptions"}: {exceptions.length}
          </span>
        </div>

        <div className="mt-4 grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label htmlFor="career-prac-select" className="block text-xs font-medium text-ink mb-1">
              {isHi ? "केयरगिवर चुनें" : "Select Caregiver Profile"}
            </label>
            <select
              id="career-prac-select"
              className="w-full min-h-[44px] rounded-lg border border-hairline bg-surface-1 px-3 py-2 text-sm text-ink"
              value={practitionerId}
              onChange={(e) => setPractitionerId(e.target.value)}
            >
              <option value="">Choose from active roster ({practitioners.length})</option>
              {practitioners.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.council_reg_number} ({p.skill_level})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="career-prac-id" className="block text-xs font-medium text-ink mb-1">
              {isHi ? "या केयरगिवर ID दर्ज करें" : "Or look up caregiver profile ID"}
            </label>
            <input
              id="career-prac-id"
              type="text"
              className="w-full min-h-[44px] rounded-lg border border-hairline bg-surface-1 px-3 py-2 text-sm text-ink"
              placeholder="Caregiver profile ID"
              value={practitionerId}
              onChange={(e) => setPractitionerId(e.target.value)}
            />
          </div>
        </div>

        {feedback && (
          <div
            className="mt-4 rounded-lg bg-sage-soft border border-primary/20 px-4 py-3 text-sm text-primary"
            role="status"
          >
            {feedback}
          </div>
        )}
      </section>

      {exceptions.length > 0 && (
        <section className="panel p-6 border-l-4 border-warn" aria-label="Expiring certificate exception queue">
          <h2 className="text-base font-semibold text-ink">
            {isHi
              ? "प्रमाणपत्र समाप्ति और अपवाद कतार"
              : `Expiring Certificate & Forfeiture Queue (${exceptions.length})`}
          </h2>
          <p className="text-xs text-ink-muted mt-1">
            Review clinicians with paused dispatch, certificates expiring within 30 days, or off-platform forfeitures.
          </p>
          <div className="mt-3 space-y-2">
            {exceptions.map((ex) => (
              <div
                key={ex.practitioner_id}
                className="rounded-lg border border-hairline bg-surface-1 p-3 flex flex-wrap items-center justify-between gap-2 text-xs"
              >
                <div className="space-y-0.5">
                  <p className="font-semibold text-ink">
                    {TIER_LABELS[ex.current_tier] ?? formatModuleLabel(ex.current_tier)} · Balance{" "}
                    {ex.upskilling_credit_balance_inr}
                  </p>
                  <p className="text-ink-muted">
                    {ex.dispatch_paused_cert_expiry
                      ? `Paused (expired: ${ex.expired_modules.map(formatModuleLabel).join(", ")})`
                      : ex.expiring_soon_modules.length > 0
                        ? `Expiring soon: ${ex.expiring_soon_modules.map(formatModuleLabel).join(", ")}`
                        : `Off-platform forfeitures: ${ex.forfeited_count}`}
                  </p>
                </div>
                <button
                  type="button"
                  className="btn min-h-[44px] text-xs whitespace-nowrap"
                  onClick={() => setPractitionerId(ex.practitioner_id)}
                >
                  Inspect Profile
                </button>
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="panel p-6">
        <h2 className="text-base font-semibold text-ink">Career Progression Ladder</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 mt-4">
          {TIER_TRACK.map((tier, idx) => {
            const isCurrent = career?.current_tier === tier.code;
            const isAchieved = career ? idx <= activeTierIndex : false;
            return (
              <div
                key={tier.code}
                className={
                  isCurrent
                    ? "rounded-lg border-2 border-primary bg-sage-soft p-4"
                    : isAchieved
                      ? "rounded-lg border border-primary/30 bg-surface-1 p-4"
                      : "rounded-lg border border-hairline bg-canvas p-4"
                }
              >
                <p className="text-xs font-semibold text-primary">{tier.multiplier}</p>
                <p className="text-sm font-semibold text-ink mt-1">{tier.label}</p>
                {isCurrent && (
                  <span className="inline-block mt-2 px-2 py-0.5 rounded-full bg-primary text-white text-xs font-medium">
                    Current Tier
                  </span>
                )}
              </div>
            );
          })}
        </div>

        {career && (
          <div className="mt-5 space-y-4">
            <div>
              <div className="flex items-center justify-between text-xs text-ink-muted mb-1">
                <span>Career ladder progress ({career.verified_visits_count} verified visits)</span>
                <span>{progressPct}%</span>
              </div>
              <div className="w-full h-2.5 bg-hairline rounded-full overflow-hidden">
                <div className="h-full bg-primary rounded-full" style={{ width: `${progressPct}%` }} />
              </div>
              {career.next_tier && (
                <p className="text-xs text-ink-muted mt-2">
                  Next milestone:{" "}
                  {TIER_LABELS[career.next_tier] ?? formatModuleLabel(career.next_tier)} (
                  {career.visits_needed_for_next_tier} more visits needed).
                </p>
              )}
            </div>

            {career.dispatch_paused_cert_expiry && (
              <div
                className="rounded-lg border border-alert/40 bg-alert-soft px-4 py-3 text-sm text-alert"
                role="alert"
              >
                <strong>Certificate expiry alert:</strong> Tier-eligible dispatch is paused until{" "}
                {career.expired_modules.map(formatModuleLabel).join(", ")} is renewed at an
                accredited partner institute.
              </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="rounded-lg border border-hairline p-4 bg-surface-1 space-y-3">
                <h3 className="text-sm font-semibold text-ink">
                  Verified Practical SOP Badges &amp; Renewal
                </h3>
                <div className="flex flex-wrap gap-2">
                  {career.active_modules.length === 0 ? (
                    <span className="text-xs text-ink-muted">
                      No active SOP micro-certifications yet.
                    </span>
                  ) : (
                    career.active_modules.map((mod) => (
                      <span
                        key={mod}
                        className="px-2.5 py-1 rounded-full bg-sage-soft text-primary text-xs font-semibold"
                      >
                        {formatModuleLabel(mod)}
                      </span>
                    ))
                  )}
                </div>

                {partners.length > 0 && (
                  <form
                    onSubmit={(e) => void handleRenewCertification(e)}
                    className="pt-3 border-t border-hairline space-y-2"
                  >
                    <p className="text-xs font-semibold text-ink">Record / Renew Certification</p>
                    <select
                      aria-label="Training partner for certification"
                      className="w-full min-h-[44px] rounded border border-hairline bg-canvas px-3 py-2 text-xs text-ink"
                      value={certPartnerId}
                      onChange={(e) => setCertPartnerId(e.target.value)}
                      required
                    >
                      <option value="">Select accredited partner</option>
                      {partners.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.partner_name}
                        </option>
                      ))}
                    </select>
                    <div className="flex flex-col sm:flex-row gap-2">
                      <select
                        aria-label="SOP Module"
                        className="min-h-[44px] rounded border border-hairline bg-canvas px-3 py-2 text-xs text-ink"
                        value={certModule}
                        onChange={(e) => setCertModule(e.target.value)}
                      >
                        {Object.entries(MODULE_LABELS).map(([k, v]) => (
                          <option key={k} value={k}>
                            {v}
                          </option>
                        ))}
                      </select>
                      <input
                        type="text"
                        aria-label="Certificate number"
                        placeholder="Cert number (e.g. HSSC-2026-88)"
                        className="flex-1 min-h-[44px] rounded border border-hairline bg-canvas px-3 py-2 text-xs text-ink"
                        value={certNumber}
                        onChange={(e) => setCertNumber(e.target.value)}
                        required
                      />
                    </div>
                    <button
                      type="submit"
                      className="btn min-h-[44px] text-xs w-full whitespace-nowrap"
                      disabled={addCertMutation.isPending}
                    >
                      Save Certificate
                    </button>
                  </form>
                )}
              </div>

              <div className="rounded-lg border border-hairline p-4 bg-surface-1 space-y-3">
                <div>
                  <h3 className="text-sm font-semibold text-ink">Sponsored Upskilling Credits</h3>
                  <p className="text-2xl font-semibold text-primary mt-1">
                    {career.upskilling_credit_balance_inr}
                  </p>
                  <p className="text-xs text-ink-muted mt-1">
                    Non-cash credits earned on verified in-app visits. Redeemable strictly toward
                    accredited partner certifications.
                  </p>
                </div>

                {partners.length > 0 && career.upskilling_credit_balance_paise > 0 && (
                  <div className="space-y-2.5">
                    <select
                      aria-label="Accredited training partner"
                      className="w-full min-h-[44px] rounded border border-hairline bg-canvas px-3 py-2 text-sm text-ink"
                      value={partnerId}
                      onChange={(e) => setPartnerId(e.target.value)}
                    >
                      <option value="">Select accredited partner institute</option>
                      {partners.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.partner_name} (
                          {ACCREDITATION_LABELS[p.accreditation_body] ??
                            formatModuleLabel(p.accreditation_body)}
                          )
                        </option>
                      ))}
                    </select>
                    <div className="flex flex-col sm:flex-row gap-2">
                      <input
                        type="number"
                        min={1}
                        aria-label="Redeem amount in INR"
                        className="w-full sm:w-28 min-h-[44px] rounded border border-hairline bg-canvas px-3 py-2 text-sm text-ink"
                        value={redeemAmountInr}
                        onChange={(e) => setRedeemAmountInr(e.target.value)}
                      />
                      <input
                        type="text"
                        aria-label="Enrollment reference"
                        placeholder="Course or batch reference"
                        className="flex-1 min-h-[44px] rounded border border-hairline bg-canvas px-3 py-2 text-sm text-ink"
                        value={enrollmentRef}
                        onChange={(e) => setEnrollmentRef(e.target.value)}
                      />
                    </div>
                    {confirmRedeem ? (
                      <ConfirmActionBar
                        prompt={`Redeem ₹${redeemAmountInr} in upskilling credits toward partner certification?`}
                        confirmLabel="Confirm Redemption"
                        busy={redeemMutation.isPending}
                        onConfirm={handleConfirmRedeem}
                        onCancel={() => setConfirmRedeem(false)}
                      />
                    ) : (
                      <div className="space-y-1">
                        <button
                          type="button"
                          className="btn-primary min-h-[44px] text-sm w-full whitespace-nowrap"
                          disabled={!partnerId || redeemMutation.isPending}
                          onClick={() => setConfirmRedeem(true)}
                        >
                          Redeem Credits
                        </button>
                        {!partnerId && (
                          <p className="text-xs text-ink-muted">
                            Select an accredited partner institute above to enable redemption.
                          </p>
                        )}
                      </div>
                    )}
                  </div>
                )}

                <div className="pt-3 border-t border-hairline space-y-2">
                  <p className="text-xs font-semibold text-ink">Off-Platform Bypass Forfeiture</p>
                  <div className="flex flex-col sm:flex-row gap-2">
                    <input
                      type="text"
                      aria-label="Incident reference"
                      placeholder="Verified incident ref"
                      className="flex-1 min-h-[44px] rounded border border-hairline bg-canvas px-3 py-2 text-xs text-ink"
                      value={forfeitRef}
                      onChange={(e) => setForfeitRef(e.target.value)}
                    />
                    <button
                      type="button"
                      className="btn min-h-[44px] text-xs whitespace-nowrap"
                      disabled={!forfeitRef.trim() || forfeitMutation.isPending}
                      onClick={() => setConfirmForfeit(true)}
                    >
                      Record Forfeiture
                    </button>
                  </div>
                  {!forfeitRef.trim() && (
                    <p className="text-xs text-ink-muted">
                      Enter a verified incident reference to enable forfeiture recording.
                    </p>
                  )}
                  {confirmForfeit && (
                    <ConfirmActionBar
                      prompt={`Forfeit accrued upskilling credits and tier multipliers for incident ${forfeitRef}?`}
                      confirmLabel="Confirm Forfeiture"
                      busy={forfeitMutation.isPending}
                      onConfirm={handleConfirmForfeit}
                      onCancel={() => setConfirmForfeit(false)}
                    />
                  )}
                </div>
              </div>
            </div>
          </div>
        )}
      </section>

      <section className="panel p-6">
        <h2 className="text-base font-semibold text-ink">Accredited Partner Training Institutes</h2>
        <p className="text-xs text-ink-muted mt-1">
          Accredited HSSC, NSDC, and hospital academy tie-ups for hands-on geriatric and clinical
          skills.
        </p>
        {partners.length === 0 ? (
          <p className="text-sm text-ink-muted mt-3">
            No accredited training partners registered yet.
          </p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mt-4">
            {partners.map((p) => (
              <div key={p.id} className="rounded-lg border border-hairline p-4 bg-surface-1">
                <p className="font-semibold text-sm text-ink">{p.partner_name}</p>
                <p className="text-xs text-ink-muted mt-1">
                  {ACCREDITATION_LABELS[p.accreditation_body] ??
                    formatModuleLabel(p.accreditation_body)}{" "}
                  ({p.accreditation_code}) | {p.city}
                </p>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
