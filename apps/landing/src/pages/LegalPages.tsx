import { useState, type FormEvent } from "react";

const API_BASE =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/+$/, "") ||
  "http://localhost:8000";

const LEGAL_ENTITY_NAME =
  (import.meta.env.VITE_LEGAL_ENTITY_NAME as string | undefined) ||
  "ShravnCare Healthcare Technologies Pvt. Ltd.";
const LEGAL_ENTITY_CIN =
  (import.meta.env.VITE_LEGAL_ENTITY_CIN as string | undefined) ||
  "U86909CH2026PTC045190";
const GRIEVANCE_OFFICER_NAME =
  (import.meta.env.VITE_GRIEVANCE_OFFICER_NAME as string | undefined) ||
  "Ananya Verma, Data Protection & Grievance Officer";

export function PrivacyPage() {
  return (
    <article className="max-w-3xl mx-auto px-4 sm:px-6 py-12 flex flex-col gap-5">
      <h1 className="text-3xl font-semibold text-ink">Privacy Policy (DPDP Act 2023)</h1>
      <p className="text-ink-muted">
        Effective Date: December 30, 2026 | Data Fiduciary: {LEGAL_ENTITY_NAME} (CIN:{" "}
        {LEGAL_ENTITY_CIN})
      </p>
      <section className="panel p-6 flex flex-col gap-3">
        <h2 className="text-lg font-semibold text-ink">1. Purpose-Limited Collection</h2>
        <p className="text-ink">
          We collect only the mobile number, verified home address, clinical home-nursing service
          details, and explicit consent timestamp required to coordinate ShravnCare visits, verify
          patient OTP consent, share family vitals updates, coordinate partner emergency escalations,
          and issue statutory GST invoices.
        </p>
        <h2 className="text-lg font-semibold text-ink">2. Data Residency and Retention</h2>
        <p className="text-ink">
          All operational records and financial ledgers are hosted exclusively in India. Non-statutory
          visit telemetry may be exported or erased upon request; statutory GST, bio-waste, and
          clinical compliance trails are retained only as required by Indian law.
        </p>
        <h2 className="text-lg font-semibold text-ink">
          3. Data Principal Rights and Self-Service Erasure
        </h2>
        <p className="text-ink">
          Under the Digital Personal Data Protection Act, 2023 and DPDP Rules 2025, you may withdraw
          non-statutory consent, request a copy of your personal data, seek correction, or request
          erasure from your account settings or by contacting our Grievance Officer below.
        </p>
        <h2 className="text-lg font-semibold text-ink">
          4. Grievance Officer and Data Protection Board Escalation
        </h2>
        <ul className="list-disc pl-5 text-ink flex flex-col gap-1.5 text-sm sm:text-base">
          <li>
            <strong>Grievance Officer:</strong> {GRIEVANCE_OFFICER_NAME}
          </li>
          <li>
            <strong>Email:</strong> privacy@shravncare.in (Accessibility: accessibility@shravncare.in)
          </li>
          <li>
            <strong>Postal Address:</strong> ShravnCare Operations Desk, Sector 17, Chandigarh
            160017, India
          </li>
          <li>
            <strong>Resolution SLA:</strong> Acknowledgement within 72 hours and final resolution
            within 90 days as mandated under DPDP Rules. If unresolved, you may escalate directly to
            the Data Protection Board of India (DPBI).
          </li>
        </ul>
      </section>
    </article>
  );
}

export function TermsPage() {
  return (
    <article className="max-w-3xl mx-auto px-4 sm:px-6 py-12 flex flex-col gap-5">
      <h1 className="text-3xl font-semibold text-ink">Terms of Service</h1>
      <p className="text-ink-muted">Effective Date: December 30, 2026</p>
      <section className="panel p-6 flex flex-col gap-3">
        <h2 className="text-lg font-semibold text-ink">1. Emergency Helpline Priority</h2>
        <p className="text-ink">
          ShravnCare is a private clinical home-nursing and elder-care platform. For immediate
          life-threatening emergencies, always dial 108 or 112 first.
        </p>
        <h2 className="text-lg font-semibold text-ink">2. Clinical and Safety Obligations</h2>
        <p className="text-ink">
          ShravnCare clinicians maintain active nursing, physiotherapy, or medical council
          registration, private-hospital attestation, 2-stage police verification, zero first-dose IV
          antibiotic administration at home, and certified bio-waste sealing under BMW Rules 2016.
        </p>
        <h2 className="text-lg font-semibold text-ink">3. NMC Compliance and Transparent Billing</h2>
        <p className="text-ink">
          ShravnCare enforces zero doctor referral commissions and zero fee-splitting in strict
          compliance with NMC regulations. Independent clinicians earn documented service fees for
          verified clinical care delivered.
        </p>
      </section>
    </article>
  );
}

