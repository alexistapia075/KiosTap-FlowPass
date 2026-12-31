"""Precondiciones que impiden confundir una demo efímera con producción."""
from __future__ import annotations
import os
from pathlib import Path


def operating_mode() -> str:
    return 'production' if os.getenv('MESA_PRODUCTION', '').strip() == '1' else 'pilot'


def verify_production_config(data_dir: Path) -> None:
    if operating_mode() != 'production':
        return
    problems = []
    path = Path(data_dir).resolve()
    if not Path(os.getenv('MESA_DATA_DIR', '')).is_absolute():
        problems.append('MESA_DATA_DIR debe ser una ruta absoluta')
    # Resolve both sides because /tmp is a symlink on macOS.
    temp_root = Path('/tmp').resolve()
    if path == temp_root or temp_root in path.parents:
        problems.append('No se permite guardar datos de producción en /tmp')
    if os.getenv('MESA_PERSISTENT_VOLUME', '') != '1' or not os.path.ismount(path):
        problems.append('Se requiere un disco realmente montado en MESA_DATA_DIR y MESA_PERSISTENT_VOLUME=1')
    if not os.getenv('MESA_BACKUP_S3_BUCKET', '').strip():
        problems.append('Configura MESA_BACKUP_S3_BUCKET para copias externas')
    if os.getenv('MESA_ENABLE_DAILY_BACKUPS', '1') != '1':
        problems.append('Habilita MESA_ENABLE_DAILY_BACKUPS=1')
    if os.getenv('MESA_ENABLE_PUBLIC_REGISTRATION', '0') != '0':
        problems.append('Deshabilita el autorregistro público en producción')
    if problems:
        raise RuntimeError('Mesa Lista no iniciará en producción: ' + '; '.join(problems))
    path.mkdir(parents=True, exist_ok=True)
    test = path / '.mesa-write-test'
    try:
        with test.open('wb') as f:
            f.write(b'Mesa Lista: verificar escritura y sincronizacion')
            f.flush(); os.fsync(f.fileno())
    finally:
        test.unlink(missing_ok=True)
