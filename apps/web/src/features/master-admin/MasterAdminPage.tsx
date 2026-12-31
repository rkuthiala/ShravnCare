import { useState, type FormEvent } from "react";
import { ApiError } from "../../api/client";
import {
  useAutoOutreachConfig,
  useCoreTenants,
  useFinancialSummary,
  useTenantTrialOverride,
  useToggleAutoOutreach,
} from "../../api/hooks";
import {
  ConfirmActionBar,
  formatInrFromPaise,
  QueuePagination,
} from "../../components/ConfirmActionBar";
import { useI18n } from "../../i18n/I18nProvider";

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const PAGE_SIZE = 20;

function safeNonNegInt(raw: string, max = 90): number {
  const n = Number(raw);
  return Number.isFinite(n) ? Math.max(0, Math.min(max, Math.trunc(n))) : 0;
}

export function MasterAdminPage() {
  const { t } = useI18n();
  const [tenantOffset, setTenantOffset] = useState(0);
  const tenantsQ = useCoreTenants(PAGE_SIZE, tenantOffset);
  const financials = useFinancialSummary();
  const trialOverride = useTenantTrialOverride();
  const autoOutreach = useAutoOutreachConfig();
  const toggleOutreach = useToggleAutoOutreach();

  const [outreachConfirmed, setOutreachConfirmed] = useState(false);
  const [outreachAuditNote, setOutreachAuditNote] = useState("");
  const [overrideTenantId, setOverrideTenantId] = useState("");
  const [overrideTrialDays, setOverrideTrialDays] = useState(14);
  const [confirmTrialSave, setConfirmTrialSave] = useState(false);
  const [banner, setBanner] = useState<{ tone: "ok" | "error"; text: string } | null>(null);

  const tenants = tenantsQ.data?.items ?? [];

  async function executeTrialOverride() {
    setBanner(null);
    if (!UUID_RE.test(overrideTenantId.trim())) {
      setConfirmTrialSave(false);
      setBanner({ tone: "error", text: "Select a valid organization for the trial period." });
      return;
    }
    try {
      const res = await trialOverride.mutateAsync({
        tenantId: overrideTenantId.trim(),
        trialDaysOverride: overrideTrialDays,
      });
      setConfirmTrialSave(false);
      setBanner({
        tone: "ok",
        text: `Custom trial period (${res.trial_days_override ?? 0} days) saved for organization ${res.tenant_id}.`,
      });
    } catch (err) {
      setConfirmTrialSave(false);
      setBanner({
        tone: "error",
        text: err instanceof ApiError ? err.detail : "Failed to save trial override.",
      });
    }
  }

  function handleTrialFormSubmit(e: FormEvent) {
    e.preventDefault();
    if (!UUID_RE.test(overrideTenantId.trim())) {
      setBanner({ tone: "error", text: "Select a valid organization for the trial period." });
      return;
    }
    setConfirmTrialSave(true);
  }

  async function handleToggleAutoOutreach(e: FormEvent) {
    e.preventDefault();
    setBanner(null);
    if (!outreachConfirmed) {
      setBanner({ tone: "error", text: "Confirm messaging compliance before toggling outreach." });
      return;
    }
    if (outreachAuditNote.trim().length < 5) {
      setBanner({ tone: "error", text: "Enter an audit note (min 5 characters)." });
      return;
    }
    const nextEnabled = !(autoOutreach.data?.auto_outreach_enabled ?? false);
    try {
      const res = await toggleOutreach.mutateAsync({
        enabled: nextEnabled,
        audit_note: outreachAuditNote.trim(),
      });
      setOutreachConfirmed(false);
      setOutreachAuditNote("");
      setBanner({
        tone: "ok",
        text: `Automated partner outreach is now ${res.auto_outreach_enabled ? "ENABLED" : "DISABLED"}.`,
      });
    } catch (err) {
      setBanner({
        tone: "error",
        text: err instanceof ApiError ? err.detail : "Failed to update automated outreach config.",
      });
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold text-ink">{t("masterHeading")}</h1>
        <span className="badge badge-ok tabular">
          Ledger balance:{" "}
          {financials.isLoading
            ? "..."
            : formatInrFromPaise(financials.data?.ledger_net_balance_paise)}
        </span>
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

      <div className="panel grid grid-cols-1 lg:grid-cols-2">
        <section className="p-5 border-b lg:border-b-0 lg:border-r border-hairline flex flex-col gap-4">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-ink">Per-Organization Trial Override</h2>
            <span className="badge tabular">Orgs: {tenantsQ.data?.total ?? tenants.length}</span>
          </div>
          <form onSubmit={handleTrialFormSubmit} className="flex flex-col gap-3">
            {tenants.length > 0 && (
              <div>
                <label htmlFor="override-tenant-select" className="block text-sm font-medium mb-1">
                  Select Organization
                </label>
                <select
                  id="override-tenant-select"
                  className="field-input min-h-[44px]"
                  value={overrideTenantId}
                  onChange={(e) => setOverrideTenantId(e.target.value)}
                >
                  <option value="">Choose an organization</option>
                  {tenants.map((org) => (
                    <option key={org.id} value={org.id}>
                      {org.name} ({org.region_code})
                    </option>
                  ))}
                </select>
                <QueuePagination
                  total={tenantsQ.data?.total ?? 0}
                  limit={PAGE_SIZE}
                  offset={tenantOffset}
                  onPageChange={setTenantOffset}
                />
              </div>
            )}
            <div>
              <label htmlFor="override-tenant-id" className="block text-sm font-medium mb-1">
                Organization ID
              </label>
              <input
                id="override-tenant-id"
                className="field-input min-h-[44px] tabular"
                placeholder="Select above or enter organization ID"
                value={overrideTenantId}
                onChange={(e) => setOverrideTenantId(e.target.value)}
                required
              />
            </div>
            <div>
              <label htmlFor="master-override-trial" className="block text-sm font-medium mb-1">
                Custom trial days (0 to 90)
              </label>
              <input
                id="master-override-trial"
                type="number"
                min={0}
                max={90}
                className="field-input min-h-[44px] tabular max-w-32"
                value={overrideTrialDays}
                onChange={(e) => setOverrideTrialDays(safeNonNegInt(e.target.value, 90))}
              />
            </div>
            {confirmTrialSave ? (
              <ConfirmActionBar
                prompt={`Apply a ${overrideTrialDays}-day custom trial override to organization ${overrideTenantId}?`}
                confirmLabel="Confirm Trial Override"
                busy={trialOverride.isPending}
                onConfirm={executeTrialOverride}
                onCancel={() => setConfirmTrialSave(false)}
              />
            ) : (
              <button
                type="submit"
                className="btn btn-primary min-h-[44px]"
                disabled={trialOverride.isPending}
              >
                {trialOverride.isPending ? "Saving..." : "Save audited trial override"}
              </button>
            )}
          </form>
        </section>

        <section className="p-5 flex flex-col gap-4">
          <h2 className="text-base font-semibold text-ink">Dual-Ledger Financial Standing</h2>
          {financials.isError ? (
            <div className="flex items-center justify-between gap-2" role="alert">
              <span className="badge badge-als">Unable to load financial summary</span>
              <button type="button" className="btn" onClick={() => void financials.refetch()}>
                {t("retryAction")}
              </button>
            </div>
          ) : (
            <dl className="grid grid-cols-2 gap-3 text-sm">
              <div className="p-3 bg-surface-2 border border-hairline rounded">
                <dt className="text-xs text-ink-muted">Clinician Net Payable</dt>
                <dd className="text-lg font-semibold tabular">
                  {financials.isLoading ? "..." : financials.data?.gig_net_payable_display ?? "--"}
                </dd>
              </div>
              <div className="p-3 bg-surface-2 border border-hairline rounded">
                <dt className="text-xs text-ink-muted">B2B Day-7 Eligible</dt>
                <dd className="text-lg font-semibold tabular">
                  {financials.isLoading
                    ? "..."
                    : financials.data?.b2b_eligible_payout_display ?? "--"}
                </dd>
              </div>
              <div className="p-3 bg-surface-2 border border-hairline rounded">
                <dt className="text-xs text-ink-muted">Pending Day-7 Retention</dt>
                <dd className="text-lg font-semibold tabular">
                  {financials.isLoading
                    ? "..."
                    : financials.data?.b2b_pending_retention_count ?? "--"}
                </dd>
              </div>
              <div className="p-3 bg-surface-2 border border-hairline rounded">
                <dt className="text-xs text-ink-muted">Doctor Orders (Analytics)</dt>
                <dd className="text-lg font-semibold tabular">
                  {financials.isLoading
                    ? "..."
                    : financials.data?.doctor_analytics_only_count ?? "--"}
                </dd>
              </div>
            </dl>
          )}
        </section>
      </div>

      <section className="panel p-5 flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-ink">{t("outreachHeading")}</h2>
            <p className="text-sm text-ink-muted mt-0.5">{t("outreachHelp")}</p>
          </div>
          <span
            className={`badge ${
              autoOutreach.data?.auto_outreach_enabled ? "badge-ok" : "badge-warn"
            }`}
          >
            {autoOutreach.isLoading
              ? "..."
              : autoOutreach.data?.auto_outreach_enabled
                ? "Auto-outreach: ON"
                : "Auto-outreach: OFF"}
          </span>
        </div>

        <form onSubmit={handleToggleAutoOutreach} className="flex flex-col gap-3 max-w-2xl">
          <div>
            <label htmlFor="outreach-audit-note" className="block text-sm font-medium mb-1">
              {t("outreachAuditLabel")}
            </label>
            <input
              id="outreach-audit-note"
              className="field-input min-h-[44px]"
              placeholder="e.g. Approved utility templates live"
              value={outreachAuditNote}
              onChange={(e) => setOutreachAuditNote(e.target.value)}
              minLength={5}
              required
            />
          </div>

          <label className="flex items-start gap-2.5 text-sm text-ink cursor-pointer">
            <input
              type="checkbox"
              className="mt-1 h-4 w-4"
              checked={outreachConfirmed}
              onChange={(e) => setOutreachConfirmed(e.target.checked)}
            />
            <span>{t("outreachConfirmLabel")}</span>
          </label>

          <div>
            <button
              type="submit"
              className="btn btn-primary min-h-[44px]"
              disabled={
                autoOutreach.isLoading ||
                autoOutreach.isError ||
                toggleOutreach.isPending ||
                !outreachConfirmed
              }
            >
              {toggleOutreach.isPending
                ? "Updating..."
                : autoOutreach.data?.auto_outreach_enabled
                  ? "Disable automated outreach"
                  : "Enable automated outreach"}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
