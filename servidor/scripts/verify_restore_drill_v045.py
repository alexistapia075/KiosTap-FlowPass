"""Ensayo NO DESTRUCTIVO de restauración de un ZIP de respaldo.

Ejemplo: python scripts/verify_restore_drill_v045.py /ruta/respaldo.zip
El servidor original y MESA_DATA_DIR no se modifican. No da una garantía de
restauración de infraestructura externa ni sustituye una prueba de desastre.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import sqlite3
import tempfile
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backup_manager import inspect_archive
from scripts.restore_backup import restore


def verify_restoration(archive: Path) -> dict:
    archive=archive.resolve(strict=True)
    verified=inspect_archive(archive)
    # Restaurar en una carpeta temporal distinta, nunca sobre los datos activos.
    with tempfile.TemporaryDirectory(prefix='kiostap-restore-drill-') as tmp:
        destination=Path(tmp)/'sandbox-only'
        outcome=restore(archive,destination,apply=True,confirm_stopped=True)
        with sqlite3.connect(destination/'mesa_lista.sqlite3') as db:
            integrity=db.execute('PRAGMA integrity_check').fetchone()[0]
            fk=db.execute('PRAGMA foreign_key_check').fetchall()
            if integrity!='ok' or fk:
                raise ValueError('Falló integridad o referencias de la base restaurada')
            tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            # No registrar nombres ni datos de los clientes: solo conteos para el ensayo.
            counts={name:db.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
                    for name in ('businesses','orders','users','fp_appointments') if name in tables}
        track=destination/'tracking_secret.bin'
        if not track.is_file() or not track.read_bytes():
            raise ValueError('La copia restaurada no conserva la clave de seguimiento')
        upload_count=sum(1 for p in (destination/'uploads').rglob('*') if p.is_file())
        return {'ok':True,'backup_sha256':verified['sha256'],
                'restored_sha256':outcome['sha256'],'integrity':integrity,
                'foreign_key_errors':len(fk),'table_counts':counts,
                'uploaded_files':upload_count,'active_data_modified':False}


def main():
    parser=argparse.ArgumentParser(description='Ensayo de recuperación sin tocar la base del negocio')
    parser.add_argument('archive',type=Path)
    args=parser.parse_args()
    try:
        print(json.dumps(verify_restoration(args.archive),ensure_ascii=False,indent=2))
    except Exception as e:
        print('NO VALIDADO:',str(e),file=sys.stderr)
        return 1
    return 0

if __name__=='__main__':
    raise SystemExit(main())
