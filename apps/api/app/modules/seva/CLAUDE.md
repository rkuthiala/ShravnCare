# Module: `seva` (AarogyaSeva & ShravnCare — ADR-008)

## Ownership
- Tables (Migration `0008_seva_shravan_care`): `care_practitioners`, `care_households`, `care_patients`, `care_service_catalog`, `shravan_subscriptions`, `care_sterile_kits`, `care_visits`, `care_biowaste_manifests`, `care_lab_samples`, `rapid_response_dispatches`.
- Mounted exclusively when `"seva"` is present in `ENABLED_MODULES` (`ADR-006`).

## Hard Invariants
1. **Zero Government Hospital Staff:** `employment_type` must be in `{'private_hospital', 'freelance', 'retired', 'contract'}` and `govt_employee_ban_attested == True`.
2. **BNSS Sec 163 2-Stage Verification:** Activation requires Stage 1 + active Group Medical Indemnity; L3 ICU/ER and Rapid-Response require Stage 2 Individual Citizen Character Certificate (auto-triggered at Visit #3).
3. **Clinical & Female Nurse Safety:** Solo female home visits restricted to 07:00–19:00 IST; hard ban on first-dose IV antibiotics & blood transfusions; mandatory 4-digit patient OTP consent; 15-min post-injection wait.
4. **BMW Rules 2016 Payout Gate:** `payout_eligible` cannot become `True` for bio-waste-generating visits until `biowaste_photo_key` is uploaded.
5. **Money & Ports:** Strictly integer `*_paise BIGINT` (`ADR-002`); WhatsApp/SMS via `app/ports/*` (`ADR-007`); zero medicine delivery.
