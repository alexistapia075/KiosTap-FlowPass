"""Verificaciones reproducibles sin compartir estado entre scripts heredados.

Uso desde servidor/: python scripts/run_checks.py
"""
from __future__ import annotations
import subprocess
import sys
import shutil
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
legacy=(
    'tests/test_v093_security.py',
    'tests/test_v094_resilience.py',
    'tests/test_v095_live.py',
)
checks=[
    ('Pruebas de la base operativa', [sys.executable,'-m','pytest','-q','tests/test_v010_operations.py','tests/test_v010_restart_persistence.py','tests/test_v010_cash_integrity.py','tests/test_v010_refunds.py','tests/test_flowpass.py','tests/test_activation_codes.py','tests/test_prismatic_ui_v024.py','tests/test_v026_commercial_plans.py','tests/test_v027_commercial_console.py','tests/test_v028_piloto_comercial.py','tests/test_v045_reliability.py']),
    *[(name, [sys.executable,name]) for name in legacy],
    ('Sintaxis Python', [sys.executable,'-m','compileall','-q','server.py','flowpass_module.py','feature_access.py','activation_codes.py','commercial_plans.py','backup_manager.py','operations.py','remote_backups.py','scripts']),
]
node=shutil.which('node')
if node:
    checks.append(('Sintaxis interfaz premium', [node,'--check','web/premium_online.js']))

for title,command in checks:
    print(f'\n▶ {title}',flush=True)
    done=subprocess.run(command,cwd=ROOT)
    if done.returncode:
        print(f'\n✗ FALLÓ: {title} (código {done.returncode})',flush=True)
        raise SystemExit(done.returncode)
print('\n✓ TODOS LOS CONTROLES DISPONIBLES PASARON',flush=True)
