#!/usr/bin/env python3
"""Diagnóstico de rutas del piloto, sin iniciar sesión ni modificar datos.
Uso: python scripts/diagnostico_local.py --base http://127.0.0.1:8000
Para comprobar un dispositivo móvil se debe abrir la IP del Mac DESDE el móvil.
"""
from __future__ import annotations
import argparse
import json
import urllib.error
import urllib.request
from urllib.parse import urlparse

paths = [
    ('Estado del servidor', '/api/health'),
    ('Inicio KiosTap', '/'),
    ('Business Control', '/platform/console'),
    ('Panel FlowPass', '/flowpass-panel'),
    ('Turnos públicos del piloto', '/flowpass/piloto-barberia'),
    ('Menú público del piloto', '/pedido/piloto-restaurante'),
]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default='http://127.0.0.1:8000')
    args = parser.parse_args()
    parsed = urlparse(args.base)
    if parsed.scheme not in ('http','https') or not parsed.netloc:
        parser.error('Usa una URL http(s) completa, por ejemplo http://127.0.0.1:8000')
    failures = 0
    for label, path in paths:
        url = args.base.rstrip('/') + path
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'KiosTap-Release-Diagnostic/1.0'})
            with urllib.request.urlopen(req,timeout=6) as resp:
                code=resp.status
                data=resp.read(3072)
                ct=resp.headers.get('Content-Type','')
            if code != 200:
                failures += 1
                print(f'ADVERTENCIA · {label}: HTTP {code}')
            elif path == '/api/health' and ('json' in ct):
                try:
                    info=json.loads(data)
                    print(f'OK · {label}: HTTP {code} · respuesta disponible')
                except json.JSONDecodeError:
                    print(f'OK · {label}: HTTP {code} · JSON no verificado')
            else:
                print(f'OK · {label}: HTTP {code}')
        except urllib.error.HTTPError as exc:
            failures += 1
            print(f'FALLO · {label}: HTTP {exc.code} ({path})')
        except Exception as exc:
            failures += 1
            print(f'FALLO · {label}: {type(exc).__name__}; revisa servidor y red ({path})')
    print(f'\nResultado: {len(paths)-failures}/{len(paths)} rutas respondieron con HTTP 200.')
    print('NOTA: este diagnóstico no prueba pagos, permisos ni acceso desde iPhone.')
    raise SystemExit(bool(failures))

if __name__ == '__main__':
    main()
