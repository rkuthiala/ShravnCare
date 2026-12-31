# RoI & Retention Audit [ROI]

**Not a build phase gate.** Scheduled for Month 2 post-launch, when real user data exists.

This document defines what to measure, how to compute it, and what thresholds prompt action.

---

## When to run

- First run: 60 days after first paying tenant goes live
- Repeat: monthly thereafter
- Trigger for emergency run: subscription churn rate > 20% in any single month

---

## Metrics to capture

### Supply side (operators/institutions)

| Metric | Formula | Target (placeholder — revise with real data) |
|---|---|---|
| Active tenants | COUNT of tenants with `status = active` | — |
| Subscription renewal rate | Tenants renewed / tenants due for renewal in period | > 80% |
| Fleet utilisation | Trips completed / (active vehicles × operating hours) | > 40% |
| Operator dispatch frequency | Avg trips/vehicle/week | > 5 |
| Onboarding conversion | Applications submitted → tenants activated / applications submitted | > 60% |
| Time to first dispatch | Days from activation to first completed trip | < 7 days |

### Demand side (patients)

| Metric | Formula | Target |
|---|---|---|
| Repeat booking rate | Patients who booked ≥ 2 trips / total patients who booked | > 30% |
| Booking completion rate | Trips completed / trips requested | > 85% |
| Cancellation rate by stage | Cancelled before dispatch / after dispatch | < 10% / < 3% |
| Average booking-to-assignment time | Median `assigned_at - requested_at` | < 5 min |

### Revenue

| Metric | Formula |
|---|---|
| MRR (Monthly Recurring Revenue) | SUM(active_vehicles × subscription_rate_paise by type) |
| Trip revenue | SUM(platform_fee_paise for completed trips in month) |
| Onboarding revenue | SUM(onboarding_fee_paise invoiced in month) |
| Net Revenue Retention | (MRR end of month - MRR start + expansion MRR) / MRR start |
| CAC (Customer Acquisition Cost) | Sales + marketing spend / new tenants activated |
| LTV estimate | Average subscription MRR per tenant × estimated months retained |
| LTV:CAC ratio | LTV / CAC — target > 3× |

### Operational

| Metric | Formula |
|---|---|
| Dispatch success rate | Trips successfully dispatched / total dispatch requests | > 90% |
| GPS coverage | Trips with complete GPS track / total trips | > 95% |
| AIS-140 compliance | Vehicles with hardware integrated / total in\_service vehicles | > 80% by Month 3 |
| Notification delivery | Successful notifications / total sent | > 97% |

---

## Data sources

All metrics should be computable from:
- `trips`, `trip_events` — demand side
- `subscription_line_items`, `invoices`, `billing_runs` — revenue
- `tenants`, `onboarding_applications` — supply side conversion
- `driver_heartbeats` — GPS coverage
- `notifications` — delivery rate

Build a read-only analytics query set in `modules/reporting/` — do not run analytics queries against operational tables in production.

---

## Action thresholds

| Metric | Threshold | Action |
|---|---|---|
| Subscription renewal rate < 70% | Month 2 | Emergency churn investigation; customer success outreach |
| Booking completion rate < 80% | Any month | Dispatch coverage gap analysis by geography |
| Time to first dispatch > 14 days | Any cohort | Onboarding friction review |
| LTV:CAC < 2× | Month 3 | Pricing review; CAC reduction plan |
| Operator dispatch frequency < 2/week | 30% of operators | At-risk operator programme |

---

## Audit record

| Run date | Run by | Key findings | Actions taken |
|---|---|---|---|
| — | — | — | — |
