import { useState, type FormEvent } from "react";
import { apiClient, ApiError } from "../../api/client";
import {
  useCreatePrivacyDataRequest,
  usePrivacyConsents,
  usePrivacyDataRequests,
  useRevokePrivacyConsent,
  useSevaSubscriptions,
  useUpdateSevaSubscriptionStatus,
} from "../../api/hooks";
import { ConfirmActionBar } from "../../components/ConfirmActionBar";
import { useI18n } from "../../i18n/I18nProvider";
import { useAuth } from "../auth/AuthProvider";

export function PrivacyCenterPage() {
  const { t, locale } = useI18n();
  const isHi = locale === "hi";
  const { session } = useAuth();

  const subsQ = useSevaSubscriptions(50, 0);
  const updateSubStatus = useUpdateSevaSubscriptionStatus();
  const dataReqsQ = usePrivacyDataRequests();
  const consentsQ = usePrivacyConsents();
  const createDataReq = useCreatePrivacyDataRequest();
  const revokeConsent = useRevokePrivacyConsent();

  const [pendingSubAction, setPendingSubAction] = useState<{
    id: string;
    nextStatus: "paused" | "cancelled" | "active";
  } | null>(null);
  const [reqKind, setReqKind] = useState<"access" | "correction" | "deletion">("access");
  const [reqReason, setReqReason] = useState("Requesting copy of my personal records");
  const [confirmRevokeWhatsapp, setConfirmRevokeWhatsapp] = useState(false);
  const [banner, setBanner] = useState<{ tone: "ok" | "error"; text: string } | null>(null);

  async function handleConfirmSubAction() {
    if (!pendingSubAction) return;
    setBanner(null);
    try {
      const res = await updateSubStatus.mutateAsync({
        subscriptionId: pendingSubAction.id,
        status: pendingSubAction.nextStatus,
        reason: `Self-service ${pendingSubAction.nextStatus} from billing center`,
      });
      setPendingSubAction(null);
      setBanner({
        tone: "ok",
        text: `Subscription updated to ${res.status}. No surprise renewals will occur while paused or cancelled.`,
      });
    } catch (err) {
      setPendingSubAction(null);
      setBanner({
        tone: "error",
        text: err instanceof ApiError ? err.detail : "Unable to update subscription status.",
      });
    }
  }

  async function handleDownloadGstReceipt() {
    if (!session?.tenantId) return;
    setBanner(null);
    try {
      const csv = await apiClient.downloadStatementCsv(session.tenantId);
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `shravan-gst-receipt-${session.tenantId}.csv`;
      a.click();
      URL.revokeObjectURL(url);
      setBanner({ tone: "ok", text: "GST billing receipt statement downloaded." });
    } catch (err) {
      setBanner({
        tone: "error",
        text: err instanceof ApiError ? err.detail : "Unable to download GST receipt.",
      });
    }
  }

  async function handleCreateDataRequest(e: FormEvent) {
    e.preventDefault();
    setBanner(null);
    const trimmedReason = reqReason.trim();
    if (trimmedReason.length < 3) {
      setBanner({
        tone: "error",
        text: "Please enter a brief reason (at least 3 characters) for your DPDP request.",
      });
      return;
    }
    try {
      const res = await createDataReq.mutateAsync({
        kind: reqKind,
        reason: trimmedReason,
      });
      setReqReason("");
      setBanner({
        tone: "ok",
        text: `DPDP ${res.kind} request logged (Ref: ${res.id}). Resolution SLA is within 90 days.`,
      });
    } catch (err) {
      setBanner({
        tone: "error",
        text: err instanceof ApiError ? err.detail : "Unable to submit privacy request.",
      });
    }
  }

  async function handleRevokeWhatsapp() {
    setBanner(null);
    try {
      await revokeConsent.mutateAsync("whatsapp_reports");
      setConfirmRevokeWhatsapp(false);
      setBanner({
        tone: "ok",
        text: "Optional WhatsApp vitals summary consent revoked. Emergency safety notifications remain unaffected.",
      });
    } catch (err) {
      setConfirmRevokeWhatsapp(false);
      setBanner({
        tone: "error",
        text: err instanceof ApiError ? err.detail : "Unable to revoke consent.",
      });
    }
  }

  return (
    <div className="space-y-6">
      <section className="panel p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold text-ink">{t("privacyHeading")}</h1>
            <p className="text-sm text-ink-muted mt-1 max-w-2xl">{t("privacySubtitle")}</p>
          </div>
          {session?.tenantId && (
            <button
              type="button"
              className="btn min-h-[44px] text-xs whitespace-nowrap"
              onClick={() => void handleDownloadGstReceipt()}
            >
              {isHi ? "GST रसीद डाउनलोड करें" : "Download GST Receipt"}
            </button>
          )}
        </div>

        {banner && (
          <div
            role={banner.tone === "error" ? "alert" : "status"}
            className={`mt-4 badge whitespace-normal ${banner.tone === "error" ? "badge-als" : "badge-ok"}`}
          >
            {banner.text}
          </div>
        )}
      </section>

      <section className="panel p-6 space-y-4" aria-label="Self-service subscription management">
        <h2 className="text-lg font-semibold text-ink">
          {isHi ? "मासिक देखभाल सदस्यता प्रबंधन" : "Active Care Plan & Self-Service Controls"}
        </h2>
        {(subsQ.data?.items.length ?? 0) === 0 ? (
          <p className="text-sm text-ink-muted">
            No active family care subscriptions found on this account yet.
          </p>
        ) : (
          <div className="space-y-3">
            {(subsQ.data?.items ?? []).map((sub) => (
              <div
                key={sub.id}
                className="rounded-lg border border-hairline bg-surface-1 p-4 space-y-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <p className="font-semibold text-sm text-ink">
                      {sub.tier.toUpperCase()} ({sub.billing_cycle}) · {sub.billed_amount_display}
                    </p>
                    <p className="text-xs text-ink-muted mt-0.5">
                      Status: {sub.status} | Remaining visits: {sub.remaining_visits}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {sub.status === "active" && (
                      <button
                        type="button"
                        className="btn min-h-[44px] text-xs"
                        onClick={() => setPendingSubAction({ id: sub.id, nextStatus: "paused" })}
                      >
                        Pause Plan
                      </button>
                    )}
                    {sub.status === "paused" && (
                      <button
                        type="button"
                        className="btn btn-primary min-h-[44px] text-xs"
                        onClick={() => setPendingSubAction({ id: sub.id, nextStatus: "active" })}
                      >
                        Resume Plan
                      </button>
                    )}
                    {sub.status !== "cancelled" && (
                      <button
                        type="button"
                        className="btn min-h-[44px] text-xs"
                        onClick={() => setPendingSubAction({ id: sub.id, nextStatus: "cancelled" })}
                      >
                        Cancel Plan
                      </button>
                    )}
                  </div>
                </div>

                {pendingSubAction?.id === sub.id && (
                  <ConfirmActionBar
                    prompt={`Set this ${sub.tier} care plan to ${pendingSubAction.nextStatus}? Existing paid visit credits remain valid through the current cycle.`}
                    confirmLabel={`Confirm ${pendingSubAction.nextStatus}`}
                    busy={updateSubStatus.isPending}
                    onConfirm={handleConfirmSubAction}
                    onCancel={() => setPendingSubAction(null)}
                  />
                )}
              </div>
            ))}
          </div>
        )}
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <section className="panel p-6 space-y-4" aria-label="DPDP data rights requests">
          <h2 className="text-lg font-semibold text-ink">
            {isHi ? "DPDP डेटा निर्यात और विलोपन अनुरोध" : "DPDP Act 2023 Data Export & Erasure"}
          </h2>
          <form onSubmit={handleCreateDataRequest} className="space-y-3">
            <label className="text-sm block">
              <span className="block text-ink-muted mb-1">Request Type</span>
              <select
                className="field-input min-h-[44px]"
                value={reqKind}
                onChange={(e) =>
                  setReqKind(e.target.value as "access" | "correction" | "deletion")
                }
              >
                <option value="access">Access &amp; Export My Stored Records</option>
                <option value="correction">Correct Personal Details</option>
                <option value="deletion">Erase Non-Statutory Personal Data</option>
              </select>
            </label>
            <label className="text-sm block">
              <span className="block text-ink-muted mb-1">Reason for Request (required)</span>
              <input
                className="field-input min-h-[44px]"
                value={reqReason}
                onChange={(e) => setReqReason(e.target.value)}
                placeholder="Describe your request for our Grievance Officer"
                minLength={3}
                required
              />
            </label>
            <button
              type="submit"
              className="btn btn-primary min-h-[44px]"
              disabled={createDataReq.isPending}
            >
              Submit DPDP Request
            </button>
          </form>

          <div className="pt-3 border-t border-hairline space-y-2">
            <h3 className="text-xs font-semibold text-ink">
              Submitted Requests ({dataReqsQ.data?.items.length ?? 0})
            </h3>
            {(dataReqsQ.data?.items ?? []).map((req) => (
              <div
                key={req.id}
                className="rounded border border-hairline p-2.5 text-xs flex justify-between gap-2 bg-surface-1"
              >
                <span>
                  <strong>{req.kind.toUpperCase()}</strong> · {req.status}
                </span>
                <span className="text-ink-muted tabular">
                  {new Date(req.created_at).toLocaleDateString("en-IN")}
                </span>
              </div>
            ))}
          </div>
        </section>

        <section className="panel p-6 space-y-4" aria-label="Consent preferences">
          <h2 className="text-lg font-semibold text-ink">
            {isHi ? "सहमति प्रबंधन" : "Consent Preferences & Withdrawal"}
          </h2>
          <p className="text-sm text-ink-muted">
            You may withdraw optional WhatsApp vitals summary consent at any time. Statutory GST
            invoices and clinical safety logs remain retained only as required by Indian law.
          </p>
          {confirmRevokeWhatsapp ? (
            <ConfirmActionBar
              prompt="Revoke optional WhatsApp vitals summary consent for this account?"
              confirmLabel="Revoke WhatsApp Consent"
              busy={revokeConsent.isPending}
              onConfirm={handleRevokeWhatsapp}
              onCancel={() => setConfirmRevokeWhatsapp(false)}
            />
          ) : (
            <div className="space-y-1.5">
              <button
                type="button"
                className="btn btn-danger min-h-[44px] whitespace-nowrap"
                onClick={() => setConfirmRevokeWhatsapp(true)}
              >
                Revoke WhatsApp Consent
              </button>
              <p className="text-xs text-ink-muted">
                Requires confirmation before revoking optional family vitals messages.
              </p>
            </div>
          )}

          <div className="pt-3 border-t border-hairline space-y-2">
            <h3 className="text-xs font-semibold text-ink">
              Recorded Consent Receipts ({consentsQ.data?.items.length ?? 0})
            </h3>
            {(consentsQ.data?.items.length ?? 0) === 0 ? (
              <p className="text-xs text-ink-muted">
                Timestamped policy-versioned consent receipts appear here as you grant or withdraw
                consent.
              </p>
            ) : (
              (consentsQ.data?.items ?? []).map((receipt) => (
                <div
                  key={receipt.id}
                  className="rounded border border-hairline p-2.5 text-xs flex flex-wrap justify-between gap-2 bg-surface-1"
                >
                  <span>
                    <strong>{receipt.purpose.replace(/_/g, " ")}</strong> ({receipt.action}) | Policy{" "}
                    <span className="tabular">{receipt.policy_version}</span>
                  </span>
                  <span className="text-ink-muted tabular">
                    {new Date(receipt.recorded_at).toLocaleString("en-IN")}
                  </span>
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
