"""Control básico de que los ZIP públicos no contengan datos locales ni secretos."""
from __future__ import annotations
import sys
import zipfile
from pathlib import PurePosixPath


def check(filename):
    with zipfile.ZipFile(filename) as z:
        bad=[]
        for name in z.namelist():
            if name.endswith('/'):continue
            parts=PurePosixPath(name).parts
            basename=parts[-1].lower()
            if ('data' in parts or '__pycache__' in parts or '.pytest_cache' in parts
                or basename.endswith(('.sqlite','.sqlite3','.db','.env','.pem','.key','.p12'))
                or (basename.startswith('.env') and basename!='.env.example') or basename in ('tracking_secret.bin','mfa_master_key.bin')):
                bad.append(name)
        if bad: raise RuntimeError('El paquete contiene archivos privados: '+', '.join(bad[:5]))
        assert z.testzip() is None,'ZIP corrupto'
        print('ZIP VERIFICADO: sin datos ni secretos detectados; entradas:',len(z.namelist()))

if __name__=='__main__':
    if len(sys.argv)<2:raise SystemExit('Uso: python scripts/verify_package_v045.py archivo.zip')
    for fn in sys.argv[1:]:check(fn)
