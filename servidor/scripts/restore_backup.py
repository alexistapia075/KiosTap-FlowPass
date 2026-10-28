"""Restaurar Mesa Lista desde respaldo verificado (siempre con servicio APAGADO).

Uso previo a la restauración (NO escribe):
  python scripts/restore_backup.py ARCHIVO.zip --data-dir /var/data
Ejecución (requiere parar el servicio y autorización humana):
  python scripts/restore_backup.py ARCHIVO.zip --data-dir /var/data --apply --confirm-stopped
No usar en paralelo con Uvicorn, ni sobre el mismo disco durante un despliegue.
"""
from __future__ import annotations
import argparse
import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backup_manager import inspect_archive


def restore(archive: Path, data_dir: Path, apply: bool, confirm_stopped: bool) -> dict:
    archive=archive.resolve()
    data_dir=data_dir.resolve()
    details=inspect_archive(archive)
    if not apply:
        return {'action':'preview',**details,'destination':str(data_dir)}
    if not confirm_stopped:
        raise RuntimeError('Apaga el servidor y confirma con --confirm-stopped')
    if archive.is_relative_to(data_dir):
        raise RuntimeError('Coloca el respaldo fuera del directorio que se va a restaurar')
    if data_dir.exists() and not data_dir.is_dir():
        raise RuntimeError('La carpeta destino debe ser un directorio')
    data_dir.mkdir(parents=True, exist_ok=True)
    # Restaura la carpeta de imágenes completa y la clave de seguimiento junto a la BD.
    with tempfile.TemporaryDirectory(prefix='.mesa-restore-', dir=data_dir.parent) as tmp:
        stage=Path(tmp)
        upload_stage=stage/'uploads'
        upload_stage.mkdir()
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():
                if name=='manifest.json':continue
                target=(stage/name).resolve()
                if not target.is_relative_to(stage):
                    raise RuntimeError('Respaldo con ruta inválida')
                target.parent.mkdir(parents=True,exist_ok=True)
                with z.open(name) as fin, target.open('wb') as fout:
                    shutil.copyfileobj(fin,fout)
        for name in ('mesa_lista.sqlite3','tracking_secret.bin'):
            if not (stage/name).is_file():raise RuntimeError('Falta '+name)
        with sqlite3.connect(stage/'mesa_lista.sqlite3') as con:
            if con.execute('PRAGMA integrity_check').fetchone()[0]!='ok':
                raise RuntimeError('La base restaurada está corrupta')
        old=stage/'old'
        old.mkdir()
        targets=['mesa_lista.sqlite3','mesa_lista.sqlite3-wal','mesa_lista.sqlite3-shm','tracking_secret.bin','uploads']
        swapped=[];installed=[]
        try:
            for name in targets:
                dst=data_dir/name
                if dst.exists():
                    os.replace(dst,old/name)
                    swapped.append(name)
            for name in ('mesa_lista.sqlite3','tracking_secret.bin','uploads'):
                os.replace(stage/name,data_dir/name)
                installed.append(name)
        except Exception:
            for name in installed:
                dest=data_dir/name
                if dest.is_dir():shutil.rmtree(dest)
                else:dest.unlink(missing_ok=True)
            for name in reversed(swapped):
                os.replace(old/name,data_dir/name)
            raise
    return {'action':'restored','destination':str(data_dir),'sha256':details['sha256']}


def main():
    p=argparse.ArgumentParser(description='Restaurar respaldo verificado con servidor detenido')
    p.add_argument('archive',type=Path)
    p.add_argument('--data-dir',required=True,type=Path)
    p.add_argument('--apply',action='store_true')
    p.add_argument('--confirm-stopped',action='store_true')
    args=p.parse_args()
    try:print(json.dumps(restore(args.archive,args.data_dir,args.apply,args.confirm_stopped),ensure_ascii=False,indent=2))
    except Exception as exc:
        print('NO RESTAURADO:',exc,file=sys.stderr)
        raise SystemExit(1)

if __name__=='__main__':main()
