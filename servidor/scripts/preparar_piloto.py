#!/usr/bin/env python3
"""Crea un piloto comercial aislado. Ejecutar SOLO en desarrollo, nunca en producción.

Desde servidor/: python scripts/preparar_piloto.py --data-dir ./datos_piloto_v028
Contraseñas y códigos salen SOLO por la terminal en el momento de la creación.
"""
from __future__ import annotations
import argparse
import os
import secrets
import sys
from pathlib import Path

parser=argparse.ArgumentParser(description='Crear empresas y licencias locales de prueba (sin datos reales)')
parser.add_argument('--data-dir',required=True,help='Directorio NUEVO y exclusivo del piloto')
args=parser.parse_args()
folder=Path(args.data_dir).expanduser().resolve()
if os.getenv('MESA_PRODUCTION')=='1':parser.error('Prohibido crear datos de piloto en producción')
if folder.exists() and any(folder.iterdir()):
    parser.error('El directorio debe ser nuevo o estar vacío. Nunca modificar una base existente.')
if any(x in str(folder).lower() for x in ('/var/data','/production','/produccion')):
    parser.error('Selecciona una carpeta de piloto, no una ruta productiva.')
folder.mkdir(parents=True,exist_ok=True)
os.environ['MESA_PRODUCTION']='0'
os.environ['MESA_DATA_DIR']=str(folder)
os.environ['MESA_ENABLE_DAILY_BACKUPS']='0'
os.environ['MESA_ENABLE_PUBLIC_REGISTRATION']='1'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
import server
def secret():return secrets.token_urlsafe(20)
admin_pwd,flow_pwd,kios_pwd=secret(),secret(),secret()
accounts=[
  ('Barbería Horizonte','piloto-barberia','Dueño FlowPass','flowpass@piloto.invalid',flow_pwd,'blank','flowpass_negocio'),
  ('Restaurante Bosque','piloto-restaurante','Dueña KiosTap','kiostap@piloto.invalid',kios_pwd,'cafe','kiostap_pro')]
with TestClient(server.app) as client:
    def req(method,path,token=None,data=None):
        r=client.request(method,'/api'+path,json=data,headers={'Authorization':'Bearer '+token} if token else {})
        if r.status_code>=400:raise RuntimeError(f'{method} {path}: {r.status_code} {r.text[:250]}')
        return r.json()
    with server.connection() as c:
        c.execute('INSERT INTO users(id,email,display_name,password_hash,is_platform_admin) VALUES(?,?,?,?,1)',
            (server.tid(),'admin@piloto.invalid','Administrador Piloto',server.new_hash(admin_pwd)))
    token=req('POST','/login',data={'email':'admin@piloto.invalid','password':admin_pwd})['token']
    created=[]
    for name,slug,owner,email,password,template,plan in accounts:
        business=req('POST','/register',data={'business_name':name,'slug':slug,'name':owner,
            'email':email,'password':password,'template':template})
        bid=business['business_id']
        issued=req('POST',f'/platform/businesses/{bid}/plan-codes',token,
            {'plan':plan,'days':30,'extra_employees':0,'reference':'PILOTO-SIN-COBRO-REAL'})
        created.append((name,email,password,bid,plan,issued['code']))
print('\n'+ '='*68)
print('PILOTO v0.28 CREADO · SOLO BASE LOCAL DE PRUEBA')
print('Datos en:',folder)
print('Administrador: admin@piloto.invalid')
print('Contraseña de administrador:',admin_pwd)
for name,email,password,bid,plan,code in created:
    print('\nNegocio:',name,'| Plan:',plan,'| Empresa:',bid)
    print('Acceso:',email,'| Contraseña:',password)
    print('CÓDIGO SIN CANJEAR:',code)
print('\nIMPORTANTE: Estos códigos SOLO sirven en ESTA base local.')
print('No son licencias pagadas, no funcionan en un servidor comercial.')
print('No compartas esta salida de Terminal con terceros.')
print('\nArrancar servidor (en otra Terminal, desde servidor/):')
print(f'export MESA_DATA_DIR="{folder}"')
print('export MESA_PRODUCTION=0 MESA_ENABLE_DAILY_BACKUPS=0 MESA_ENABLE_PUBLIC_REGISTRATION=0')
print('python -m uvicorn server:app --host 127.0.0.1 --port 8000')
print('Abrir http://127.0.0.1:8000/platform/console para el administrador')
print('Abrir http://127.0.0.1:8000/ para iniciar sesión como negocio')
print('='*68)
