#!/usr/bin/env python3
"""Ejecuta pruebas de módulos en procesos separados para evitar estado global compartido.
No modifica la base de datos del usuario; las pruebas utilizan entornos aislados.
Ejecutar desde servidor/: python scripts/verificar_modulos_finales.py
"""
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
modules = [
    'test_v030_private_plans.py',
    'test_v032_business_control.py',
    'test_v034_payroll_expenses.py',
    'test_v037_commission_balances.py',
    'test_v039_edit_kiosk_caps.py',
    'test_v039_kios_security.py',
    'test_v040_staff_archive.py',
    'test_v041_business_staff_dashboard.py',
    'test_flowpass_public_booking_v020.py',
    'test_flowpass_appointments_v019.py',
    'test_flowpass_staff_v021.py',
    'test_flowpass_checkout_v018.py',
    'test_flowpass_ticket_checkout.py',
    'test_flowpass_v025_operations.py',
    'test_flowpass_reminder_queue_v023.py',
    'test_flowpass_confirm_reminders_v022.py',
    'test_welcome_modules.py',
    'test_flowpass_finance.py',
]
failures = []
for i, module in enumerate(modules, 1):
    print(f'[{i}/{len(modules)}] {module}', flush=True)
    try:
        result = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', f'tests/{module}'], cwd=root, capture_output=True, text=True, timeout=50)
    except subprocess.TimeoutExpired:
        failures.append((module, 'TIMEOUT'))
        print('  TIMEOUT (>50s)', flush=True)
        continue
    print('  ' + ('PASS' if result.returncode == 0 else 'FAIL') + ' · ' + (result.stdout.strip().splitlines()[-1] if result.stdout.strip() else 'No output'), flush=True)
    if result.returncode != 0:
        failures.append((module, (result.stdout+result.stderr)[-1200:]))

print(f'\nRESULTADO: {len(modules)-len(failures)}/{len(modules)} módulos correctos',flush=True)
for name, reason in failures:
    print(f'ERROR {name}: {reason}',flush=True)
sys.exit(bool(failures))
