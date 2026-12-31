import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { getLastRequestId } from "../api/client";
import { useCreateSupportTicket, useHealth, queryKeys } from "../api/hooks";
import { connectRealtime, type WsConnectionState } from "../api/realtime";
import { useI18n } from "../i18n/I18nProvider";
import { useAuth } from "../features/auth/AuthProvider";
import { ROUTE_ROLES } from "../features/auth/roles";

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

export function ConsoleLayout({ children }: { children: ReactNode }) {
  const { t, locale, setLocale } = useI18n();
  const { session, logout, hasAnyRole } = useAuth();
  const location = useLocation();
  const qc = useQueryClient();
  const health = useHealth();
  const createTicket = useCreateSupportTicket();

  const [wsState, setWsState] = useState<WsConnectionState>("offline");
  const [asOf, setAsOf] = useState<string>(
    new Date().toLocaleTimeString("en-IN", { hour12: false })
  );
  const [installPrompt, setInstallPrompt] = useState<BeforeInstallPromptEvent | null>(null);
  const [helpOpen, setHelpOpen] = useState(false);
  const [helpCategory, setHelpCategory] = useState<
    "bug" | "billing" | "clinical" | "emergency_escalation" | "privacy" | "other"
  >("bug");
  const [helpMessage, setHelpMessage] = useState("");
  const [helpStatus, setHelpStatus] = useState<string | null>(null);

  useEffect(() => {
    function onBeforeInstall(ev: Event) {
      ev.preventDefault();
      setInstallPrompt(ev as BeforeInstallPromptEvent);
    }
    window.addEventListener("beforeinstallprompt", onBeforeInstall);
    return () => window.removeEventListener("beforeinstallprompt", onBeforeInstall);
  }, []);

  async function handleInstallApp() {
    if (!installPrompt) return;
    await installPrompt.prompt();
    await installPrompt.userChoice;
    setInstallPrompt(null);
  }

  async function handleSupportSubmit(e: FormEvent) {
    e.preventDefault();
    setHelpStatus(null);
    if (helpMessage.trim().length < 5) {
      setHelpStatus("Please describe the issue (min 5 characters).");
      return;
    }
    try {
      const res = await createTicket.mutateAsync({
        category: helpCategory,
        message: helpMessage.trim(),
        route_path: location.pathname,
        app_version: health.data?.version ?? "0.1.0",
        client_request_id: getLastRequestId(),
      });
      setHelpMessage("");
      setHelpStatus(
        res.request_id
          ? `Issue reported. Support ref: ${res.id} (${res.request_id}).`
          : `Issue reported. Support ref: ${res.id}.`
      );
    } catch (err) {
      setHelpStatus(err instanceof Error ? err.message : "Unable to submit ticket.");
    }
  }

  useEffect(() => {
    if (!session?.tenantId) return;
    const channels = [
      `tenant:${session.tenantId}:care_ops`,
      `tenant:${session.tenantId}:emergency`,
    ];
    return connectRealtime({
      channels,
      onStateChange: (nextState, nextAsOf) => {
        setWsState(nextState);
        if (nextAsOf) {
          setAsOf(new Date(nextAsOf).toLocaleTimeString("en-IN", { hour12: false }));
        }
      },
      onUnauthorized: () => {
        void logout();
      },
      onMessage: (msg) => {
        if (msg.type === "pong" || msg.type === "connected") return;
        void qc.invalidateQueries({ queryKey: queryKeys.careOps(session.tenantId) });
        void qc.invalidateQueries({ queryKey: queryKeys.escalations(session.tenantId) });
      },
    });
  }, [session?.tenantId, qc, logout]);

  const navItems = [
    { to: "/care", label: t("navCare"), roles: ROUTE_ROLES.care },
    { to: "/home-audit", label: t("navHomeAudit"), roles: ROUTE_ROLES.homeAudit },
    { to: "/career", label: t("navCareer"), roles: ROUTE_ROLES.career },
    { to: "/ledgers", label: t("navLedgers"), roles: ROUTE_ROLES.ledgers },
    { to: "/institution", label: t("navInstitution"), roles: ROUTE_ROLES.institution },
    { to: "/master-admin", label: t("navMaster"), roles: ROUTE_ROLES.masterAdmin },
    { to: "/privacy-center", label: t("navPrivacy"), roles: ROUTE_ROLES.privacy },
  ].filter((item) => hasAnyRole(item.roles));

  return (
    <div className="min-h-screen bg-canvas text-ink">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:p-2 focus:bg-primary focus:text-white"
      >
        Skip to main content
      </a>
      <header className="bg-surface-1 border-b border-hairline">
        <div className="max-w-7xl mx-auto px-4 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-3 min-w-0">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <rect x="2" y="2" width="20" height="20" rx="4" stroke="currentColor" strokeWidth="2" />
              <path d="M12 7v10M7 12h10" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
            </svg>
            <span className="font-semibold text-base text-ink">{t("brandTitle")}</span>
            <span className="hidden sm:inline-flex badge badge-ok">Home &amp; Elder Care</span>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
            <span
              className={`badge tabular ${wsState === "live" ? "badge-ok" : "badge-warn"}`}
              aria-live="polite"
            >
              {wsState === "live"
                ? locale === "hi"
                  ? "लाइव"
                  : "Live"
                : wsState === "reconnecting"
                  ? locale === "hi"
                    ? "पुनः जुड़ रहा है"
                    : "Reconnecting"
                  : locale === "hi"
                    ? "ऑफ़लाइन"
                    : "Offline"}
            </span>
            <span className="hidden md:inline text-xs text-ink-muted tabular whitespace-nowrap">
              {locale === "hi" ? `अपडेट ${asOf} IST` : `As of ${asOf} IST`}
            </span>
            {installPrompt && (
              <button
                type="button"
                className="btn whitespace-nowrap"
                onClick={() => void handleInstallApp()}
              >
                {locale === "hi" ? "ऐप इंस्टॉल करें" : "Install App"}
              </button>
            )}
            <button
              type="button"
              className="btn whitespace-nowrap"
              onClick={() => {
                setHelpOpen((v) => !v);
                setHelpStatus(null);
              }}
            >
              {locale === "hi" ? "सहायता" : "Help"}
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => setLocale(locale === "en" ? "hi" : "en")}
            >
              {locale === "en" ? "हिन्दी" : "English"}
            </button>
            <button type="button" className="btn" onClick={() => void logout()}>
              {t("signOut")}
            </button>
          </div>
        </div>

        {helpOpen && (
          <div className="max-w-7xl mx-auto px-4 pb-3">
            <form
              onSubmit={(e) => void handleSupportSubmit(e)}
              className="panel p-4 space-y-3"
              aria-label="In-app help and issue report"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-ink">
                  {locale === "hi" ? "सहायता / समस्या रिपोर्ट करें" : "Help / Report Issue"}
                </h2>
                <span className="text-xs text-ink-muted">
                  {locale === "hi"
                    ? "हमारी सहायता टीम जल्द ही जवाब देगी।"
                    : "Our care operations team will follow up shortly."}
                </span>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
                <select
                  aria-label="Issue category"
                  className="field-input"
                  value={helpCategory}
                  onChange={(e) =>
                    setHelpCategory(
                      e.target.value as
                        | "bug"
                        | "billing"
                        | "clinical"
                        | "emergency_escalation"
                        | "privacy"
                        | "other"
                    )
                  }
                >
                  <option value="bug">App / Screen</option>
                  <option value="clinical">Home Nursing / Care</option>
                  <option value="emergency_escalation">Emergency Escalation</option>
                  <option value="billing">Billing / Ledgers</option>
                  <option value="privacy">Privacy / DPDP</option>
                  <option value="other">Other</option>
                </select>
                <input
                  aria-label="Issue description"
                  className="field-input sm:col-span-2"
                  value={helpMessage}
                  onChange={(e) => setHelpMessage(e.target.value)}
                  placeholder="Describe what happened..."
                  required
                />
                <div className="flex gap-2">
                  <button
                    type="submit"
                    className="btn btn-primary whitespace-nowrap"
                    disabled={createTicket.isPending}
                  >
                    Submit
                  </button>
                  <button
                    type="button"
                    className="btn whitespace-nowrap"
                    onClick={() => setHelpOpen(false)}
                  >
                    Close
                  </button>
                </div>
              </div>
              {helpStatus && (
                <p role="status" className="text-xs text-ink font-medium">
                  {helpStatus}
                </p>
              )}
            </form>
          </div>
        )}

        <nav
          aria-label="Primary console navigation"
          className="max-w-7xl mx-auto px-4 pb-3 flex flex-nowrap sm:flex-wrap overflow-x-auto gap-2"
        >
          {navItems.map((item) => {
            const active = location.pathname === item.to;
            return (
              <Link
                key={item.to}
                to={item.to}
                className={`btn whitespace-nowrap shrink-0 ${active ? "btn-primary" : ""}`}
                aria-current={active ? "page" : undefined}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>
      </header>

      <main id="main-content" className="max-w-7xl mx-auto p-4">
        {children}
      </main>
    </div>
  );
}
