"""Enroll an existing platform administrator in offline TOTP (pilot/production).
Only run locally using the same MESA_DATA_DIR as the actual server. Back up
MESA_MFA_MASTER_KEY OUTSIDE the database and never send the secret in chat.
"""
import os,sys
from argparse import ArgumentParser
from getpass import getpass
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import connection,check_hash,TRACK_KEY,operating_mode,now
from admin_mfa import new_secret,seal,encryption_key,otpauth_uri
p=ArgumentParser();p.add_argument('--email',required=True);p.add_argument('--rotate',action='store_true')
a=p.parse_args();email=a.email.strip().lower()
with connection() as db:
    row=db.execute('SELECT id,password_hash FROM users WHERE email=? AND is_platform_admin=1 AND active=1',(email,)).fetchone()
    if not row:p.error('Administrador activo no encontrado')
    has=bool(db.execute('SELECT 1 FROM platform_mfa WHERE user_id=?',(row['id'],)).fetchone())
if has and not a.rotate:p.error('MFA ya configurado. Usa --rotate para invalidar el secreto anterior')
password=getpass('Confirma tu contraseña de administrador: ')
if not check_hash(password,row['password_hash']):p.error('Contraseña incorrecta')
if a.rotate and input('Esto cerrará todas sus sesiones. Escribe ROTAR para confirmar: ')!='ROTAR':p.error('Cancelado')
key=encryption_key(TRACK_KEY,operating_mode()=='production')
secret=new_secret()
with connection() as db:
    db.execute('BEGIN IMMEDIATE')
    db.execute('INSERT INTO platform_mfa(user_id,encrypted_secret,last_step,created_at) VALUES(?,?,-1,?) ON CONFLICT(user_id) DO UPDATE SET encrypted_secret=excluded.encrypted_secret,last_step=-1,created_at=excluded.created_at',
               (row['id'],seal(secret,key,row['id']),now()))
    db.execute('DELETE FROM sessions WHERE user_id=?',(row['id'],))
print('MFA habilitado. Agrega esta clave manualmente a tu app de autenticación:')
print('CUENTA:',email)
print('SECRETO (guardar de forma segura, no compartir):',secret)
print('URI para apps autenticadoras:',otpauth_uri(secret,email))
print('Todas las sesiones previas del administrador se invalidaron.')