export function RefundPolicyPage() {
  return (
    <article className="max-w-3xl mx-auto px-4 sm:px-6 py-12 flex flex-col gap-5">
      <h1 className="text-3xl font-semibold text-ink">Refund &amp; Cancellation Policy</h1>
      <p className="text-ink-muted">Effective Date: December 30, 2026</p>
      <section className="panel p-6 flex flex-col gap-3">
        <h2 className="text-lg font-semibold text-ink">1. Visit 1 Credit Window</h2>
        <p className="text-ink">
          Families who subscribe to a monthly ShravnCare plan within 48 hours of their first trial
          home visit receive a 100% credit of the Visit 1 fee toward their first billing cycle.
        </p>
        <h2 className="text-lg font-semibold text-ink">2. Monthly Subscriptions</h2>
        <p className="text-ink">
          Subscriptions cancelled prior to the next renewal date incur zero future charges. Unused
          visit credits remain valid through the end of the active billing period.
        </p>
        <h2 className="text-lg font-semibold text-ink">3. Visit Refunds</h2>
        <p className="text-ink">
          Scheduled visits cancelled at least 4 hours in advance or verified as service failures are
          refunded to the original payment source within 5 to 7 business days.
        </p>
      </section>
    </article>
  );
}

export function ContactPage() {
  const [orgName, setOrgName] = useState("");
  const [roleType, setRoleType] = useState("shravan_family");
  const [phone, setPhone] = useState("");
  const [city, setCity] = useState("Chandigarh");
  const [notes, setNotes] = useState("");
  const [website, setWebsite] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submittedId, setSubmittedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (orgName.trim().length < 2 || phone.trim().length < 10) {
      setError("Enter your family or organization name and a valid 10-digit mobile number.");
      return;
    }
    setSubmitting(true);
    try {
      const resp = await fetch(`${API_BASE}/v1/growth/partner-inquiry`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({
          org_name: orgName.trim(),
          role_type: roleType,
          phone: phone.trim(),
          city: city.trim(),
          notes: notes.trim() || null,
          website,
        }),
      });
      if (!resp.ok) {
        const body = (await resp.json().catch(() => ({}))) as { detail?: string };
        throw new Error(body.detail || `Submission failed (${resp.status})`);
      }
      const data = (await resp.json()) as { id: string };
      setSubmittedId(data.id);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Could not reach our care desk. Please retry or email privacy@shravncare.in."
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <article className="max-w-3xl mx-auto px-4 sm:px-6 py-12 flex flex-col gap-5">
      <h1 className="text-3xl font-semibold text-ink">Enroll Your Family or Partner With Us</h1>
      <p className="text-ink-muted">
        Serving senior families across India alongside hospital discharge desks, specialty clinics,
        and certified medical transport partners.
      </p>

      <section className="panel p-6">
        {submittedId ? (
          <div role="status" aria-live="polite" className="flex flex-col gap-2">
            <h2 className="text-lg font-semibold text-ok">Care inquiry recorded</h2>
            <p className="text-ink">
              Reference <span className="tabular font-medium">{submittedId}</span>: Our care
              coordination team will contact <strong>{orgName}</strong> ({city}) on{" "}
              <span className="tabular">{phone}</span> within 1 business day.
            </p>
          </div>
        ) : (
          <form onSubmit={(e) => void handleSubmit(e)} className="flex flex-col gap-4">
            <div className="sr-only" aria-hidden="true">
              <label htmlFor="contact-website">Website</label>
              <input
                id="contact-website"
                tabIndex={-1}
                autoComplete="off"
                value={website}
                onChange={(e) => setWebsite(e.target.value)}
              />
            </div>

            <div>
              <label htmlFor="contact-org" className="block text-sm font-medium mb-1">
                Family, Hospital, or Partner Name
              </label>
              <input
                id="contact-org"
                className="field-input"
                value={orgName}
                onChange={(e) => setOrgName(e.target.value)}
                placeholder="e.g. Sharma Family or Shivalik Hospital Discharge Desk"
                required
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label htmlFor="contact-type" className="block text-sm font-medium mb-1">
                  Inquiry Type
                </label>
                <select
                  id="contact-type"
                  className="field-input"
                  value={roleType}
                  onChange={(e) => setRoleType(e.target.value)}
                >
                  <option value="shravan_family">Senior Family Home Care Plan</option>
                  <option value="hospital_discharge_desk">Hospital Discharge Desk Partner</option>
                  <option value="clinic_institution">Specialty Clinic / Trust Partner</option>
                  <option value="transport_partner">Certified Medical Transport Partner</option>
                </select>
              </div>
              <div>
                <label htmlFor="contact-city" className="block text-sm font-medium mb-1">
                  City
                </label>
                <input
                  id="contact-city"
                  className="field-input"
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  placeholder="Chandigarh, Mohali, Panchkula, or your city"
                  required
                />
              </div>
            </div>

            <div>
              <label htmlFor="contact-phone" className="block text-sm font-medium mb-1">
                Mobile Number (+91)
              </label>
              <input
                id="contact-phone"
                type="tel"
                className="field-input tabular"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="+91 98765 43210"
                required
              />
            </div>

            <div>
              <label htmlFor="contact-notes" className="block text-sm font-medium mb-1">
                Care Needs or Partnership Notes (optional)
              </label>
              <input
                id="contact-notes"
                className="field-input"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="e.g. Gold couple plan, post-TKR physiotherapy, or hospital discharge coordination"
              />
            </div>

            {error ? (
              <p role="alert" className="text-sm text-als font-medium">
                {error}
              </p>
            ) : null}

            <div>
              <button
                type="submit"
                className="btn btn-primary whitespace-nowrap"
                disabled={submitting}
              >
                {submitting ? "Submitting..." : "Submit Inquiry"}
              </button>
            </div>
          </form>
        )}
      </section>
    </article>
  );
}
