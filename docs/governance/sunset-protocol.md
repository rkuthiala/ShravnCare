# Sunset / Deprecation Protocol [SUN]

Run at Phase 4 gate. Validates that the versioning and deprecation system works before real clients depend on it.

---

## The rule

API breaking changes require a new version route (`/v2/`). The old route continues to function during a deprecation window. Clients are notified via a `Deprecation` response header.

No route is silently removed. No route changes its response schema without a version bump.

---

## The Phase 4 Sunset Test

Choose one endpoint that was built in Phase 2 or Phase 3. Replace its behaviour in v2.

Suggested candidate: `GET /v1/trips/{id}` — add a new field `medical_staff_names` to the response. This is additive (v1 safe), but simulate it as a breaking change for the test.

### Steps

**Step 1 — Create the v2 route**
```python
# apps/api/app/modules/booking/router.py
@router.get("/v2/trips/{trip_id}")
async def get_trip_v2(trip_id: UUID, ...) -> TripResponseV2:
    ...
```

**Step 2 — Add Deprecation header to v1 route**
```python
@router.get("/v1/trips/{trip_id}")
async def get_trip_v1(trip_id: UUID, response: Response, ...) -> TripResponseV1:
    response.headers["Deprecation"] = "true"
    response.headers["Sunset"] = "2026-12-31"
    response.headers["Link"] = '</v2/trips/{trip_id}>; rel="successor-version"'
    ...
```

**Step 3 — Verify v1 still works**
```bash
curl -v https://staging.aarogyavahan.in/v1/trips/{test_trip_id}
# Must return 200 with original schema
# Must include Deprecation: true header
```

**Step 4 — Verify v2 works**
```bash
curl https://staging.aarogyavahan.in/v2/trips/{test_trip_id}
# Must return 200 with new schema
```

**Step 5 — Verify old TypeScript client still compiles**
```bash
# Regenerate client from current OpenAPI spec (which now includes both v1 and v2)
make openapi
# Old TypeScript code using the v1 client must still compile without changes
npm run type-check
```

**Step 6 — Verify contract drift check catches a manual edit**
```bash
# Manually edit one field name in apps/web/src/api/ (simulating a developer workaround)
git diff apps/web/src/api/
# CI must fail on: git diff --exit-code apps/web/src/api/
```

### Pass conditions

- [ ] `GET /v1/trips/{id}` returns 200 with `Deprecation: true` header
- [ ] `GET /v2/trips/{id}` returns 200 with new schema
- [ ] Old TypeScript client compiles without modification after v2 route added
- [ ] CI contract drift check catches a manually edited generated file

---

## Record

| Phase gate | Date | Endpoint tested | Pass |
|---|---|---|---|
| Phase 4 | — | — | ⬜ |
