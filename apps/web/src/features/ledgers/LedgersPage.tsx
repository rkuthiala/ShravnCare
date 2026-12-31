import { useState, type FormEvent } from "react";
import { apiClient, ApiError } from "../../api/client";
import type { AttributionChannel, GigPractitionerRole, GigWorkType } from "../../api/generated";
import {
  useBulkReleaseCleanPartnerPayouts,
  useEvaluatePartnerRetention,
  useGigLedgerEntries,
  usePartnerAttributions,
  useRecordGigServiceFee,
  useRecordPartnerAttribution,
  useSevaPractitioners,
} from "../../api/hooks";
import { ConfirmActionBar, QueuePagination } from "../../components/ConfirmActionBar";
import { useI18n } from "../../i18n/I18nProvider";
import { useAuth } from "../auth/AuthProvider";

const PAGE_SIZE = 20;

export function LedgersPage() {
  const { t, locale } = useI18n();
  const isHi = locale === "hi";
  const { session } = useAuth();

  const [gigOffset, setGigOffset] = useState(0);
  const [partnerOffset, setPartnerOffset] = useState(0);

  const gigQ = useGigLedgerEntries(PAGE_SIZE, gigOffset);
  const partnerQ = usePartnerAttributions(PAGE_SIZE, partnerOffset);
  const pracsQ = useSevaPractitioners(50, 0);
  const recordGig = useRecordGigServiceFee();
  const recordPartner = useRecordPartnerAttribution();
  const evalRetention = useEvaluatePartnerRetention();
  const bulkRelease = useBulkReleaseCleanPartnerPayouts();

  // Gig Ledger Form (INR inputs, biowasteVerified defaults to false)
  const [pracId, setPracId] = useState("");
  const [pracRole, setPracRole] = useState<GigPractitionerRole>("rn");
  const [workType, setWorkType] = useState<GigWorkType>("nursing_visit");
  const [artifactId, setArtifactId] = useState("");
  const [grossInr, setGrossInr] = useState("1500");
  const [biowasteVerified, setBiowasteVerified] = useState(false);

  // Partner Attribution Form (INR inputs)
  const [channel, setChannel] = useState<AttributionChannel>("hospital_discharge_desk");
  const [partnerOrg, setPartnerOrg] = useState("");
  const [partnerGstin, setPartnerGstin] = useState("");
  const [householdId, setHouseholdId] = useState("");
  const [month1Inr, setMonth1Inr] = useState("4999");

  const [confirmBulkRelease, setConfirmBulkRelease] = useState(false);
  const [confirmSingleId, setConfirmSingleId] = useState<string | null>(null);
  const [banner, setBanner] = useState<{ tone: "ok" | "error"; text: string } | null>(null);

  const partnerItems = partnerQ.data?.items ?? [];
  const cleanReadyCount = partnerItems.filter((r) => r.day7_ready).length;
  const flaggedCount = partnerItems.filter(
    (r) => r.status === "pending_day7_retention" && !r.day7_ready
  ).length;

  async function handleRecordGig(e: FormEvent) {
    e.preventDefault();
    setBanner(null);
    const grossPaise = Math.round((Number(grossInr) || 0) * 100);
    try {
      const res = await recordGig.mutateAsync({
        practitioner_id: pracId.trim(),
        practitioner_role: pracRole,
        work_type: workType,
        clinical_artifact_id: artifactId.trim(),
        clinical_artifact_type: "visit_record",
        gross_fee_paise: grossPaise,
        biowaste_required: workType === "nursing_visit",
        biowaste_proof_verified: biowasteVerified,
      });
      setBanner({
        tone: "ok",
        text: `Recorded clinical service fee (${res.gross_fee_display}, net payable ${res.net_payable_display} after TDS 194J).`,
      });
      setArtifactId("");
      setBiowasteVerified(false);
    } catch (err) {
      setBanner({
        tone: "error",
        text: err instanceof ApiError ? err.detail : "Unable to record service fee.",
      });
    }
  }

  async function handleRecordPartner(e: FormEvent) {
    e.preventDefault();
    setBanner(null);
    const month1Paise = Math.round((Number(month1Inr) || 0) * 100);
    try {
      const res = await recordPartner.mutateAsync({
        channel,
        partner_org_name: partnerOrg.trim(),
        partner_gstin: partnerGstin.trim() || null,
        household_id: householdId.trim(),
        month1_collected_paise: month1Paise,
      });
      setBanner({
        tone: "ok",
        text:
          String(res.status).startsWith("analytics_only")
            ? `Recorded doctor clinical order for ${res.partner_org_name} (analytics only, zero commission per NMC rules).`
            : `Recorded B2B attribution for ${res.partner_org_name}. Payout ${res.payout_display} held until Day-7 retention.`,
      });
      setPartnerOrg("");
      setPartnerGstin("");
    } catch (err) {
      setBanner({
        tone: "error",
        text: err instanceof ApiError ? err.detail : "Unable to record partner attribution.",
      });
    }
  }

  async function handleEvaluateDay7(attributionId: string) {
    setBanner(null);
    try {
      // Server computes elapsed Day-7 retention strictly from recorded timestamp
      const res = await evalRetention.mutateAsync({
        attributionId,
        active: true,
      });
      setConfirmSingleId(null);
      setBanner({
        tone: "ok",
        text: `Day-7 retention verified for ${res.partner_org_name}: status is now ${res.status}.`,
      });
    } catch (err) {
      setConfirmSingleId(null);
      setBanner({
        tone: "error",
        text: err instanceof ApiError ? err.detail : "Unable to evaluate Day-7 retention.",
      });
    }
  }

  async function handleBulkReleaseClean() {
    setBanner(null);
    try {
      const res = await bulkRelease.mutateAsync();
      setConfirmBulkRelease(false);
      setBanner({
        tone: "ok",
        text: `Released ${res.released_count} Day-7 verified payouts (${res.skipped_count} pending or incomplete items skipped for review).`,
      });
    } catch (err) {
      setConfirmBulkRelease(false);
      setBanner({
        tone: "error",
        text: err instanceof ApiError ? err.detail : "Bulk Day-7 release failed.",
      });
    }
  }

  async function handleDownloadGstStatement() {
    if (!session?.tenantId) return;
    setBanner(null);
    try {
      const csv = await apiClient.downloadStatementCsv(session.tenantId);
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `shravan-gst-statement-${session.tenantId}.csv`;
      a.click();
      URL.revokeObjectURL(url);
      setBanner({ tone: "ok", text: "B2B Hospital GST statement downloaded." });
    } catch (err) {
      setBanner({
        tone: "error",
        text: err instanceof ApiError ? err.detail : "Unable to download GST statement.",
      });
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold text-ink">{t("ledgersHeading")}</h1>
          <p className="text-sm text-ink-muted">{t("ledgersSubtitle")}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="badge badge-ok">
            {isHi ? "NMC अनुपालन सक्रिय" : "NMC Zero Fee-Splitting Enforced"}
          </span>
          {session?.tenantId && (
            <button
              type="button"
              className="btn min-h-[44px] text-xs whitespace-nowrap"
              onClick={() => void handleDownloadGstStatement()}
            >
              {isHi ? "B2B GST विवरण डाउनलोड करें" : "Download B2B GST Statement"}
            </button>
          )}
        </div>
      </div>

      {banner && (
        <div
          role={banner.tone === "error" ? "alert" : "status"}
          className={`badge whitespace-normal ${banner.tone === "error" ? "badge-als" : "badge-ok"}`}
        >
          {banner.text}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <section className="panel p-4 space-y-3" aria-label="Clinician service fee ledger">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-ink">
              {isHi
                ? "1. स्वतंत्र चिकित्सक सेवा शुल्क लेज़र (TDS 194J)"
                : "1. Independent Clinician Service-Fee Ledger (TDS 194J)"}
            </h2>
            <span className="badge tabular">Total: {gigQ.data?.total ?? gigQ.data?.items.length ?? 0}</span>
          </div>
          <form onSubmit={handleRecordGig} className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <label className="text-sm block">
                <span className="block text-ink-muted mb-1">
                  {isHi ? "चिकित्सक चुनें" : "Select Clinician"}
                </span>
                {(pracsQ.data?.items.length ?? 0) > 0 ? (
                  <select
                    className="field-input min-h-[44px]"
                    value={pracId}
                    onChange={(e) => setPracId(e.target.value)}
                    required
                  >
                    <option value="">Choose verified clinician</option>
                    {(pracsQ.data?.items ?? []).map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.council_reg_number} ({p.skill_level})
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    className="field-input min-h-[44px]"
                    value={pracId}
                    onChange={(e) => setPracId(e.target.value)}
                    placeholder="Clinician profile ID"
                    required
                  />
                )}
              </label>
              <label className="text-sm block">
                <span className="block text-ink-muted mb-1">Clinical Role</span>
                <select
                  className="field-input min-h-[44px]"
                  value={pracRole}
                  onChange={(e) => setPracRole(e.target.value as GigPractitionerRole)}
                >
                  <option value="rn">Registered Nurse (RN)</option>
                  <option value="doctor">Physician (MBBS/MD)</option>
                  <option value="physiotherapist">Physiotherapist</option>
                  <option value="phlebotomist">Phlebotomist</option>
                </select>
              </label>
              <label className="text-sm block">
                <span className="block text-ink-muted mb-1">Documented Clinical Work</span>
                <select
                  className="field-input min-h-[44px]"
                  value={workType}
                  onChange={(e) => setWorkType(e.target.value as GigWorkType)}
                >
                  <option value="nursing_visit">Nursing Visit</option>
                  <option value="clinical_consultation">Clinical Consultation</option>
                  <option value="physiotherapy_session">Physiotherapy Session</option>
                  <option value="diagnostics_collection">Diagnostics Collection</option>
                  <option value="protocol_advisory">Protocol Advisory</option>
                </select>
              </label>
              <label className="text-sm block">
                <span className="block text-ink-muted mb-1">Gross Fee (INR ₹)</span>
                <input
                  type="number"
                  min={1}
                  step="1"
                  className="field-input min-h-[44px] tabular"
                  value={grossInr}
                  onChange={(e) => setGrossInr(e.target.value)}
                  required
                />
              </label>
            </div>
            <label className="text-sm block">
              <span className="block text-ink-muted mb-1">Verified Visit / Proof ID</span>
              <input
                className="field-input min-h-[44px]"
                value={artifactId}
                onChange={(e) => setArtifactId(e.target.value)}
                placeholder="VISIT-2026-0091"
                required
              />
            </label>
            <label className="flex items-center gap-2 text-sm cursor-pointer">
              <input
                type="checkbox"
                className="h-4 w-4"
                checked={biowasteVerified}
                onChange={(e) => setBiowasteVerified(e.target.checked)}
              />
              <span>
                {isHi
                  ? "बायो-वेस्ट सील फोटो प्रमाण सत्यापित किया गया"
                  : "Bio-waste sealing proof verified (explicit check required)"}
              </span>
            </label>
            <button
              type="submit"
              className="btn btn-primary min-h-[44px] whitespace-nowrap"
              disabled={recordGig.isPending}
            >
              {isHi ? "सेवा शुल्क सहेजें" : "Save Service Fee"}
            </button>
          </form>

          <div className="pt-2 border-t border-hairline space-y-2">
            <h3 className="text-xs font-semibold text-ink">
              Recent Service-Fee Entries ({gigQ.data?.total ?? gigQ.data?.items.length ?? 0})
            </h3>
            {(gigQ.data?.items ?? []).length === 0 ? (
              <p className="text-xs text-ink-muted">No service-fee entries recorded yet.</p>
            ) : (
              (gigQ.data?.items ?? []).map((entry) => (
                <div key={entry.id} className="border border-hairline rounded p-2 text-xs flex justify-between gap-2">
                  <span>
                    {entry.practitioner_role} · {entry.work_type} ({entry.clinical_artifact_id})
                  </span>
                  <span className="font-semibold tabular">Net {entry.net_payable_display}</span>
                </div>
              ))
            )}
            <QueuePagination
              total={gigQ.data?.total ?? 0}
              limit={PAGE_SIZE}
              offset={gigOffset}
              onPageChange={setGigOffset}
            />
          </div>
        </section>

        <section className="panel p-4 space-y-3" aria-label="B2B partner attribution ledger">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-ink">
              {isHi
                ? "2. B2B अस्पताल साझेदार लेज़र (7-दिन गेट)"
                : "2. B2B Institutional & Transport Attribution (Day-7 Gate)"}
            </h2>
            <div className="flex flex-wrap gap-1.5">
              {flaggedCount > 0 && (
                <span className="badge badge-warn tabular">Holding: {flaggedCount}</span>
              )}
              <span className="badge badge-ok tabular">Ready: {cleanReadyCount}</span>
            </div>
          </div>

          {cleanReadyCount > 0 && !confirmBulkRelease && (
            <div className="rounded-lg bg-sage-soft border border-primary/20 p-3 flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-medium text-primary">
                {cleanReadyCount} server-verified Day-7 payouts ready for 1-click release.
              </span>
              <button
                type="button"
                className="btn btn-primary min-h-[44px] text-xs whitespace-nowrap"
                onClick={() => setConfirmBulkRelease(true)}
              >
                Approve All Clean ({cleanReadyCount})
              </button>
            </div>
          )}

          {confirmBulkRelease && (
            <ConfirmActionBar
              prompt={`Release ${cleanReadyCount} server-verified Day-7 B2B partner payouts now? Incomplete or <7-day records will be skipped automatically.`}
              confirmLabel={`Confirm Bulk Release (${cleanReadyCount})`}
              busy={bulkRelease.isPending}
              onConfirm={handleBulkReleaseClean}
              onCancel={() => setConfirmBulkRelease(false)}
            />
          )}

          <form onSubmit={handleRecordPartner} className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <label className="text-sm block">
                <span className="block text-ink-muted mb-1">Attribution Channel</span>
                <select
                  className="field-input min-h-[44px]"
                  value={channel}
                  onChange={(e) => setChannel(e.target.value as AttributionChannel)}
                >
                  <option value="hospital_discharge_desk">Hospital Discharge Desk (B2B)</option>
                  <option value="transport_agency_partner">Transport Partner Agency (B2B)</option>
                  <option value="doctor_clinical_order">Doctor Clinical Order (Analytics Only)</option>
                </select>
              </label>
              <label className="text-sm block">
                <span className="block text-ink-muted mb-1">Partner Organization</span>
                <input
                  className="field-input min-h-[44px]"
                  value={partnerOrg}
                  onChange={(e) => setPartnerOrg(e.target.value)}
                  placeholder="Max Mohali Discharge Desk"
                  required
                />
              </label>
              <label className="text-sm block">
                <span className="block text-ink-muted mb-1">Partner GSTIN (15 chars, B2B)</span>
                <input
                  className="field-input min-h-[44px] tabular"
                  value={partnerGstin}
                  onChange={(e) => setPartnerGstin(e.target.value)}
                  placeholder="03AABCM1234F1Z5"
                />
              </label>
              <label className="text-sm block">
                <span className="block text-ink-muted mb-1">Month-1 Collected (INR ₹)</span>
                <input
                  type="number"
                  min={0}
                  step="1"
                  className="field-input min-h-[44px] tabular"
                  value={month1Inr}
                  onChange={(e) => setMonth1Inr(e.target.value)}
                  required
                />
              </label>
            </div>
            <label className="text-sm block">
              <span className="block text-ink-muted mb-1">Family Household ID</span>
              <input
                className="field-input min-h-[44px]"
                value={householdId}
                onChange={(e) => setHouseholdId(e.target.value)}
                placeholder="Household reference"
                required
              />
            </label>
            <button
              type="submit"
              className="btn min-h-[44px] whitespace-nowrap"
              disabled={recordPartner.isPending}
            >
              {isHi ? "एट्रिब्यूशन सहेजें" : "Save Attribution"}
            </button>
          </form>

          <div className="pt-2 border-t border-hairline space-y-2">
            <h3 className="text-xs font-semibold text-ink">
              Attributed Households ({partnerQ.data?.total ?? partnerItems.length})
            </h3>
            {partnerItems.length === 0 ? (
              <p className="text-xs text-ink-muted">No partner attributions recorded yet.</p>
            ) : null}
            {partnerItems.map((rec) => (
              <div key={rec.id} className="border border-hairline rounded p-2 text-xs space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="font-semibold text-ink">{rec.partner_org_name}</span>{" "}
                    <span className="text-ink-muted">
                      ({rec.status.replace(/_/g, " ")})
                      {typeof rec.paid_retention_days === "number"
                        ? ` · Day ${rec.paid_retention_days}`
                        : ""}
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="tabular font-medium">{rec.payout_display}</span>
                    {rec.status === "pending_day7_retention" && (
                      <button
                        type="button"
                        className="btn min-h-[44px] text-xs"
                        onClick={() => setConfirmSingleId(rec.id)}
                      >
                        Verify Day-7
                      </button>
                    )}
                  </div>
                </div>
                {confirmSingleId === rec.id && (
                  <ConfirmActionBar
                    prompt={`Release Day-7 payout (${rec.payout_display}) for ${rec.partner_org_name}? Eligibility is verified strictly on the server.`}
                    confirmLabel="Release Payout"
                    busy={evalRetention.isPending}
                    onConfirm={() => handleEvaluateDay7(rec.id)}
                    onCancel={() => setConfirmSingleId(null)}
                  />
                )}
              </div>
            ))}
            <QueuePagination
              total={partnerQ.data?.total ?? 0}
              limit={PAGE_SIZE}
              offset={partnerOffset}
              onPageChange={setPartnerOffset}
            />
          </div>
        </section>
      </div>
    </div>
  );
}
