#!/usr/bin/env python3
"""
check-phase-gate.py

CI enforcement script. Reads the BUILD-TRACKER.md and phase docs to verify
that a phase gate is actually closed before allowing CI to mark it complete.

Usage:
    python scripts/check-phase-gate.py phase-01
    python scripts/check-phase-gate.py phase-02
    python scripts/check-phase-gate.py all

Exit codes:
    0 = gate passes
    1 = gate fails (with reasons printed)
"""

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
TRACKER = ROOT / "docs" / "build" / "BUILD-TRACKER.md"
BUILD_DIR = ROOT / "docs" / "build"
GOVERNANCE_DIR = ROOT / "docs" / "governance"
DECISIONS_DIR = ROOT / "docs" / "decisions"
API_DIR = ROOT / "apps" / "api"

PHASES = ["phase-01", "phase-02", "phase-03", "phase-04", "phase-05"]

ERRORS: list[str] = []
WARNINGS: list[str] = []


def error(msg: str) -> None:
    ERRORS.append(f"  ✗ {msg}")


def warn(msg: str) -> None:
    WARNINGS.append(f"  ⚠ {msg}")


def ok(msg: str) -> None:
    print(f"  ✓ {msg}")


# ---------------------------------------------------------------------------
# Gate checklist parsing
# ---------------------------------------------------------------------------

def parse_gate_checklist(phase: str) -> tuple[list[str], list[str]]:
    """Returns (unchecked_items, checked_items) from the phase doc gate checklist."""
    phase_file = BUILD_DIR / f"{phase}.md"
    if not phase_file.exists():
        error(f"Phase doc not found: {phase_file}")
        return [], []

    content = phase_file.read_text(encoding="utf-8")
    # Find gate checklist section
    gate_section = re.search(r"## (?:Phase \d+ )?Gate Checklist.*?(?=\n## |\Z)", content, re.DOTALL)
    if not gate_section:
        error(f"No gate checklist found in {phase_file.name}")
        return [], []

    checklist = gate_section.group(0)
    unchecked = re.findall(r"^- \[ \] (.+)$", checklist, re.MULTILINE)
    checked = re.findall(r"^- \[x\] (.+)$", checklist, re.MULTILINE | re.IGNORECASE)
    return unchecked, checked


# ---------------------------------------------------------------------------
# File existence checks
# ---------------------------------------------------------------------------

def check_file_exists(path: Path, label: str) -> bool:
    if path.exists():
        ok(f"{label} exists")
        return True
    else:
        error(f"{label} missing: {path.relative_to(ROOT)}")
        return False


# ---------------------------------------------------------------------------
# Source code hygiene checks
# ---------------------------------------------------------------------------

