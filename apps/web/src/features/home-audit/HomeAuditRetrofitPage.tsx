import { useState } from "react";
import type { RetrofitPackCode } from "../../api/client";
import type { ShravanTier } from "../../api/generated";
import {
  useApplyAuditRetainerCredit,
  useApproveRetrofit,
  useCompleteRetrofit,
  useCreateRetrofit,
  useDispatchRetrofit,
  useHomeAudits,
  useIssueHomeAuditShareToken,
  useRetrofits,
  useSevaSubscriptions,
  useUploadRetrofitProofPhoto,
} from "../../api/hooks";
import { ConfirmActionBar, QueuePagination } from "../../components/ConfirmActionBar";
import { useI18n } from "../../i18n/I18nProvider";

const PAGE_SIZE = 20;

const PACK_LABELS: Record<RetrofitPackCode, string> = {
  BATHROOM_FALL_PROOF: "Bathroom Fall-Proof Pack",
  WHOLE_HOME_MOBILITY_NIGHT: "Whole-Home Mobility & Night Path Pack",
  CUSTOM_OT_RETROFIT: "Custom OT-Supervised Retrofit",
};

const STATUS_LABELS: Record<string, string> = {
  QUOTED: "Quoted",
  APPROVED_PAID: "Approved & Paid",
  PARTNER_DISPATCHED: "Partner Dispatched",
  COMPLETED_VERIFIED: "Completed & Verified",
};

const PROOF_LABELS: Record<string, string> = {
  BEFORE: "Before Photo",
  AFTER: "After Photo",
  ANCHOR_BOLT_LOAD_TEST: "Anchor-Bolt Load Test",
};

const SEVERITY_LABELS: Record<string, string> = {
  RED: "High Priority",
  AMBER: "Moderate",
  GREEN: "Safe",
};

function formatTitleLabel(raw: string): string {
  return raw
    .toLowerCase()
    .split("_")
    .map((w) => (w ? w[0]!.toUpperCase() + w.slice(1) : ""))
    .join(" ");
}

const PACK_CARDS: ReadonlyArray<{
  code: RetrofitPackCode;
  title: string;
  priceRange: string;
  summary: string;
}> = [
  {
    code: "BATHROOM_FALL_PROOF",
    title: "Bathroom Fall-Proof Pack",
    priceRange: "₹9,999 to ₹14,999",
    summary:
      "Grade-304 stainless grab bars, anti-skid nano coating for wet marble floors, and ergonomic raised commode seat.",
  },
  {
    code: "WHOLE_HOME_MOBILITY_NIGHT",
    title: "Whole-Home Mobility & Night Path Pack",
    priceRange: "₹16,999 to ₹24,999",
    summary:
      "Bathroom grab bars, bedside assist rail, motion-sensor night path lighting, and beveled door-sill ramps.",
  },
  {
    code: "CUSTOM_OT_RETROFIT",
    title: "Custom OT-Supervised Retrofit",
    priceRange: "Itemized from Red & Amber hazards",
    summary:
      "Tailored bill of materials built directly from your room-by-room safety audit findings.",
  },
];

