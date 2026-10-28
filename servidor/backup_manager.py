"""Respaldo verificable de Mesa Lista (instancia única + copia externa opcional).

Los objetos externos requieren cifrado del proveedor, IAM de mínimos privilegios y retención.
"""
from __future__ import annotations
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import threading
import uuid
import zipfile
from remote_backups import enabled as remote_enabled, upload_verified
from datetime import datetime, timezone
from pathlib import Path

_LOCK = threading.Lock()


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def inspect_archive(path: Path) -> dict:
    """Verifica ZIP + manifiesto + integridad SQLite. No extrae rutas arbitrarias."""
    path = Path(path)
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None:
            raise ValueError('El ZIP contiene archivos corruptos')
        names = z.namelist()
        if len(set(names)) != len(names) or 'manifest.json' not in names or 'mesa_lista.sqlite3' not in names:
            raise ValueError('El ZIP tiene entradas inválidas')
        manifest = json.loads(z.read('manifest.json'))
        files = manifest.get('files', {})
        if not isinstance(files, dict) or set(files) != (set(names) - {'manifest.json'}):
            raise ValueError('El manifiesto no coincide con el ZIP')
        for name, expected in files.items():
            if name.startswith('/') or '..' in Path(name).parts or '\\' in name:
                raise ValueError('Ruta inválida en el respaldo')
            if _hash(z.read(name)) != expected:
                raise ValueError('Suma de comprobación incorrecta: ' + name)
        with tempfile.TemporaryDirectory(prefix='mesa-verify-') as temp:
            db = Path(temp) / 'check.sqlite3'
            db.write_bytes(z.read('mesa_lista.sqlite3'))
            with sqlite3.connect('file:' + str(db) + '?mode=ro', uri=True) as con:
                result = con.execute('PRAGMA integrity_check').fetchone()[0]
                if result != 'ok':
                    raise ValueError('La base de datos del respaldo está dañada: ' + str(result))
        return {'valid': True, 'created_at': manifest['created_at'], 'files': len(files), 'size_bytes': path.stat().st_size, 'sha256': _hash(path.read_bytes())}


def create_backup(db_path: Path, key_file: Path, media_root: Path, backup_dir: Path, retention: int = 14, mirror_dir: Path | None = None) -> dict:
    """Crea y verifica copia atómica; si falla, no elimina copias anteriores."""
    if not _LOCK.acquire(blocking=False):
        raise RuntimeError('Ya se está creando otro respaldo')
    try:
        db_path = Path(db_path)
        backup_dir = Path(backup_dir)
        backup_dir.mkdir(parents=True, exist_ok=True)
        if not db_path.is_file() or not Path(key_file).is_file():
            raise RuntimeError('Falta la base de datos o la clave de seguimiento')
        label = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S') + '_' + uuid.uuid4().hex[:8]
        destination = backup_dir / ('mesa_lista_' + label + '.zip')
        with tempfile.TemporaryDirectory(prefix='.mesa-backup-', dir=backup_dir) as temp:
            temp = Path(temp)
            snap = temp / 'mesa_lista.sqlite3'
            with sqlite3.connect('file:' + str(db_path) + '?mode=ro', uri=True) as src:
                with sqlite3.connect(snap) as out:
                    src.backup(out)
            with sqlite3.connect(snap) as con:
                if con.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                    raise ValueError('Falló la verificación de la copia SQLite')
            files = {'mesa_lista.sqlite3': snap.read_bytes(), 'tracking_secret.bin': Path(key_file).read_bytes()}
            if Path(media_root).exists():
                for item in sorted(Path(media_root).rglob('*')):
                    if item.is_file():
                        files['uploads/' + item.relative_to(media_root).as_posix()] = item.read_bytes()
            manifest = {
                'format': 'mesa-lista-backup-v1',
                'created_at': datetime.now(timezone.utc).isoformat(),
                'files': {name: _hash(raw) for name, raw in files.items()}
            }
            archive = temp / 'archive.zip'
            with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
                for name, raw in files.items():
                    z.writestr(name, raw)
                z.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False, sort_keys=True))
            inspect_archive(archive)
            os.replace(archive, destination)
            try: destination.chmod(0o600)
            except OSError: pass
        result = inspect_archive(destination)
        result['file'] = destination.name
        result['mirror'] = 'no configurado'
        if mirror_dir:
            mirror_dir = Path(mirror_dir).resolve()
            if mirror_dir == backup_dir.resolve():
                raise ValueError('El espejo debe estar en otra carpeta')
            mirror_dir.mkdir(parents=True, exist_ok=True)
            dest_mirror = mirror_dir / destination.name
            copy_tmp = mirror_dir / (destination.name + '.part')
            shutil.copyfile(destination, copy_tmp)
            os.replace(copy_tmp, dest_mirror)
            if inspect_archive(dest_mirror)['sha256'] != result['sha256']:
                raise ValueError('No se verificó el respaldo espejo')
            result['mirror'] = 'verificado'
        result['remote'] = {'status': 'no configurado'}
        if remote_enabled():
            # Sin confirmación remota, interrumpir aquí: conservar respaldos locales.
            result['remote'] = upload_verified(destination, result['sha256'])
        elif os.getenv('MESA_PRODUCTION', '') == '1':
            raise RuntimeError('Producción exige un respaldo externo verificable')
        # Eliminar archivos antiguos solo después de verificar el nuevo respaldo.
        for older in sorted(backup_dir.glob('mesa_lista_*.zip'), key=lambda x: x.stat().st_mtime, reverse=True)[max(1, retention):]:
            older.unlink(missing_ok=True)
        status = backup_dir / 'backup_status.json'
        temp_status = backup_dir / '.backup_status.tmp'
        temp_status.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
        os.replace(temp_status, status)
        return result
    finally:
        _LOCK.release()
