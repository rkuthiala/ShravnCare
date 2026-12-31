# Contributing to AarogyaVahan

## Branch Strategy

| Branch | Purpose |
|---|---|
| `main` | Production-ready code only. Protected. |
| `develop` | Integration branch. All feature branches merge here. |
| `feature/<ticket>-<short-desc>` | New features (`feature/AV-42-dispatch-offers`) |
| `fix/<ticket>-<short-desc>` | Bug fixes (`fix/AV-101-otp-retry`) |
| `chore/<desc>` | Non-functional: deps, config, docs (`chore/update-dependencies`) |

## Pull Request Rules

- Every PR targets `develop` (never directly to `main`)
- PR title format: `[AV-123] Short description of change`
- Required: passing CI, at least 1 approval
- Required: migration tested up AND down if schema changes included
- No `--no-verify` bypasses on commits

## Commit Message Convention

```
type(scope): short description

Types: feat | fix | chore | docs | test | refactor | perf
Scope: api | web | mobile | infra | billing | dispatch | auth

Examples:
  feat(dispatch): implement offer-based TTL dispatch queue
  fix(billing): correct proration for mid-cycle vehicle retirement
  chore(infra): add redis healthcheck to docker-compose
```

## Code Standards

### Python (apps/api)
- Formatter: `ruff format` (enforced in CI)
- Linter: `ruff check` with rules: E, F, I, UP, S, B
- Type hints: required on all public functions
- Tests: `pytest`, minimum 90% coverage on new modules

### TypeScript (apps/web)
- Formatter: Prettier
- Linter: ESLint with TypeScript strict rules
- No `any` types — use `unknown` and narrow

### Dart (apps/mobile)
- Formatter: `dart format`
- Linter: `flutter_lints` analysis options
- No hardcoded strings — all via localisation catalogs (`en.json`, `hi.json`)

## Security Rules (Non-negotiable)

- No credentials in source code — all secrets via `.env` locally, AWS Secrets Manager in production
- No wildcard CORS in production
- All money amounts stored as `BIGINT` in paise — never `DECIMAL` or `FLOAT`
- All Razorpay webhooks verified with HMAC-SHA256 constant-time comparison
- No OTP values in logs — only last 4 digits of phone number in dev logs

## Local Setup

```bash
cp .env.example .env
# Fill in required values
make dev
make migrate
make seed   # optional: load dev data
```

See [README.md](README.md) for full setup instructions.