export function HomeAuditRetrofitPage() {
  const { t, locale } = useI18n();
  const isHi = locale === "hi";
  const [auditOffset, setAuditOffset] = useState(0);

  const auditsQuery = useHomeAudits(PAGE_SIZE, auditOffset);
  const retrofitsQuery = useRetrofits();
  const subsQuery = useSevaSubscriptions(50, 0);
  const createRetrofit = useCreateRetrofit();
  const approveRetrofit = useApproveRetrofit();
  const dispatchRetrofit = useDispatchRetrofit();
  const uploadProof = useUploadRetrofitProofPhoto();
  const completeRetrofit = useCompleteRetrofit();
  const issueShareToken = useIssueHomeAuditShareToken();
  const applyRetainerCredit = useApplyAuditRetainerCredit();

  const [selectedAuditId, setSelectedAuditId] = useState<string>("");
  const [selectedSubId, setSelectedSubId] = useState<string>("");
  const [selectedPlanTier, setSelectedPlanTier] = useState<ShravanTier>("gold");
  const [paymentRefInput, setPaymentRefInput] = useState<string>("");
  const [confirmApproveId, setConfirmApproveId] = useState<string | null>(null);
  const [vendorNameInput, setVendorNameInput] = useState<string>("Shravan Certified Crew");
  const [proofKind, setProofKind] = useState<"BEFORE" | "AFTER" | "ANCHOR_BOLT_LOAD_TEST">(
    "ANCHOR_BOLT_LOAD_TEST"
  );
  const [proofCaption, setProofCaption] = useState<string>("Concrete wall pull-test verified");
  const [confirmCredit, setConfirmCredit] = useState<boolean>(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [shareUrl, setShareUrl] = useState<string | null>(null);
  const [copiedLink, setCopiedLink] = useState<boolean>(false);

  const audits = auditsQuery.data?.items ?? [];
  const activeAudit = audits.find((a) => a.id === selectedAuditId) ?? audits[0] ?? null;
  const householdSubs = (subsQuery.data?.items ?? []).filter(
    (s) => !activeAudit || s.household_id === activeAudit.household_id
  );
  const effectiveSubId = selectedSubId || householdSubs[0]?.id || "";
  const retrofits = (retrofitsQuery.data?.items ?? []).filter(
    (r) => !activeAudit || r.audit_id === activeAudit.id
  );

  async function handleRequestPack(packCode: RetrofitPackCode) {
    if (!activeAudit) return;
    setFeedback(null);
    try {
      const order = await createRetrofit.mutateAsync({ auditId: activeAudit.id, packCode });
      setFeedback(`Retrofit quote ready (${order.total_inr} incl. GST).`);
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Unable to create retrofit quote.");
    }
  }

  async function handleApproveAndPay(orderId: string) {
    setFeedback(null);
    const trimmedRef = paymentRefInput.trim();
    if (!trimmedRef) {
      setFeedback("Enter a verified payment reference before approving.");
      return;
    }
    try {
      await approveRetrofit.mutateAsync({
        orderId,
        paymentRef: trimmedRef,
      });
      setConfirmApproveId(null);
      setPaymentRefInput("");
      setFeedback("Retrofit approved and paid. Partner crew dispatch is ready.");
    } catch (err) {
      setConfirmApproveId(null);
      setFeedback(err instanceof Error ? err.message : "Unable to approve retrofit order.");
    }
  }

  async function handleDispatchCrew(orderId: string) {
    setFeedback(null);
    try {
      const res = await dispatchRetrofit.mutateAsync({
        orderId,
        partnerVendorName: vendorNameInput.trim() || "Shravan Certified Crew",
      });
      setFeedback(`Partner crew dispatched: ${res.partner_vendor_name}.`);
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Unable to dispatch retrofit crew.");
    }
  }

  async function handleUploadProofFile(orderId: string, file: File | null) {
    if (!file) return;
    setFeedback(null);
    try {
      await uploadProof.mutateAsync({
        orderId,
        proofKind,
        caption: proofCaption.trim() || PROOF_LABELS[proofKind] || "Verification proof",
        file,
      });
      setFeedback(`${PROOF_LABELS[proofKind]} uploaded and stored securely.`);
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Proof photo upload failed.");
    }
  }

  async function handleCompleteRetrofit(orderId: string) {
    setFeedback(null);
    try {
      await completeRetrofit.mutateAsync(orderId);
      setFeedback("Retrofit installation verified and marked complete.");
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Unable to complete retrofit order.");
    }
  }

  async function handleShareNriReport() {
    if (!activeAudit) return;
    setFeedback(null);
    setCopiedLink(false);
    try {
      const res = await issueShareToken.mutateAsync(activeAudit.id);
      setShareUrl(`${window.location.origin}/report/${res.share_token}`);
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Unable to create family report link.");
    }
  }

  async function handleCopyShareUrl() {
    if (!shareUrl) return;
    try {
      await navigator.clipboard?.writeText(shareUrl);
    } catch {
      // Fallback when clipboard permission is unavailable in embedded views
    }
    setCopiedLink(true);
  }

  async function handleStartRetainerWithCredit() {
    if (!activeAudit || !effectiveSubId) {
      setFeedback("Enroll the household in a monthly care plan first to apply the ₹999 credit.");
      return;
    }
    setFeedback(null);
    try {
      const matchedSub = householdSubs.find((s) => s.id === effectiveSubId);
      const res = await applyRetainerCredit.mutateAsync({
        auditId: activeAudit.id,
        subscriptionId: effectiveSubId,
        planTier: matchedSub?.tier ?? selectedPlanTier,
        isCouple: matchedSub?.is_couple ?? false,
      });
      setConfirmCredit(false);
      setFeedback(
        `₹999 audit credit applied once. Month-1 net care plan fee: ${res.net_month1_inr}.`
      );
    } catch (err) {
      setConfirmCredit(false);
      setFeedback(err instanceof Error ? err.message : "Unable to apply ₹999 retainer credit.");
    }
  }

  return (
    <div className="space-y-6">
      <section className="panel p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold text-ink">{t("homeAuditHeading")}</h1>
            <p className="text-sm text-ink-muted mt-1 max-w-2xl">{t("homeAuditSubtitle")}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="badge tabular">
              {isHi ? "कुल ऑडिट" : "Total Audits"}: {auditsQuery.data?.total ?? audits.length}
            </span>
            {activeAudit && (
              <button
                type="button"
                className="btn-secondary min-h-[44px]"
                onClick={() => void handleShareNriReport()}
                disabled={issueShareToken.isPending}
              >
                {isHi ? "7-दिन NRI रिपोर्ट साझा करें" : "Share 7-Day NRI Report"}
              </button>
            )}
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
        {shareUrl && (
          <div className="mt-3 rounded-lg bg-surface-1 border border-hairline px-4 py-3 flex flex-wrap items-center justify-between gap-3">
            <div className="text-xs text-ink-muted min-w-0">
              <p className="font-medium text-ink">Shareable family link ready (valid for 7 days)</p>
              <a href={shareUrl} className="truncate mt-0.5 text-primary underline block">
                {shareUrl}
              </a>
            </div>
            <button
              type="button"
              className="btn-secondary min-h-[44px] whitespace-nowrap"
              onClick={() => void handleCopyShareUrl()}
            >
              {copiedLink ? "Copied!" : "Copy Shareable Link"}
            </button>
          </div>
        )}
      </section>

      {audits.length > 1 && (
        <div className="space-y-2">
          <div className="flex flex-wrap gap-2">
            {audits.map((a) => (
              <button
                key={a.id}
                type="button"
                onClick={() => setSelectedAuditId(a.id)}
                className={
                  activeAudit?.id === a.id
                    ? "btn-primary min-h-[44px] text-xs"
                    : "btn-secondary min-h-[44px] text-xs"
                }
              >
                Score {a.safety_score}/100 (
                {a.steadi_risk_band === "HIGH_FALL_RISK" ? "High Fall Risk" : "Low Fall Risk"})
              </button>
            ))}
          </div>
          <QueuePagination
            total={auditsQuery.data?.total ?? 0}
            limit={PAGE_SIZE}
            offset={auditOffset}
            onPageChange={setAuditOffset}
          />
        </div>
      )}

      {!activeAudit ? (
        <section className="panel p-6">
          <h2 className="text-base font-semibold text-ink">No completed home safety audits yet</h2>
          <p className="text-sm text-ink-muted mt-1">
            Once an occupational therapist or care coordinator completes a ₹999 senior home safety
            audit, the 0 to 100 Safety Score, room hazard cards, and turnkey retrofit packs appear
            here.
          </p>
        </section>
      ) : (
        <>
          <section className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="panel p-5">
              <p className="text-xs font-medium text-ink-muted">Home Safety Score</p>
              <p className="text-4xl font-semibold text-primary mt-2" aria-label="Home safety score">
                {activeAudit.safety_score}
                <span className="text-base font-normal text-ink-muted"> / 100</span>
              </p>
              <div className="w-full h-2.5 bg-hairline rounded-full mt-3 overflow-hidden">
                <div
                  className="h-full bg-primary rounded-full"
                  style={{ width: `${activeAudit.safety_score}%` }}
                />
              </div>
              <p className="text-xs text-ink-muted mt-2">
                {activeAudit.red_hazard_count} Red hazards, {activeAudit.amber_hazard_count} Amber
                hazards, {activeAudit.green_domain_count} Green zones
              </p>
            </div>

            <div className="panel p-5">
              <p className="text-xs font-medium text-ink-muted">Clinical Fall-Risk Screen</p>
              <p className="text-2xl font-semibold text-ink mt-2">
                Score {activeAudit.steadi_score} / 14
              </p>
              <span
                className={
                  activeAudit.steadi_risk_band === "HIGH_FALL_RISK"
                    ? "inline-block mt-3 px-2.5 py-1 rounded-full text-xs font-semibold bg-alert-soft text-alert"
                    : "inline-block mt-3 px-2.5 py-1 rounded-full text-xs font-semibold bg-sage-soft text-primary"
                }
              >
                {activeAudit.steadi_risk_band === "HIGH_FALL_RISK"
                  ? "High Fall Risk"
                  : "Low Fall Risk"}
              </span>
              <p className="text-xs text-ink-muted mt-2">
                Based on the 12-item clinical Stay Independent mobility screen.
              </p>
            </div>

            <div className="panel p-5 flex flex-col justify-between gap-3">
              <div>
                <p className="text-xs font-medium text-ink-muted">Month-1 Retainer Auto-Credit</p>
                <p className="text-lg font-semibold text-ink mt-1">
                  {activeAudit.retainer_credit_applied
                    ? "₹999 Credit Applied"
                    : "₹999 Credit Available (30 Days)"}
                </p>
                <p className="text-xs text-ink-muted mt-1">
                  100% of your {activeAudit.audit_fee_inr} audit fee deducts automatically from
                  Month 1 of your active ShravnCare plan.
                </p>
              </div>
              {!activeAudit.retainer_credit_applied && (
                <div className="space-y-2">
                  {householdSubs.length > 0 ? (
                    <select
                      aria-label="Select family care plan"
                      className="field-input min-h-[44px] text-xs"
                      value={effectiveSubId}
                      onChange={(e) => setSelectedSubId(e.target.value)}
                    >
                      {householdSubs.map((s) => (
                        <option key={s.id} value={s.id}>
                          {formatTitleLabel(s.tier)} ({s.billed_amount_display})
                        </option>
                      ))}
                    </select>
                  ) : (
                    <select
                      aria-label="Plan tier for credit"
                      className="field-input min-h-[44px] text-xs"
                      value={selectedPlanTier}
                      onChange={(e) => setSelectedPlanTier(e.target.value as ShravanTier)}
                    >
                      <option value="essential">Essential Care</option>
                      <option value="gold">Gold Family Care</option>
                      <option value="platinum">Platinum Senior Shield</option>
                    </select>
                  )}
                  {confirmCredit ? (
                    <ConfirmActionBar
                      prompt="Apply the one-time ₹999 audit credit to this family subscription?"
                      confirmLabel="Apply ₹999 Credit"
                      busy={applyRetainerCredit.isPending}
                      onConfirm={handleStartRetainerWithCredit}
                      onCancel={() => setConfirmCredit(false)}
                    />
                  ) : (
                    <button
                      type="button"
                      className="btn-primary min-h-[44px] w-full"
                      disabled={applyRetainerCredit.isPending || !effectiveSubId}
                      onClick={() => setConfirmCredit(true)}
                    >
                      {effectiveSubId
                        ? "Apply ₹999 Credit to Plan"
                        : "Enroll Family Plan First"}
                    </button>
                  )}
                </div>
              )}
              {activeAudit.retainer_credit_applied && (
                <button
                  type="button"
                  className="btn-primary min-h-[44px] w-full whitespace-nowrap"
                  disabled
                >
                  ₹999 Credit Applied
                </button>
              )}
            </div>
          </section>

          <section className="panel p-6">
            <h2 className="text-lg font-semibold text-ink">Room-by-Room Hazard Cards</h2>
            <p className="text-xs text-ink-muted mt-1">
              Red items require immediate intervention. Grab bars and rails require concrete wall
              anchor-bolt load verification.
            </p>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mt-4">
              {activeAudit.hazards.map((hz) => (
                <article key={hz.id} className="rounded-lg border border-hairline p-4 bg-surface-1">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="font-semibold text-sm text-ink">{hz.room_label}</h3>
                    <span
                      className={
                        hz.severity === "RED"
                          ? "px-2 py-0.5 rounded-full text-xs font-semibold bg-alert-soft text-alert"
                          : hz.severity === "AMBER"
                            ? "px-2 py-0.5 rounded-full text-xs font-semibold bg-amber-100 text-amber-900"
                            : "px-2 py-0.5 rounded-full text-xs font-semibold bg-sage-soft text-primary"
                      }
                    >
                      {SEVERITY_LABELS[hz.severity] ?? formatTitleLabel(hz.severity)}
                    </span>
                  </div>
                  <p className="text-sm text-ink mt-2">{hz.summary}</p>
                  <p className="text-xs text-ink-muted mt-1">
                    Recommended fix: {hz.recommended_fix}
                  </p>
                  <div className="mt-2 flex items-center justify-between text-xs text-ink-muted">
                    <span>Est. fix: {hz.estimated_cost_inr}</span>
                    {hz.requires_wall_anchor && (
                      <span className="font-medium text-primary">
                        Solid-wall anchor test required
                      </span>
                    )}
                  </div>
                </article>
              ))}
            </div>
            {activeAudit.photos.length > 0 && (
              <div className="mt-5 pt-4 border-t border-hairline">
                <h3 className="text-sm font-semibold text-ink">
                  Private Hazard Photos ({activeAudit.photos.length})
                </h3>
                <div className="mt-2 grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
                  {activeAudit.photos.map((p) => (
                    <figure
                      key={p.id}
                      className="rounded border border-hairline p-2 bg-canvas text-xs"
                    >
                      {p.presigned_url && (
                        <img
                          src={p.presigned_url}
                          alt={p.label}
                          width={400}
                          height={240}
                          className="w-full h-32 object-cover rounded mb-2"
                        />
                      )}
                      <figcaption className="text-ink-muted">
                        <span className="font-medium text-ink">{p.label}</span> (
                        {formatTitleLabel(p.domain)})
                      </figcaption>
                    </figure>
                  ))}
                </div>
              </div>
            )}
          </section>

          <section className="panel p-6">
            <h2 className="text-lg font-semibold text-ink">Turnkey Retrofit Packs</h2>
            <p className="text-xs text-ink-muted mt-1">
              Approve a standardized safety pack with verified payment. Every grab bar and rail
              installation requires Before, After, and Anchor-Bolt Load-Test photo verification
              before completion.
            </p>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mt-4">
              {PACK_CARDS.map((pack) => (
                <div
                  key={pack.code}
                  className="rounded-lg border border-hairline p-4 flex flex-col justify-between bg-surface-1"
                >
                  <div>
                    <h3 className="font-semibold text-sm text-ink">{pack.title}</h3>
                    <p className="text-sm font-semibold text-primary mt-1">{pack.priceRange}</p>
                    <p className="text-xs text-ink-muted mt-2">{pack.summary}</p>
                  </div>
                  <button
                    type="button"
                    className="btn-secondary min-h-[44px] mt-4 w-full text-xs"
                    disabled={createRetrofit.isPending}
                    onClick={() => void handleRequestPack(pack.code)}
                  >
                    Generate Quote
                  </button>
                </div>
              ))}
            </div>

            {retrofits.length > 0 && (
              <div className="mt-6 space-y-4">
                <h3 className="text-sm font-semibold text-ink">Active Retrofit Orders</h3>
                {retrofits.map((ord) => (
                  <div
                    key={ord.id}
                    className="rounded-lg border border-hairline p-4 bg-canvas space-y-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <p className="font-semibold text-sm text-ink">
                          {PACK_LABELS[ord.pack_code] ?? formatTitleLabel(ord.pack_code)} (
                          {ord.total_inr} incl. GST)
                        </p>
                        <p className="text-xs text-ink-muted mt-0.5">
                          Status: {STATUS_LABELS[ord.status] ?? formatTitleLabel(ord.status)}
                          {ord.partner_vendor_name
                            ? ` | Partner: ${ord.partner_vendor_name}`
                            : ""}
                        </p>
                      </div>
                    </div>

                    {ord.status === "QUOTED" && (
                      <div className="space-y-2">
                        <div className="flex flex-col sm:flex-row gap-2">
                          <input
                            type="text"
                            aria-label="Verified payment reference"
                            placeholder="Verified payment ref (e.g. pay_Q8x912345)"
                            className="field-input min-h-[44px] flex-1 text-xs"
                            value={paymentRefInput}
                            onChange={(e) => setPaymentRefInput(e.target.value)}
                          />
                          <button
                            type="button"
                            className="btn-primary min-h-[44px] text-xs whitespace-nowrap"
                            disabled={!paymentRefInput.trim() || approveRetrofit.isPending}
                            onClick={() => setConfirmApproveId(ord.id)}
                          >
                            Approve &amp; Pay
                          </button>
                        </div>
                        {!paymentRefInput.trim() && (
                          <p className="text-xs text-ink-muted">
                            Enter a verified payment reference to enable approval.
                          </p>
                        )}
                        {confirmApproveId === ord.id && (
                          <ConfirmActionBar
                            prompt={`Approve ${PACK_LABELS[ord.pack_code]} (${ord.total_inr}) with verified payment reference ${paymentRefInput}?`}
                            confirmLabel="Confirm Approval"
                            busy={approveRetrofit.isPending}
                            onConfirm={() => handleApproveAndPay(ord.id)}
                            onCancel={() => setConfirmApproveId(null)}
                          />
                        )}
                      </div>
                    )}

                    {ord.status === "APPROVED_PAID" && (
                      <div className="flex flex-col sm:flex-row gap-2">
                        <input
                          type="text"
                          aria-label="Installation partner crew name"
                          className="field-input min-h-[44px] flex-1 text-xs"
                          value={vendorNameInput}
                          onChange={(e) => setVendorNameInput(e.target.value)}
                          placeholder="Partner installation team"
                        />
                        <button
                          type="button"
                          className="btn-primary min-h-[44px] text-xs whitespace-nowrap"
                          disabled={dispatchRetrofit.isPending}
                          onClick={() => void handleDispatchCrew(ord.id)}
                        >
                          Dispatch Crew
                        </button>
                      </div>
                    )}

                    {ord.status === "PARTNER_DISPATCHED" && (
                      <div className="space-y-2 pt-2 border-t border-hairline">
                        <p className="text-xs font-semibold text-ink">
                          Upload Verification Proof Photos &amp; Complete Installation
                        </p>
                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                          <select
                            aria-label="Proof photo type"
                            className="field-input min-h-[44px] text-xs"
                            value={proofKind}
                            onChange={(e) =>
                              setProofKind(
                                e.target.value as "BEFORE" | "AFTER" | "ANCHOR_BOLT_LOAD_TEST"
                              )
                            }
                          >
                            <option value="BEFORE">Before Photo</option>
                            <option value="ANCHOR_BOLT_LOAD_TEST">Anchor-Bolt Load Test</option>
                            <option value="AFTER">After Photo</option>
                          </select>
                          <input
                            type="text"
                            aria-label="Proof photo caption"
                            className="field-input min-h-[44px] text-xs"
                            value={proofCaption}
                            onChange={(e) => setProofCaption(e.target.value)}
                            placeholder="Photo caption"
                          />
                          <input
                            type="file"
                            accept="image/*"
                            aria-label="Upload proof image"
                            className="field-input min-h-[44px] text-xs"
                            onChange={(e) =>
                              void handleUploadProofFile(ord.id, e.target.files?.[0] ?? null)
                            }
                          />
                        </div>
                        <button
                          type="button"
                          className="btn-primary min-h-[44px] text-xs whitespace-nowrap"
                          disabled={completeRetrofit.isPending}
                          onClick={() => void handleCompleteRetrofit(ord.id)}
                        >
                          Complete Retrofit
                        </button>
                      </div>
                    )}

                    {ord.proof_photos.length > 0 && (
                      <div className="mt-3 pt-3 border-t border-hairline">
                        <p className="text-xs font-semibold text-ink">
                          Verification Proof Gallery ({ord.proof_photos.length} photos)
                        </p>
                        <div className="mt-2 grid grid-cols-1 sm:grid-cols-3 gap-2">
                          {ord.proof_photos.map((pf) => (
                            <figure
                              key={pf.id}
                              className="rounded border border-hairline p-2 bg-surface-1 text-xs"
                            >
                              {pf.presigned_url && (
                                <img
                                  src={pf.presigned_url}
                                  alt={pf.caption}
                                  width={400}
                                  height={240}
                                  className="w-full h-28 object-cover rounded mb-1.5"
                                />
                              )}
                              <figcaption className="text-primary font-medium">
                                {PROOF_LABELS[pf.proof_kind] ?? formatTitleLabel(pf.proof_kind)}:{" "}
                                {pf.caption}
                              </figcaption>
                            </figure>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
