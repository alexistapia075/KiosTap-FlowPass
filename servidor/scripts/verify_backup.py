"""Verifica un respaldo existente sin modificar datos.

Uso: python scripts/verify_backup.py ruta/al/archivo.zip
"""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backup_manager import inspect_archive

if len(sys.argv) != 2:
    raise SystemExit('Uso: python scripts/verify_backup.py RUTA_DEL_RESPALDO.zip')
try:
    result = inspect_archive(Path(sys.argv[1]))
    print(json.dumps(result, indent=2, ensure_ascii=False))
except Exception as exc:
    print('RESPALDO NO VÁLIDO:', exc, file=sys.stderr)
    raise SystemExit(1)
