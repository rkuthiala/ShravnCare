# Website Launch Checklist Audit (`apps/landing/` & `apps/web/`)

**Scope:** Public Marketing & Live Tracking Site (`apps/landing/`) + Operations Web Consoles (`apps/web/`)
**Theme:** Locked Direction C — Warm Clinical Command (`#FBF8F3` ivory, `#0F5132` forest-emerald, `#B42318` ALS crimson)
**Audit Standard:** 20-Point Automated Pre-Flight + 10-Point External Registration & Launch Handoff (`website-launch-checklist`)

---

## Part A — Automated Code & Pre-Flight Verification

### 1. Security & Legal Essentials

| Check | Status | Evidence |
|---|---|---|
| No secrets on frontend | **Done** | Zero private keys/secrets in `apps/landing/` or `apps/web/`; only public `VITE_API_BASE_URL` / `VITE_GOOGLE_CLIENT_ID`. |
| Force HTTPS & Security Headers | **Done** | CloudFront `redirect-to-https` + `aws_cloudfront_response_headers_policy` (`HSTS`, `nosniff`, `DENY`, `Referrer-Policy`, `Permissions-Policy`) in `infra/terraform/storage_cdn.tf`; matching headers on FastAPI `apps/api/app/main.py`. |
| Privacy (DPDP 2023), Terms & 7-Day Refund | **Done** | `/privacy`, `/terms`, `/refund-policy`, and `/contact` live in `apps/landing/src/pages/LegalPages.tsx`, linked in EN & हिन्दी footer. |
| Licensed Assets & Emergency Disclaimer | **Done** | Zero third-party stock images; crisp inline SVG icons; Google Fonts (IBM Plex Sans, JetBrains Mono, Noto Sans Devanagari); prominent `108` / `112` emergency banner at top + footer + `/track/:token`. |
| React ErrorBoundary | **Done** | Top-level `apps/landing/src/components/ErrorBoundary.tsx` wrapping `<BrowserRouter>` with emergency `108` fallback. |
| Form Validation & Abuse Protection | **Done** | Client validation on `/contact` + server-side `429` per-IP rate limiting and `413` 1 MB payload cap on public API routes. |

### 2. SEO & AI Discoverability

| Check | Status | Evidence |
|---|---|---|
| Unique Title, Meta Description & Canonical URL | **Done** | `<title>`, `<meta name="description">`, and `<link rel="canonical" href="https://aarogyavahan.in/" />` in `apps/landing/index.html`. |
| Semantic Heading Hierarchy (`h1`–`h3`) | **Done** | Single `<h1>` per route, semantic `<header>`, `<nav>`, `<main id="main-content">`, `<aside>`, `<footer>`. |
| Structured Data (JSON-LD) | **Done** | Valid `Organization` JSON-LD matching visible Tricity pilot scope in `apps/landing/index.html`. |
| OpenGraph & Twitter Cards | **Done** | `og:title`, `og:description`, `og:type`, `og:locale`, `twitter:card` configured. |
| Favicon | **Done** | Crisp Direction C SVG favicon at `apps/landing/public/favicon.svg`. |
| `sitemap.xml` & `robots.txt` (AI search bots) | **Done** | `public/sitemap.xml` lists all public routes; `public/robots.txt` allows `OAI-SearchBot` & `PerplexityBot` while disallowing `/api/`, `/admin/`, and `/track/`. |
| `llms.txt` | **Done** | Clean Markdown summary of Tricity scope, 6 ambulance classes, DPDP & 108 safety at `apps/landing/public/llms.txt`. |

### 3. Performance, Accessibility & UX Polish

| Check | Status | Evidence |
|---|---|---|
| Keyboard Navigation & Skip Link | **Done** | `Skip to main content` link + instant `2px solid #0F5132` `:focus-visible` outlines on every interactive element. |
| WCAG AA Contrast & Devanagari Safety | **Done** | `sloplint.mjs` `0 FAIL, 0 REFLEX, 0 WARN`; `leading-[1.36]` Devanagari H1; `text-wrap: balance`. |
| Mobile Responsiveness (`390×844`) | **Done** | Verified `scrollWidth === innerWidth` (`0px` overflow) in EN & हिन्दी via headless Chrome CDP; Visual Jury Round 3 **PASS GATE (`9.43 / 10`)**. |
| Custom 404 Page | **Done** | `<Route path="*" element={<NotFoundPage />} />` with home CTA and `108` disclaimer. |
| One Clear Primary CTA | **Done** | Unmistakable forest-emerald primary CTA (`Onboard Your Institution` / `अपना संस्थान जोड़ें`). |

---

## Part B — External Account Registrations (Founder Handoff at DNS Cutover)

| Registration | Status | Action Required at Custom Domain Cutover |
|---|---|---|
| **Google Search Console** (`https://search.google.com/search-console`) | **Needs Login** | Verify `aarogyavahan.in` via DNS TXT record and submit `https://aarogyavahan.in/sitemap.xml`. |
| **Bing Webmaster Tools** (`https://www.bing.com/webmasters`) | **Needs Login** | Import from GSC and submit `sitemap.xml` (feeds ChatGPT Search & Copilot indexing). |
| **Google Business Profile** | **Needs Login** | Claim Tricity Chandigarh headquarters listing once physical office address is finalized. |
| **Analytics & Social Preview Check** | **Needs Login** | Paste privacy-compliant analytics snippet (off by default until cookie consent if tracking cookies used) and verify OG preview in WhatsApp/LinkedIn after DNS live. |
