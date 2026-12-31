import { useEffect, useState } from "react";
import { BrowserRouter, Link, Route, Routes, useLocation } from "react-router-dom";
import { CLINICAL_PILLARS, COPY, SHRAVAN_PLANS, type Locale } from "./content";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { ContactPage, PrivacyPage, RefundPolicyPage, TermsPage } from "./pages/LegalPages";

const WEB_APP_URL = (import.meta.env.VITE_WEB_APP_URL as string | undefined)?.replace(/\/+$/, "");

function NotFoundPage() {
  return (
    <article className="max-w-xl mx-auto px-4 sm:px-6 py-16 text-center flex flex-col gap-4">
      <h1 className="text-3xl font-semibold text-ink">Page not found</h1>
      <p className="text-ink-muted">
        The page you requested does not exist. For emergencies, call 108 or 112 immediately.
      </p>
      <div>
        <Link to="/" className="btn btn-primary">
          Return to home
        </Link>
      </div>
    </article>
  );
}

function MedicalCrossIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <rect x="3" y="3" width="18" height="18" rx="4" stroke="currentColor" strokeWidth="2" />
      <path d="M12 7v10M7 12h10" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
    </svg>
  );
}

function HomePage({ locale }: { locale: Locale }) {
  const c = COPY[locale];
  const isHindi = locale === "hi";

  return (
    <div className="flex flex-col">
      {/* Hero */}
      <section className="max-w-6xl w-full mx-auto px-4 sm:px-6 pt-10 sm:pt-12 pb-14 grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
        <div className="lg:col-span-7 flex flex-col gap-5">
          <span className="inline-flex items-center self-start px-3 py-1 rounded-full border border-hairline bg-surface-alt text-sm font-medium text-primary">
            {c.regionTag}
          </span>
          <h1
            className={`text-3xl sm:text-5xl font-semibold tracking-tight text-ink ${
              isHindi ? "leading-[1.36] sm:leading-[1.36]" : "leading-[1.15] sm:leading-[1.12]"
            }`}
          >
            {c.heroTitle}
          </h1>
          <p className="text-base sm:text-lg text-ink-muted max-w-2xl">{c.heroLead}</p>
          <div className="flex flex-col sm:flex-row sm:flex-wrap gap-3 pt-1">
            <Link to="/contact" className="btn btn-primary w-full sm:w-auto justify-center whitespace-nowrap">
              {c.ctaStart}
            </Link>
            <a href="#plans" className="btn w-full sm:w-auto justify-center whitespace-nowrap">
              {c.ctaPlans}
            </a>
          </div>
        </div>

        {/* Clinical Trust Specification Card */}
        <aside className="lg:col-span-5 panel p-5 sm:p-6 flex flex-col gap-4">
          <h2 className="text-lg font-semibold text-ink">{c.trustHeading}</h2>
          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
            {c.trustItems.map((item) => (
              <div key={item.title} className="p-3 rounded-lg bg-surface-alt border border-hairline">
                <dt className="font-semibold text-primary">{item.title}</dt>
                <dd className="text-ink-muted mt-0.5">{item.desc}</dd>
              </div>
            ))}
          </dl>
        </aside>
      </section>

      {/* 6-Pillar Clinical Catalog */}
      <section id="services" className="border-t border-hairline bg-surface-alt/50 py-14">
        <div className="max-w-6xl w-full mx-auto px-4 sm:px-6 flex flex-col gap-6">
          <div className="flex flex-col gap-2 max-w-3xl">
            <h2 className="text-2xl sm:text-3xl font-semibold text-ink">{c.servicesHeading}</h2>
            <p className="text-ink-muted text-sm sm:text-base">{c.servicesLead}</p>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {CLINICAL_PILLARS.map((pillar) => (
              <div key={pillar.code} className="panel p-5 flex flex-col justify-between gap-3">
                <div className="flex flex-col gap-2">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="text-base font-semibold text-ink">
                      {isHindi ? pillar.titleHi : pillar.titleEn}
                    </h3>
                    <span
                      className={`px-2 py-0.5 rounded-full text-xs font-medium shrink-0 border border-hairline ${
                        pillar.liveV1 ? "bg-surface-alt text-primary" : "bg-canvas text-warn"
                      }`}
                    >
                      {pillar.liveV1 ? c.liveTag : c.partnerTag}
                    </span>
                  </div>
                  <p className="text-sm text-ink-muted">
                    {isHindi ? pillar.summaryHi : pillar.summaryEn}
                  </p>
                </div>
                <div className="pt-2 border-t border-hairline flex items-center justify-between text-sm">
                  <span className="font-semibold text-primary tabular">
                    {isHindi ? pillar.priceHi : pillar.priceEn}
                  </span>
                  <Link to="/contact" className="text-ink hover:text-primary font-medium underline">
                    {c.navContact}
                  </Link>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ShravnCare Monthly Family Plans */}
      <section id="plans" className="border-t border-hairline py-14">
        <div className="max-w-6xl w-full mx-auto px-4 sm:px-6 flex flex-col gap-6">
          <div className="flex flex-col gap-2 max-w-3xl">
            <h2 className="text-2xl sm:text-3xl font-semibold text-ink">{c.plansHeading}</h2>
            <p className="text-ink-muted text-sm sm:text-base">{c.plansLead}</p>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {SHRAVAN_PLANS.map((plan) => (
              <div
                key={plan.tier}
                className={`panel p-6 flex flex-col justify-between gap-4 ${
                  plan.featured ? "border-primary" : ""
                }`}
              >
                <div className="flex flex-col gap-3">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-xl font-semibold text-ink">
                      {isHindi ? plan.nameHi : plan.nameEn}
                    </h3>
                    {plan.featured && (
                      <span className="px-2.5 py-0.5 rounded-full text-xs font-medium bg-surface-alt border border-hairline text-primary">
                        {c.recommendedTag}
                      </span>
                    )}
                  </div>
                  <div className="flex flex-col gap-0.5">
                    <span className="text-2xl font-semibold text-primary tabular">
                      {isHindi ? plan.singleHi : plan.singleEn}
                    </span>
                    <span className="text-sm text-ink-muted tabular">
                      {isHindi ? plan.coupleHi : plan.coupleEn}
                    </span>
                  </div>
                  <ul className="flex flex-col gap-2 text-sm text-ink list-disc pl-5">
                    {(isHindi ? plan.pointsHi : plan.pointsEn).map((pt) => (
                      <li key={pt}>{pt}</li>
                    ))}
                  </ul>
                </div>
                <Link
                  to="/contact"
                  className={`btn w-full justify-center ${plan.featured ? "btn-primary" : ""}`}
                >
                  {c.navContact}
                </Link>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Home Safety Audit, Turnkey Retrofit & Career-Ladder Caregivers */}
      <section id="home-audit" className="border-t border-hairline py-14">
        <div className="max-w-6xl w-full mx-auto px-4 sm:px-6 flex flex-col gap-5">
          <h2 className="text-2xl sm:text-3xl font-semibold text-ink">{c.homeAuditHeading}</h2>
          <p className="text-ink-muted max-w-3xl">{c.homeAuditLead}</p>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            {c.homeAuditCards.map((card) => (
              <div key={card.title} className="panel p-5 flex flex-col gap-2">
                <h3 className="text-base font-semibold text-primary">{card.title}</h3>
                <p className="text-sm text-ink-muted">{card.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Safety, Hospital Partnerships & Dual-Vendor Emergency Escalation */}
      <section id="safety" className="border-t border-hairline bg-surface-alt/50 py-14">
        <div className="max-w-6xl w-full mx-auto px-4 sm:px-6 flex flex-col gap-5">
          <h2 className="text-2xl sm:text-3xl font-semibold text-ink">{c.safetyHeading}</h2>
          <p className="text-ink-muted max-w-3xl">{c.safetyLead}</p>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            {c.safetyCards.map((card) => (
              <div key={card.title} className="panel p-5 flex flex-col gap-2">
                <h3 className="text-base font-semibold text-primary">{card.title}</h3>
                <p className="text-sm text-ink-muted">{card.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}

const CONSENT_STORAGE_KEY = "sc_consent_receipt_v1";
const CONSENT_POLICY_VERSION = "2026-12-30";

interface ConsentReceipt {
  policyVersion: string;
  analyticsOptIn: boolean;
  recordedAt: string;
}

function loadConsentReceipt(): ConsentReceipt | null {
  try {
    const raw = window.localStorage.getItem(CONSENT_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as ConsentReceipt;
    return parsed.policyVersion === CONSENT_POLICY_VERSION ? parsed : null;
  } catch {
    return null;
  }
}

const ROUTE_META: Record<string, { title: string; description: string }> = {
  "/": {
    title: "ShravnCare | Hospital-Grade Home Nursing & Elder Care Across India",
    description:
      "Verified hospital-trained nurses, post-surgical physiotherapy, home diagnostics, and monthly senior care plans for families across India.",
  },
  "/privacy": {
    title: "Privacy Policy & DPDP Act 2023 | ShravnCare",
    description:
      "DPDP Act 2023/2025 privacy notice, Grievance Officer details, data retention schedule, and self-service consent rights.",
  },
  "/terms": {
    title: "Terms of Service | ShravnCare",
    description:
      "Clinical home-care terms, emergency 108/112 notice, and NMC-compliant partnership standards.",
  },
  "/refund-policy": {
    title: "Refund & Cancellation Policy | ShravnCare",
    description:
      "ShravnCare Visit 1 48-hour credit window, subscription cancellation, and transparent refund terms.",
  },
  "/contact": {
    title: "Enroll or Partner | ShravnCare",
    description:
      "Enroll senior parents in ShravnCare or connect your hospital discharge desk and certified transport agency.",
  },
};

function RouteMetaSync() {
  const { pathname, hash } = useLocation();

  useEffect(() => {
    const meta = ROUTE_META[pathname] ?? {
      title: "Page Not Found | ShravnCare",
      description: "The requested page was not found. For medical emergencies call 108 or 112.",
    };

    document.title = meta.title;
    const descEl = document.querySelector('meta[name="description"]');
    if (descEl) {
      descEl.setAttribute("content", meta.description);
    }
    let canonEl = document.querySelector('link[rel="canonical"]');
    if (!canonEl) {
      canonEl = document.createElement("link");
      canonEl.setAttribute("rel", "canonical");
      document.head.appendChild(canonEl);
    }
    canonEl.setAttribute("href", `https://shravncare.in${pathname}`);

    if (hash) {
      const target = document.getElementById(hash.slice(1));
      if (target) {
        target.scrollIntoView({ behavior: "smooth" });
      }
    }
  }, [pathname, hash]);

  return null;
}

export function App() {
  const [locale, setLocale] = useState<Locale>("en");
  const [consentReceipt, setConsentReceipt] = useState<ConsentReceipt | null>(() =>
    typeof window !== "undefined" ? loadConsentReceipt() : null
  );
  const c = COPY[locale];

  function saveConsent(analyticsOptIn: boolean) {
    const receipt: ConsentReceipt = {
      policyVersion: CONSENT_POLICY_VERSION,
      analyticsOptIn,
      recordedAt: new Date().toISOString(),
    };
    try {
      window.localStorage.setItem(CONSENT_STORAGE_KEY, JSON.stringify(receipt));
    } catch {
      // ignore private browsing storage blocks
    }
    setConsentReceipt(receipt);
  }

  useEffect(() => {
    document.documentElement.lang = locale;
  }, [locale]);

  return (
    <ErrorBoundary>
      <BrowserRouter>
        <RouteMetaSync />
        <div className="min-h-screen flex flex-col">
          <a
            href="#main-content"
            className="sr-only focus:not-sr-only focus:p-2 focus:bg-primary focus:text-canvas"
          >
            Skip to main content
          </a>
          <div className="bg-als text-canvas text-sm py-2 px-4 text-center font-medium">
            <a href="tel:108" className="underline underline-offset-2 hover:opacity-90">
              {c.emergencyStrip}
            </a>
          </div>

          <header className="sticky top-0 z-20 bg-surface border-b border-hairline">
            <div className="max-w-6xl w-full mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-2">
              <Link
                to="/"
                className="inline-flex items-center gap-2 font-semibold text-base sm:text-lg text-primary whitespace-nowrap"
              >
                <MedicalCrossIcon />
                <span>{c.brand}</span>
              </Link>

              <nav aria-label="Primary navigation" className="flex items-center gap-2 sm:gap-4 text-sm">
                <Link to="/#services" className="hidden md:inline-block px-2 py-2 text-ink hover:text-primary font-medium">
                  {c.navServices}
                </Link>
                <Link to="/#plans" className="hidden md:inline-block px-2 py-2 text-ink hover:text-primary font-medium">
                  {c.navPlans}
                </Link>
                <Link to="/#safety" className="hidden md:inline-block px-2 py-2 text-ink hover:text-primary font-medium">
                  {c.navSafety}
                </Link>
                {WEB_APP_URL && (
                  <a
                    href={`${WEB_APP_URL}/login`}
                    rel="noopener noreferrer"
                    className="hidden sm:inline-block px-2 py-2 text-ink hover:text-primary font-medium whitespace-nowrap"
                  >
                    {locale === "hi" ? "कंसोल" : "Console"}
                  </a>
                )}
                <button
                  type="button"
                  className="btn text-sm whitespace-nowrap px-3"
                  onClick={() => setLocale((prev) => (prev === "en" ? "hi" : "en"))}
                >
                  {locale === "en" ? "हिन्दी" : "EN"}
                </button>
                <Link to="/contact" className="btn btn-primary text-sm whitespace-nowrap px-3 sm:px-4">
                  <span className="sm:hidden">{c.navContactCompact}</span>
                  <span className="hidden sm:inline">{c.navContact}</span>
                </Link>
              </nav>
            </div>
          </header>

          <main id="main-content" className="flex-1">
            <Routes>
              <Route path="/" element={<HomePage locale={locale} />} />
              <Route path="/privacy" element={<PrivacyPage />} />
              <Route path="/terms" element={<TermsPage />} />
              <Route path="/refund-policy" element={<RefundPolicyPage />} />
              <Route path="/contact" element={<ContactPage />} />
              <Route path="*" element={<NotFoundPage />} />
            </Routes>
          </main>

          <footer className="border-t border-hairline bg-surface py-8">
            <div className="max-w-6xl w-full mx-auto px-4 sm:px-6 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 text-sm text-ink-muted">
              <p className="max-w-xl">{c.footerDisclaimer}</p>
              <nav aria-label="Legal navigation" className="flex flex-wrap gap-4 font-medium text-ink">
                <Link to="/privacy" className="hover:text-primary py-1">
                  {c.footerPrivacy}
                </Link>
                <Link to="/terms" className="hover:text-primary py-1">
                  {c.footerTerms}
                </Link>
                <Link to="/refund-policy" className="hover:text-primary py-1">
                  {c.footerRefund}
                </Link>
                <Link to="/contact" className="hover:text-primary py-1">
                  {c.footerContact}
                </Link>
              </nav>
            </div>
          </footer>

          {!consentReceipt && (
            <aside
              aria-label="Privacy and analytics preferences"
              className="fixed bottom-3 left-3 right-3 sm:left-auto sm:right-5 sm:max-w-md panel p-3.5 z-30 flex flex-col gap-2.5"
            >
              <p className="text-xs text-ink">
                {locale === "hi"
                  ? "वैकल्पिक एनालिटिक्स डिफ़ॉल्ट रूप से बंद है। केवल आवश्यक कार्यक्षमता सक्रिय है।"
                  : "Optional analytics is OFF by default. Only essential site functionality is active."}
              </p>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  className="btn text-xs whitespace-nowrap"
                  onClick={() => saveConsent(false)}
                >
                  {locale === "hi" ? "केवल आवश्यक" : "Essential Only"}
                </button>
                <button
                  type="button"
                  className="btn btn-primary text-xs whitespace-nowrap"
                  onClick={() => saveConsent(true)}
                >
                  {locale === "hi" ? "एनालिटिक्स स्वीकारें" : "Allow Analytics"}
                </button>
              </div>
            </aside>
          )}
        </div>
      </BrowserRouter>
    </ErrorBoundary>
  );
}
