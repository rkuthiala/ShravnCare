import { useParams } from "react-router-dom";
import { usePublicNriReport } from "../../api/hooks";
import { useI18n } from "../../i18n/I18nProvider";

const SEVERITY_LABELS: Record<string, string> = {
  RED: "High Priority",
  AMBER: "Moderate",
  GREEN: "Safe",
};

const PROOF_LABELS: Record<string, string> = {
  BEFORE: "Before Photo",
  AFTER: "After Photo",
  ANCHOR_BOLT_LOAD_TEST: "Anchor-Bolt Load Test",
};

function formatTitle(raw: string): string {
  return raw
    .toLowerCase()
    .split("_")
    .map((w) => (w ? w[0]!.toUpperCase() + w.slice(1) : ""))
    .join(" ");
}

export function PublicReportPage() {
  const { token = "" } = useParams<{ token: string }>();
  const { t, locale, setLocale } = useI18n();
  const reportQuery = usePublicNriReport(token);

  return (
    <div className="min-h-screen bg-canvas text-ink">
      <header className="bg-surface-1 border-b border-hairline print:hidden">
        <div className="max-w-5xl mx-auto px-4 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <span className="font-semibold text-base text-ink">{t("publicReportHeading")}</span>
            <span className="badge badge-ok">Verified Link</span>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              className="btn min-h-[44px]"
              onClick={() => setLocale(locale === "en" ? "hi" : "en")}
            >
              {locale === "en" ? "हिन्दी" : "English"}
            </button>
            <button
              type="button"
              className="btn btn-primary min-h-[44px] whitespace-nowrap"
              onClick={() => window.print()}
            >
              {t("printSavePdf")}
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-5xl mx-auto p-4 sm:p-6 space-y-6">
        {reportQuery.isLoading && (
          <section className="panel p-6" role="status">
            <p className="text-sm text-ink-muted">{t("loadingState")}</p>
          </section>
        )}

        {reportQuery.isError && (
          <section className="panel p-6 border-l-4 border-warn" role="alert">
            <h1 className="text-lg font-semibold text-ink">Report link unavailable</h1>
            <p className="text-sm text-ink-muted mt-1">
              This 7-day family report link may have expired or been revoked. Ask your care
              coordinator to generate a fresh link.
            </p>
          </section>
        )}

        {reportQuery.data && (
          <>
            <section className="panel p-6">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <h1 className="text-2xl font-semibold text-ink">
                    {t("publicReportHeading")}
                  </h1>
                  <p className="text-xs text-ink-muted mt-1">
                    Completed on{" "}
                    {new Date(reportQuery.data.report.completed_at).toLocaleDateString("en-GB", {
                      day: "numeric",
                      month: "short",
                      year: "numeric",
                    })}{" "}
                    | Link valid until{" "}
                    {new Date(reportQuery.data.token_expires_at).toLocaleDateString("en-GB", {
                      day: "numeric",
                      month: "short",
                      year: "numeric",
                    })}
                  </p>
                </div>
                <span
                  className={`badge ${
                    reportQuery.data.report.steadi_risk_band === "HIGH_FALL_RISK"
                      ? "badge-warn"
                      : "badge-ok"
                  }`}
                >
                  {reportQuery.data.report.steadi_risk_band === "HIGH_FALL_RISK"
                    ? "High Fall Risk"
                    : "Low Fall Risk"}
                </span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mt-5">
                <div className="rounded-lg border border-hairline bg-surface-1 p-4">
                  <p className="text-xs text-ink-muted">Overall Home Safety Score</p>
                  <p className="text-4xl font-semibold text-primary mt-1 tabular">
                    {reportQuery.data.report.safety_score}
                    <span className="text-base font-normal text-ink-muted"> / 100</span>
                  </p>
                </div>
                <div className="rounded-lg border border-hairline bg-surface-1 p-4">
                  <p className="text-xs text-ink-muted">CDC STEADI Fall Screen</p>
                  <p className="text-2xl font-semibold text-ink mt-1 tabular">
                    {reportQuery.data.report.steadi_score} / 14
                  </p>
                  <p className="text-xs text-ink-muted mt-1">
                    Score 4 or higher recommends priority grab-bar &amp; floor intervention.
                  </p>
                </div>
                <div className="rounded-lg border border-hairline bg-surface-1 p-4">
                  <p className="text-xs text-ink-muted">Room-by-Room Breakdown</p>
                  <p className="text-sm font-semibold text-ink mt-2 tabular">
                    {reportQuery.data.report.red_hazard_count} Red,{" "}
                    {reportQuery.data.report.amber_hazard_count} Amber,{" "}
                    {reportQuery.data.report.green_domain_count} Green
                  </p>
                </div>
              </div>
            </section>

            <section className="panel p-6 space-y-4">
              <h2 className="text-lg font-semibold text-ink">Room Hazards &amp; Clinical Fixes</h2>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {reportQuery.data.report.hazards.map((hz) => (
                  <article
                    key={hz.id}
                    className="rounded-lg border border-hairline p-4 bg-surface-1"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="font-semibold text-sm text-ink">{hz.room_label}</h3>
                      <span
                        className={`badge ${
                          hz.severity === "RED"
                            ? "badge-als"
                            : hz.severity === "AMBER"
                              ? "badge-bls"
                              : "badge-ok"
                        }`}
                      >
                        {SEVERITY_LABELS[hz.severity] ?? formatTitle(hz.severity)}
                      </span>
                    </div>
                    <p className="text-sm text-ink mt-2">{hz.summary}</p>
                    <p className="text-xs text-ink-muted mt-1">
                      Recommended fix: {hz.recommended_fix} ({hz.estimated_cost_inr})
                    </p>
                  </article>
                ))}
              </div>
            </section>

            {reportQuery.data.report.photos.length > 0 && (
              <section className="panel p-6 space-y-3">
                <h2 className="text-lg font-semibold text-ink">Audit Hazard Photo Gallery</h2>
                <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-4">
                  {reportQuery.data.report.photos.map((photo) => (
                    <figure
                      key={photo.id}
                      className="rounded-lg border border-hairline p-3 bg-surface-1"
                    >
                      {photo.presigned_url ? (
                        <img
                          src={photo.presigned_url}
                          alt={photo.label}
                          className="w-full aspect-[5/3] object-contain bg-surface-2 rounded mb-2"
                        />
                      ) : (
                        <div className="w-full h-32 rounded bg-surface-2 flex items-center justify-center text-xs text-ink-muted mb-2">
                          Verified photo attached
                        </div>
                      )}
                      <figcaption className="text-xs text-ink">
                        <strong>{photo.label}</strong> ({formatTitle(photo.domain)})
                      </figcaption>
                    </figure>
                  ))}
                </div>
              </section>
            )}

            {reportQuery.data.retrofits.length > 0 && (
              <section className="panel p-6 space-y-4">
                <h2 className="text-lg font-semibold text-ink">
                  Retrofit Installation &amp; Anchor-Bolt Load-Test Gallery
                </h2>
                {reportQuery.data.retrofits.map((ord) => (
                  <div
                    key={ord.id}
                    className="rounded-lg border border-hairline p-4 bg-surface-1 space-y-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="font-semibold text-sm text-ink">
                        {formatTitle(ord.pack_code)} ({ord.total_inr} incl. GST)
                      </p>
                      <span className="badge badge-ok">{formatTitle(ord.status)}</span>
                    </div>
                    {ord.proof_photos.length > 0 && (
                      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                        {ord.proof_photos.map((pf) => (
                          <figure
                            key={pf.id}
                            className="rounded border border-hairline p-2 bg-canvas"
                          >
                            {pf.presigned_url ? (
                              <img
                                src={pf.presigned_url}
                                alt={pf.caption}
                                className="w-full aspect-[5/3] object-contain bg-surface-2 rounded mb-1.5"
                              />
                            ) : (
                              <div className="w-full h-24 rounded bg-surface-2 flex items-center justify-center text-xs text-ink-muted mb-1.5">
                                Verified installation proof
                              </div>
                            )}
                            <figcaption className="text-xs text-primary font-medium">
                              {PROOF_LABELS[pf.proof_kind] ?? formatTitle(pf.proof_kind)}:{" "}
                              {pf.caption}
                            </figcaption>
                          </figure>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </section>
            )}
          </>
        )}
      </main>
    </div>
  );
}
