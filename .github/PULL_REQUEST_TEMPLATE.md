## Summary

<!-- What does this PR do? Why? Link the ticket: Fixes AV-XXX -->

## Type of Change

- [ ] Feature
- [ ] Bug fix
- [ ] Refactor (no behaviour change)
- [ ] Docs / config only
- [ ] Infrastructure

## Test Plan

- [ ] Unit tests added / updated
- [ ] Integration tests pass locally (`make test-api`)
- [ ] Web tests pass (`make test-web`)
- [ ] Tested manually in local dev environment

## Schema Changes

- [ ] No schema changes
- [ ] Migration added — tested `alembic upgrade head` AND `alembic downgrade -1`

## Security Checklist

- [ ] No secrets or credentials in code
- [ ] All money amounts stored as `BIGINT` in paise (no `DECIMAL`/`FLOAT`)
- [ ] Razorpay/UPI webhooks verified with HMAC if touched
- [ ] No OTP values in logs

## Breaking Changes

<!-- List any breaking API changes, migration impacts, or env var additions -->
