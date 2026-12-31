import { useState, type FormEvent } from "react";
import { apiClient, ApiError } from "../../api/client";
import type { InstitutionPricingMode } from "../../api/generated";
import {
  useAddBeneficiary,
  useBeneficiaries,
  useBulkImportBeneficiaries,
  useCareOpsSummary,
  useDeleteBeneficiary,
  useOrgGroupRollup,
  usePricingMode,
  useSetPricingMode,
} from "../../api/hooks";
import { ConfirmActionBar } from "../../components/ConfirmActionBar";
import { useI18n } from "../../i18n/I18nProvider";
import { useAuth } from "../auth/AuthProvider";

const PRICING_MODE_LABELS: Record<InstitutionPricingMode, string> = {
  govt_mandated_all: "Standard Schedule",
  free_all: "Institution-Sponsored Free Care",
  subcommunity_free_public_paid: "Sponsored for Members, Standard for Public",
};

export function InstitutionConsolePage() {
  const { t } = useI18n();
  const { session, hasAnyRole } = useAuth();
  const canViewGroupRollup = hasAnyRole(["hospital_group_admin", "master_admin"]);
  const [groupIdInput, setGroupIdInput] = useState("");
  const groupRollupQ = useOrgGroupRollup(canViewGroupRollup ? groupIdInput : null);
  const ops = useCareOpsSummary(session?.tenantId ?? null);
  const pricingModeQ = usePricingMode(session?.tenantId ?? null);
  const setPricingMode = useSetPricingMode();
  const beneficiariesQ = useBeneficiaries(session?.tenantId ?? null);
  const addBeneficiary = useAddBeneficiary();
  const bulkImport = useBulkImportBeneficiaries();
  const deleteBeneficiary = useDeleteBeneficiary();

  const [selectedMode, setSelectedMode] = useState<InstitutionPricingMode>("govt_mandated_all");
  const [modeConfirmed, setModeConfirmed] = useState(false);
  const [benPhone, setBenPhone] = useState("+91");
  const [benMemberId, setBenMemberId] = useState("");
  const [benLabel, setBenLabel] = useState("");
  const [bulkCsv, setBulkCsv] = useState("phone,member_id,label\n9876500001,EMP-01,Staff");
  const [confirmRemoveId, setConfirmRemoveId] = useState<string | null>(null);
  const [banner, setBanner] = useState<{ tone: "ok" | "error"; text: string } | null>(null);

  async function handleSavePricingMode(e: FormEvent) {
    e.preventDefault();
    if (!session?.tenantId || !modeConfirmed) return;
    setBanner(null);
    try {
      const res = await setPricingMode.mutateAsync({
        tenantId: session.tenantId,
        pricingMode: selectedMode,
      });
      setModeConfirmed(false);
      setBanner({ tone: "ok", text: `Institutional pricing mode updated to ${res.pricing_mode}.` });
    } catch (err) {
      setBanner({
        tone: "error",
        text: err instanceof ApiError ? err.detail : "Could not update pricing mode.",
      });
    }
  }

  async function handleAddBeneficiary(e: FormEvent) {
    e.preventDefault();
    if (!session?.tenantId) return;
    setBanner(null);
    try {
      await addBeneficiary.mutateAsync({
        tenantId: session.tenantId,
        body: {
          phone: benPhone.trim(),
          member_id: benMemberId.trim() || null,
          label: benLabel.trim() || null,
        },
      });
      setBenPhone("+91");
      setBenMemberId("");
      setBenLabel("");
      setBanner({ tone: "ok", text: "Sponsored beneficiary added." });
    } catch (err) {
      setBanner({
        tone: "error",
        text: err instanceof ApiError ? err.detail : "Failed to add beneficiary.",
      });
    }
  }

  async function handleBulkCsv(e: FormEvent) {
    e.preventDefault();
    if (!session?.tenantId) return;
    setBanner(null);
    try {
      const res = await bulkImport.mutateAsync({ tenantId: session.tenantId, csvText: bulkCsv });
      setBanner({
        tone: "ok",
        text: `Bulk CSV import complete: ${res.imported_count} imported, ${res.skipped_count} skipped.`,
      });
    } catch (err) {
      setBanner({
        tone: "error",
        text: err instanceof ApiError ? err.detail : "Bulk CSV import failed.",
      });
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold text-ink">{t("institutionHeading")}</h1>
        {session?.tenantId ? (
          <button
            type="button"
            className="btn text-sm whitespace-nowrap"
            onClick={async () => {
              if (!session.tenantId) return;
              try {
                const csv = await apiClient.downloadStatementCsv(session.tenantId);
                const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
                const url = URL.createObjectURL(blob);
                const a = document.createElement("a");
                a.href = url;
                a.download = `shravan-statement-${session.tenantId}.csv`;
                a.click();
                URL.revokeObjectURL(url);
              } catch (err) {
                setBanner({
                  tone: "error",
                  text: err instanceof ApiError ? err.detail : "CSV export failed.",
                });
              }
            }}
          >
            Export Ledger CSV
          </button>
        ) : null}
      </div>

      {banner ? (
        <div
          role={banner.tone === "error" ? "alert" : "status"}
          aria-live="polite"
          className={`badge whitespace-normal ${banner.tone === "error" ? "badge-als" : "badge-ok"}`}
        >
          {banner.text}
        </div>
      ) : null}

      <section className="panel p-5" aria-label="Hospital care operations summary">
        <h2 className="text-base font-semibold text-ink mb-3">Home-Care Operations Summary</h2>
        {ops.isError ? (
          <div className="flex flex-col gap-2" role="alert">
            <span className="badge badge-als">Unable to load care summary</span>
            <button type="button" className="btn w-fit" onClick={() => void ops.refetch()}>
              {t("retryAction")}
            </button>
          </div>
        ) : (
          <dl className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-sm">
            <div className="p-3 bg-surface-2 border border-hairline rounded">
              <dt className="text-xs text-ink-muted">Active Clinicians</dt>
              <dd className="text-lg font-semibold tabular">
                {ops.isLoading ? "..." : ops.data?.active_practitioners ?? "--"}
              </dd>
            </div>
            <div className="p-3 bg-surface-2 border border-hairline rounded">
              <dt className="text-xs text-ink-muted">Active Care Plans</dt>
              <dd className="text-lg font-semibold tabular">
                {ops.isLoading ? "..." : ops.data?.active_subscriptions ?? "--"}
              </dd>
            </div>
            <div className="p-3 bg-surface-2 border border-hairline rounded">
              <dt className="text-xs text-ink-muted">Completed Home Visits</dt>
              <dd className="text-lg font-semibold tabular">
                {ops.isLoading ? "..." : ops.data?.completed_visits ?? "--"}
              </dd>
            </div>
            <div className="p-3 bg-surface-2 border border-hairline rounded">
              <dt className="text-xs text-ink-muted">Emergency Escalations</dt>
              <dd className="text-lg font-semibold tabular">
                {ops.isLoading ? "..." : ops.data?.emergency_escalations ?? "--"}
              </dd>
            </div>
          </dl>
        )}
      </section>

      <section className="panel p-5 flex flex-col gap-4" aria-label="Institutional pricing policy">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-ink">Institutional Care Sponsorship Policy</h2>
          <span className="badge badge-ok tabular">
            Active:{" "}
            {PRICING_MODE_LABELS[pricingModeQ.data?.pricing_mode ?? "govt_mandated_all"] ??
              "Standard Schedule"}
          </span>
        </div>
        <form onSubmit={handleSavePricingMode} className="flex flex-col gap-3 max-w-2xl">
          <select
            aria-label="Institutional pricing mode"
            className="field-input"
            value={selectedMode}
            onChange={(e) => setSelectedMode(e.target.value as InstitutionPricingMode)}
          >
            <option value="govt_mandated_all">Standard Schedule</option>
            <option value="free_all">Institution-Sponsored Free Care</option>
            <option value="subcommunity_free_public_paid">
              Sponsored for Members, Standard for Public
            </option>
          </select>
          <label className="flex items-start gap-2 text-sm text-ink cursor-pointer">
            <input
              type="checkbox"
              className="mt-1 h-4 w-4"
              checked={modeConfirmed}
              onChange={(e) => setModeConfirmed(e.target.checked)}
            />
            <span>Confirm sponsorship policy change (recorded in your organization activity log).</span>
          </label>
          <div>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={!modeConfirmed || setPricingMode.isPending}
            >
              Save Policy
            </button>
          </div>
        </form>
      </section>

      <section className="panel grid grid-cols-1 lg:grid-cols-2" aria-label="Sponsored beneficiary directory">
        <div className="p-5 border-b lg:border-b-0 lg:border-r border-hairline flex flex-col gap-3">
          <h2 className="text-base font-semibold text-ink">
            Sponsored Beneficiary Directory ({beneficiariesQ.data?.total ?? 0})
          </h2>
          <form onSubmit={handleAddBeneficiary} className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <input
              aria-label="Beneficiary phone"
              className="field-input tabular"
              placeholder="+919876543210"
              value={benPhone}
              onChange={(e) => setBenPhone(e.target.value)}
              required
            />
            <input
              aria-label="Member ID"
              className="field-input"
              placeholder="Member ID"
              value={benMemberId}
              onChange={(e) => setBenMemberId(e.target.value)}
            />
            <input
              aria-label="Label"
              className="field-input"
              placeholder="Senior / Staff"
              value={benLabel}
              onChange={(e) => setBenLabel(e.target.value)}
            />
            <button type="submit" className="btn btn-primary sm:col-span-3">
              Add Beneficiary
            </button>
          </form>
          <div className="flex flex-col gap-1.5 text-sm">
            {beneficiariesQ.data?.items.map((b) => (
              <div
                key={b.id}
                className="flex flex-col gap-2 p-2 bg-surface-2 border border-hairline rounded"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="tabular">
                    {b.phone} {b.label ? `· ${b.label}` : ""}
                  </span>
                  <button
                    type="button"
                    className="btn min-h-[44px] text-xs"
                    onClick={() => setConfirmRemoveId(b.id)}
                  >
                    Remove
                  </button>
                </div>
                {confirmRemoveId === b.id && (
                  <ConfirmActionBar
                    prompt={`Remove ${b.phone} from sponsored beneficiaries?`}
                    confirmLabel="Confirm Removal"
                    busy={deleteBeneficiary.isPending}
                    onConfirm={async () => {
                      if (!session?.tenantId) return;
                      await deleteBeneficiary.mutateAsync({
                        tenantId: session.tenantId,
                        beneficiaryId: b.id,
                      });
                      setConfirmRemoveId(null);
                      setBanner({ tone: "ok", text: `Removed beneficiary ${b.phone}.` });
                    }}
                    onCancel={() => setConfirmRemoveId(null)}
                  />
                )}
              </div>
            ))}
          </div>
        </div>

        <div className="p-5 flex flex-col gap-3">
          <h2 className="text-base font-semibold text-ink">Bulk CSV Beneficiary Import</h2>
          <form onSubmit={handleBulkCsv} className="flex flex-col gap-2">
            <label htmlFor="bulk-ben-csv" className="text-xs text-ink-muted">
              Columns: phone,member_id,label,valid_until
            </label>
            <textarea
              id="bulk-ben-csv"
              rows={4}
              className="field-input tabular"
              value={bulkCsv}
              onChange={(e) => setBulkCsv(e.target.value)}
            />
            <button type="submit" className="btn btn-primary w-fit" disabled={bulkImport.isPending}>
              Import CSV Beneficiaries
            </button>
          </form>
        </div>
      </section>

      {canViewGroupRollup && (
        <section className="panel p-5 flex flex-col gap-3" aria-label="Group overview across your hospitals">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-ink">Group overview across your hospitals</h2>
            <span className="badge badge-ok">Group Admin</span>
          </div>
          <label className="text-sm block max-w-md">
            <span className="block text-ink-muted mb-1">Hospital Group ID</span>
            <input
              className="field-input tabular"
              value={groupIdInput}
              onChange={(e) => setGroupIdInput(e.target.value)}
              placeholder="Enter your Hospital Group ID"
            />
          </label>
          {groupRollupQ.data && (
            <dl className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-sm pt-1">
              <div className="border border-hairline rounded-md p-3 bg-surface-1">
                <dt className="text-xs text-ink-muted">Branches</dt>
                <dd className="text-lg font-semibold tabular">{groupRollupQ.data.branch_count}</dd>
              </div>
              <div className="border border-hairline rounded-md p-3 bg-surface-1">
                <dt className="text-xs text-ink-muted">Home Visits</dt>
                <dd className="text-lg font-semibold tabular">{groupRollupQ.data.total_bookings}</dd>
              </div>
              <div className="border border-hairline rounded-md p-3 bg-surface-1">
                <dt className="text-xs text-ink-muted">SLA Compliance</dt>
                <dd className="text-lg font-semibold tabular">
                  {groupRollupQ.data.sla_compliance_pct}%
                </dd>
              </div>
              <div className="border border-hairline rounded-md p-3 bg-surface-1">
                <dt className="text-xs text-ink-muted">Shravan Plans</dt>
                <dd className="text-lg font-semibold tabular">
                  {groupRollupQ.data.seva_enrollments}
                </dd>
              </div>
            </dl>
          )}
        </section>
      )}
    </div>
  );
}
