# AarogyaVahan

Marketplace platform for patient transport and ambulance management in India.

## What This Is

AarogyaVahan is a B2B2C SaaS platform that connects ambulance operators and institutions with patients who need transport. Think Uber for ambulances — with a platform subscription model, white-labelled apps for institutions, and full compliance with GOI AIS-140 GPS mandate.

**Revenue streams:** Onboarding fee per ambulance (by type) · Monthly subscription per active ambulance · Per-trip platform fee

## Repository Structure

```
apps/
  api/        FastAPI backend (Python 3.12, PostgreSQL 16, Redis)
  web/        React web console (Dispatcher, Fleet Manager, Admin views)
  mobile/     Flutter app (Patient, Driver, Operator — single binary, role-based)
docs/
  architecture/   System architecture and module map
  schema/         Database schema and data model
  billing/        Payment architecture, subscription and unit economics
  forensics/      Pre-build codebase analysis (historical, read-only reference)
  reference/      Source reference material from related projects
infra/
  terraform/      AWS infrastructure as code (ap-south-1)
  docker/         Dockerfiles per service
scripts/          Dev and ops utility scripts
.github/
  workflows/      CI/CD pipelines
```

## Quick Start (Local Dev)

```bash
cp .env.example .env
# Fill in required values in .env

make dev          # Start all services via docker-compose
make api-logs     # Tail API logs
make migrate      # Run database migrations
make test         # Run full test suite
```

## Key Documentation

- [Architecture](docs/architecture/ARCHITECTURE.md)
- [Database Schema](docs/schema/SCHEMA.md)
- [Payment Architecture](docs/billing/08-payment-architecture.md)
- [Payment Flows](docs/billing/09-payment-flows.md)
- [Subscription Architecture](docs/billing/10-subscription-architecture.md)
- [Unit Economics](docs/billing/07-unit-economics.md)

## Tech Stack

| Layer | Technology |
|---|---|
| API | Python 3.12, FastAPI, SQLAlchemy 2, Alembic |
| Database | PostgreSQL 16 (RDS Multi-AZ), Redis (ElastiCache) |
| Background jobs | Celery + Redis |
| Mobile | Flutter 3.x (iOS + Android) |
| Web console | React 18, TypeScript |
| Infrastructure | AWS (ap-south-1): Fargate, RDS, ElastiCache, S3, SQS, Secrets Manager |
| Payments | Razorpay, UPI AutoPay (NPCI) |
| Notifications | MSG91 (OTP primary + failover) |
| GPS | Driver phone telemetry + AIS-140 hardware stream (dual-stream, phone primary) |

## Environment Variables

See [.env.example](.env.example) for all required variables with descriptions.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).