def check_no_decimal_float_in_billing() -> None:
    billing_dir = API_DIR / "app" / "modules" / "billing"
    if not billing_dir.exists():
        warn("Billing module not yet created — skipping money type check")
        return

    violations = []
    for py_file in billing_dir.rglob("*.py"):
        content = py_file.read_text(encoding="utf-8")
        # Exclude comments and string literals (rough check)
        for i, line in enumerate(content.splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            if re.search(r"\b(DECIMAL|Float|float\(|Decimal\()", line):
                violations.append(f"{py_file.relative_to(ROOT)}:{i}: {stripped[:80]}")

    if violations:
        for v in violations:
            error(f"DECIMAL/FLOAT in billing: {v}")
    else:
        ok("No DECIMAL/FLOAT types in billing module")


def _annotation_contains_any(node: ast.AST | None) -> bool:
    """Return True if an AST type-annotation node references `Any`."""
    if node is None:
        return False
    for child in ast.walk(node):
        if isinstance(child, ast.Name) and child.id == "Any":
            return True
        if isinstance(child, ast.Attribute) and child.attr == "Any":
            return True
    return False


def check_no_any_types() -> None:
    modules_dir = API_DIR / "app" / "modules"
    if not modules_dir.exists():
        warn("Modules dir not yet created — skipping Any type check")
        return

    violations = []
    for py_file in modules_dir.rglob("*.py"):
        if "test" in py_file.parts:
            continue
        source = py_file.read_text(encoding="utf-8")
        try:
            tree = ast.parse(source, filename=str(py_file))
        except SyntaxError as exc:
            violations.append(f"{py_file.relative_to(ROOT)}:{exc.lineno or 0} (SyntaxError)")
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                all_args = (
                    list(node.args.posonlyargs)
                    + list(node.args.args)
                    + list(node.args.kwonlyargs)
                )
                if node.args.vararg:
                    all_args.append(node.args.vararg)
                if node.args.kwarg:
                    all_args.append(node.args.kwarg)
                for arg in all_args:
                    if _annotation_contains_any(arg.annotation):
                        violations.append(f"{py_file.relative_to(ROOT)}:{arg.lineno}")
                if _annotation_contains_any(node.returns):
                    violations.append(f"{py_file.relative_to(ROOT)}:{node.lineno}")
            elif isinstance(node, ast.AnnAssign):
                if _annotation_contains_any(node.annotation):
                    violations.append(f"{py_file.relative_to(ROOT)}:{node.lineno}")

    if violations:
        for v in violations[:5]:  # Show max 5
            error(f"Any type found: {v}")
        if len(violations) > 5:
            error(f"...and {len(violations) - 5} more Any type violations")
    else:
        ok("No Any types in module code")


BANNED_VENDOR_SDKS = {
    "razorpay",
    "boto3",
    "botocore",
    "firebase_admin",
    "googlemaps",
    "twilio",
    "sentry_sdk",
}


def check_no_direct_vendor_imports() -> None:
    """Enforce ADR-007: modules must use typed ports, never import vendor SDKs directly."""
    modules_dir = API_DIR / "app" / "modules"
    if not modules_dir.exists():
        warn("Modules dir not yet created — skipping ADR-007 vendor SDK import check")
        return

    violations = []
    for py_file in modules_dir.rglob("*.py"):
        if "test" in py_file.parts:
            continue
        source = py_file.read_text(encoding="utf-8")
        try:
            tree = ast.parse(source, filename=str(py_file))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    if top in BANNED_VENDOR_SDKS:
                        violations.append(f"{py_file.relative_to(ROOT)}:{node.lineno} imports {top}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                top = node.module.split(".")[0]
                if top in BANNED_VENDOR_SDKS:
                    violations.append(f"{py_file.relative_to(ROOT)}:{node.lineno} imports from {top}")

    if violations:
        for v in violations:
            error(f"ADR-007 violation (direct vendor SDK import in module): {v}")
    else:
        ok("No direct third-party vendor SDK imports in modules (ADR-007)")


def check_no_hardcoded_secrets() -> None:
    src_dirs = [API_DIR / "app", ROOT / "apps" / "web" / "src"]
    patterns = [
        r"sk_live_[a-zA-Z0-9]+",          # Razorpay live key
        r"rzp_live_[a-zA-Z0-9]+",          # Razorpay key ID
        r"password\s*=\s*['\"][^'\"]{4,}", # hardcoded password
        r"secret\s*=\s*['\"][^'\"]{8,}",   # hardcoded secret
    ]
    violations = []
    for src_dir in src_dirs:
        if not src_dir.exists():
            continue
        for f in src_dir.rglob("*"):
            if f.suffix not in (".py", ".ts", ".tsx", ".dart"):
                continue
            if "test" in str(f) or ".env" in str(f):
                continue
            content = f.read_text(encoding="utf-8", errors="ignore")
            for pattern in patterns:
                if re.search(pattern, content, re.IGNORECASE):
                    violations.append(f"{f.relative_to(ROOT)}: matched {pattern[:30]}")

    if violations:
        for v in violations:
            error(f"Potential hardcoded secret: {v}")
    else:
        ok("No hardcoded secrets detected in source")


def check_rls_in_migrations() -> None:
    migrations_dir = API_DIR / "migrations" / "versions"
    if not migrations_dir.exists():
        warn("Migrations dir not yet created — skipping RLS check")
        return

    missing_rls = []
    for migration_file in sorted(migrations_dir.glob("*.py")):
        content = migration_file.read_text(encoding="utf-8")
        # Check if migration creates tables but lacks RLS
        tables_created = re.findall(r"op\.create_table\(['\"](\w+)['\"]", content)
        if tables_created:
            has_rls = "ENABLE ROW LEVEL SECURITY" in content or "enable row level security" in content.lower()
            if not has_rls:
                missing_rls.append(f"{migration_file.name}: creates {tables_created} but no RLS")

    if missing_rls:
        for m in missing_rls:
            error(f"Missing RLS: {m}")
    else:
        ok("All migrations with CREATE TABLE include RLS")


def check_governance_docs_exist() -> None:
    required = [
        "anti-goals.md",
        "adversarial-sweep.md",
        "economic-constraints.md",
        "red-team.md",
        "token-drain.md",
        "telemetry-baseline.md",
        "sunset-protocol.md",
        "roi-retention.md",
        "mobile-feedback.md",
        "decisions-as-artifacts.md",
    ]
    for doc in required:
        check_file_exists(GOVERNANCE_DIR / doc, f"Governance: {doc}")


def check_adr_index() -> None:
    adr_files = list(DECISIONS_DIR.glob("ADR-[0-9]*.md"))
    if not adr_files:
        warn("No ADR files found yet")
        return
    ok(f"Found {len(adr_files)} ADR files")

    if not TRACKER.exists():
        error(f"BUILD-TRACKER.md missing: {TRACKER.relative_to(ROOT)}")
        return

    # Verify ADRs referenced in BUILD-TRACKER exist
    tracker_content = TRACKER.read_text(encoding="utf-8")
    referenced = re.findall(r"ADR-(\d{3})-[\w-]+\.md", tracker_content)
    for ref_num in referenced:
        matching = [f for f in adr_files if f.name.startswith(f"ADR-{ref_num}")]
        if not matching:
            error(f"ADR-{ref_num} referenced in BUILD-TRACKER but file not found")


# ---------------------------------------------------------------------------
# Per-phase checks
# ---------------------------------------------------------------------------

def check_phase_01() -> None:
    print("\n[Phase 1] Foundation checks")

    check_file_exists(API_DIR / "app" / "main.py", "API main.py")
    check_file_exists(API_DIR / "app" / "settings.py", "settings.py")
    check_file_exists(API_DIR / "app" / "database.py", "database.py")
    check_file_exists(API_DIR / "alembic.ini", "alembic.ini")
    check_file_exists(API_DIR / ".importlinter", "import-linter config")
    check_file_exists(API_DIR / "pyproject.toml", "pyproject.toml")

    # Check module stubs exist
    for module in ["core", "identity", "fleet", "booking", "dispatch", "billing", "notifications", "audit", "reporting"]:
        module_dir = API_DIR / "app" / "modules" / module
        check_file_exists(module_dir / "service.py", f"modules/{module}/service.py")
        check_file_exists(module_dir / "events.py", f"modules/{module}/events.py")
        check_file_exists(module_dir / "schemas.py", f"modules/{module}/schemas.py")

    # Check first migration
    migrations_dir = API_DIR / "migrations" / "versions"
    if migrations_dir.exists():
        migration_files = list(migrations_dir.glob("*.py"))
        outbox_migration = [f for f in migration_files if "outbox" in f.name]
        if outbox_migration:
            ok("Migration 0001 (outbox_events) found")
        else:
            error("Migration 0001 (outbox_events) not found")
    else:
        error("Migrations directory not created")


def check_phase_02() -> None:
    print("\n[Phase 2] Booking loop checks")
    check_phase_01()  # Phase 2 requires Phase 1

    # Check key module files exist
    modules_to_check = {
        "identity": ["otp.py", "jwt.py", "router.py"],
        "core": ["documents.py", "router.py"],
        "fleet": ["gps.py", "ais140.py", "staff.py", "router.py"],
        "booking": ["state_machine.py", "router.py"],
        "dispatch": ["ranking.py", "router.py"],
        "notifications": ["sms.py", "push.py", "consumers.py"],
    }
    for module, files in modules_to_check.items():
        for f in files:
            check_file_exists(API_DIR / "app" / "modules" / module / f, f"modules/{module}/{f}")

    check_no_any_types()
    check_no_direct_vendor_imports()
    check_no_hardcoded_secrets()
    check_rls_in_migrations()


def check_phase_03() -> None:
    print("\n[Phase 3] Billing checks")
    check_phase_02()

    billing_files = ["fare.py", "razorpay_client.py", "webhooks.py", "ledger.py",
                     "cash.py", "subscriptions.py", "billing_run.py", "dunning.py", "settlement.py",
                     "onboarding_fee.py", "router.py"]
    for f in billing_files:
        check_file_exists(API_DIR / "app" / "modules" / "billing" / f, f"modules/billing/{f}")

    check_file_exists(API_DIR / "app" / "worker" / "beat_schedule.py", "apps/api/app/worker/beat_schedule.py")
    check_file_exists(API_DIR / "app" / "worker" / "jobs" / "reconciliation.py", "apps/api/app/worker/jobs/reconciliation.py")
    check_no_decimal_float_in_billing()
    check_no_hardcoded_secrets()


def check_phase_04() -> None:
    print("\n[Phase 4] Web console checks")
    check_phase_03()

    web_src = ROOT / "apps" / "web" / "src"
    check_file_exists(web_src / "api", "Web generated API client dir")
    check_file_exists(web_src / "features" / "auth", "Web auth feature")
    check_file_exists(web_src / "features" / "dispatch", "Web dispatch feature")
    check_file_exists(API_DIR / "app" / "routers" / "realtime.py", "WebSocket realtime router")

    # Check no hand-written fetch calls in web features (.ts and .tsx)
    features_dir = web_src / "features"
    if features_dir.exists():
        violations = []
        for ts_file in list(features_dir.rglob("*.ts")) + list(features_dir.rglob("*.tsx")):
            content = ts_file.read_text(encoding="utf-8")
            if re.search(r"\bfetch\s*\(|axios\.(get|post|put|patch|delete)\s*\(", content):
                violations.append(str(ts_file.relative_to(ROOT)))
        if violations:
            for v in violations:
                error(f"Hand-written API call found (use generated client): {v}")
        else:
            ok("No hand-written fetch/axios calls in web features")


def check_phase_05() -> None:
    print("\n[Phase 5] Mobile + landing checks")
    check_phase_04()

    mobile_lib = ROOT / "apps" / "mobile" / "lib"
    check_file_exists(mobile_lib / "config" / "env.dart", "Flutter env config")
    check_file_exists(mobile_lib / "api", "Flutter generated API client dir")
    check_file_exists(mobile_lib / "services" / "gps_sender.dart", "GPS sender service")
    check_file_exists(ROOT / "apps" / "landing", "Landing page app dir")


# ---------------------------------------------------------------------------
# Gate checklist items check
# ---------------------------------------------------------------------------

def check_gate_checklist(phase: str) -> None:
    unchecked, checked = parse_gate_checklist(phase)
    if unchecked:
        print(f"\n  Gate checklist: {len(checked)} checked, {len(unchecked)} unchecked")
        for item in unchecked:
            error(f"Gate item unchecked: {item[:80]}")
    else:
        ok(f"All {len(checked)} gate checklist items are checked")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run_phase(phase: str) -> None:
    print(f"\n{'='*60}")
    print(f"Checking gate: {phase}")
    print('='*60)

    # Always check governance docs
    check_governance_docs_exist()
    check_adr_index()

    # Phase-specific checks
    dispatch = {
        "phase-01": check_phase_01,
        "phase-02": check_phase_02,
        "phase-03": check_phase_03,
        "phase-04": check_phase_04,
        "phase-05": check_phase_05,
    }
    if phase in dispatch:
        dispatch[phase]()
    else:
        error(f"Unknown phase: {phase}")
        return

    # Check gate checklist in the phase doc
    check_gate_checklist(phase)


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: check-phase-gate.py <phase-01|phase-02|...|all>")
        return 1

    target = sys.argv[1].lower()
    phases_to_check = PHASES if target == "all" else [target]

    for phase in phases_to_check:
        run_phase(phase)

    print(f"\n{'='*60}")
    if WARNINGS:
        print("Warnings:")
        for w in WARNINGS:
            print(w)

    if ERRORS:
        print(f"\nFailed — {len(ERRORS)} error(s):")
        for e in ERRORS:
            print(e)
        print("\nPhase gate is NOT closed.")
        return 1
    else:
        print(f"\nAll checks passed. Phase gate is CLOSED.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
