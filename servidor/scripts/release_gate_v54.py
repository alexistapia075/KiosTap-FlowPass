"""V54: run synthetic reliability gates locally, never against live tenants.

Usage:
  cd servidor
  python scripts/release_gate_v54.py

Requires servidor/requirements-test.txt and Node.js 22+.
For the IndexedDB gate, install fake-indexeddb into a disposable folder and set
INDEXEDDB_MODULE to that folder's fake-indexeddb module path. This script NEVER
changes production data, triggers deploys or contacts Render APIs.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Explicit safe synthetic scenarios. Do NOT scan production files or databases.
GATES = [
    ("Order ack/retry, offline duplicate safety", ["node", "tests/order_confirmation_v54.cjs"]),
    ("Printed authorization, cancellations, receipts", ["node", "tests/print_safety_v54.cjs"]),
    ("Customer QR menu and order flow", ["node", "tests/customer_qr_v49.cjs"]),
    ("Customer experience and cart", ["node", "tests/customer_experience_v51.cjs"]),
    ("Synthetic WAL backup, restore, tampering", [sys.executable, "-m", "pytest", "-q", "tests/test_backup_restore_drill_v54.py"]),
    ("Offline stale pricing and idempotency", [sys.executable, "-m", "pytest", "-q", "tests/test_offline_quotes.py"]),
    ("Kitchen service, permissions, cash ledger", [sys.executable, "-m", "pytest", "-q", "tests/test_service_workflow.py"]),
    ("Cash movement integrity and active orders", [sys.executable, "-m", "pytest", "-q", "tests/test_cash_movements_and_active_orders.py"]),
]

def main() -> int:
    print("KiosTap V54 reliability drill — synthetic data only", flush=True)
    missing, failures = [], []
    for name, cmd in GATES:
        if not shutil.which(cmd[0]) and not Path(cmd[0]).exists():
            missing.append(cmd[0])
            continue
        with tempfile.TemporaryDirectory(prefix="kiostap-v54-gate-") as isolated_data:
            env = {**os.environ,
                   "MESA_DATA_DIR": isolated_data,
                   "MESA_PRODUCTION": "0",
                   "MESA_ENABLE_DAILY_BACKUPS": "0",
                   "MESA_BACKUP_S3_BUCKET": "",
                   "PYTHONDONTWRITEBYTECODE": "1"}
            started = time.monotonic()
            try:
                result = subprocess.run(cmd, cwd=ROOT, env=env,
                    text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
                okay = result.returncode == 0
                output = result.stdout
            except (subprocess.TimeoutExpired, OSError) as exc:
                okay, output = False, str(exc)
            print(("PASS " if okay else "FAIL ") + name +
                  f" ({time.monotonic()-started:.1f}s)", flush=True)
            if not okay:
                failures.append(name)
                print(output[-2400:], flush=True)
    # Browser-independent IndexedDB simulation needs the test adapter. It is
    # a separate hard gate, not silently counted as passed when unavailable.
    fake = os.environ.get("INDEXEDDB_MODULE", "").strip()
    if not fake or not Path(fake).exists():
        missing.append("INDEXEDDB_MODULE (fake-indexeddb test adapter)")
    else:
        with tempfile.TemporaryDirectory(prefix="kiostap-v54-idb-") as isolated_data:
            env = {**os.environ, "MESA_DATA_DIR": isolated_data, "MESA_PRODUCTION": "0"}
            proc = subprocess.run(["node", "tests/offline_outbox_v53.cjs"], cwd=ROOT, env=env,
                capture_output=True, text=True, timeout=90)
            if proc.returncode:
                failures.append("IndexedDB atomic outbox")
                print("FAIL IndexedDB atomic outbox\n" + (proc.stdout + proc.stderr)[-2400:], flush=True)
            else:
                print("PASS IndexedDB atomic outbox", flush=True)
    if missing:
        print("NOT VALIDATED (missing dependencies): " + ", ".join(sorted(set(missing))), flush=True)
    print("WARNING: Browser/Safari E2E, real thermal printing and production backup recovery "
          "remain separate acceptance gates.", flush=True)
    if failures or missing:
        print("RELEASE GATE: NOT APPROVED", flush=True)
        return 1
    print("RELEASE GATE: SYNTHETIC TESTS PASSED (not full production certification)", flush=True)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
