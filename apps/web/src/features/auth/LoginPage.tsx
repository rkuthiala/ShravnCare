import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError } from "../../api/client";
import { useGoogleLogin, useRequestOtp, useVerifyOtp } from "../../api/hooks";
import { useI18n } from "../../i18n/I18nProvider";
import { useAuth } from "./AuthProvider";

interface GoogleIdentityCredentialResponse {
  credential?: string;
}

interface GoogleAccountsIdApi {
  initialize: (cfg: {
    client_id: string;
    callback: (resp: GoogleIdentityCredentialResponse) => void;
  }) => void;
  prompt: () => void;
}

declare global {
  interface Window {
    google?: {
      accounts?: {
        id?: GoogleAccountsIdApi;
      };
    };
  }
}

export function LoginPage() {
  const { t, locale, setLocale } = useI18n();
  const { completeOtpLogin } = useAuth();
  const navigate = useNavigate();

  const [step, setStep] = useState<"phone" | "otp">("phone");
  const [phone, setPhone] = useState("+91");
  const [otpRequestId, setOtpRequestId] = useState("");
  const [otp, setOtp] = useState("");
  const [dpdpConsent, setDpdpConsent] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const reqOtp = useRequestOtp();
  const verOtp = useVerifyOtp();
  const googleAuth = useGoogleLogin();

  async function submitGoogleCredential(idToken: string) {
    setErrorMsg(null);
    try {
      const resp = await googleAuth.mutateAsync({
        id_token: idToken,
        surface: "console",
        dpdp_consent_accepted: dpdpConsent,
      });
      completeOtpLogin(resp);
      navigate("/care", { replace: true });
    } catch (err) {
      setErrorMsg(
        err instanceof ApiError
          ? err.detail
          : "Google sign-in failed. Verify your staff email authorization and retry."
      );
    }
  }

  function handleGoogleClick() {
    setErrorMsg(null);
    const clientId = (import.meta.env.VITE_GOOGLE_CLIENT_ID as string | undefined)?.trim();
    const gis = window.google?.accounts?.id;
    if (!clientId || !gis) {
      setErrorMsg(t("googleNotConfigured"));
      return;
    }
    gis.initialize({
      client_id: clientId,
      callback: (resp) => {
        if (resp.credential) {
          void submitGoogleCredential(resp.credential);
        } else {
          setErrorMsg("Google sign-in did not complete. Please try again.");
        }
      },
    });
    gis.prompt();
  }

  async function handleRequestOtp(e: FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    if (!/^\+[1-9]\d{7,14}$/.test(phone.trim())) {
      setErrorMsg("Enter a valid mobile number with country code (for example +919876543210).");
      return;
    }
    try {
      const res = await reqOtp.mutateAsync({ phone_e164: phone.trim() });
      setOtpRequestId(res.request_id);
      setStep("otp");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Could not send OTP right now. Please check your connection and try again.");
    }
  }

  async function handleVerifyOtp(e: FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    if (!dpdpConsent) {
      setErrorMsg("DPDP operational consent is required to sign in.");
      return;
    }
    try {
      const resp = await verOtp.mutateAsync({
        phone_e164: phone.trim(),
        request_id: otpRequestId,
        otp: otp.trim(),
        dpdp_consent_accepted: dpdpConsent,
        policy_version: "2026-01",
      });
      completeOtpLogin(resp);
      navigate("/care", { replace: true });
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "OTP verification failed. Check the 6-digit code and retry.");
    }
  }

  return (
    <main className="min-h-screen flex items-center justify-center p-4 sm:p-6 bg-canvas">
      <section className="panel w-full max-w-md min-w-0 p-5 sm:p-6" aria-labelledby="login-heading">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          <div className="flex items-center gap-2 min-w-0 text-primary">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true" className="shrink-0">
              <rect x="2" y="2" width="20" height="20" rx="4" stroke="currentColor" strokeWidth="2" />
              <path d="M12 7v10M7 12h10" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
            </svg>
            <span className="font-semibold text-primary">ShravnCare</span>
          </div>
          <div className="flex gap-2 shrink-0" role="group" aria-label="Language">
            <button
              type="button"
              className={`btn px-3 ${locale === "en" ? "btn-primary" : ""}`}
              onClick={() => setLocale("en")}
            >
              English
            </button>
            <button
              type="button"
              className={`btn px-3 ${locale === "hi" ? "btn-primary" : ""}`}
              onClick={() => setLocale("hi")}
            >
              हिन्दी
            </button>
          </div>
        </div>

        <h1 id="login-heading" className="text-xl font-semibold text-ink mb-2 break-words">
          {t("loginTitle")}
        </h1>
        <p className="text-sm text-ink-muted mb-5">{t("loginSubtitle")}</p>

        {step === "phone" ? (
          <form onSubmit={handleRequestOtp} className="flex flex-col gap-4" noValidate>
            <div>
              <label htmlFor="login-phone" className="block text-sm font-medium text-ink mb-1">
                {t("phoneLabel")}
              </label>
              <input
                id="login-phone"
                type="tel"
                inputMode="tel"
                autoComplete="tel"
                className="field-input tabular"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="+919876543210"
                required
              />
            </div>

            {errorMsg ? (
              <div role="alert" className="badge badge-als whitespace-normal">
                {errorMsg}
              </div>
            ) : null}

            <button type="submit" className="btn btn-primary w-full" disabled={reqOtp.isPending}>
              {reqOtp.isPending ? t("sendingOtp") : t("sendOtp")}
            </button>

            <div className="flex items-center gap-3 my-1" aria-hidden="true">
              <span className="h-px flex-1 bg-hairline" />
              <span className="text-xs text-ink-muted">{t("orDivider")}</span>
              <span className="h-px flex-1 bg-hairline" />
            </div>

            <button
              type="button"
              className="btn w-full"
              disabled={googleAuth.isPending}
              onClick={handleGoogleClick}
            >
              <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true" className="shrink-0">
                <path
                  fill="currentColor"
                  d="M9 7.36v3.48h4.84c-.21 1.12-.85 2.07-1.8 2.71l2.91 2.26c1.7-1.57 2.68-3.88 2.68-6.63 0-.64-.06-1.25-.16-1.82H9z"
                />
                <path
                  fill="currentColor"
                  d="M9 18c2.43 0 4.47-.8 5.96-2.19l-2.91-2.26c-.8.54-1.83.86-3.05.86-2.34 0-4.33-1.58-5.04-3.71H.95v2.33A9 9 0 0 0 9 18z"
                />
                <path
                  fill="currentColor"
                  d="M3.96 10.7A5.41 5.41 0 0 1 3.68 9c0-.59.1-1.16.28-1.7V4.97H.95A9 9 0 0 0 0 9c0 1.45.35 2.82.95 4.03l3.01-2.33z"
                />
                <path
                  fill="currentColor"
                  d="M9 3.58c1.32 0 2.51.45 3.44 1.35l2.58-2.58C13.46.89 11.43 0 9 0A9 9 0 0 0 .95 4.97L3.96 7.3C4.67 5.17 6.66 3.58 9 3.58z"
                />
              </svg>
              <span>{googleAuth.isPending ? t("signingInGoogle") : t("continueWithGoogle")}</span>
            </button>
          </form>
        ) : (
          <form onSubmit={handleVerifyOtp} className="flex flex-col gap-4" noValidate>
            <div>
              <label htmlFor="login-otp" className="block text-sm font-medium text-ink mb-1">
                {t("otpLabel")}
              </label>
              <input
                id="login-otp"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                className="field-input tabular"
                value={otp}
                onChange={(e) => setOtp(e.target.value)}
                placeholder="123456"
                required
              />
            </div>

            <label className="flex items-center gap-3 min-h-[44px] py-1 text-sm text-ink-muted cursor-pointer">
              <input
                type="checkbox"
                checked={dpdpConsent}
                onChange={(e) => setDpdpConsent(e.target.checked)}
                className="h-5 w-5 shrink-0"
              />
              <span>{t("dpdpConsent")}</span>
            </label>

            {errorMsg ? (
              <div role="alert" className="badge badge-als whitespace-normal">
                {errorMsg}
              </div>
            ) : null}

            <div className="flex gap-2">
              <button
                type="button"
                className="btn flex-1"
                onClick={() => {
                  setStep("phone");
                  setErrorMsg(null);
                }}
              >
                Change number
              </button>
              <button type="submit" className="btn btn-primary flex-1" disabled={verOtp.isPending}>
                {verOtp.isPending ? t("verifyingOtp") : t("verifySignIn")}
              </button>
            </div>
          </form>
        )}
      </section>
    </main>
  );
}
