"""Create privileged platform account locally, NEVER by public web registration.
Run with MESA_DATA_DIR set to deployment's data directory:
  python scripts/create_platform_admin.py --email admin@example.com
Prompts for the password securely (minimum 16 characters).
"""
import sys
from pathlib import Path
from getpass import getpass
from argparse import ArgumentParser
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import connection, new_hash, tid

parser=ArgumentParser();parser.add_argument('--email',required=True);parser.add_argument('--name',default='Administrador general');args=parser.parse_args()
email=args.email.strip().lower()
if '@' not in email:parser.error('Correo inválido')
password=getpass('Contraseña de administrador (mínimo 16 caracteres): ')
if len(password)<16:parser.error('La contraseña debe tener al menos 16 caracteres')
confirm=getpass('Repetir contraseña: ')
if password!=confirm:parser.error('Las contraseñas no coinciden')
with connection() as con:
    row=con.execute('SELECT id FROM users WHERE email=?',(email,)).fetchone()
    if row:
        con.execute('UPDATE users SET is_platform_admin=1,password_hash=?,active=1 WHERE id=?',(new_hash(password),row['id']))
        con.execute('DELETE FROM sessions WHERE user_id=?',(row['id'],))
    else:
        con.execute('INSERT INTO users(id,email,display_name,password_hash,is_platform_admin) VALUES (?,?,?,?,1)',(tid(),email,args.name,new_hash(password)))
print('Cuenta general habilitada. No compartas sus credenciales.')
